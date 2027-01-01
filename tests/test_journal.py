import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import bot
from cards import art, card, _encoded
from database import Journal, ROOT, UTC, medal
from publish import snapshot, upload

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
    def test_signoff_reminder_uses_local_time_and_skips_signed_years(self):
        store = Journal(self.db.path, tz="Asia/Tokyo", clock=lambda:self.now)
        self.now = datetime(2027,12,17,23,59,tzinfo=UTC)
        self.assertEqual(store.signoff_alerts(), [])
        self.now += timedelta(minutes=1)
        self.assertEqual(store.signoff_alerts(), [(2028,1,"signoff_reminder")])
        store.sign_off(2028, CSV)
        self.assertEqual(store.signoff_alerts(), [])
        self.now = datetime(2027,12,31,15,tzinfo=UTC)
        self.assertEqual(store.signoff_alerts(), [])

    def test_publish_updates_only_changed_data(self):
        raw = b'{"years":{},"hunters":[]}'
        def response(content):
            r = Mock()
            r.__enter__ = Mock(return_value=r)
            r.__exit__ = Mock(return_value=False)
            r.read.return_value = json.dumps(dict(sha="initial", content=base64.b64encode(content).decode()))
            return r
        with patch("publish.urlopen", side_effect=[response(raw),response(b"{}"),response(raw)]) as api:
            self.assertFalse(upload("example/site","dummy",raw))
            self.assertEqual(api.call_count,1)
            self.assertTrue(upload("example/site","dummy",raw))
            request = api.call_args.args[0]
            self.assertEqual(request.method,"PUT")
            self.assertEqual(request.full_url,"https://api.github.com/repos/example/site/contents/data.json")
            sent = json.loads(request.data)
            self.assertEqual(sent["sha"],"initial")
            self.assertEqual(base64.b64decode(sent["content"]),raw)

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

    def test_empty_install_first_sign_off(self):
        fresh = Journal(Path(self.tmp.name)/"new.db")
        fresh.init()
        fresh.init()
        with fresh.connect() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM hunts").fetchone()[0],0)
        for _ in range(2):
            fresh.sign_off(2027,CSV)
            with fresh.connect() as con:
                ids = [r[0] for r in con.execute("SELECT id FROM challenges WHERE year=2027 ORDER BY id")]
                self.assertEqual(ids,list(range(1,121)))

    def test_legacy_upgrade(self):
        # Exercise the legacy shape on every machine, even before the bot's first run.
        path = Path(self.tmp.name)/"legacy.db"
        con = sqlite3.connect(path)
        try:
            con.executescript("""
                CREATE TABLE members(discord_id INTEGER PRIMARY KEY, joined_date TEXT);
                CREATE TABLE months(id INTEGER PRIMARY KEY, year INTEGER, month_number INTEGER,
                                    name TEXT, UNIQUE(year, month_number));
                CREATE TABLE hunts(id INTEGER PRIMARY KEY, month_id INTEGER, hunt_number INTEGER,
                                   name TEXT, description TEXT, icon TEXT, UNIQUE(month_id,hunt_number));
                CREATE TABLE hunt_completions(id INTEGER PRIMARY KEY, discord_id INTEGER, hunt_id INTEGER,
                    status TEXT, submitted_at TEXT, approved_at TEXT, approved_by INTEGER, proof_url TEXT);
                INSERT INTO members VALUES(42,'2026-01-01');
                INSERT INTO months VALUES(5,2027,1,'January');
                INSERT INTO hunts VALUES(701,5,1,'Placeholder','','');
                INSERT INTO months VALUES(6,2026,1,'January');
                INSERT INTO hunts VALUES(702,6,1,'Former hunt','','');
                INSERT INTO hunt_completions VALUES(123,42,702,'approved','2026-01-10','2026-01-11',10,'proof');
            """)
        finally:
            con.close()
        legacy = Journal(path)
        legacy.init()
        legacy.init()
        legacy.sign_off(2027,CSV)
        with legacy.connect() as con:
            self.assertEqual([tuple(r) for r in con.execute("SELECT * FROM members")],[(42,'2026-01-01')])
            self.assertEqual([tuple(r) for r in con.execute(
                "SELECT legacy_id,discord_id,hunt_id,status FROM submissions")],[(123,42,702,"approved")])
            self.assertEqual(con.execute("SELECT count(*) FROM challenges WHERE year=2027").fetchone()[0],120)
            self.assertEqual(con.execute(
                "SELECT id FROM challenges WHERE year=2027 AND month=1 AND slot=1").fetchone()[0],701)
            self.assertEqual(con.execute("SELECT name FROM hunts WHERE id=702").fetchone()[0],"Former hunt")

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

    def test_proof_reminder_deadline_and_size(self):
        self.db.preference(10,"Rowan",tz="America/New_York")
        for hunt in range(1,11):
            sid = self.db.submit(10,"Rowan",hunt,"proof")
            self.db.decide(sid,20,"more proof","a"*400)
        self.assertLess(len(bot.proof_reminder(self.db,10)),1850)
        self.assertIn("/submissions",bot.proof_reminder(self.db,10))
        self.assertFalse(self.db.proof_requests(20))
        end = self.db.deadline(2027,1,"America/New_York")
        self.assertEqual(self.db.proof_requests(10)[0]["deadline"],int(end.timestamp()))
        self.now = end-timedelta(minutes=1)
        sid = self.db.submit(10,"Rowan",1,"replacement")
        self.db.decide(sid,20,"more proof","still missing")
        self.now += timedelta(hours=71)
        self.assertEqual([r["hunt_id"] for r in self.db.proof_requests(10)], [1])
        self.now += timedelta(hours=1)
        self.assertFalse(self.db.proof_requests(10))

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
    async def test_signoff_notices_across_restart_and_new_year(self):
        self.now = datetime(2027,12,31,23,59,tzinfo=UTC)
        self.db.announced(2027,12,"release")
        self.db.announced(2027,12,"reminder")
        staff = Mock(send=AsyncMock())
        staff.permissions_for.return_value.view_channel = False
        with (patch.object(bot, "db", self.db),
              patch.object(bot.client, "review_id", 200, create=True),
              patch.object(bot.client, "reminder", 48, create=True),
              patch.object(bot.client, "hunt_role", 42),
              patch.object(bot.client, "wait_until_ready", AsyncMock()),
              patch.object(bot.client, "channel", return_value=staff) as channel):
            await bot.client.calendar()
            self.assertIn("Prepare the 2028", staff.send.await_args.args[0])
            bot.db = Journal(self.db.path, clock=lambda:self.now)
            await bot.client.calendar()
            staff.send.assert_awaited_once()
            self.now += timedelta(minutes=1)
            await bot.client.calendar()
            await bot.client.calendar()
            self.assertEqual(staff.send.await_count, 2)
            self.assertIn("2028 hunts are on hold", staff.send.await_args.args[0])
            self.assertEqual([c.args[0] for c in channel.call_args_list], [200,200])
            for call in staff.send.await_args_list:
                self.assertIn("sign-off 2028 challenges-2028.csv", call.args[0])
                self.assertIs(call.kwargs["allowed_mentions"], bot.NO_PINGS)
            self.db.sign_off(2028, CSV)
            self.assertEqual(self.db.due(48), [(2028,1,"release")])

    async def test_unsigned_startup_retries_failed_notice(self):
        empty = Journal(Path(self.tmp.name)/"empty.db", clock=lambda:self.now)
        empty.init()
        send = AsyncMock(side_effect=[ValueError("unavailable"), None])
        with (patch.object(bot, "db", empty),
              patch.object(bot.client, "reminder", 48, create=True),
              patch.object(bot.client, "wait_until_ready", AsyncMock()),
              patch.object(bot.client, "review_channel", return_value=Mock(send=send)),
              patch.object(bot.client, "channel") as public):
            with self.assertLogs("haven", level="ERROR"):
                await bot.client.calendar()
            self.assertEqual(empty.signoff_alerts(), [(2027,1,"signoff_missing")])
            await bot.client.calendar()
            self.assertIn("2027 hunts are on hold", send.await_args.args[0])
            self.assertEqual(empty.signoff_alerts(), [])
            public.assert_not_called()

    async def test_hunt_notifications(self):
        self.now = datetime(2027,1,31,tzinfo=UTC)
        role = SimpleNamespace(id=42,mentionable=True)
        monthly, alerts = Mock(), Mock()
        monthly.send = AsyncMock(return_value=SimpleNamespace(jump_url="https://discord.com/example"))
        alerts.send = AsyncMock()
        alerts.guild.get_role.return_value = role
        with (patch.object(bot, "db", self.db),
              patch.object(bot.client, "announce_id", 1001, create=True),
              patch.object(bot.client, "hunt_channel", 1003),
              patch.object(bot.client, "hunt_role", 42),
              patch.object(bot.client, "reminder", 48, create=True),
              patch.object(bot.client, "wait_until_ready", AsyncMock()),
              patch.object(bot.client, "channel", side_effect={1001:monthly,1003:alerts}.__getitem__)):
            await bot.client.calendar()
            await bot.client.calendar()
            self.assertEqual(monthly.send.await_count,2)
            self.assertEqual(alerts.send.await_count,2)
            for call in monthly.send.await_args_list:
                self.assertIs(call.kwargs["allowed_mentions"],bot.NO_PINGS)
            for call in alerts.send.await_args_list:
                self.assertTrue(call.args[0].startswith("<@&42> "))
                self.assertIn("https://discord.com/example",call.args[0])
                self.assertEqual(call.kwargs["allowed_mentions"].to_dict(), {"roles":[42],"parse":[]})

    async def test_same_channel_and_unmentionable_role(self):
        ch = Mock()
        ch.send = AsyncMock()
        role = SimpleNamespace(id=42,mentionable=True)
        ch.guild.get_role.return_value = role
        with (patch.object(bot,"db",self.db),
              patch.object(bot.client,"announce_id",1001,create=True),
              patch.object(bot.client,"hunt_channel",1001),
              patch.object(bot.client,"hunt_role",42),
              patch.object(bot.client,"reminder",48,create=True),
              patch.object(bot.client,"wait_until_ready",AsyncMock()),
              patch.object(bot.client,"channel",return_value=ch)):
            await bot.client.calendar()
            ch.send.assert_awaited_once()
            self.assertIn("<@&42>",ch.send.await_args.args[0])
            role.mentionable = False
            ch.permissions_for.return_value.mention_everyone = False
            self.now = datetime(2027,1,31,tzinfo=UTC)
            with self.assertLogs("haven",level="WARNING"):
                await bot.client.calendar()
            self.assertEqual(ch.send.await_count,2)
            self.assertIs(ch.send.await_args.kwargs["allowed_mentions"],bot.NO_PINGS)

    async def test_member_notifications_never_grant_review_access(self):
        with (patch.object(bot.client,"server",101,create=True),
              patch.object(bot.client,"review_id",102,create=True),
              patch.object(bot.client,"roles",{99},create=True)):
            for role, channel in [(101,103),(99,103),(42,102),(42,0),(0,103)]:
                with self.assertRaises(SystemExit):
                    bot.client.configure_hunt_pings(role,channel)
            self.assertEqual(bot.client.roles,{99})

    async def test_missing_access_stops_before_scheduling(self):
        denied = bot.discord.Forbidden(SimpleNamespace(status=403,reason="Forbidden"),
                                       {"code":50001, "message":"Missing Access"})
        with (patch.object(bot, "db", self.db),
              patch.object(bot.client, "server", 101, create=True),
              patch.object(bot.tree, "copy_global_to"),
              patch.object(bot.tree, "sync", side_effect=denied),
              patch.object(bot.client.calendar, "start") as start):
            with self.assertRaisesRegex(bot.GuildAccessError, "GUILD_ID=101.*--check-access"):
                await bot.client.setup_hook()
            start.assert_not_called()

    async def test_access_probe_is_read_only(self):
        guild = SimpleNamespace(id=101, name="Haven", fetch_channels=AsyncMock(return_value=[]))
        channel = Mock(spec=bot.discord.TextChannel)
        channel.guild = guild
        with (patch.object(bot.discord, "Client") as client,
              patch.object(bot.app,"CommandTree") as tree,
              patch("builtins.print") as output):
            probe = client.return_value.__aenter__.return_value
            probe.fetch_guild.return_value = guild
            probe.fetch_channel.return_value = channel
            tree.return_value.fetch_commands = AsyncMock()
            self.assertTrue(await bot.check_access("test-secret",101,{"ANNOUNCE_CHANNEL_ID":102}))
            tree.return_value.fetch_commands.assert_awaited_once_with(guild=guild)
            channel.name = "monthly-hunts"
            channel.id = 102
            guild.fetch_channels.return_value = [channel]
            probe.fetch_channel.side_effect = bot.discord.Forbidden(
                SimpleNamespace(status=403,reason="Forbidden"), {"code":50001,"message":"Missing Access"})
            self.assertFalse(await bot.check_access("test-secret",101,
                             {"ANNOUNCE_CHANNEL_ID":222,"HUNT_PING_CHANNEL_ID":222}))
            self.assertEqual(probe.fetch_channel.await_count,2)
            self.assertIn("Found #monthly-hunts here with ID 102",str(output.call_args_list))
            probe.fetch_channel.side_effect = None
            probe.fetch_guild.side_effect = bot.discord.Forbidden(
                SimpleNamespace(status=403,reason="Forbidden"), {"code":50001,"message":"Missing Access"})
            self.assertFalse(await bot.check_access("test-secret",111,{"ANNOUNCE_CHANNEL_ID":102}))
            self.assertIn("belongs to server 101",str(output.call_args_list))
            self.assertNotIn("test-secret",str(output.call_args_list))
            tree.return_value.sync.assert_not_called()
            channel.send.assert_not_called()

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


class VisibilityTests(Fixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(bot,"db",self.db))
        for key, value in dict(server=1,roles={42},announce_id=100,review_id=200,ping=0).items():
            self.enterContext(patch.object(bot.client,key,value,create=True))
        self.channel = self.enterContext(patch.object(bot.client,"review_channel")).return_value
        self.channel.send = AsyncMock()
        self.channel.fetch_message = AsyncMock()
        self.user = SimpleNamespace(id=10,display_name="Rowan",roles=[])
        self.reviewer = SimpleNamespace(id=20,display_name="Finch",roles=[SimpleNamespace(id=42)])

    def interaction(self, cid, user=None):
        return SimpleNamespace(user=user or self.user,guild_id=1,channel_id=cid,
            permissions=SimpleNamespace(manage_guild=False),response=AsyncMock(),
            followup=AsyncMock(),edit_original_response=AsyncMock())

    async def test_shared_pages_and_private_opt_out(self):
        sid = self.db.submit(10,"Rowan",1,"secret")
        self.db.decide(sid,20,"approved")
        for channel, caller, target, private, hidden in [
                (100,self.user,None,False,False), (100,self.user,None,True,True),
                (100,self.reviewer,self.user,False,True), (300,self.user,None,False,True),
                (200,self.reviewer,self.user,False,False), (200,self.reviewer,self.user,True,True)]:
            i = self.interaction(channel,caller)
            await bot.journal.callback(i,target,private=private)
            self.assertEqual(i.response.defer.await_args.kwargs["ephemeral"],hidden)
            result = i.followup.send.await_args.kwargs
            self.assertEqual(result["ephemeral"],hidden)
            result["file"].close()
            if not hidden:
                view = result["view"]
                self.assertFalse(await view.interaction_check(self.interaction(channel,SimpleNamespace(id=99))))
                await view.open(i,1)
                update = i.edit_original_response.await_args.kwargs
                self.assertTrue(update["view"].shared)
                self.assertIn("1 of 10",update["embed"].fields[0].name)
                self.assertNotIn("secret",str(update["embed"].to_dict()))
                update["attachments"][0].close()

    async def test_shared_prologue_and_private_button(self):
        with self.db.connect(True) as con:
            con.execute("INSERT INTO prologue VALUES(10,1,4)")
        for private in (True,False):
            i = self.interaction(100)
            await bot.prologue.callback(i,private=private)
            self.assertEqual(i.response.defer.await_args.kwargs["ephemeral"],private)
            i.followup.send.await_args.kwargs["file"].close()
            await bot.journal.callback(i,private=private)
            book = i.followup.send.await_args.kwargs
            book["file"].close()
            await next(b for b in book["view"].children if getattr(b,"label","")=="Prologue").callback(i)
            self.assertEqual(i.followup.send.await_args.kwargs["ephemeral"],private)
            i.followup.send.await_args.kwargs["file"].close()

    async def test_staff_share_history_only_in_verification(self):
        for n in range(1,7):
            sid = self.db.submit(10,"Rowan",n,"private proof")
            self.db.decide(sid,20,"approved")
        for cid, user in [(100,self.reviewer),(200,self.user),(300,self.reviewer)]:
            i = self.interaction(cid,user)
            other = self.user if user == self.reviewer else self.reviewer
            with self.assertRaises(ValueError):
                await bot.submissions.callback(i,other)
            await bot.submissions.callback(i)
            self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
        i = self.interaction(200,self.reviewer)
        await bot.submissions.callback(i,self.user)
        result = i.response.send_message.await_args.kwargs
        self.assertFalse(result["ephemeral"])
        self.assertIn("6 approved",result["embed"].description)
        self.assertIn("<@20>",result["embed"].fields[0].value)
        self.assertNotIn("private proof",str(result["embed"].to_dict()))
        view = result["view"]
        other = self.interaction(200,SimpleNamespace(id=21,roles=self.reviewer.roles))
        self.assertTrue(await view.interaction_check(other))
        await view.move(other,1)
        self.assertEqual(other.response.edit_message.await_args.kwargs["view"].target,10)
        with self.assertRaises(ValueError):
            await view.interaction_check(self.interaction(200))

    async def test_one_staff_review_and_shared_decision(self):
        i = self.interaction(200,self.reviewer)
        msg = SimpleNamespace(id=444,jump_url="https://discord.com/channels/1/200/444",edit=AsyncMock())
        self.channel.send.return_value = self.channel.fetch_message.return_value = msg
        self.channel.get_partial_message.return_value = msg
        await bot.validate.callback(self.interaction(100),1,"private proof")
        await bot.pending.callback(i)
        self.assertFalse(i.response.send_message.await_args.kwargs["ephemeral"])
        await bot.verify.callback(i,self.user,1)
        await bot.verify.callback(i,self.user,1)
        self.channel.send.assert_awaited_once()
        self.assertFalse(i.followup.send.await_args.kwargs["ephemeral"])
        self.assertIn(msg.jump_url,i.followup.send.await_args.args[0])
        with patch.object(bot.client,"fetch_user",AsyncMock()):
            await bot.resolve(i,1,"approved",self.db)
        edited = msg.edit.await_args.kwargs
        self.assertIn("approved",edited["content"])
        self.assertIn("<@10>",edited["content"])
        self.assertNotIn("private proof",edited["content"])
        self.assertEqual(edited["attachments"],[])
        self.assertIsNone(edited["view"])

    async def test_private_review_elsewhere(self):
        i = self.interaction(100,self.reviewer)
        self.db.submit(10,"Rowan",1,"proof")
        await bot.pending.callback(i)
        self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])
        await bot.verify.callback(i,self.user,1)
        self.assertTrue(i.followup.send.await_args.kwargs["ephemeral"])
        self.channel.send.assert_not_called()

    async def test_more_proof_dms_and_private_reminders(self):
        i = self.interaction(200,self.reviewer)
        msg = SimpleNamespace(edit=AsyncMock())
        self.channel.get_partial_message.return_value = msg
        with patch.object(bot.client,"fetch_user",AsyncMock()) as fetch:
            for hunt, decision, reason in [(1,"approved",""),(5,"more proof","Show the achievement"),
                                           (7,"more proof","Show 500G")]:
                sid = self.db.submit(10,"Rowan",hunt,"private evidence")
                self.db.posted(sid,444+sid)
                await bot.resolve(i,sid,decision,self.db,reason)
                fetch.assert_awaited_with(10)
                dm = fetch.return_value.send.await_args
                self.assertIs(dm.kwargs["allowed_mentions"],bot.NO_PINGS)
                self.assertIn("DM sent",msg.edit.await_args.kwargs["content"])
                self.assertNotIn("private evidence",dm.args[0])
                if decision == "more proof":
                    self.assertIn(reason,dm.args[0])
                    self.assertIn(f"/validate challenge_id:{hunt}",dm.args[0])
                    self.assertIn(f"<t:{int(self.db.deadline(2027,1).timestamp())}:F>",dm.args[0])
            with self.assertRaises(ValueError):
                await bot.resolve(i,sid,"more proof",self.db,"duplicate")
            self.assertEqual(fetch.return_value.send.await_count,3)
        hunter = self.interaction(100)
        await bot.challenges.callback(hunter)
        reply = hunter.response.send_message.await_args.kwargs
        self.assertTrue(reply["ephemeral"])
        self.assertIn("Show 500G",reply["content"])
        self.assertIn("Show the achievement",reply["content"])
        await bot.journal.callback(hunter)
        public, private = hunter.followup.send.await_args_list
        public.kwargs["file"].close()
        self.assertFalse(public.kwargs["ephemeral"])
        self.assertNotIn("Show 500G",str(public.kwargs["embed"].to_dict()))
        self.assertTrue(private.kwargs["ephemeral"])
        self.assertIn("Show 500G",private.args[0])
        await bot.validate.callback(hunter,5,"updated evidence")
        confirmation = hunter.followup.send.await_args
        self.assertTrue(confirmation.kwargs["ephemeral"])
        self.assertIn("Show 500G",confirmation.args[0])
        self.assertNotIn("Show the achievement",confirmation.args[0])
        other = self.interaction(100,self.reviewer)
        await bot.journal.callback(other,self.user)
        other.followup.send.assert_awaited_once()
        other.followup.send.await_args.kwargs["file"].close()

    async def test_blocked_more_proof_dm_and_missing_staff_post(self):
        i = self.interaction(100,self.reviewer)
        sid = self.db.submit(10,"Rowan",5,"evidence")
        self.db.posted(sid,444)
        self.channel.get_partial_message.return_value.edit = AsyncMock(side_effect=ValueError("missing"))
        with patch.object(bot.client,"fetch_user",AsyncMock()) as fetch, self.assertLogs("haven","WARNING"):
            fetch.return_value.send.side_effect = bot.discord.Forbidden(
                SimpleNamespace(status=403,reason="Forbidden"),{"code":50007,"message":"Cannot send"})
            await bot.resolve(i,sid,"more proof",self.db,"Show the achievement")
        self.assertEqual(self.db.get(sid)["status"],"more proof")
        self.channel.send.assert_awaited_once()
        receipt = self.channel.send.await_args
        self.assertIn("DM failed",receipt.args[0])
        self.assertIn("Contact the hunter",receipt.args[0])
        self.assertIs(receipt.kwargs["allowed_mentions"],bot.NO_PINGS)
        self.assertTrue(i.followup.send.await_args.kwargs["ephemeral"])
        self.assertIn("DM failed",i.followup.send.await_args.args[0])
        self.assertIn("Show the achievement",bot.proof_reminder(self.db,10))


class PracticeTests(Fixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(bot, "sessions", bot.Sessions()))
        self.enterContext(patch.object(bot, "db", self.db))
        self.enterContext(patch.object(bot.client, "server", 1, create=True))
        self.enterContext(patch.object(bot.client, "roles", {42}, create=True))
        self.fetch = self.enterContext(patch.object(bot.client, "fetch_user", AsyncMock()))
        self.channel = self.enterContext(patch.object(bot.client, "channel"))
        self.i = SimpleNamespace(guild_id=1, user=SimpleNamespace(
            id=10, display_name="Rowan", roles=[SimpleNamespace(id=42)]),
            permissions=SimpleNamespace(manage_guild=False), response=AsyncMock(), followup=AsyncMock())
        self.addAsyncCleanup(bot.sessions.end, 10)

    async def test_private_approval_before_launch(self):
        self.now = datetime(2026,12,20,tzinfo=UTC)
        i = self.i
        before = self.db.path.read_bytes()
        await bot.test_start.callback(i)
        store = bot.sessions.get(10)
        self.assertEqual(store.current(), (2027,1))
        self.assertFalse(store.page(10,2027)[2])
        self.assertFalse(self.db.page(10,2027)[1])
        await bot.test_validate.callback(i, 1, "Practice")
        view = i.followup.send.await_args.kwargs["view"]
        self.assertFalse(view.is_persistent())
        self.assertFalse(view.children[0].custom_id.startswith("review:"))
        await bot.test_pending.callback(i)
        queue = i.response.send_message.await_args.kwargs["view"]
        await next(b for b in queue.children if b.label == "Review 1").callback(i)
        await i.followup.send.await_args.kwargs["view"].children[0].callback(i)
        self.assertTrue(store.page(10,2027)[1][0]["earned"])
        self.assertFalse(store.pending())
        await bot.test_submissions.callback(i)
        self.assertIn("Approved", i.response.send_message.await_args.kwargs["embed"].fields[0].value)
        await bot.test_journal.callback(i)
        result = i.followup.send.await_args.kwargs
        self.assertIn("TEST", result["embed"].title)
        self.assertIs(result["view"].store, store)
        result["file"].close()
        await bot.test_end.callback(i)
        self.assertFalse(Path(store.path).exists())
        self.assertEqual(self.db.path.read_bytes(), before)
        self.assertTrue(all(c.kwargs["ephemeral"] for c in
                            i.followup.send.await_args_list + i.response.send_message.await_args_list))
        self.fetch.assert_not_called()
        self.channel.assert_not_called()

    async def test_stale_reviews_and_matching_live_ids(self):
        i = self.i
        live_id = self.db.submit(10,"Rowan",1,"Live proof")
        await bot.test_start.callback(i)
        first = bot.sessions.get(10)
        await bot.test_validate.callback(i,1,"Practice")
        review = i.followup.send.await_args.kwargs["view"]
        self.assertEqual(live_id, first.pending()[0]["id"])
        with self.assertRaises(ValueError):
            await bot.Review(live_id).children[0].callback(i)
        await bot.test_start.callback(i,2)
        await bot.test_validate.callback(i,11,"Practice")
        await bot.sessions.end(10, first)
        with self.assertRaises(ValueError):
            await review.children[0].callback(i)
        self.assertEqual(bot.sessions.get(10).get(1)["status"],"pending")
        self.assertEqual(self.db.get(live_id)["status"],"pending")
        self.assertFalse(Path(first.path).exists())

    async def test_access_and_expiration(self):
        i = self.i
        i.user.roles = []
        with self.assertRaises(ValueError):
            await bot.test_start.callback(i)
        i.permissions.manage_guild = True
        await bot.test_start.callback(i,12)
        store = bot.sessions.get(10)
        await bot.test_validate.callback(i,120,"Practice")
        approve = i.followup.send.await_args.kwargs["view"].children[0]
        i.user.id = 11
        with self.assertRaises(ValueError):
            await approve.callback(i)
        i.user.id = 10
        i.permissions.manage_guild = False
        with self.assertRaises(ValueError):
            await approve.callback(i)
        i.permissions.manage_guild = True
        await bot.sessions.end(10,store)
        with self.assertRaises(ValueError):
            await approve.callback(i)
        self.assertFalse(Path(store.path).exists())

    async def test_unsigned_season_and_feedback(self):
        i = self.i
        with self.db.connect(True) as conn:
            conn.execute("DELETE FROM seasons")
        await bot.test_start.callback(i)
        store = bot.sessions.get(10)
        for sid, decision in enumerate(("more proof","rejected","approved"),1):
            await bot.test_validate.callback(i,1,"Proof")
            await bot.resolve(i,sid,decision,store,"Practice feedback")
        self.assertEqual(len(store.history(10)),3)
        self.assertFalse(self.db.years())
        self.assertFalse(self.db.history(10))
        self.fetch.assert_not_called()
        self.channel.assert_not_called()
