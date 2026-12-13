"""Подсказки следующих действий после ответа.

suggestions(text, state) → строка с вариантами или None.
Смотрит на исходный запрос (команду или NL-интент) и предлагает
логичное продолжение диалога.
"""
from __future__ import annotations

import re


def _fmt(items):
    return "💡 Дальше:\n" + "\n".join(f"• {i}" for i in items)


def suggestions(text, state=None):
    low = text.lower().strip()
    parts = low.split(None, 1)
    cmd = parts[0] if parts else ""
    rest = parts[1] if len(parts) > 1 else ""

    # ---------- slash-команды ----------
    if cmd == "/mem":
        return _fmt(["/top — кто грузит CPU",
                     "/notify 1h — статистика за час",
                     "«почисти кэш» — если память жмёт"])
    if cmd == "/disk":
        return _fmt(["/cleanup — освободить место",
                     "/cleanup deep — глубокая чистка",
                     "/find <имя> — найти файл"])
    if cmd == "/cleanup":
        return _fmt(["/disk — сколько освободилось",
                     "/mem — состояние памяти"])
    if cmd == "/top":
        return _fmt(["/mem — подробнее по памяти",
                     "/git status — если тормозит сборка"])
    if cmd == "/uptime":
        return _fmt(["/mem", "/disk"])
    if cmd == "/notify":
        return _fmt(["/mem — память сейчас",
                     "/disk — диск сейчас",
                     "/notify day — за сутки"])
    if cmd == "/git":
        sub = rest.split()[0] if rest.split() else ""
        if sub in ("status", ""):
            return _fmt(["/git pull — подтянуть изменения",
                         "/git push — отправить коммиты",
                         '/git commit -m "текст" — закоммитить']
                        if sub == "status" else
                        ["/git status", "/git log --oneline -10"])
        if sub in ("pull", "push", "commit", "merge", "stash"):
            return _fmt(["/git status — что изменилось",
                         "/git log --oneline -5 — последние коммиты"])
        if sub in ("log", "diff", "show"):
            return _fmt(["/git status", "/git diff — незакоммиченное"])
        return _fmt(["/git status", "/git log --oneline -10"])
    if cmd == "/cd":
        return _fmt(["/pwd — где я",
                     "/ls — содержимое папки",
                     "/find <имя> — поиск файла"])
    if cmd == "/pwd":
        return _fmt(["/ls", "/cd <путь> — сменить папку"])
    if cmd == "/ls":
        return _fmt(["/cat <файл> — прочитать",
                     "/get <файл> — скачать файл",
                     "/find <имя> — поиск"])
    if cmd == "/cat":
        return _fmt(["/get <файл> — отправить целиком",
                     "/ls — вернуться к списку"])
    if cmd == "/find":
        return _fmt(["нажми 📎 под результатом — пришлю файл",
                     "/get <путь> — или укажи путь вручную",
                     "/search <запрос> — поиск в интернете"])
    if cmd == "/get":
        return _fmt(["/find <имя> — найти ещё",
                     "/ls — содержимое папки"])
    if cmd == "/build":
        return _fmt(["/git status — что изменилось",
                     "/cd <путь> — другой проект"])
    if cmd in ("/plan", "/search", "/raw", "/voice", "/topics",
               "/bind", "/unbind", "/route", "/remind", "/reminders",
               "/job", "/jobs", "/alerts", "/brief", "/help", "/start"):
        return None  # служебные — без подсказок

    # ---------- natural language ----------
    if re.match(r"^(привет|здравствуй|hello|hi|добрый)", low):
        return _fmt(["«память» — загрузка RAM",
                     "«диск» — место на диске",
                     "«сводка» — план + память + диск",
                     "«погода» — прогноз"])
    if re.search(r"памят|ram\b|оперативк", low):
        return _fmt(["/top — кто ест CPU",
                     "/notify 1h — статистика за час"])
    if re.search(r"диск|место на|свободн", low):
        return _fmt(["«почисти кэш» — освободить место",
                     "/cleanup deep — глубокая чистка"])
    if re.search(r"cpu|процесс|тормоз|нагрузк", low):
        return _fmt(["/mem — загрузка памяти",
                     "«почисти кэш» — разгрузить систему"])
    if re.search(r"календар|встреч|план на|расписан", low):
        return _fmt(["/brief — полная сводка",
                     "напомни за час — «напомни через 1 час про встречу»"])
    if re.search(r"\bкурс|валют|доллар|евро|юан", low):
        return None
    if re.search(r"погод", low):
        return _fmt(["/plan — что сегодня по календарю",
                     "«который час»"])
    if re.search(r"время|который час|дата", low):
        return None
    if re.search(r"найди|поищи|find|search", low):
        return _fmt(["«найди файл X» — поиск по диску",
                     "/search X — поиск в интернете"])
    if re.search(r"сводк|брифинг", low):
        return _fmt(["/job add daily 09:00 report:briefing — каждый день",
                     "«план на сегодня» — только календарь"])
    if re.search(r"кажд(ое|ый|ую|ые)", low):
        return _fmt(["/job list — мои задачи",
                     "/job del <id> — удалить"])
    if re.search(r"напомн|напоминан", low):
        return _fmt(["/reminders — список",
                     "«сводка» — что у меня сегодня"])
    if re.search(r"git|гит", low):
        return _fmt(["/git status", "/git log --oneline -5"])
    if re.search(r"собер|build|компиляц", low):
        return _fmt(["/git status — что изменилось"])

    # fallback для непонятных NL-запросов
    return _fmt(["/help — все команды",
                 "«сводка» — план + память + диск",
                 "напиши что нужно — например «почисти кэш»"])
