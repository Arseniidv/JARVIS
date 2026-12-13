"""Документы: скачать из Telegram → извлечь текст → LLM-саммари."""
from __future__ import annotations

import urllib.request
import uuid
from pathlib import Path
from tgbot.config import TMP_DIR
from tgbot.util import run, trunc
from tgbot.telegram import api

TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".yaml", ".yml",
            ".log", ".csv", ".swift", ".rs", ".html", ".css", ".sh", ".sql"}
OFFICE_EXT = {".doc", ".docx", ".rtf"}
MAX_PDF_PAGES = 30
MAX_DOWNLOAD = 20 * 1024 * 1024   # 20 МБ
MAX_TEXT = 30000                  # символов в LLM


def download(token, file_id):
    info = api(token, "getFile", {"file_id": file_id}, timeout=20)
    fpath = info["result"]["file_path"]
    size = info["result"].get("file_size", 0)
    if size > MAX_DOWNLOAD:
        return None, f"Файл {size // 1024 // 1024} МБ — слишком большой"
    url = f"https://api.telegram.org/file/bot{token}/{fpath}"
    data = urllib.request.urlopen(url, timeout=60).read()
    TMP_DIR.mkdir(exist_ok=True)
    p = TMP_DIR / f"doc_{uuid.uuid4().hex[:6]}_{Path(fpath).name}"
    p.write_bytes(data)
    return p, None


def _pdf_text(path):
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        parts = []
        for i, page in enumerate(reader.pages[:MAX_PDF_PAGES]):
            parts.append(page.extract_text() or "")
        text = "\n".join(parts).strip()
        if len(reader.pages) > MAX_PDF_PAGES:
            text += f"\n… [ещё {len(reader.pages) - MAX_PDF_PAGES} стр.]"
        return text or None
    except Exception as e:
        print(f"pdf extract: {e}", flush=True)
        return None


def extract_text(path):
    suf = path.suffix.lower()
    try:
        if suf == ".pdf":
            return _pdf_text(path)
        if suf in TEXT_EXT:
            return path.read_text(errors="ignore")
        if suf in OFFICE_EXT:
            r = run(["textutil", "-convert", "txt", "-stdout", str(path)],
                    timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout
        return None
    except Exception:
        return None


def handle_document(token, doc):
    """Возвращает саммари текстом или None если формат не поддерживается."""
    path, err = download(token, doc["file_id"])
    if err:
        return f"⚠️ {err}"
    try:
        name = doc.get("file_name") or path.name
        text = extract_text(path)
        if text is None:
            return (f"📄 «{name}» — формат не читаю. Могу: txt/md/код, "
                    f"pdf, doc/docx/rtf.")
        text = trunc(text, MAX_TEXT)
        from tgbot import llm
        ans = llm.llm_answer(
            f"Пользователь прислал документ «{name}». Вот его текст:\n\n"
            f"{text}\n\nПрочитай и кратко перескажи суть по-русски, "
            f"по пунктам если уместно.")
        return ans or (f"📄 «{name}» прочитан ({len(text)} символов), "
                       f"но LLM недоступен для саммари.")
    finally:
        try:
            path.unlink()
        except OSError:
            pass
