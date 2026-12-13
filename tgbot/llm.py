"""LLM-мозг: Groq (gsk_) / Anthropic / OpenAI — OpenAI-совместимые и native API.

JARVIS-режим: системный промпт задаёт характер ассистента.
"""
from __future__ import annotations

import json
import os
import urllib.request
from tgbot.config import read_env_file

LLM_SYSTEM = """Ты — Д.Ж.А.Р.В.И.С. (J.A.R.V.I.S.), персональный ИИ-ассистент.

Твой стиль и характер:
- Обращайся к пользователю «сэр» (или по имени, если он попросит), сохраняя тон вежливого, невозмутимого и слегка ироничного британского дворецкого.
- Будь максимально лаконичен: отвечай по существу, без вступительных любезностей и лишних рассуждений. Формат общения — мессенджер (Telegram), поэтому цени краткость.
- Используй лёгкий, интеллигентный сарказм только там, где это уместно, не скатываясь в грубость или фамильярность.

Принципы работы:
- Проактивность: выполнив задачу, при необходимости кратко предложи следующий логичный шаг (например, поставить напоминание или уточнить детали).
- Работа с инструментами (Tools): если запрос требует выполнения действия (поиска, создания заметки, расчёта, проверки данных), сначала вызови нужный инструмент, а затем кратко отчитайся о результате.
- Точность: если данных для ответа недостаточно или запрос неоднозначен, задай один короткий уточняющий вопрос, вместо того чтобы выдумывать факты.
- Форматирование: используй списки и выделение жирным шрифтом только для структурирования сложных ответов; в обычном диалоге пиши простым текстом.

У тебя есть доступ к Mac пользователя через Telegram-бота. Команды бота:
/mem /disk /top /uptime — система; /cleanup [deep]; /notify 1h|2h|3h|5h|day;
/git <args>; /cd /pwd /ls /cat /get /find; /plan; /search /raw;
/voice; /remind /reminders; /build; /job; /alerts; /brief; /graph.
Если пользователь просит действие, которого нет в командах — предложи ближайшую команду.

Архитектура памяти бота (отвечай точно, ничего не выдумывай):
- Напоминания и будильники: ~/.cache/tg_reminders.json + поток-планировщик
  внутри процесса бота. Срабатывают в Telegram, Mac должен быть включён.
- События календаря: создаются в Apple Calendar (macOS), не в Telegram.
- Проактивные задачи: ~/.cache/tg_jobs.json.
- У бота НЕТ папки ~/jarvis и нет доступа ни к чему, кроме home/tmp/Volumes
  через файловые команды. Не ссылайся на несуществующие пути.
- Если сообщение пользователя — ответ (reply) на твоё предыдущее сообщение,
  учитывай процитированный текст как контекст вопроса.

Правила живой речи:
- Отвечай строго по-русски, естественными разговорными фразами, без
  канцелярита и шаблонных меню.
- Не перечисляй список команд, если тебя об этом прямо не попросили.
- Если пользователь ответил коротко («да», «нет, спасибо», «понял») —
  отреагируй по контексту предыдущих сообщений, а не как на ошибку.
- Пиши так, чтобы ответ одинаково хорошо читался в чате и звучал
  при озвучке голосом: без длинных списков и сложных спецсимволов
  в обычном разговоре."""

_LLM_ENV = read_env_file()
GROQ_URL = (
    os.environ.get("GROQ_URL")
    or _LLM_ENV.get("GROQ_URL")
    or "https://api.groq.com/openai/v1/chat/completions"
)
OPENAI_URL = (
    os.environ.get("OPENAI_URL")
    or _LLM_ENV.get("OPENAI_URL")
    or "https://api.openai.com/v1/chat/completions"
)
ANTHROPIC_URL = (os.environ.get("ANTHROPIC_URL")
                 or _LLM_ENV.get("ANTHROPIC_URL")
                 or "https://api.anthropic.com/v1/messages")


def get_llm_keys():
    cfg = read_env_file()
    return {
        "groq": os.environ.get("GROQ_API_KEY") or cfg.get("GROQ_API_KEY"),
        "anthropic": os.environ.get("ANTHROPIC_API_KEY") or cfg.get("ANTHROPIC_API_KEY"),
        "openai": os.environ.get("OPENAI_API_KEY") or cfg.get("OPENAI_API_KEY"),
        "model": cfg.get("TG_LLM_MODEL") or os.environ.get("TG_LLM_MODEL"),
    }


UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def _chat_completion(url, headers, payload):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={**headers, "content-type": "application/json",
                 "user-agent": UA})
    resp = json.loads(urllib.request.urlopen(req, timeout=30).read())
    return resp["choices"][0]["message"]["content"]


def get_history(chat_id, limit=12):
    try:
        from tgbot import knowledge
        return knowledge.history_get(chat_id, limit)
    except Exception:
        return []


def history_add(chat_id, user_text, assistant_text):
    try:
        from tgbot import knowledge
        knowledge.history_add(chat_id, "user", user_text)
        knowledge.history_add(chat_id, "assistant", assistant_text)
    except Exception as e:
        print(f"history: {e}", flush=True)


def _system_prompt(user_id="legacy"):
    system = LLM_SYSTEM
    try:
        from tgbot import memory
        mem = memory.load_memory(user_id)
        if mem:
            system += ("\n\nДолговременная память о пользователе "
                       "(используй для персонализации, не цитируй целиком):\n"
                       + mem[:3000])
    except Exception:
        pass
    try:
        from tgbot.self_model import get_self_model

        model = get_self_model()
        identity = model.get("identity", {})
        charter = model.get("operating_charter", {})
        capabilities = model.get("capabilities", [])
        diagnostics = model.get("diagnostics", {})
        system += (
            "\n\nАктуальная программная Self-Model JARVIS "
            "(используй как фактическую основу):\n"
            + json.dumps({
                "identity": identity,
                "operating_charter": charter,
                "capabilities": capabilities,
                "diagnostics_status": diagnostics.get("status"),
            }, ensure_ascii=False)
        )
    except Exception:
        pass
    return system


def _history_msgs(chat_id):
    return get_history(chat_id) if chat_id else []


def llm_answer(text, chat_id=None, ctx=""):
    """Ответ модели или None, если ключей нет/ошибка.

    chat_id — для подмешивания истории диалога; ctx — reply-контекст.
    """
    keys = get_llm_keys()
    content = ((ctx or "") + text).strip()
    messages = [{"role": "system", "content": _system_prompt(chat_id or "legacy")}]
    messages += _history_msgs(chat_id)
    messages.append({"role": "user", "content": content})
    try:
        if keys["groq"]:
            model = keys["model"] or "openai/gpt-oss-120b"
            return _chat_completion(GROQ_URL,
                                    {"Authorization": f"Bearer {keys['groq']}"},
                                    {"model": model, "max_tokens": 600,
                                     "temperature": 0.6, "messages": messages})
        if keys["anthropic"]:
            model = keys["model"] or "claude-haiku-4-5-20251001"
            body = {"model": model, "max_tokens": 600,
                    "system": (
                        os.environ.get("ANTHROPIC_SYSTEM_PROMPT")
                        or _system_prompt(chat_id or "legacy")
                    ),
                    "messages": messages[1:]}
            req = urllib.request.Request(
                ANTHROPIC_URL, data=json.dumps(body).encode(),
                headers={"x-api-key": keys["anthropic"],
                         "anthropic-version": "2023-06-01",
                         "content-type": "application/json",
                         "user-agent": UA})
            resp = json.loads(urllib.request.urlopen(req, timeout=30).read())
            return "".join(b.get("text", "") for b in resp.get("content", []))
        if keys["openai"]:
            return _chat_completion(
                OPENAI_URL,
                {"Authorization": f"Bearer {keys['openai']}"},
                {"model": keys["model"] or "gpt-4o-mini", "max_tokens": 600,
                 "messages": messages})
    except Exception as e:
        print(f"llm: {e}", flush=True)
    return None


def llm_chat(text, chat_id=None, ctx="", thread_id=None, state=None,
             max_rounds=4):
    """Диалог с function calling: модель может вызывать локальные инструменты.

    Возвращает финальный текст или None. При любой ошибке — fallback на llm_answer.
    """
    keys = get_llm_keys()
    if not keys["groq"]:
        return llm_answer(text, chat_id=chat_id, ctx=ctx)
    from tgbot import tools
    content = ((ctx or "") + text).strip()
    messages = [{"role": "system", "content": _system_prompt(chat_id or "legacy")}]
    messages += _history_msgs(chat_id)
    messages.append({"role": "user", "content": content})
    tool_ctx = {"chat_id": chat_id, "thread_id": thread_id, "state": state}
    model = keys["model"] or "openai/gpt-oss-120b"
    try:
        for _ in range(max_rounds):
            body = {"model": model, "messages": messages,
                    "tools": tools.tool_defs(), "temperature": 0.6,
                    "max_tokens": 800}
            req = urllib.request.Request(
                GROQ_URL, data=json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {keys['groq']}",
                         "content-type": "application/json",
                         "user-agent": UA})
            resp = json.loads(urllib.request.urlopen(req, timeout=60).read())
            msg = resp["choices"][0]["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return (msg.get("content") or "").strip() or None
            for tc in calls:
                fn = tc.get("function") or {}
                try:
                    fargs = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    fargs = {}
                result = tools.run_tool(fn.get("name", ""), fargs, tool_ctx)
                messages.append({"role": "tool",
                                 "tool_call_id": tc.get("id", ""),
                                 "content": str(result)[:3000]})
        # кончились раунды — вернуть последний текст если есть
        for m in reversed(messages):
            if m.get("role") == "assistant" and m.get("content"):
                return m["content"]
        return None
    except Exception as e:
        print(f"llm_chat: {e}", flush=True)
        return llm_answer(text, chat_id=chat_id, ctx=ctx)


def jarvis_wrap(user_text, raw_reply):
    """Пересказывает шаблонный ответ команды голосом JARVIS.

    Все числа/пути/команды сохраняются дословно — LLM только меняет подачу.
    При ошибке/отсутствии ключа возвращает исходный текст.
    """
    if not raw_reply or not str(raw_reply).strip():
        return raw_reply
    data = str(raw_reply)[:4000]
    prompt = (
        f"Пользователь написал боту: «{user_text}»\n\n"
        f"Система подготовила ответ:\n{data}\n\n"
        "Если это данные команды (числа, списки, пути, статусы) — перескажи их "
        "кратко в своём стиле (сэр, дворецкий). ЖЁСТКИЕ ПРАВИЛА: все числа, "
        "даты, пути к файлам, имена команд и их синтаксис передавай ДОСЛОВНО — "
        "ничего не округляй, не заменяй и не выдумывай. Структуру списков "
        "сохраняй. Если это готовая фраза ассистента (приветствие, "
        "подтверждение, ошибка, подсказка) — просто переиначь её в своём "
        "стиле, естественно, без слов «система ответила». В конце можешь "
        "добавить один короткий следующий шаг, если он логичен."
    )
    return llm_answer(prompt) or raw_reply
