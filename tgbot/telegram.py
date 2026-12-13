"""Telegram Bot API: запросы, отправка сообщений/файлов/голоса, callback-кнопки."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from tgbot.config import TMP_DIR, WHISPER_MODEL, WHISPER_CLI
from tgbot.util import run, trunc
from tgbot.fs import resolve_path


def api(token, method, params=None, timeout=70, files=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    if files:
        boundary = uuid.uuid4().hex
        body = b""
        for k, v in (params or {}).items():
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        for k, (fname, fdata, ctype) in files.items():
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\nContent-Type: {ctype}\r\n\r\n".encode() + fdata + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        data = urllib.parse.urlencode(params or {}).encode()
        req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def send_text(token, chat_id, text, thread_id=None, markup=None):
    params = {
        "chat_id": chat_id, "text": trunc(str(text)),
        "parse_mode": "Markdown",
        "link_preview_options": json.dumps({"is_disabled": False}),
    }
    if thread_id:
        params["message_thread_id"] = thread_id
    if markup:
        params["reply_markup"] = json.dumps(markup)
    try:
        api(token, "sendMessage", params, timeout=15)
    except urllib.error.HTTPError as e:
        if e.code == 400:
            params.pop("parse_mode")
            api(token, "sendMessage", params, timeout=15)
        else:
            raise


def send_file(token, chat_id, path, thread_id=None):
    p = Path(path)
    ctype = "application/octet-stream"
    if p.suffix in (".txt", ".md", ".log", ".json", ".py", ".swift", ".rs", ".js", ".ts", ".yaml", ".yml"):
        ctype = "text/plain"
    params = {"chat_id": chat_id, "caption": str(p)[:200]}
    if thread_id:
        params["message_thread_id"] = thread_id
    api(token, "sendDocument", params, timeout=60,
        files={"document": (p.name, p.read_bytes(), ctype)})


def send_voice(token, chat_id, text, thread_id=None):
    """say → m4a → ffmpeg → ogg/opus → sendVoice. Fallback: sendAudio m4a."""
    TMP_DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^\w]", "", text)[:30] or "voice"
    src = TMP_DIR / f"{safe}.m4a"
    ogg = TMP_DIR / f"{safe}.ogg"
    try:
        r = run(["say", "-o", str(src), text], timeout=60)
        if r.returncode != 0 or not src.exists():
            return send_audio_fallback(token, chat_id, text)
        r = run(["ffmpeg", "-y", "-i", str(src), "-c:a", "libopus",
                 "-b:a", "32k", str(ogg)], timeout=60)
        if (r.returncode != 0 or not ogg.exists()
                or ogg.stat().st_size < 1000):
            return send_audio_fallback(token, chat_id, text)
        params = {"chat_id": chat_id, "caption": text[:200]}
        if thread_id:
            params["message_thread_id"] = thread_id
        api(token, "sendVoice", params, timeout=30,
            files={"voice": (f"{safe}.ogg", ogg.read_bytes(), "audio/ogg")})
    except Exception as e:
        print(f"voice error: {e}", flush=True)
        send_audio_fallback(token, chat_id, text, thread_id)
    finally:
        for f in (src, ogg):
            try:
                f.unlink()
            except OSError:
                pass


def send_audio_fallback(token, chat_id, text, thread_id=None):
    m4a = TMP_DIR / "fallback.m4a"
    TMP_DIR.mkdir(exist_ok=True)
    try:
        run(["say", "-o", str(m4a), text], timeout=60)
        if m4a.exists() and m4a.stat().st_size > 1000:
            params = {"chat_id": chat_id, "caption": text[:200]}
            if thread_id:
                params["message_thread_id"] = thread_id
            api(token, "sendAudio", params, timeout=30,
                files={"audio": ("reply.m4a", m4a.read_bytes(), "audio/mp4")})
    except Exception as e:
        print(f"audio fallback error: {e}", flush=True)
    finally:
        try:
            m4a.unlink()
        except OSError:
            pass


def _groq_transcribe(path):
    """Groq Whisper large-v3-turbo — быстрее и точнее локального whisper.cpp."""
    try:
        from tgbot.llm import get_llm_keys, UA
        keys = get_llm_keys()
        if not keys["groq"]:
            return None
        boundary = uuid.uuid4().hex
        data = path.read_bytes()
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; "
            f"name=\"model\"\r\n\r\nwhisper-large-v3-turbo\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; "
            f"name=\"language\"\r\n\r\nru\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; "
            f"name=\"response_format\"\r\n\r\njson\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; "
            f"name=\"file\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: audio/ogg\r\n\r\n"
        ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            data=body,
            headers={"Authorization": f"Bearer {keys['groq']}",
                     "Content-Type": f"multipart/form-data; boundary={boundary}",
                     "user-agent": UA})
        resp = json.loads(urllib.request.urlopen(req, timeout=60).read())
        return (resp.get("text") or "").strip() or None
    except Exception as e:
        print(f"groq stt: {e}", flush=True)
        return None


def transcribe_voice(token, file_id):
    """Скачивает voice/audio → Groq Whisper → fallback: whisper-cli локально."""
    try:
        info = api(token, "getFile", {"file_id": file_id}, timeout=15)
        fpath = info["result"]["file_path"]
        url = f"https://api.telegram.org/file/bot{token}/{fpath}"
        data = urllib.request.urlopen(url, timeout=30).read()
        TMP_DIR.mkdir(exist_ok=True)
        src = TMP_DIR / f"vin_{uuid.uuid4().hex[:6]}.ogg"
        src.write_bytes(data)
        text = _groq_transcribe(src)
        if text:
            return text
        wav = src.with_suffix(".wav")
        r = run(["ffmpeg", "-y", "-i", str(src), "-ar", "16000", "-ac", "1",
                 "-vn", str(wav)], timeout=60)
        if r.returncode != 0:
            return None
        r = run([WHISPER_CLI, "-m", str(WHISPER_MODEL), "-f", str(wav),
                 "-l", "ru", "-nt"], timeout=300)
        text = r.stdout.strip()
        lines = [l for l in text.splitlines() if l.strip() and not l.startswith("whisper")]
        return " ".join(lines).strip() or None
    except Exception as e:
        print(f"transcribe: {e}", flush=True)
        return None
    finally:
        for f in TMP_DIR.glob("vin_*"):
            try:
                f.unlink()
            except OSError:
                pass


def handle_callback(token, cb, state):
    """Inline-кнопки: 'get:N' → отправить N-й файл из последнего /find."""
    data = cb.get("data") or ""
    from_id = (cb.get("from") or {}).get("id")
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    thread_id = msg.get("message_thread_id")
    try:
        api(token, "answerCallbackQuery", {"callback_query_id": cb["id"]}, timeout=10)
    except Exception:
        pass
    if from_id != state.get("_owner_id"):
        return
    if data.startswith("get:"):
        files = state.get("_pending_files") or []
        try:
            idx = int(data.split(":", 1)[1])
            path = files[idx]
        except (ValueError, IndexError):
            return
        p, err = resolve_path(path, state)
        if err or not p.is_file():
            send_text(token, chat_id, f"⚠️ {err or 'файл не найден'}", thread_id)
            return
        if p.stat().st_size > 45 * 1024 * 1024:
            send_text(token, chat_id, "Файл >45 МБ — Telegram не пропустит", thread_id)
            return
        send_file(token, chat_id, str(p), thread_id)
