"""Единая SQLite-база знаний: факты о пользователе + история диалогов.

~/.cache/tg_jarvis.db
  facts(id, text, entities JSON, created)
  history(id, chat_id, role, content, ts)

Граф знаний: сущности извлекаются из фактов (LLM-теги + ключевые слова),
/graph рисует ASCII-граф и предлагает, что узнать дальше.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

from tgbot.config import MEMORY_PATH

DB_PATH = Path.home() / ".cache" / "tg_jarvis.db"
HISTORY_KEEP = 100  # сообщений на чат
MAX_FACTS = 200

STOP = {"что", "как", "для", "это", "мой", "моя", "мои", "the", "and", "for",
        "его", "её", "их", "все", "уже", "тоже", "очень", "когда", "если"}

_conn = None


def _db():
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(exist_ok=True)
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript("""
            CREATE TABLE IF NOT EXISTS facts(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                entities TEXT NOT NULL DEFAULT '[]',
                created REAL NOT NULL,
                user_id TEXT NOT NULL DEFAULT 'legacy');
            CREATE TABLE IF NOT EXISTS history(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                ts REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_hist ON history(chat_id, id);
        """)
        fact_columns = {
            row[1] for row in _conn.execute("PRAGMA table_info(facts)")
        }
        if "user_id" not in fact_columns:
            _conn.execute(
                "ALTER TABLE facts ADD COLUMN user_id "
                "TEXT NOT NULL DEFAULT 'legacy'"
            )
        _conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_facts_user "
            "ON facts(user_id, id)"
        )
        _conn.commit()
        _migrate_md()
    return _conn


def _migrate_md():
    """Одноразовый перенос фактов из tg_memory.md в БД."""
    if not MEMORY_PATH.exists():
        return
    try:
        facts = [l[1:].strip() for l in MEMORY_PATH.read_text().splitlines()
                 if l.strip().startswith("-") and l[1:].strip()]
    except Exception:
        return
    if not facts:
        return
    db = _db()
    have = {r[0] for r in db.execute("SELECT text FROM facts")}
    for t in facts:
        if t not in have:
            db.execute(
                "INSERT INTO facts(text,entities,created,user_id) "
                "VALUES(?,?,?,?)",
                (t, "[]", time.time(), "legacy"),
            )
    db.commit()
    MEMORY_PATH.write_text("")  # источник истины теперь БД


# ---------- факты ----------

def _keywords(text):
    """Fallback-извлечение сущностей: значимые слова + КАПС."""
    words = re.findall(r"[A-Za-zА-Яа-яЁё][\w-]{3,}", text)
    caps = [w for w in re.findall(r"\b[A-ZА-ЯЁ][\w-]{2,}\b", text)]
    kws = []
    for w in words + caps:
        lw = w.lower()
        if lw not in STOP and lw not in kws and len(kws) < 5:
            kws.append(lw)
    return kws[:5]


def _llm_entities(text):
    """Просит LLM выделить 1–3 сущности/темы факта. None при ошибке."""
    try:
        from tgbot import llm
        ans = llm.llm_answer(
            "Извлеки из факта 1–3 ключевые сущности или темы "
            "(имена, проекты, увлечения, места). Ответь только списком "
            "через запятую, без пояснений.\n\nФакт: " + text)
        if ans:
            ents = [e.strip().strip("•-—") for e in ans.split(",")]
            ents = [e for e in ents if 2 < len(e) < 40][:4]
            if ents:
                return ents
    except Exception:
        pass
    return None


def fact_add(text, user_id="legacy"):
    text = " ".join(text.split())[:300]
    if not text:
        return "Пустой факт."
    db = _db()
    have = db.execute(
        "SELECT text FROM facts WHERE user_id=? AND lower(text)=lower(?)",
        (user_id, text),
    ).fetchone()
    if have:
        return f"Уже помню: {text}"
    n = db.execute(
        "SELECT COUNT(*) FROM facts WHERE user_id=?",
        (user_id,),
    ).fetchone()[0]
    if n >= MAX_FACTS:
        return f"Память полна ({MAX_FACTS} фактов) — /forget что-то старое"
    ents = _llm_entities(text) or _keywords(text)
    db.execute(
        "INSERT INTO facts(text,entities,created,user_id) VALUES(?,?,?,?)",
        (text, json.dumps(ents, ensure_ascii=False), time.time(), user_id),
    )
    db.commit()
    return f"🧠 Запомнил: {text}"


def fact_forget(match, user_id="legacy"):
    db = _db()
    rows = db.execute(
        "SELECT id,text FROM facts WHERE user_id=?",
        (user_id,),
    ).fetchall()
    if not rows:
        return "🧠 Память пуста."
    if match.lower() == "all":
        db.execute("DELETE FROM facts WHERE user_id=?", (user_id,))
        db.commit()
        return f"🧠 Забыл всё ({len(rows)} фактов)"
    dead = [r[0] for r in rows if match.lower() in r[1].lower()]
    for i in dead:
        db.execute("DELETE FROM facts WHERE id=?", (i,))
    db.commit()
    return (f"🧠 Забыто фактов: {len(dead)}" if dead
            else f"Ничего не нашлось по «{match}»")


def facts_all(user_id="legacy"):
    return _db().execute(
        "SELECT text, entities FROM facts WHERE user_id=? ORDER BY id",
        (user_id,),
    ).fetchall()


def load_memory(user_id="legacy"):
    """Текстовый дамп фактов для system prompt."""
    rows = facts_all(user_id)
    return "\n".join(f"- {t}" for t, _ in rows)


def cmd_memory(user_id="legacy"):
    rows = facts_all(user_id)
    if not rows:
        return ("🧠 Долговременная память пуста.\n"
                "/remember <факт> — научить меня, "
                "/forget <текст> — забыть, /graph — карта знаний.")
    return f"🧠 Помню о вас ({len(rows)}):\n" + "\n".join(
        f"- {t}" for t, _ in rows[:30])


# ---------- история диалогов ----------

def history_add(chat_id, role, content):
    content = str(content)[:2000]
    db = _db()
    db.execute("INSERT INTO history(chat_id,role,content,ts) VALUES(?,?,?,?)",
               (str(chat_id), role, content, time.time()))
    db.execute(
        "DELETE FROM history WHERE chat_id=? AND id NOT IN "
        "(SELECT id FROM history WHERE chat_id=? ORDER BY id DESC LIMIT ?)",
        (str(chat_id), str(chat_id), HISTORY_KEEP))
    db.commit()


def history_get(chat_id, limit=12):
    rows = _db().execute(
        "SELECT role,content FROM history WHERE chat_id=? "
        "ORDER BY id DESC LIMIT ?", (str(chat_id), limit)).fetchall()
    return [{"role": r, "content": c} for r, c in reversed(rows)]


# ---------- граф знаний ----------

def _graph_nodes(user_id="legacy"):
    """entity -> [факты]. Сущности из БД + ключевые слова фактов."""
    nodes = {}
    for text, ents in facts_all(user_id):
        try:
            tags = json.loads(ents or "[]")
        except Exception:
            tags = []
        for e in (tags or _keywords(text)):
            nodes.setdefault(e.lower(), {"name": e, "facts": []})
            nodes[e.lower()]["facts"].append(text)
    return nodes


def _ascii_graph(nodes):
    """Древовидный ASCII-рендер: сущность → связанные сущности."""
    names = sorted(nodes, key=lambda k: -len(nodes[k]["facts"]))[:12]
    if not names:
        return "Граф пуст — добавьте факты через /remember."
    lines = ["🕸 ГРАФ ЗНАНИЙ", ""]
    for name in names:
        n = nodes[name]
        lines.append(f"● {n['name']}  ({len(n['facts'])} факт(ов))")
        for f in n["facts"][:2]:
            lines.append(f"   └─ {f[:80]}")
        # связи: общие ключевые слова с другими узлами
        others = []
        ftext = " ".join(n["facts"]).lower()
        for other in names:
            if other == name:
                continue
            words = set(re.findall(r"[a-zа-яё]{4,}", other))
            if any(w in ftext for w in words):
                others.append(nodes[other]["name"])
        if others:
            lines.append(f"   ⇄ {', '.join(others[:4])}")
    return "\n".join(lines)


def cmd_graph(user_id="legacy"):
    rows = facts_all(user_id)
    if not rows:
        return ("🧠 Граф знаний пуст.\n"
                "/remember <факт> — научить меня, потом /graph — карта.")
    nodes = _graph_nodes(user_id)
    out = [_ascii_graph(nodes)]
    out.append(f"\n📊 Всего: {len(rows)} фактов, {len(nodes)} сущностей")
    # LLM: что узнать дальше + источники
    try:
        from tgbot import llm
        facts_txt = "\n".join(f"- {t}" for t, _ in rows[:40])
        sugg = llm.llm_answer(
            "Вот что я знаю о пользователе:\n" + facts_txt +
            "\n\nПредложи ровно 3 коротких факта, которые стоит узнать "
            "обо мне дальше (чтобы персонализировать помощь), и 2–3 "
            "источника/темы для изучения, релевантные моим интересам. "
            "Формат: 'Узнать: ... | Источники: ...' — кратко, по-русски.")
        if sugg:
            out.append("\n💡 " + sugg.strip())
    except Exception:
        pass
    return "\n".join(out)
