"""Персистентное состояние: workdir/voice, топики форума, правила маршрутов, напоминания."""
from __future__ import annotations

import json
from pathlib import Path
from tgbot.config import (STATE_PATH, TOPICS_PATH, ROUTES_PATH, REMINDERS_PATH,
                          JOBS_PATH, ALERTS_PATH, APPROVALS_PATH)


def _load_json(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            pass
    return default


def _save_json(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1))


# ---------- state ----------

def load_state(path=STATE_PATH):
    return _load_json(Path(path), None) or {
        "workdir": str(Path.home()),
        "voice_mode": False,
    }


def save_state(state):
    path = Path(state.get("_state_path") or STATE_PATH)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(state))


# ---------- topics ----------

def load_topics():
    return _load_json(TOPICS_PATH, {})


def save_topics(topics):
    _save_json(TOPICS_PATH, topics)


def topic_name(topics, chat_id, thread_id):
    return topics.get(str(chat_id), {}).get(str(thread_id))


def thread_id_by_name(topics, chat_id, name):
    for tid, tname in topics.get(str(chat_id), {}).items():
        if tname == name:
            return int(tid)
    return None


def auto_route(text, chat_id, thread_id, topics, routes):
    """Возвращает thread_id топика, куда должен уйти ответ."""
    rules = routes.get(str(chat_id))
    if not rules:
        return thread_id
    low = text.lower()
    current_name = topic_name(topics, chat_id, thread_id)
    for name, kws in rules.items():
        if name == current_name:
            continue
        if any(k.lower() in low for k in kws):
            tid = thread_id_by_name(topics, chat_id, name)
            if tid:
                return tid
    return thread_id


# ---------- routes ----------

def load_routes():
    return _load_json(ROUTES_PATH, {})


def save_routes(routes):
    _save_json(ROUTES_PATH, routes)


# ---------- reminders ----------

def load_reminders():
    return _load_json(REMINDERS_PATH, [])


def save_reminders(items):
    REMINDERS_PATH.parent.mkdir(exist_ok=True)
    REMINDERS_PATH.write_text(json.dumps(items, ensure_ascii=False))


# ---------- jobs (проактивные задачи) ----------

def load_jobs():
    return _load_json(JOBS_PATH, [])


def save_jobs(items):
    _save_json(JOBS_PATH, items)


# ---------- alerts (сторожевые уведомления) ----------

def load_alerts():
    return _load_json(ALERTS_PATH, None) or {
        "enabled": True, "disk_gb": 20, "mem_pct": 90,
        "battery": True, "cooldowns": {}, "last_cleanup_proposal": 0,
    }


def save_alerts(cfg):
    _save_json(ALERTS_PATH, cfg)


# ---------- approvals (подтверждения кнопками) ----------

def load_approvals():
    return _load_json(APPROVALS_PATH, {})


def save_approvals(items):
    _save_json(APPROVALS_PATH, items)
