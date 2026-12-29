"""Staff import of the First Hunters workbook. Only verified counts and Discord IDs persist."""
import re
from zipfile import BadZipFile

HEADERS = ("Discord user ID", "Hunter (optional)", "Jan", "Feb", "Mar", "Apr", "May",
           "Jun", "Jul", "Aug", "Sep", "Oct")
EXAMPLE = (3, 4, 2, 5, 3, 4, 3, 2, 5, 1)


def read_records(rows):
    if tuple(next(rows, ())[:12]) != HEADERS:
        raise ValueError("Use the original Prologue 2026 headers and column order.")
    records = {}
    for i, row in enumerate(rows, 2):
        if not any(value is not None and value != "" for value in row[:12]):
            continue
        uid = row[0]
        if (not isinstance(uid, str) or not re.fullmatch(r"[1-9][0-9]{14,18}", uid.strip())
                or int(uid) >= 2**63):
            raise ValueError(f"Row {i}: paste the full Discord user ID again into a Text cell.")
        uid = int(uid)
        if uid in records:
            raise ValueError(f"Row {i}: duplicate Discord user ID. Combine the two rows.")
        values = {}
        for month, n in enumerate(row[2:12], 1):
            if n is None or n == "":
                continue
            if type(n) not in (int, float) or not 0 <= n <= 999 or int(n) != n:
                raise ValueError(f"Row {i}, {HEADERS[month+1]}: enter a whole number from 0 to 999 or leave blank.")
            values[month] = int(n)
        if not values:
            raise ValueError(f"Row {i}: no monthly totals. Leave the whole row empty until totals are available.")
        records[uid] = values
    if not records:
        raise ValueError("The workbook contains no monthly records.")
    return records


def workbook_records(path):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        try:
            if "Prologue 2026" not in book.sheetnames:
                raise ValueError("Missing worksheet 'Prologue 2026'.")
            return read_records(book["Prologue 2026"].iter_rows(max_col=12, values_only=True))
        finally:
            book.close()
    except (InvalidFileException, BadZipFile, KeyError, OSError) as exc:
        raise ValueError(f"Cannot read the .xlsx workbook: {exc}") from exc


def import_records(db, records, apply=False):
    changes = []
    with db.connect(write=apply) as con:
        for uid, values in records.items():
            old = dict(con.execute("SELECT month,hunts FROM prologue WHERE discord_id=?", (uid,)))
            for month, count in values.items():
                if old.get(month) != count:
                    changes.append((uid, month, old.get(month), count))
        if apply:
            con.executemany("""INSERT INTO prologue(discord_id,month,hunts) VALUES (?,?,?)
                ON CONFLICT(discord_id,month) DO UPDATE SET hunts=excluded.hunts""",
                [(uid, month, n) for uid, month, _, n in changes])
    return changes
