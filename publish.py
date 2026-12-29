"""Allowlisted public snapshot. Only data.json is eligible for upload."""
import base64
import json
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from database import ROOT


def snapshot(db):
    data = {"years": {}, "hunters": []}
    with db.connect() as con:
        for y in db.years():
            months = db.page(0,y)
            data["years"][y] = {
                "hunts": [{k:c[k] for k in ("id","month","slot","name","description")}
                          for hunts in months.values() for c in hunts],
                "stats": db.stats(y)
            }
        for p in con.execute("SELECT * FROM profiles WHERE public_id IS NOT NULL ORDER BY public_id"):
            earned = [r[0] for r in con.execute("""SELECT c.id FROM challenges c JOIN submissions s
                ON c.id=s.hunt_id WHERE s.discord_id=? AND s.status='approved'
                AND (c.year,c.month)<=(?,?) ORDER BY c.id""", (p["discord_id"], *db.current()))]
            hunter = dict(key=p["public_id"],name=p["name"],earned=earned)
            counts = db.legacy_counts(con, p["discord_id"])
            if counts:
                hunter["prologue"] = list(counts)
            data["hunters"].append(hunter)
    return data


def upload(repo, token, raw):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+",repo):
        raise ValueError("Set PAGES_REPO to owner/repository.")
    url = f"https://api.github.com/repos/{repo}/contents/data.json"
    headers = {"Authorization":"Bearer "+token, "Accept":"application/vnd.github+json",
               "Content-Type":"application/json","User-Agent":"Haven-Journal"}
    body = {"message":"Refresh the public Hunter’s Journal", "content":base64.b64encode(raw).decode()}
    try:
        with urlopen(Request(url,headers=headers), timeout=20) as response:
            current = json.load(response)
        if base64.b64decode(current["content"]) == raw:
            return False
        body["sha"] = current["sha"]
    except HTTPError as exc:
        if exc.code != 404:
            raise
    with urlopen(Request(url,headers=headers,data=json.dumps(body).encode(),method="PUT"),timeout=20):
        return True


def publish(db, online=True):
    dest = ROOT / "web" / "data.json"
    raw = json.dumps(snapshot(db),ensure_ascii=False,separators=(",",":")).encode()
    if not dest.exists() or dest.read_bytes()!=raw:
        temp = dest.with_suffix(".tmp")
        temp.write_bytes(raw)
        temp.replace(dest)
    repo, token = os.getenv("PAGES_REPO"), os.getenv("PAGES_TOKEN")
    if online and (repo or token):
        if not repo or not token:
            raise ValueError("Set both PAGES_REPO and PAGES_TOKEN, or neither.")
        return upload(repo,token,raw)
