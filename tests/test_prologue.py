import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from dotenv import dotenv_values
from PIL import Image

import bot
import manage
from database import Journal, ROOT
from prologue import EXAMPLE, HEADERS, import_records, read_records
from publish import snapshot

UID = 1234567890123456789


class PrologueTests(unittest.IsolatedAsyncioTestCase):
    async def test_check_role_without_sending(self):
        channel = Mock(spec=bot.discord.TextChannel)
        guild = AsyncMock(id=111)
        guild.get_role = Mock(return_value=SimpleNamespace(name="Hunters",mentionable=False))
        channel.id, channel.guild = 222, guild
        guild.fetch_channels.return_value = [channel]
        settings = {"HUNT_PING_CHANNEL_ID":222,"ANNOUNCE_CHANNEL_ID":222}
        with (patch.object(bot.discord,"Client") as client,
              patch.object(bot.app,"CommandTree") as tree,patch("builtins.print")):
            probe = client.return_value.__aenter__.return_value
            probe.fetch_guild.return_value = guild
            probe.fetch_channel.return_value = channel
            tree.return_value.fetch_commands = AsyncMock()
            channel.permissions_for.return_value.mention_everyone = False
            self.assertFalse(await bot.check_access("fake",111,settings,333))
            channel.permissions_for.return_value.mention_everyone = True
            self.assertTrue(await bot.check_access("fake",111,settings,333))
            channel.send.assert_not_called()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Journal(self.root / "test.db")
        self.db.init()

    def test_input_validation(self):
        row = [str(UID), "name", 0, None, 3]
        self.assertEqual(read_records(iter([HEADERS,[],row])), {UID:{1:0,3:3}})
        for invalid in ([row,row], [[UID,"name",3]], [["1.23E18","",4]], [row+[-1]],
                        [row+[3.2]], [row+["=9"]], [row+[True]], [row+[1000]], [[str(UID),""]]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read_records(iter([HEADERS,*invalid]))

    def test_import_and_sharing(self):
        records = {UID:{1:2, 2:0, 10:1}}
        self.assertEqual(len(import_records(self.db,records)),3)
        self.assertIsNone(self.db.prologue(UID))
        import_records(self.db,records,True)
        self.assertEqual(import_records(self.db,records,True),[])
        self.assertFalse(snapshot(self.db)["hunters"])
        self.db.preference(UID,"Rowan",share=True)
        data = snapshot(self.db)
        self.assertFalse(data["years"])
        self.assertNotIn(str(UID),json.dumps(data))
        self.assertEqual(data["hunters"][0]["prologue"],[2,0,None,None,None,None,None,None,None,1])
        self.db.sign_off(2027,ROOT/"challenges-2027.csv")
        self.assertEqual(self.db.stats(2027)["total"],0)
        self.assertFalse(self.db.history(UID))
        import_records(self.db,{UID:{1:0}},True)
        self.assertEqual(self.db.prologue(UID)[9],1)
        import_records(self.db,{UID:{10:0}},True)
        self.assertIsNone(self.db.prologue(UID))
        self.assertNotIn("prologue",snapshot(self.db)["hunters"][0])
        self.db.preference(UID,"Rowan",share=False)
        self.assertFalse(snapshot(self.db)["hunters"])

    async def test_open_and_download(self):
        i = SimpleNamespace(user=SimpleNamespace(id=UID,display_name="Rowan"),
                            response=AsyncMock(),followup=AsyncMock())
        with patch.object(bot,"db",self.db):
            with self.assertRaises(ValueError):
                await bot.prologue.callback(i)
            import_records(self.db,{UID:dict(enumerate(EXAMPLE,1))},True)
            await bot.journal.callback(i)
            self.assertTrue(i.followup.send.await_args.kwargs["ephemeral"])
            self.db.sign_off(2027,ROOT/"challenges-2027.csv")
            view = bot.Book(UID,i.user,2027)
            _, f = await view.render()
            f.close()
            await next(b for b in view.children if getattr(b,"label","")=="Prologue").callback(i)
            result = i.followup.send.await_args.kwargs
            with Image.open(result["file"].fp) as art:
                self.assertEqual(art.size,(1536,1024))
            result["file"].close()
            await result["view"].badge.callback(i)
            download = i.response.send_message.await_args.kwargs["file"]
            self.assertEqual(download.filename,"first-hunter.png")
            download.close()

    def test_haven_ping_configuration(self):
        env = self.root / ".env"
        env.write_text("DISCORD_TOKEN=example\nANNOUNCE_CHANNEL_ID=1587255879798104296\nHUNT_PING_ROLE_ID=\n")
        with (patch.object(manage,"ROOT",self.root),patch("sys.argv",["manage.py","haven-pings"]),
              patch.dict(os.environ,{},clear=True),patch("builtins.print")):
            manage.main()
            saved = dotenv_values(env)
            self.assertEqual(saved["HUNT_PING_ROLE_ID"],"1466157287197507696")
            self.assertEqual(saved["HUNT_PING_CHANNEL_ID"],saved["ANNOUNCE_CHANNEL_ID"])
            self.assertEqual(saved["DISCORD_TOKEN"],"example")
            os.environ["ANNOUNCE_CHANNEL_ID"]="100"
            with self.assertRaises(SystemExit):
                manage.main()
