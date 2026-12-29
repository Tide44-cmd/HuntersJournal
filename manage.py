"""Local staff controls. No Discord login required."""
import argparse
import os
from urllib.error import HTTPError, URLError
from dotenv import load_dotenv, set_key
from database import ROOT, Journal, bank
from publish import publish
from prologue import workbook_records, import_records, HEADERS


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("check").add_argument("csv")
    sign = sub.add_parser("sign-off")
    sign.add_argument("year",type=int)
    sign.add_argument("csv")
    sub.add_parser("export")
    sub.add_parser("publish", help="Sync the public journal to the configured Pages repository now")
    sub.add_parser("status")
    sub.add_parser("haven-pings", help="Enable the Haven role on live #monthly-hunts updates")
    legacy = sub.add_parser("prologue", help="Preview 2026 totals or apply verified changes")
    legacy.add_argument("workbook")
    legacy.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.action == "haven-pings":
        channel, role = "1587255879798104296", "1466157287197507696"
        if os.getenv("ANNOUNCE_CHANNEL_ID") != channel or not (ROOT / ".env").is_file():
            raise SystemExit("These IDs belong to the Haven. Check ANNOUNCE_CHANNEL_ID in .env first.")
        if role in {r.strip() for r in os.getenv("STAFF_ROLE_IDS", "").split(",")}:
            raise SystemExit("Keep the member notification role separate from staff roles.")
        for setting, value in (("HUNT_PING_ROLE_ID", role), ("HUNT_PING_CHANNEL_ID", channel)):
            set_key(str(ROOT / ".env"), setting, value, quote_mode="never")
        print("Saved monthly release and reminder pings in .env. Restart the bot to load them.")
        return
    if args.action == "check":
        print(f"{len(bank(args.csv))} challenges validated. No database changes.")
        return
    if args.action == "prologue":
        try:
            records = workbook_records(args.workbook)
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
    db = Journal(tz=os.getenv("TIMEZONE","Europe/London"),grace=int(os.getenv("GRACE_HOURS","12")))
    db.init()
    if args.action == "prologue":
        changes = import_records(db, records, apply=args.apply)
        for uid, month, old, n in changes:
            print(f"{uid}  {HEADERS[month+1]}  {old if old is not None else '—'} -> {n}")
        print(f"{len(records)} hunters checked, {len(changes)} monthly changes.",
              "Applied." if args.apply else "Preview only. Repeat with --apply to save.")
    elif args.action == "sign-off":
        db.sign_off(args.year,args.csv)
        print(f"{args.year} approved. Current and past months are now locked against edits.")
    elif args.action == "export":
        publish(db, online=False)
        print("Wrote web/data.json locally.")
    elif args.action == "publish":
        repo = os.getenv("PAGES_REPO")
        if not repo or not os.getenv("PAGES_TOKEN"):
            raise SystemExit("Set PAGES_REPO and PAGES_TOKEN in .env before publishing.")
        try:
            changed = publish(db)
        except HTTPError as exc:
            raise SystemExit(f"GitHub HTTP {exc.code}. Check the repository, token expiry and Contents write access.") from None
        except (ValueError, URLError, TimeoutError) as exc:
            raise SystemExit(f"Could not publish the journal. {exc}") from None
        print(f"{repo}/data.json", "updated. Allow time for Pages to deploy." if changed else
              "already matches the public journal. No commit needed.")
    else:
        print("Signed years",db.years(),"• Pending reviews",len(db.pending()))


if __name__ == "__main__":
    main()
