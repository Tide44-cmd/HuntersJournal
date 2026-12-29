CREATE TABLE IF NOT EXISTS members(discord_id INTEGER PRIMARY KEY, joined_date TEXT);
CREATE TABLE IF NOT EXISTS journals(id INTEGER PRIMARY KEY, discord_id INTEGER NOT NULL, year INTEGER NOT NULL, UNIQUE(discord_id,year));
CREATE TABLE IF NOT EXISTS months(id INTEGER PRIMARY KEY, year INTEGER NOT NULL, month_number INTEGER NOT NULL, name TEXT NOT NULL, UNIQUE(year,month_number));
CREATE TABLE IF NOT EXISTS hunts(id INTEGER PRIMARY KEY AUTOINCREMENT, month_id INTEGER NOT NULL, hunt_number INTEGER NOT NULL, name TEXT NOT NULL, description TEXT, icon TEXT, UNIQUE(month_id,hunt_number));
CREATE TABLE IF NOT EXISTS seasons(year INTEGER PRIMARY KEY, signed_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS profiles(discord_id INTEGER PRIMARY KEY, name TEXT, timezone TEXT, public_id TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS announcements(year INTEGER, month INTEGER, kind TEXT, PRIMARY KEY(year,month,kind));
CREATE TABLE IF NOT EXISTS prologue(
    discord_id INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 10),
    hunts INTEGER NOT NULL CHECK(hunts BETWEEN 0 AND 999),
    PRIMARY KEY(discord_id, month)
);
CREATE TABLE IF NOT EXISTS submissions(
    id INTEGER PRIMARY KEY AUTOINCREMENT, legacy_id INTEGER UNIQUE,
    discord_id INTEGER NOT NULL, hunt_id INTEGER NOT NULL, evidence TEXT,
    image BLOB, extension TEXT, submitted INTEGER NOT NULL, message_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending', reviewer INTEGER, decided INTEGER, reason TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS active_attempt ON submissions(discord_id,hunt_id) WHERE status IN ('pending','approved');
CREATE INDEX IF NOT EXISTS member_attempts ON submissions(discord_id,hunt_id,status);
CREATE VIEW IF NOT EXISTS challenges AS
    SELECT h.id,m.year,m.month_number AS month,h.hunt_number AS slot,h.name,h.description,h.icon
    FROM hunts h JOIN months m ON h.month_id=m.id JOIN seasons a ON a.year=m.year;
