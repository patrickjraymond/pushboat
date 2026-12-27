"""The history file: one row for everything that ended, and this Mac's readings. Sizes, times, the titles of issues and
of this project's chats, and the line a review adds to its verdict. What agents read and wrote is in `runs/`, for a while.
Rows are replaced, never added twice, so writing one again is always safe."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
from dataclasses import astuple

SLOT = 300  # seconds: tokens and readings are kept for every five minutes

TABLES = {
    # one agent run. role: writer, reviewer, investigation, plan, ask. attempt: first, again
    "runs": "id TEXT PRIMARY KEY, ticket TEXT, role TEXT, agent TEXT, model TEXT, start REAL, end REAL, fresh INT, reread INT, "
            "written INT, peak INT, steps INT, attempt TEXT, result TEXT, sources TEXT",
    # one ticket from its first start to its end. result: merged, stopped, reported, nothing
    "tickets": "id TEXT PRIMARY KEY, ticket TEXT, title TEXT, release TEXT, lane INT, start REAL, end REAL, result TEXT, why TEXT, "
               "fixes INT, lines INT, pr INT, first_pass INT",
    # each time an issue waited for the owner. kind: that of the question, or parked. answered: 0 while it waits
    "asked": "ticket TEXT, at REAL, kind TEXT, answered REAL, PRIMARY KEY (ticket, at)",
    # the merges of which the owner said that they broke something
    "broke": "ticket TEXT PRIMARY KEY, at REAL",
    # what a ticket did and when. kind: w writing, f fixing, c check, r review, h holding. slot: the lane, or for c the check
    "spans": "ticket TEXT, kind TEXT, slot INT, start REAL, end REAL, note TEXT, PRIMARY KEY (ticket, kind, start)",
    # what was used in each five minutes. who: w writers, r reviewers, o other calls, c chats of this project, x other chats, as one number
    "tokens": "at INT, who TEXT, model TEXT, source TEXT, fresh INT, reread INT, written INT, PRIMARY KEY (at, who, model, source)",
    "chats": "id TEXT PRIMARY KEY, title TEXT, start REAL, end REAL, fresh INT, reread INT, written INT, peak INT, models TEXT, "
             "sources TEXT, sizes TEXT, cuts TEXT",
    "mac": "at INT PRIMARY KEY, cpu_lanes REAL, cpu_checks REAL, cpu_other REAL, mem_lanes REAL, mem_checks REAL, mem_other REAL, "
           "heat INT, who TEXT",
    # how much of a Claude limit was used. kind: session, weekly
    "limits": "at REAL, kind TEXT, used REAL, resets REAL, PRIMARY KEY (at, kind)",
    # what each chat used in each five minutes, so a stretch of time can be counted chat by chat
    "slots": "chat TEXT, at INT, fresh INT, reread INT, written INT, PRIMARY KEY (chat, at)",
    # the messages already counted: a resumed or forked chat copies them into a new log
    "seen": "id TEXT PRIMARY KEY",
    # how far each log was read, so only new lines are read again
    "logs": "path TEXT PRIMARY KEY, size INT, state TEXT",
}

CHATS = ("chats", "slots", "seen", "logs")
# these are in a file in the project's own folder: an issue #2 is in each project, and a chat of one is another chat for the next
OF_A_PROJECT = ("runs", "tickets", "spans", "asked", "broke", "tokens", *CHATS)


class History:
    def __init__(self, path, project=None):
        self.lock, self.place = threading.RLock(), None  # the folder of the project whose tables these are
        self.db = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.execute("PRAGMA journal_mode=WAL")
            for table, columns in TABLES.items():
                self.db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
            self.db.execute("CREATE INDEX IF NOT EXISTS runs_ticket ON runs (ticket, start)")
        if project:
            self.use(project)

    def use(self, project):
        """From now on the issues are those of the project in this folder. The first time, it takes over the ones that an
        older version kept in the shared file. The chats are counted again: that version did not tell the project's from others."""
        project.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.lock:
            if any(row["name"] == "project" for row in self.db.execute("PRAGMA database_list")):
                self.db.execute("DETACH project")
            self.db.execute("ATTACH ? AS project", (str(project / "history.db"),))
            self.db.execute("PRAGMA project.journal_mode=WAL")
            shared = {row["name"] for row in self.db.execute("SELECT name FROM main.sqlite_master WHERE type = 'table'")}
            self.place = project
            with self.db:
                for table in OF_A_PROJECT:
                    self.db.execute(f"CREATE TABLE IF NOT EXISTS project.{table} ({TABLES[table]})")
                    if table in shared and table not in CHATS:
                        agents = " WHERE who != 'c'" if table == "tokens" else ""
                        self.db.execute(f"INSERT OR IGNORE INTO project.{table} SELECT * FROM main.{table}{agents}")
                self.db.execute("CREATE INDEX IF NOT EXISTS project.runs_ticket ON runs (ticket, start)")
            with self.db:  # only once they are safe in the other file. From here a name means the project's table
                for table in shared.intersection(OF_A_PROJECT):
                    self.db.execute(f"DROP TABLE main.{table}")

    def put(self, table, *rows):
        """Each row is a dict or a tuple in the table's own order."""
        if not rows:
            return
        width = len(columns_of(table))
        rows = [tuple(r[c] for c in columns_of(table)) if isinstance(r, dict) else tuple(r) for r in rows]
        with self.lock, self.db:
            self.db.executemany(f"INSERT OR REPLACE INTO {table} VALUES ({','.join('?' * width)})", rows)

    def count_from(self, at):
        """An older version did not write down its questions, so its merges say nothing about help."""
        if not self.one("SELECT 1 FROM asked WHERE ticket = ''"):
            self.put("asked", ("", at, "began", at))

    def answered(self, ticket, at):
        with self.lock, self.db:
            self.db.execute("UPDATE asked SET answered = ? WHERE ticket = ? AND answered = 0", (at, ticket))

    def broke(self, ticket, at):
        """The owner says that this merge broke something, or takes it back with at = 0."""
        with self.lock, self.db:
            self.db.execute("DELETE FROM broke WHERE ticket = ?", (ticket,))
            if at:
                self.db.execute("INSERT INTO broke VALUES (?, ?)", (ticket, at))

    def last_merges(self, many=20):
        """{merged, alone, asked, broke} of the last merges. alone: with no question and no merge by hand."""
        rows = self.all("""SELECT t.why, EXISTS (SELECT 1 FROM broke WHERE broke.ticket = t.ticket) AS broke,
            (SELECT count(*) FROM asked WHERE asked.ticket = t.ticket) AS waits,
            (SELECT count(*) FROM asked WHERE asked.ticket = t.ticket AND kind != 'parked') AS asked
            FROM tickets AS t WHERE t.result = 'merged' AND t.end >= (SELECT coalesce(min(at), 0) FROM asked WHERE ticket = '') ORDER BY t.end DESC LIMIT ?""", many)
        return {"merged": len(rows), "alone": sum(not row["why"] and not row["waits"] for row in rows),
                "asked": sum(row["asked"] for row in rows), "broke": sum(row["broke"] for row in rows)}

    def put_sample(self, sample):
        *numbers, who = astuple(sample)
        self.put("mac", (int(numbers[0] // SLOT * SLOT), *numbers[1:], json.dumps(who)))

    def add_tokens(self, at, who, model, source, fresh, reread, written):
        """Adds to what that five minutes already holds. For readers that see each message once."""
        with self.lock, self.db:
            self.db.execute("INSERT INTO tokens VALUES (?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET fresh = fresh + excluded.fresh, "
                            "reread = reread + excluded.reread, written = written + excluded.written",
                            (int(at // SLOT * SLOT), who, model, source, fresh, reread, written))

    def all(self, sql, *values):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, values)]

    def one(self, sql, *values):
        return next(iter(self.all(sql, *values)), None)

    def since(self, table, start, column="end"):
        return self.all(f"SELECT * FROM {table} WHERE {column} >= ? ORDER BY {column}", start)

    def as_spreadsheet(self):
        """Every finished ticket as CSV, with a byte mark so a spreadsheet reads the letters right."""
        rows = self.all("SELECT t.ticket, title, release, result, why, start, end, fixes, lines, pr, "
                        "(SELECT sum(fresh + reread + written) FROM runs r WHERE r.ticket = t.ticket AND r.start >= t.start - 1 "
                        "AND r.start <= t.end) AS tokens FROM tickets t ORDER BY end DESC")
        out = io.StringIO()
        names = ["ticket", "title", "release", "result", "why", "start", "end", "fixes", "lines", "pr", "tokens"]
        sheet = csv.writer(out)
        sheet.writerow(names)
        sheet.writerows([safe_cell(r[n]) for n in names] for r in rows)
        return "\ufeff" + out.getvalue()


def safe_cell(value):
    """A title that begins like a formula is written as text, so opening the file runs nothing."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" else value


def columns_of(table):
    return [c.split()[0] for c in TABLES[table].split(", PRIMARY KEY (")[0].split(", ")]
