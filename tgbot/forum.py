"""Форум-группы: /voice, /topics, /bind, /unbind, /route."""
from __future__ import annotations

from tgbot.store import save_state, save_topics, save_routes, thread_id_by_name


def cmd_voice(args, state):
    if args and args[0].lower() in ("on", "вкл", "1"):
        state["voice_mode"] = True
    elif args and args[0].lower() in ("off", "выкл", "0"):
        state["voice_mode"] = False
    else:
        state["voice_mode"] = not state["voice_mode"]
    save_state(state)
    return "🔊 Голосовые ответы " + ("ВКЛ" if state["voice_mode"] else "ВЫКЛ")


def cmd_topics(args, chat_id, thread_id, topics):
    chat_topics = topics.get(str(chat_id), {})
    if not chat_topics:
        return ("Тем пока нет. Создай топики в группе и напиши в каждом "
                "/bind <имя> — или просто напиши что-нибудь, бот запомнит треды.")
    lines = ["🗂 Темы:"]
    for tid, name in sorted(chat_topics.items(), key=lambda x: x[1]):
        mark = " ◀️" if str(tid) == str(thread_id) else ""
        lines.append(f"• {name} (id {tid}){mark}")
    return "\n".join(lines)


def cmd_bind(args, chat_id, thread_id, topics):
    if not thread_id:
        return "Эта команда работает только внутри топика форума."
    name = " ".join(args).strip() or f"topic-{thread_id}"
    topics.setdefault(str(chat_id), {})[str(thread_id)] = name
    save_topics(topics)
    return f"🗂 Топик привязан к теме «{name}»"


def cmd_unbind(chat_id, thread_id, topics):
    if not thread_id:
        return "Эта команда работает только внутри топика форума."
    removed = topics.get(str(chat_id), {}).pop(str(thread_id), None)
    save_topics(topics)
    return f"🗂 Отвязано: {removed}" if removed else "Тут ничего не привязано"


def cmd_route(args, chat_id, routes, topics):
    chat_rules = routes.setdefault(str(chat_id), {})
    if not args:
        if not chat_rules:
            return ("Правил нет.\nДобавить: /route add <тема> <ключ1> <ключ2>...\n"
                    "Удалить: /route del <тема>\nСписок: /route")
        lines = ["🛣 Правила маршрутизации:"]
        for name, kws in chat_rules.items():
            tid = thread_id_by_name(topics, chat_id, name)
            status = "ок" if tid else "⚠️ топик не найден"
            lines.append(f"• «{name}» [{status}]: {', '.join(kws)}")
        return "\n".join(lines)
    sub = args[0].lower()
    if sub == "add" and len(args) >= 3:
        name = args[1]
        kws = args[2:]
        chat_rules[name] = kws
        save_routes(routes)
        return f"🛣 «{name}» ← {', '.join(kws)}"
    if sub == "del" and len(args) >= 2:
        removed = chat_rules.pop(args[1], None)
        save_routes(routes)
        return f"🛣 Удалено: {args[1]}" if removed else f"Правила для «{args[1]}» не было"
    return "Использование: /route | /route add <тема> <ключи...> | /route del <тема>"
