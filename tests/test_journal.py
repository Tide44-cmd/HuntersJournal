from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import bot
from cards import art, card, _encoded
from database import Journal, ROOT, UTC, medal
from publish import snapshot

CSV = ROOT / "challenges-2027.csv"


class Fixture:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = datetime(2027,1,5,tzinfo=UTC)
        self.db = Journal(Path(self.tmp.name)/"test.db", clock=lambda:self.now)
        self.db.init()
        self.db.sign_off(2027, CSV)


class Tests(Fixture, unittest.TestCase):
    def test_years(self):
        self.db.sign_off(2028,CSV)
        self.assertEqual(self.db.default_year(),2027)
        self.assertEqual(len(self.db.page(10,2027)[1]),10)
        self.assertFalse(self.db.page(10,2027)[2])
        self.assertFalse(self.db.page(10,2028)[1])
        with self.assertRaises(ValueError):
            self.db.submit(10,'Hunter',11,'early')
        self.now = datetime(2028,1,1,tzinfo=UTC)
        self.assertEqual(self.db.page(10,2028)[1][0]["id"],121)
        self.assertEqual(len(self.db.page(10,2027)[12]),10)

    def test_legacy_upgrade(self):
        path = ROOT / 'hunters_haven.db'
        if not path.exists():
            self.skipTest("Existing installation unavailable")
        with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as src, sqlite3.connect(Path(self.tmp.name)/"copy.db") as dest:
            src.backup(dest)
            before = dest.execute("SELECT * FROM members").fetchall()
            ids = dest.execute("SELECT id FROM hunts ORDER BY id").fetchall()
        src.close()
        dest.close()
        copy = Journal(Path(self.tmp.name)/"copy.db")
        copy.init()
        copy.init()
        with copy.connect() as db:
            self.assertEqual(before,[tuple(r) for r in db.execute("SELECT * FROM members")])
            self.assertEqual(ids,[tuple(r) for r in db.execute("SELECT id FROM hunts ORDER BY id")])
        if not copy.years() and not copy.pending():
            copy.sign_off(2027,CSV)
            with copy.connect() as db:
                self.assertEqual(ids,[tuple(r) for r in db.execute("SELECT id FROM hunts ORDER BY id")])

    def test_approval(self):
        for h in range(1,11):
            sid = self.db.submit(10,"Hunter",h,"private")
            self.assertEqual(self.db.stats(2027)["total"],h-1)
            with self.assertRaises(ValueError):
                self.db.decide(sid,10,"approved")
            self.db.decide(sid,20,"approved")
            with self.assertRaises(ValueError):
                self.db.decide(sid,20,"rejected","stale")
            with self.assertRaises(ValueError):
                self.db.submit(10,"Hunter",h,"duplicate")
        self.assertEqual(self.db.stats(2027)["gold"],1)
        self.assertEqual([medal(i) for i in range(11)],[""]*3+["bronze"]*4+["silver"]*3+["gold"])

    def test_race(self):
        def submit(_):
            try:
                return self.db.submit(10,"A",1,"test")
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(submit,range(8))),1)
        self.db.posted(1,42)
        self.assertEqual(len(self.db.pending()),1)
        self.assertFalse(self.db.pending(True))

    def test_review(self):
        with self.assertRaises(ValueError):
            self.db.submit(10,"A",1)
        s = self.db.submit(10,"A",1,"",b"image","png")
        self.db.decide(s,12,"rejected","reason")
        self.assertIsNone(self.db.get(s)["image"])
        again = self.db.submit(10,"A",1,"abc")
        self.now += timedelta(days=31)
        self.db.decide(again,13,"more proof","clarify")
        self.now += timedelta(hours=71)
        self.db.submit(10,"A",1,"replacement")
        self.assertEqual(len(self.db.history(10)),3)
        self.assertEqual(self.db.get(s)["reviewer"],12)
        self.assertEqual(self.db.get(again)["reason"],"clarify")

    def test_deadlines_and_events(self):
        self.now = datetime(2027,1,31,tzinfo=UTC)
        self.assertEqual(len(self.db.due(48)),2)
        for event in self.db.due(48):
            self.db.announced(*event)
        self.assertEqual(self.db.due(48),[])
        self.db.preference(10,"A",tz="America/Los_Angeles")
        self.now = datetime(2027,2,1,12,tzinfo=UTC)
        self.assertEqual(self.db.due(48),[(2027,2,"release")])
        self.db.submit(10,"A",1,"text")
        with self.assertRaises(ValueError):
            self.db.submit(11,"B",1,"late")
        self.assertEqual(self.db.deadline(2027,3).hour,11)

    def test_privacy(self):
        user = 87123456789123456
        s = self.db.submit(user,"Private name",1,"private text")
        self.db.decide(s,99,"approved","secret")
        self.assertFalse(snapshot(self.db)["hunters"])
        self.db.preference(user,"Shared",share=True)
        d = snapshot(self.db)
        self.assertEqual(d["hunters"][0]["earned"],[1])
        for word in ("secret","Private name","private text","Heart to Heart",str(user),"discord_id","reviewer"):
            self.assertNotIn(word,json.dumps(d))
        self.db.preference(user,"Shared",share=False)
        self.assertFalse(snapshot(self.db)["hunters"])

    def test_amendment(self):
        p = Path(self.tmp.name)/"new.csv"
        draft = CSV.read_text(encoding="utf8")
        p.write_text(draft.replace("Heart to Heart","Renamed"),encoding="utf8")
        self.db.sign_off(2027,p)
        p.write_text(draft.replace("First Light","New"),encoding="utf8")
        with self.assertRaises(ValueError):
            self.db.sign_off(2027,p)
        self.now += timedelta(days=31)
        self.assertEqual(self.db.page(10,2027)[2][0]["name"],"Renamed")

    def test_artwork(self):
        import hashlib
        from PIL import Image
        images = [art(m,h,t) for m in range(1,13) for h in range(1,11) for t in ("bronze","silver","gold")]
        for path in images:
            with Image.open(path) as img:
                self.assertEqual(img.size,(400,400))
                self.assertEqual(img.mode,'RGBA')
                img.verify()
        self.assertEqual(len({hashlib.sha256(p.read_bytes()).digest() for p in images}),360)

    def test_cache_tracks_hunts_and_releases(self):
        _encoded.cache_clear()
        rows = self.db.page(10,2027,1)
        first = card(2027,rows,1)
        original = first.getvalue()
        first.close()
        self.assertEqual(card(2027,rows,1).getvalue(),original)
        self.assertEqual(_encoded.cache_info().hits,1)
        rows[1][0]["earned"] = True
        updated = card(2027,rows,1).getvalue()
        self.assertNotEqual(updated,original)
        rows[1][0]["earned"],rows[1][1]["earned"] = False,True
        self.assertNotEqual(updated,card(2027,rows,1).getvalue())
        sealed = card(2027,rows,2).getvalue()
        self.now = datetime(2027,2,2,tzinfo=UTC)
        feb = self.db.page(10,2027,2)
        self.assertFalse(feb[1])
        self.assertEqual(len(feb[2]),10)
        self.assertNotEqual(sealed,card(2027,feb,2).getvalue())

    def test_every_chapter_and_medal(self):
        from PIL import Image
        self.now = datetime(2027,12,2,tzinfo=UTC)
        pages = self.db.page(10,2027)
        for month,rows in pages.items():
            for h in rows:
                h["earned"] = h["slot"]<=min(month-1,10)
            with Image.open(card(2027,pages,month)) as img:
                self.assertEqual(img.size,(1200,800))
                self.assertEqual(img.format,"JPEG")
        overview = card(2027,pages).getvalue()
        pages[1][0]["earned"]=True
        self.assertNotEqual(overview,card(2027,pages).getvalue())
        self.assertNotEqual(overview,card(2028,pages).getvalue())


class DiscordTests(Fixture, unittest.IsolatedAsyncioTestCase):
    async def test_public_posts_stay_in_monthly_hunts(self):
        monthly, review = 1001, 1002
        self.now = datetime(2027,1,31,tzinfo=UTC)
        with (patch.object(bot, "db", self.db),
              patch.object(bot.client, "announce_id", monthly, create=True),
              patch.object(bot.client, "reminder", 48, create=True),
              patch.object(bot.client, "wait_until_ready", AsyncMock()),
              patch.object(bot.client, "channel") as channel):
            channel.return_value.send = AsyncMock()
            await bot.client.calendar()
            self.assertEqual(channel.return_value.send.await_count, 2)
            self.assertEqual([call.args[0] for call in channel.call_args_list], [monthly,monthly])
            for cid in (monthly, review, 42):
                response = SimpleNamespace(send_message=AsyncMock())
                await bot.journalstats.callback(SimpleNamespace(channel_id=cid,response=response),2027)
                self.assertEqual(response.send_message.await_args.kwargs["ephemeral"], cid != monthly)

    async def test_views(self):
        member = SimpleNamespace(id=10,display_name="Rowan")
        with patch.object(bot,"db",self.db):
            for m in (0,1,2,12):
                v = bot.Book(10,member,2027,m)
                embed,file = await v.render()
                self.assertLess(len(embed),6000)
                self.assertEqual(len(v.children),14 if m==1 else 4)
                self.assertGreater(len(file.fp.getvalue()),1000)
                self.assertEqual(embed.image.url, "attachment://"+file.filename)
                self.assertEqual(file.filename,"journal.jpg")
                file.close()
            self.assertTrue(bot.Review(1).is_persistent())
            sid = self.db.submit(10,"Rowan",2,"screen")
            self.assertEqual(len(bot.proof(self.db.get(sid))["view"].children),3)

    async def test_staff(self):
        with patch.object(bot.client,"server",1,create=True), patch.object(bot.client,"roles",{42},create=True):
            i = SimpleNamespace(guild_id=1, user=SimpleNamespace(roles=[]),
                                permissions=SimpleNamespace(manage_guild=False))
            self.assertFalse(bot.staff(i))
            i.user.roles.append(SimpleNamespace(id=42))
            self.assertTrue(bot.staff(i))
            i.guild_id=2
            self.assertFalse(bot.staff(i))
