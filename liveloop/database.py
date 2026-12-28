from __future__ import annotations
import json, sqlite3, threading
from pathlib import Path
from typing import Any
from .domain import utc_now

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS profiles(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, config_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, profile_id INTEGER, state TEXT NOT NULL, started_at TEXT, ended_at TEXT, FOREIGN KEY(profile_id) REFERENCES profiles(id));
CREATE TABLE IF NOT EXISTS gift_events(id INTEGER PRIMARY KEY, session_id INTEGER, event_id TEXT NOT NULL UNIQUE, gift_name TEXT NOT NULL, sender TEXT, quantity INTEGER, outcome TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, category TEXT NOT NULL, action TEXT NOT NULL, details_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS telemetry(id INTEGER PRIMARY KEY, metric TEXT NOT NULL, value REAL NOT NULL, tags_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
"""

class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self._lock = path, threading.RLock()
        db=self.connect()
        try:
            db.executescript(SCHEMA);db.execute("INSERT OR IGNORE INTO schema_migrations(version,applied_at) VALUES(1,?)",(utc_now(),));db.commit()
        finally: db.close()
    def connect(self):
        db=sqlite3.connect(self.path, timeout=10); db.row_factory=sqlite3.Row; return db
    def execute(self, sql: str, params=()):
        with self._lock:
            db=self.connect()
            try:
                cur=db.execute(sql, params); db.commit(); return cur.lastrowid
            finally: db.close()
    def query(self, sql: str, params=()):
        with self._lock:
            db=self.connect()
            try: return [dict(r) for r in db.execute(sql, params).fetchall()]
            finally: db.close()
    def audit(self, category: str, action: str, details: dict[str, Any] | None=None):
        self.execute("INSERT INTO audit_log(category,action,details_json,created_at) VALUES(?,?,?,?)",(category,action,json.dumps(details or {},ensure_ascii=False),utc_now()))
    def metric(self, name: str, value: float=1, tags: dict[str, Any] | None=None):
        self.execute("INSERT INTO telemetry(metric,value,tags_json,created_at) VALUES(?,?,?,?)",(name,value,json.dumps(tags or {},ensure_ascii=False),utc_now()))
    def get_setting(self,key:str,default=None):
        rows=self.query("SELECT value_json FROM settings WHERE key=?",(key,));return json.loads(rows[0]["value_json"]) if rows else default
    def set_setting(self,key:str,value):
        self.execute("INSERT INTO settings(key,value_json,updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at",(key,json.dumps(value,ensure_ascii=False),utc_now()))
    def recover_interrupted_sessions(self):
        terminal=("COMPLETED","FAILED");rows=self.query("SELECT id,state FROM sessions WHERE state NOT IN (?,?)",terminal)
        for row in rows:
            self.execute("UPDATE sessions SET state='FAILED',ended_at=? WHERE id=?",(utc_now(),row["id"]));self.audit("session","recovered_after_crash",{"session_id":row["id"],"previous_state":row["state"]})
        return len(rows)
    def backup_to(self,destination:Path):
        destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
        with self._lock:
            source=self.connect();target=sqlite3.connect(destination)
            try:source.backup(target);target.commit()
            finally:target.close();source.close()
        return destination
    def record_gift_result(self,session_id:int,event, outcome:str):
        with self._lock:
            db=self.connect()
            try:
                db.execute("INSERT INTO gift_events(session_id,event_id,gift_name,sender,quantity,outcome,created_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET outcome=excluded.outcome",(session_id,event.event_id,event.gift_name,event.sender,event.quantity,outcome,utc_now()))
                db.execute("INSERT INTO telemetry(metric,value,tags_json,created_at) VALUES(?,?,?,?)",("gift."+outcome,1,json.dumps({"gift":event.gift_name},ensure_ascii=False),utc_now()));db.commit()
            finally:db.close()
