"""Долговременная память: тонкая обёртка над knowledge.py (SQLite).

/remember <факт>   — запомнить
/forget <текст>    — забыть факты по подстроке (all — всё)
/memory            — показать что помнит
/graph             — карта знаний + suggestions
"""
from __future__ import annotations

from tgbot import knowledge

# совместимость со старым API
def add_fact(text, user_id="legacy"):
    return knowledge.fact_add(text, user_id)


def forget(match, user_id="legacy"):
    return knowledge.fact_forget(match, user_id)


def cmd_memory(user_id="legacy"):
    return knowledge.cmd_memory(user_id)


def load_memory(user_id="legacy"):
    return knowledge.load_memory(user_id)


def cmd_graph(user_id="legacy"):
    return knowledge.cmd_graph(user_id)
