"""SQLite store. Each write checks its preconditions under the same write lock."""
import calendar
import csv
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent
UTC = timezone.utc
MONTHS = list(calendar.month_name)
TIERS = ("", "bronze", "silver", "gold")


def medal(count):
    return TIERS[(count >= 3) + (count >= 7) + (count >= 10)]


def zone(name):
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Use a timezone like Europe/London or America/New_York.") from None


def following(year, month):
    return (year + month // 12, month % 12 + 1)


def bank(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = {}
        for line, r in enumerate(csv.DictReader(f), 2):
            try:
                key = int(r["month"]), int(r["slot"])
                entry = tuple(r[k].strip() for k in ("name", "description", "icon"))
            except (KeyError, TypeError, ValueError, AttributeError):
                raise ValueError(f"Invalid CSV row {line}. Check the headings and values.") from None
            if (key in rows or not all(entry) or len(entry[0]) > 50
                    or len(entry[1]) > 250 or len(entry[2]) > 12
                    or any("\n" in x or "\r" in x for x in entry)):
                raise ValueError(f"Duplicate or invalid challenge on line {line}.")
            rows[key] = entry
    if set(rows) != {(m, n) for m in range(1, 13) for n in range(1, 11)}:
        raise ValueError("Expected 12 months with slots 1–10 exactly once each.")
    return rows


class Journal:
    # Only the isolated PracticeJournal overrides this. Live reviewers can
    # never approve their own evidence, including via a stale button.
    practice_owner = None

    def __init__(self, path=ROOT / "hunters_haven.db", tz="Europe/London", grace=12, clock=None):
        self.path = path
        self.tz = zone(tz)
        self.grace = timedelta(hours=grace)
        self.clock = clock or (lambda: datetime.now(UTC))

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    def init(self):
        with self.connect(True) as db:
            for statement in (ROOT / "schema.sql").read_text(encoding="utf8").split(";"):
                if statement.strip():
                    db.execute(statement)
            # Import the old completion table once, keeping its IDs and original rows intact.
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='hunt_completions'").fetchone():
                db.execute("""INSERT OR IGNORE INTO submissions
                    (legacy_id,discord_id,hunt_id,status,submitted,decided,reviewer,evidence)
                    SELECT id,discord_id,hunt_id,status,coalesce(strftime('%s',submitted_at),0),
                    strftime('%s',approved_at),approved_by,coalesce(proof_url,'') FROM hunt_completions""")

    def sign_off(self, year, path):
        if not 2000 <= year <= 9998:
            raise ValueError("Year must be between 2000 and 9998.")
        rows = bank(path)
        now = self.clock()
        with self.connect(True) as db:
            signed = db.execute("SELECT 1 FROM seasons WHERE year=?", (year,)).fetchone()
            for (m, n), entry in sorted(rows.items()):
                db.execute("INSERT OR IGNORE INTO months(year,month_number,name) VALUES(?,?,?)",
                           (year, m, MONTHS[m]))
                mid = db.execute("SELECT id FROM months WHERE year=? AND month_number=?", (year, m)).fetchone()[0]
                old = db.execute("SELECT * FROM hunts WHERE month_id=? AND hunt_number=?", (mid, n)).fetchone()
                if old:
                    if tuple(old[k] for k in ("name", "description", "icon")) == entry:
                        continue
                    if (signed and self.start(year, m) <= now) or db.execute(
                            "SELECT 1 FROM submissions WHERE hunt_id=?", (old["id"],)).fetchone():
                        raise ValueError(f"Cannot change released or attempted hunt #{old['id']}.")
                    db.execute("UPDATE hunts SET name=?, description=?, icon=? WHERE id=?", (*entry, old["id"]))
                else:
                    db.execute("INSERT INTO hunts(month_id,hunt_number,name,description,icon) VALUES(?,?,?,?,?)",
                               (mid, n, *entry))
            db.execute("INSERT OR REPLACE INTO seasons VALUES(?,?)", (year, int(now.timestamp())))

    def start(self, year, month):
        return datetime(year, month, 1, tzinfo=self.tz).astimezone(UTC)

    def deadline(self, year, month, tz=None):
        return datetime(*following(year, month), 1, tzinfo=zone(tz) if tz else self.tz).astimezone(UTC) + self.grace

    def proof_deadline(self, year, month, tz, decided):
        return max(self.deadline(year, month, tz), datetime.fromtimestamp(decided, UTC) + timedelta(hours=72))

    def proof_requests(self, uid):
        """Only the latest attempt at each hunt can still need a response."""
        with self.connect() as db:
            rows = db.execute("""SELECT s.hunt_id,s.reason,s.decided,c.name,c.year,c.month,p.timezone
                FROM submissions s JOIN challenges c ON c.id=s.hunt_id
                LEFT JOIN profiles p ON p.discord_id=s.discord_id
                WHERE s.discord_id=? AND s.status='more proof' AND NOT EXISTS (
                    SELECT 1 FROM submissions later WHERE later.discord_id=s.discord_id
                    AND later.hunt_id=s.hunt_id AND later.id>s.id)
                ORDER BY s.decided DESC""", (uid,)).fetchall()
        now = self.clock()
        requests = []
        for row in rows:
            end = self.proof_deadline(row["year"], row["month"], row["timezone"], row["decided"])
            if now < end:
                requests.append(dict(row, deadline=int(end.timestamp())))
        return requests

    def years(self):
        with self.connect() as db:
            return [r[0] for r in db.execute("SELECT year FROM seasons ORDER BY year DESC")]

    def current(self):
        today = self.clock().astimezone(self.tz)
        return today.year, today.month

    def default_year(self):
        years = self.years()
        if not years:
            raise ValueError("No journal has been signed off yet. Ask the events team.")
        return next((y for y in years if y <= self.current()[0]), min(years))

    def register(self, uid, year, name):
        with self.connect(True) as db:
            db.execute("INSERT OR IGNORE INTO members VALUES(?,datetime('now'))", (uid,))
            if year is not None:
                db.execute("INSERT OR IGNORE INTO journals(discord_id,year) VALUES(?,?)", (uid, year))
            db.execute("""INSERT INTO profiles(discord_id,name) VALUES(?,?)
                       ON CONFLICT(discord_id) DO UPDATE SET name=excluded.name""", (uid, name))

    def preference(self, uid, name, *, tz=None, share=None):
        self.register(uid, self.default_year() if self.years() else None, name)
        with self.connect(True) as db:
            if tz is not None:
                zone(tz)
                db.execute("UPDATE profiles SET timezone=? WHERE discord_id=?", (tz, uid))
            if share is not None:
                db.execute("UPDATE profiles SET public_id=CASE WHEN ? THEN coalesce(public_id,?) END WHERE discord_id=?",
                           (share, secrets.token_hex(8), uid))
            return db.execute("SELECT * FROM profiles WHERE discord_id=?", (uid,)).fetchone()

    @staticmethod
    def legacy_counts(con, uid):
        counts = dict(con.execute("SELECT month,hunts FROM prologue WHERE discord_id=?", (uid,)))
        if any(counts.values()):
            return tuple(counts.get(m) for m in range(1, 11))
        return None

    def prologue(self, uid):
        with self.connect() as con:
            return self.legacy_counts(con, uid)

    def user_zone(self, uid):
        with self.connect() as db:
            r = db.execute("SELECT timezone FROM profiles WHERE discord_id=?", (uid,)).fetchone()
            return r[0] if r else None

    def page(self, uid, year, month=0):
        """Read released hunts, restricting page turns to the requested chapter."""
        months = {m: [] for m in range(1, 13)}
        current = self.current()
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM seasons WHERE year=?", (year,)).fetchone():
                raise ValueError("No signed journal for that year.")
            if month and (year, month) > current:
                return months
            for r in db.execute("""SELECT c.*, EXISTS(SELECT 1 FROM submissions s
                    WHERE s.hunt_id=c.id AND s.discord_id=? AND s.status='approved') AS earned
                    FROM challenges c WHERE year=? AND (year,month)<=(?,?)
                    AND (?=0 OR month=?) ORDER BY month, slot""", (uid, year, *current, month, month)):
                months[r["month"]].append(dict(r))
        return months

    def submit(self, uid, name, hunt_id, evidence="", image=None, extension=None):
        now = self.clock()
        stamp = int(now.timestamp())
        with self.connect(True) as db:
            hunt = db.execute("SELECT * FROM challenges WHERE id=?", (hunt_id,)).fetchone()
            if not hunt or self.start(hunt["year"], hunt["month"]) > now:
                raise ValueError("Unknown or unreleased challenge. Check /challenges for IDs.")
            last = db.execute("""SELECT status,decided FROM submissions WHERE discord_id=? AND hunt_id=?
                               ORDER BY id DESC LIMIT 1""", (uid, hunt_id)).fetchone()
            if last and last["status"] in ("approved", "pending"):
                raise ValueError("Already approved or awaiting review. See /submissions.")
            profile = db.execute("SELECT timezone FROM profiles WHERE discord_id=?", (uid,)).fetchone()
            tz = profile[0] if profile else None
            if last and last["status"] == "more proof":
                end = self.proof_deadline(hunt["year"], hunt["month"], tz, last["decided"])
            else:
                end = self.deadline(hunt["year"], hunt["month"], tz)
            if now >= end:
                raise ValueError("The submission window has closed.")
            if not evidence.strip() and not image:
                raise ValueError("Provide text evidence, a link or a screenshot.")
            db.execute("INSERT OR IGNORE INTO members VALUES(?,datetime('now'))", (uid,))
            db.execute("INSERT OR IGNORE INTO journals(discord_id,year) VALUES(?,?)", (uid, hunt["year"]))
            db.execute("""INSERT INTO profiles(discord_id,name) VALUES(?,?)
                       ON CONFLICT(discord_id) DO UPDATE SET name=excluded.name""", (uid, name))
            return db.execute("""INSERT INTO submissions(discord_id,hunt_id,evidence,image,extension,submitted)
                               VALUES(?,?,?,?,?,?)""", (uid, hunt_id, evidence.strip(), image, extension, stamp)).lastrowid

    def get(self, sid):
        with self.connect() as db:
            r = db.execute("""SELECT s.*,c.year,c.month,c.slot,c.name,c.description FROM submissions s
                    JOIN challenges c ON c.id=s.hunt_id WHERE s.id=?""", (sid,)).fetchone()
            if not r:
                raise ValueError("Submission not found.")
            return dict(r)

    def pending(self, unposted=False):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT s.id,s.discord_id,s.hunt_id,s.message_id,c.name
                FROM submissions s JOIN challenges c ON c.id=s.hunt_id
                WHERE status='pending' AND (?=0 OR message_id IS NULL) ORDER BY s.id""", (unposted,))]

    def posted(self, sid, mid):
        with self.connect(True) as db:
            db.execute("UPDATE submissions SET message_id=? WHERE id=?", (mid, sid))

    def history(self, uid):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT s.id,hunt_id,status,submitted,reason,decided,reviewer,c.name
                FROM submissions s JOIN challenges c ON c.id=s.hunt_id WHERE discord_id=? ORDER BY s.id DESC""", (uid,))]

    def decide(self, sid, reviewer, decision, reason=""):
        if decision not in ("approved", "more proof", "rejected"):
            raise ValueError("Invalid decision.")
        if decision != "approved" and not reason.strip():
            raise ValueError("Please give the hunter a reason.")
        with self.connect(True) as db:
            changed = db.execute("""UPDATE submissions SET status=?, reviewer=?, reason=?, decided=?, image=NULL
                WHERE id=? AND status='pending' AND (discord_id!=? OR discord_id=?)""",
                (decision, reviewer, reason.strip(), int(self.clock().timestamp()), sid,
                 reviewer, self.practice_owner)).rowcount
            if not changed:
                raise ValueError("Already reviewed, missing, or your own submission.")

    def stats(self, year):
        with self.connect() as db:
            scores = db.execute("""SELECT discord_id,month,count(*) AS n FROM challenges c
                JOIN submissions s ON s.hunt_id=c.id WHERE year=? AND status='approved'
                GROUP BY discord_id,month""", (year,)).fetchall()
            top = db.execute("""SELECT c.name, count(*) n FROM submissions s JOIN challenges c ON c.id=s.hunt_id
                WHERE year=? AND status='approved' GROUP BY c.id ORDER BY n DESC,c.id LIMIT 3""", (year,)).fetchall()
            return dict(hunters=len({r[0] for r in scores}), total=sum(r[2] for r in scores),
                        medals=sum(r[2] >= 3 for r in scores), gold=sum(r[2] == 10 for r in scores),
                        top=[dict(r) for r in top])

    def due(self, reminder_hours):
        y, m = self.current()
        if y not in self.years():
            return []
        with self.connect() as db:
            sent = {r[0] for r in db.execute("SELECT kind FROM announcements WHERE year=? AND month=?", (y,m))}
        events = ["release"]
        if reminder_hours and self.clock() >= self.start(*following(y,m)) - timedelta(hours=reminder_hours):
            events.append("reminder")
        return [(y, m, k) for k in events if k not in sent]

    def signoff_alerts(self):
        """Staff notices are keyed to the target January, even when sent in December."""
        now = self.clock().astimezone(self.tz)
        checks = [(now.year, 1, "signoff_missing")]
        if now >= datetime(now.year, 12, 18, 9, tzinfo=self.tz):
            checks.append((now.year + 1, 1, "signoff_reminder"))
        with self.connect() as db:
            return [event for event in checks if not db.execute("""
                SELECT 1 FROM seasons WHERE year=?1
                UNION ALL
                SELECT 1 FROM announcements WHERE year=?1 AND month=?2 AND kind=?3
            """, event).fetchone()]

    def announced(self, y, m, kind):
        with self.connect(True) as db:
            db.execute("INSERT OR IGNORE INTO announcements VALUES(?,?,?)", (y,m,kind))
