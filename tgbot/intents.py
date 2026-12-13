"""Natural-language intents: распознавание намерений в обычном тексте."""
from __future__ import annotations

import re
from datetime import datetime
from tgbot.store import save_state
from tgbot.util import trunc
from tgbot import system, fs, dev, web, calendar, remind, llm, jobs, alerts, memory

GREET_RE = re.compile(r"^(привет|здравствуй|здорово|hello|hi|добрый (день|вечер|утро)|салют|хай)\b", re.I)
BYE_RE = re.compile(r"^(пока|до свидания|спасибо|благодарю|thanks|bye)\b", re.I)


def detect_voice_toggle(text, state):
    """'пришли голосовое' / 'ответь текстом'."""
    low = text.lower()
    if text.strip().startswith("/"):
        return None
    if "голосов" in low or "озвуч" in low:
        if not state["voice_mode"]:
            state["voice_mode"] = True
            save_state(state)
            return "🔊 Голосовой режим ВКЛ — теперь отвечаю голосом и текстом. «ответь текстом» — выключить."
        return None
    if ("текст" in low and ("ответ" in low or "пиши" in low or "напиши" in low)) or "без голоса" in low:
        if state["voice_mode"]:
            state["voice_mode"] = False
            save_state(state)
            return "💬 Голосовой режим ВЫКЛ — отвечаю только текстом."
        return None
    return None


def natural_dispatch(text, state, chat_id, thread_id, topics, routes, ctx="",
                     channel="", conversation_id=None):
    low = text.lower().strip()

    if GREET_RE.match(low):
        return ("Привет! Я твой командный бот 🖥\n"
                "Спроси что угодно: «память», «диск», «почисти кэш», "
                "«план на сегодня», «git status», «найди файл X», "
                "«погода», «что нового в чате». /help — все команды."), None

    if BYE_RE.match(low):
        return "👋 Обращайся!", None

    # ---- автономность: задачи по расписанию, сводка, алерты ----
    m = re.search(r"кажд(ое|ый|ую|ые|ого|ей)\s+(утро|день|вечер|час|часа|\d+\s*мин\w*|\d+\s*час\w*)", low)
    if m:
        period, when = m.group(1), m.group(2)
        rest = low[m.end():].strip(" ,.;")
        # угадать действие по тексту
        if re.search(r"памят|ram", rest):
            action = "report:mem"
        elif re.search(r"диск|место", rest):
            action = "report:disk"
        elif re.search(r"топ|cpu|процесс", rest):
            action = "report:top"
        elif re.search(r"сводк|брифинг|план|статус|отчёт|отчет", rest) or not rest:
            action = "report:briefing"
        else:
            action = f"say:{rest}"
        if when == "утро":
            return jobs.cmd_job_add(["daily", "09:00", action], chat_id, thread_id), None
        if when in ("день", "вечер"):
            return jobs.cmd_job_add(["daily", "18:00" if when == "вечер" else "14:00", action],
                                    chat_id, thread_id), None
        mm = re.match(r"(\d+)\s*(мин\w*|час\w*)", when)
        if mm:
            n = int(mm.group(1))
            unit = mm.group(2)
            spec = f"{n}{'h' if unit.startswith('час') else 'm'}"
            kind = "every"
            return jobs.cmd_job_add([kind, spec, action], chat_id, thread_id), None
        return jobs.cmd_job_add(["every", "1h", action], chat_id, thread_id), None

    if re.search(r"сводк|брифинг|итог[иа] дня|подведи итог", low):
        return jobs.run_action("report:briefing"), None
    if re.search(r"выключи алерт|отключи алерт|стоп алерт", low):
        return alerts.cmd_alerts(["off"]), None
    if re.search(r"включи алерт", low):
        return alerts.cmd_alerts(["on"]), None

    # будильник: «разбуди в 7:30», «поставь будильник на 7:00»
    m = re.match(r"(?:разбуди(?:\s+меня)?|поставь\s+будильник|заведи\s+будильник)"
                 r"(?:\s+(?:на|в))?\s*(.+)", low)
    if m and re.search(r"\d", m.group(1)):
        due = remind.parse_due(m.group(1))
        if due:
            return remind.add_reminder(chat_id, thread_id, "⏰ Будильник", due), None

    # событие в календарь: «создай встречу завтра в 15:00», «добавь планёрку»
    if re.search(r"(создай|добавь|запланируй|поставь).{0,40}"
                 r"(встреч|событ|планёрк|звонок|дело)|(встреч|событ|планёрк).{0,40}"
                 r"(создай|добавь|запланируй|поставь)", low):
        txt = re.sub(r"^(?:создай|добавь|запланируй|поставь|мне)\s+", "", low)
        txt = re.sub(r"^(?:встречу|событие|планёрку|звонок|дело|event|meeting)\s+",
                     "", txt)
        return calendar.cmd_event(txt.split()), None

    # граф знаний: «покажи граф», «система знаний обо мне», «визуализируй»
    if re.search(r"\bграф\b|систем\w+ знаний|карт\w+ знаний|визуализир\w+|"
                 r"связанн\w+ (факт|знани)|что между (факт|знани)", low):
        return memory.cmd_graph(), None

    # долговременная память: «запомни …», «забудь …», «что ты помнишь обо мне»
    m = re.match(r"(?:запомни|запиши в память|запомни насчёт|remember)[\s,:]+(.+)", low)
    if m:
        return memory.add_fact(m.group(1), state.get("_owner_id", "legacy")), None
    m = re.match(r"(?:забудь|forget)[\s,]+(.+)", low)
    if m:
        return memory.forget(m.group(1), state.get("_owner_id", "legacy")), None
    if re.search(r"что (?:ты )?помнишь|помнишь обо мне|знаешь обо мне|"
                 r"долговременн\w+ память", low):
        return memory.cmd_memory(state.get("_owner_id", "legacy")), None

    # ссылка в сообщении → саммари (явная просьба или голый URL)
    m = re.search(r"https?://\S+", text)
    if m and (re.search(r"суммариз|перескаж|выжимк|что там|про что|объясни|"
                        r"tl;?dr|переведи|проанализируй", low)
              or len(low.split()) <= 2):
        fetched = web.fetch_url(m.group(0))
        if not fetched:
            return "⚠️ Не смог открыть ссылку — сайт недоступен или пуст", None
        ans = llm.llm_answer(
            f"Пользователь прислал ссылку {m.group(0)}. Вот текст страницы:\n\n"
            f"{fetched}\n\nПерескажи суть кратко по-русски, по делу.",
            chat_id=chat_id, ctx=ctx)
        if ans:
            state["_llm_done"] = True
            return trunc(ans), None
        return trunc(fetched[:1500]), None

    # git: «git status», «сделай git pull», «гит log»
    git_m = re.search(r"\b(git|гит)\b\s*(.*)", low)
    if git_m:
        rest = git_m.group(2).strip()
        git_words = ["status", "pull", "push", "commit", "log", "diff",
                     "add", "branch", "fetch", "merge", "stash", "clone"]
        args = [w for w in rest.split() if w in git_words or w.startswith("-")]
        if "commit" in args and "-m" not in args:
            args += ["-m", rest.split("commit", 1)[-1].strip().strip('"') or "commit"]
        if not args:
            args = ["status"]
        return dev.cmd_git(args, state), None

    if re.search(r"памят|ram\b|оперативк", low):
        return system.cmd_mem(), None
    if re.search(r"диск|место на|свободн", low):
        return system.cmd_disk(), None
    if re.search(r"cpu|процесс|тормоз|нагрузк|что ест", low):
        return system.cmd_top(), None
    if re.search(r"аптайм|uptime|как давно включ", low):
        return system.cmd_uptime(), None
    if re.search(r"почист|кэш|cache|deriveddata|освободи место", low):
        return system.cmd_cleanup(["deep"] if "deep" in low or "всё" in low else []), None
    if re.search(r"календар|встреч|план на|расписан", low):
        return calendar.cmd_plan([]), None
    if re.search(r"погод", low):
        return web.cmd_weather(), None
    if re.search(r"\bкурс(?!ов)|валют|доллар|евро|юан", low):
        return web.cmd_currency(text.split()[1:]), None
    if re.search(r"напомн", low):
        return remind.cmd_remind_nl(text, chat_id, thread_id), None
    if re.search(r"напоминан", low) and re.search(r"список|покажи|что|мои", low):
        return remind.cmd_reminders_list(), None
    if re.search(r"собер|build|компиляц|swift build|cargo build", low):
        return fs.cmd_build([], state), None
    if re.search(r"время|который час|дата|число", low):
        return f"🕐 {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}", None

    # computer control: «запусти Telegram», «открой Spotify»
    from tgbot.computer import intents as computer_intents
    computer_reply = computer_intents.try_computer_intent(
        text,
        {
            "chat_id": chat_id,
            "thread_id": thread_id,
            "state": state,
            "channel": channel,
            "conversation_id": conversation_id,
        },
    )
    if computer_reply is not None:
        return computer_reply, None

    # файлы: «найди файл X», «покажи X», «открой папку X», «ls X»
    looks_like_file = bool(re.search(r"\.(pdf|docx?|xlsx?|pptx?|zip|rar|png|jpe?g|swift|py|rs|txt|md|json|ya?ml|mp[34]|mov|dmg|pkg)\b", low))
    m = re.search(r"(?:найди|найти|поищи|search|find)[\s]+(?:файл[\s]+|папк[уи][\s]+)?(.+)", low)
    if m and ("файл" in low or "папк" in low or looks_like_file) \
            and not re.search(r"интернет|погугл|поиск в сети|новост", low):
        query = m.group(1).strip().strip('"\'«»')
        if query:
            return fs.cmd_find([query], state), None
    elif m:
        # «найди X» без "файл" — веб-поиск
        query = re.sub(r"^в (интернете|сети|google|яндексе)\s+", "", m.group(1).strip())
        return web.cmd_search(query.split()), None
    m = re.search(r"(?:покажи|прочитай|открой|cat)[\s]+(.+)", low)
    if m:
        path = m.group(1).strip().strip('"')
        p, err = fs.resolve_path(path, state)
        if err:
            return err, None
        if p.is_file():
            return None, p
        if p.is_dir():
            return fs.cmd_ls([path], state), None
        return fs.cmd_find([path], state), None
    if re.search(r"папк|директор|ls\b|что в", low):
        return fs.cmd_ls([], state), None
    if re.search(r"cd\b|перейди|зайди в", low):
        m = re.search(r"(?:в|into)\s+(.+)$", low)
        if m:
            return fs.cmd_cd([m.group(1).strip()], state), None

    # поиск в интернете
    m = re.search(r"^(.+?)\s+что (?:это|значит|такое)\??$", low)
    if m:
        return web.cmd_search(m.group(1).split()), None
    m = re.search(r"(?:погугли|найди в (?:интернете|сети)|загугли|search|что такое|кто такой|кто такая)\s+(.+)", low)
    if m:
        return web.cmd_search(m.group(1).strip().split()), None

    # notify: «отчёт за 2 часа», «статистика за день»
    m = re.search(r"(?:отчёт|отчет|статистик|notify)[а-я]*\s+за\s+(.+)", low)
    if m:
        period_map = {"час": "1h", "2 часа": "2h", "3 часа": "3h",
                      "5 часов": "5h", "день": "day", "сутки": "day"}
        key = m.group(1).strip()
        return system.cmd_notify([period_map.get(key, key)]), None

    # прямое обращение к ИИ: «джарвис, ...», «jarvis ...»
    m = re.match(r"(?:джарвис|jarvis|жарвис)[,\s]+(.+)", low)
    if m:
        ans = llm.llm_chat(m.group(1), chat_id=chat_id, ctx=ctx,
                           thread_id=thread_id, state=state)
        if ans:
            state["_llm_done"] = True
            return trunc(ans), None

    # LLM-first: любая непонятая фраза — живой диалог с историей и инструментами
    ans = llm.llm_chat(text, chat_id=chat_id, ctx=ctx,
                       thread_id=thread_id, state=state)
    if ans:
        state["_llm_done"] = True
        return trunc(ans), None
    # LLM недоступен: длинная фраза → веб-поиск, короткая → шаблон
    if len(low.split()) >= 3:
        return web.cmd_search(low.split()), None
    return ("Сэр, я не совсем понял. Уточните, пожалуйста, или /help."), None
