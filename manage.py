"""Local staff controls. No Discord login required."""
import argparse
import os
from dotenv import load_dotenv
from database import ROOT, Journal, bank
from publish import publish


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("check").add_argument("csv")
    sign = sub.add_parser("sign-off")
    sign.add_argument("year",type=int)
    sign.add_argument("csv")
    sub.add_parser("export")
    sub.add_parser("status")
    args = parser.parse_args()
    if args.action == "check":
        print(f"{len(bank(args.csv))} challenges validated. No database changes.")
        return
    db = Journal(tz=os.getenv("TIMEZONE","Europe/London"),grace=int(os.getenv("GRACE_HOURS","12")))
    db.init()
    if args.action == "sign-off":
        db.sign_off(args.year,args.csv)
        print(f"{args.year} approved. Current and past months are now locked against edits.")
    elif args.action == "export":
        publish(db, online=False)
        print("Wrote web/data.json locally.")
    else:
        print("Signed years",db.years(),"• Pending reviews",len(db.pending()))


if __name__ == "__main__":
    main()
