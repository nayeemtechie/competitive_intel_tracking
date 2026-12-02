"""SQLite storage; one transaction per observation."""
import hashlib
import difflib
import sqlite3
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            url TEXT PRIMARY KEY, hash TEXT, etag TEXT, last_modified TEXT,
            checked_at TEXT NOT NULL, status TEXT NOT NULL, error TEXT
        );
        CREATE TABLE IF NOT EXISTS snapshots (
            url TEXT NOT NULL, hash TEXT NOT NULL, text TEXT NOT NULL,
            first_seen TEXT NOT NULL, PRIMARY KEY(url, hash)
        );
        CREATE TABLE IF NOT EXISTS changes (
            id INTEGER PRIMARY KEY, url TEXT NOT NULL, old_hash TEXT NOT NULL,
            new_hash TEXT NOT NULL, detected_at TEXT NOT NULL, diff TEXT NOT NULL,
            UNIQUE(url, old_hash, new_hash)
        );
        """)
    def previous(self, url):
        row = self.db.execute("SELECT * FROM sources WHERE url=?", (url,)).fetchone()
        return dict(row) if row else {}
    def record_error(self, url, error):
        with self.db:
            self.db.execute("""INSERT INTO sources(url,checked_at,status,error) VALUES(?,?,'error',?)
                ON CONFLICT(url) DO UPDATE SET checked_at=excluded.checked_at,status='error',error=excluded.error""",
                (url, now(), str(error)[:500]))
    def observe(self, url, result):
        previous = self.previous(url)
        timestamp = now()
        with self.db:
            if result.not_modified:
                self.db.execute("UPDATE sources SET checked_at=?,status='ok',error=NULL WHERE url=?", (timestamp,url))
                return "unchanged"
            if not result.text:
                raise ValueError("Empty observation")
            digest = hashlib.sha256(result.text.encode()).hexdigest()
            self.db.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?,?,?)", (url,digest,result.text,timestamp))
            old = previous.get("hash")
            status = "baseline" if not old else "unchanged"
            if old and old != digest:
                prior = self.db.execute("SELECT text FROM snapshots WHERE url=? AND hash=?", (url,old)).fetchone()
                diff = "\n".join(difflib.unified_diff(prior["text"].splitlines(),result.text.splitlines(),fromfile="previous",tofile="current",n=2))
                cursor = self.db.execute("INSERT OR IGNORE INTO changes(url,old_hash,new_hash,detected_at,diff) VALUES(?,?,?,?,?)",(url,old,digest,timestamp,diff))
                status = "changed" if cursor.rowcount else "duplicate_change"
            self.db.execute("""INSERT INTO sources VALUES(?,?,?,?,?,'ok',NULL)
                ON CONFLICT(url) DO UPDATE SET hash=excluded.hash,etag=excluded.etag,last_modified=excluded.last_modified,
                checked_at=excluded.checked_at,status='ok',error=NULL""",
                (url,digest,result.etag,result.last_modified,timestamp))
            return status
    def candidates(self, since):
        return [dict(r) for r in self.db.execute("SELECT * FROM changes WHERE detected_at>=? ORDER BY detected_at DESC,id DESC",(since,))]
    def health(self):
        return [dict(r) for r in self.db.execute("SELECT url,checked_at,status,error FROM sources ORDER BY url")]
    def close(self):
        self.db.close()
