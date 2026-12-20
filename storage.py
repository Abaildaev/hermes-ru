"""Состояние панели. Один владелец на экземпляр, сессии по каналам и провайдерам."""
import json
import sqlite3
import time
from pathlib import Path

from catalog import OPTIONS, Problem, choose


class Store:
    def __init__(self, folder):
        folder = Path(folder)
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.db = sqlite3.connect(folder/"panel.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chats(
          id TEXT PRIMARY KEY,channel TEXT NOT NULL,title TEXT NOT NULL,
          model TEXT NOT NULL,updated INTEGER NOT NULL,history TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS turns(
          n INTEGER PRIMARY KEY,chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
          model TEXT NOT NULL,question TEXT NOT NULL,image TEXT,answer TEXT NOT NULL,at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS turns_by_chat ON turns(chat,n);
        """)

    def get(self, key, default=""):
        row = self.db.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
        return row["v"] if row else default

    def update(self, values):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)", values.items())

    def key(self, provider):
        return self.get("key_" + provider)

    def default(self, channel):
        return choose(self.get("model_" + channel, OPTIONS[0].id))

    def chats(self):
        return [dict(row) for row in self.db.execute(
            "SELECT id,title,model,updated FROM chats WHERE channel='web' ORDER BY updated DESC")]

    def chat(self, uid, channel="web"):
        row = self.db.execute("SELECT * FROM chats WHERE id=? AND channel=?", (uid,channel)).fetchone()
        if row is None:
            raise Problem("Не удалось найти этот диалог.")
        return row

    def history(self, uid):
        self.chat(uid)
        return [dict(row) for row in self.db.execute(
            "SELECT n,model,question,image IS NOT NULL AS photo,answer,at FROM turns WHERE chat=? ORDER BY n", (uid,))]

    def image(self, n):
        row = self.db.execute("""SELECT t.image FROM turns t JOIN chats c ON c.id=t.chat
            WHERE c.channel='web' AND t.n=?""", (n,)).fetchone()
        return row["image"] if row else None

    def delete(self, uid):
        self.chat(uid)
        with self.db:
            self.db.execute("DELETE FROM chats WHERE id=? AND channel='web'", (uid,))

    def save(self, uid, channel, model, text, photo, result):
        now = int(time.time()*1000)
        title = " ".join(text.split())[:72] or "Изображение"
        with self.db:
            self.db.execute("""INSERT INTO chats VALUES(?,?,?,?,?,?)
              ON CONFLICT(id) DO UPDATE SET model=excluded.model,updated=excluded.updated,history=excluded.history""",
              (uid,channel,title,model.id,now,json.dumps(result["history"],ensure_ascii=False)))
            self.db.execute("INSERT INTO turns(chat,model,question,image,answer,at) VALUES(?,?,?,?,?,?)",
                            (uid,model.id,text,photo,result["reply"],now))
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", ("model_"+channel,model.id))
            if channel == "telegram":
                self.db.execute("INSERT OR REPLACE INTO settings VALUES('tg_chat',?)", (uid,))
