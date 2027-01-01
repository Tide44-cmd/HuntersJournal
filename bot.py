"""Discord gateway bot for one Haven server. Importing this file never logs in."""
import argparse
import asyncio
from io import BytesIO
import logging
import os

import aiohttp
import discord
from discord import app_commands as app, ui
from discord.ext import tasks
from dotenv import load_dotenv

from cards import art, card, prologue_card
from database import Journal, MONTHS, ROOT, medal
from publish import publish
from practice import Sessions

LOG = logging.getLogger("haven")
GREEN = 0x286050
NO_PINGS = discord.AllowedMentions.none()
db = Journal()
sessions = Sessions()


def label(store):
    return "🧪 TEST • " if store.practice_owner is not None else ""


def check_session(i, store):
    if store.practice_owner is not None:
        require_staff(i)
        if i.user.id != store.practice_owner or sessions.get(i.user.id) is not store:
            raise ValueError("This test has ended. Open your current /test journal.")


def staff(i):
    return i.guild_id == client.server and (
        i.permissions.manage_guild or any(r.id in client.roles for r in i.user.roles))


def require_staff(i):
    if not staff(i):
        raise ValueError("Only the events team and server managers can use this action.")


def staff_channel(i, store):
    """Share staff results only in the configured, restricted verification channel."""
    if (store.practice_owner is not None or not getattr(i, "channel_id", None)
            or i.channel_id != client.review_id or not staff(i)):
        return False
    client.review_channel()  # Recheck @everyone visibility, including on button clicks.
    return True


def share_book(i, member, store, private):
    if private or store.practice_owner is not None or not getattr(i, "channel_id", None):
        return False
    if i.channel_id == client.announce_id:
        return member.id == i.user.id
    return staff_channel(i, store)


async def error(i, exc):
    exc = getattr(exc, "original", exc)
    if isinstance(exc, ValueError):
        message = str(exc)
    else:
        LOG.error("Interaction failed", exc_info=exc)
        message = "I couldn't finish that action. Please try again."
    send = i.followup.send if i.response.is_done() else i.response.send_message
    await send(message, ephemeral=True)


class View(ui.View):
    async def on_error(self, i, exc, item):
        await error(i, exc)


class Personal(View):
    def __init__(self, owner, store=None):
        super().__init__(timeout=600)
        self.owner = owner
        self.store = store if store is not None else db

    async def interaction_check(self, i):
        if self.owner != i.user.id:
            await i.response.send_message("Open your own copy with a slash command.", ephemeral=True)
            return False
        check_session(i, self.store)
        return True


def listing(year, month, hunts, end, personal=False, store=None):
    test = store is not None and store.practice_owner is not None
    prefix = label(store) if test else ""
    if not hunts:
        return discord.Embed(title=f"{prefix}{MONTHS[month]} {year} • Locked",
                             description="Come back soon, hunter. The challenge awaits.", color=GREEN)
    lines = []
    for c in hunts:
        icon = "✅" if personal and c["earned"] else c["icon"]
        lines.append(f"{icon} **#{c['id']}  {c['name']}**\n{c['description']}")
    embed = discord.Embed(title=f"{prefix}{MONTHS[month]} {year} • Hunts", color=GREEN,
                          description="\n".join(lines))
    if test:
        embed.add_field(name="Practice only", value="Use /test validate with a hunt ID and proof. "
                        "Only /test commands use this simulated journal.")
        return embed
    embed.add_field(name="Claim a badge", value=f"Use /validate with the hunt ID and proof.\n"
                    f"{'Your' if personal else 'Default'} deadline <t:{int(end.timestamp())}:F> • /timezone to customise.")
    return embed


class Prologue(Personal):
    def __init__(self, owner, member, store):
        super().__init__(owner, store)
        self.member = member

    @ui.button(label="First Hunter badge", style=discord.ButtonStyle.success)
    async def badge(self, i, button):
        await i.response.send_message(label(self.store)+"First Hunter • Trials of the Hunter, 2026",
                                      file=discord.File(ROOT / "web/first-hunter.png"), ephemeral=True)

    async def send(self, i, private=False):
        check_session(i, self.store)
        counts = await asyncio.to_thread(self.store.prologue, self.member.id)
        if not counts:
            raise ValueError("No 2026 hunts have been recorded for this hunter yet.")
        shared = share_book(i, self.member, self.store, private)
        await i.response.defer(ephemeral=not shared, thinking=True)
        text = " • ".join(f"{MONTHS[m][:3]} {n if n is not None else '—'}"
                          for m,n in enumerate(counts,1))
        if None in counts:
            text += "\nA dash means the record is still missing."
        if self.store.practice_owner is not None:
            text += "\nSample totals for this practice session only."
        embed = discord.Embed(title=label(self.store)+"The Prologue • Trials of the Hunter",
                              description=text, color=GREEN)
        embed.set_author(name=self.member.display_name+" • First Hunter")
        image = await asyncio.to_thread(prologue_card, self.member.display_name, counts)
        embed.set_image(url="attachment://prologue.jpg")
        await i.followup.send(embed=embed, file=discord.File(image,filename="prologue.jpg"),
                              view=self, ephemeral=not shared, allowed_mentions=NO_PINGS)


class Book(Personal):
    def __init__(self, owner, member, year, month=0, store=None, *, shared=False):
        super().__init__(owner, store)
        self.member, self.year, self.month = member, year, month
        self.shared = shared
        menu = ui.Select(placeholder="Select month", row=2, options=[
            discord.SelectOption(label=MONTHS[m], value=str(m)) for m in range(1,13)])

        async def select(i):
            await self.open(i, int(menu.values[0]))
        menu.callback = select
        self.add_item(menu)

    async def open(self, i, month):
        await i.response.defer()
        v = Book(self.owner, self.member, self.year, month, self.store, shared=self.shared)
        embed, file = await v.render()
        await i.edit_original_response(embed=embed, attachments=[file], view=v)

    @ui.button(label="Previous", row=3)
    async def back(self, i, button):
        await self.open(i, self.month-1)

    @ui.button(label="Overview", style=discord.ButtonStyle.primary, row=3)
    async def overview(self, i, button):
        await self.open(i, 0)

    @ui.button(label="Next", row=3)
    async def forward(self, i, button):
        await self.open(i, self.month+1)

    async def render(self):
        m, y = self.month, self.year
        self.back.disabled = m <= 1
        self.overview.disabled = m == 0
        self.forward.disabled = m == 12
        self.forward.label = "Next" if m else "January"
        store = self.store
        if await asyncio.to_thread(store.prologue,self.member.id):
            button = ui.Button(label="Prologue", style=discord.ButtonStyle.success, row=3)

            async def archive(i):
                await Prologue(self.owner, self.member, store).send(i, private=not self.shared)
            button.callback = archive
            self.add_item(button)
        pages = await asyncio.to_thread(store.page, self.member.id, y, m)
        if m:
            tz = await asyncio.to_thread(store.user_zone,self.owner) if pages[m] and not self.shared else None
            embed = listing(y, m, pages[m], store.deadline(y,m,tz), True, store)
            embed.set_author(name=self.member.display_name)
            count = sum(h["earned"] for h in pages[m])
            tier = medal(count)
            if self.shared and pages[m]:
                embed.clear_fields()
                embed.add_field(name=f"✅ {count} of {len(pages[m])} hunts approved",
                                value="Use /challenges for your personal proof deadline.")
            for hunt in pages[m]:
                button = ui.Button(label=f"#{hunt['id']}", emoji="✅" if hunt["earned"] else "🔒",
                    style=discord.ButtonStyle.success if hunt["earned"] else discord.ButtonStyle.secondary,
                    row=(hunt["slot"]-1)//5)

                async def detail(i, h=hunt):
                    text = f"{label(store)}**#{h['id']} • {h['name']}**\n{h['description']}\n"
                    if h["earned"]:
                        await i.response.send_message(text + "Earned • " + (tier or "bronze").title(),
                           file=discord.File(art(m,h["slot"],tier)), ephemeral=True)
                    else:
                        cmd = "/test validate" if store.practice_owner is not None else "/validate"
                        await i.response.send_message(text+f"Use {cmd} challenge_id:{h['id']} with evidence.",
                                                      ephemeral=True)
                button.callback = detail
                self.add_item(button)
        else:
            counts = [sum(h["earned"] for h in rows) for rows in pages.values()]
            embed = discord.Embed(title=f"{label(store)}{self.member.display_name} • {y}",
                description=f"**{sum(counts)}/120** hunts • **{sum(n>=3 for n in counts)}** medals • "
                            f"**{counts.count(10)}** gold months\nSelect a month to see the hunts.  🥉 3   🥈 7   🥇 10", color=GREEN)
        embed.set_image(url="attachment://journal.jpg")
        if self.shared:
            embed.set_footer(text="Only the person who opened this journal can turn its pages.")
        data = await asyncio.to_thread(card, y, pages, m)
        return embed, discord.File(data, filename="journal.jpg")


class ListView(Personal):
    def __init__(self, owner, queue=False, page=0, store=None, *, shared=False, target=None):
        super().__init__(owner, store)
        self.queue, self.page = queue, page
        self.shared = shared
        self.target = target if target is not None else owner

    async def interaction_check(self, i):
        if not self.shared:
            return await super().interaction_check(i)
        if not staff_channel(i, self.store):
            raise ValueError("Only staff can browse this list in the verification channel.")
        return True

    def render(self, i):
        if self.queue or self.shared:
            require_staff(i)
        if self.shared and not staff_channel(i, self.store):
            raise ValueError("Open this list in the verification channel.")
        rows = self.store.pending() if self.queue else self.store.history(self.target)
        pages = max(1, (len(rows)+4)//5)
        self.page = min(self.page, pages-1)
        self.prev.disabled = self.page == 0
        self.next.disabled = self.page >= pages-1
        title = "Awaiting review" if self.queue else ("Submission history" if self.shared else "Your submissions")
        embed = discord.Embed(title=f"{label(self.store)}{title} • {len(rows)}", color=GREEN)
        if self.shared and not self.queue:
            approved = sum(r["status"] == "approved" for r in rows)
            embed.description = f"<@{self.target}> • **{approved} approved**"
        embed.set_footer(text=f"Page {self.page+1} / {pages}")
        for r in rows[self.page*5:self.page*5+5]:
            if self.queue:
                value = f"<@{r['discord_id']}>"
                button = ui.Button(label=f"Review {r['id']}", row=0)

                async def inspect(i, sid=r["id"]):
                    require_staff(i)
                    await show_review(i, sid, self.store)
                button.callback = inspect
                self.add_item(button)
            else:
                value = f"{r['status'].title()} • <t:{r['submitted']}:d>\n{r['reason'] or ''}"
                if self.shared and r["reviewer"]:
                    value += f"\nReviewed by <@{r['reviewer']}>"
                if r["status"] == "more proof":
                    if self.store.practice_owner is not None:
                        value += "\nResubmit with /test validate."
                    elif self.shared:
                        value += f"\nExtension until <t:{r['decided']+72*3600}:f>."
                    else:
                        value += f"\nResubmit with /validate. Extension until <t:{r['decided']+72*3600}:f>."
            embed.add_field(name=f"{r['id']}  •  #{r['hunt_id']}  {r['name']}", value=value, inline=False)
        return embed

    async def move(self, i, delta):
        view = ListView(self.owner, self.queue, self.page+delta, self.store,
                        shared=self.shared, target=self.target)
        await i.response.edit_message(embed=view.render(i), view=view)

    @ui.button(label="Previous", row=1)
    async def prev(self, i, button):
        await self.move(i,-1)

    @ui.button(label="Refresh", row=1)
    async def refresh(self, i, button):
        await self.move(i,0)

    @ui.button(label="Next", row=1)
    async def next(self, i, button):
        await self.move(i,1)


def proof(r, store=None):
    store = store if store is not None else db
    embed = discord.Embed(title=f"{label(store)}Review {r['id']}   •   #{r['hunt_id']}  {r['name']}",
        description=f"<@{r['discord_id']}>   •   <t:{r['submitted']}:f>\n{r['description']}", color=GREEN)
    if r["evidence"]:
        embed.add_field(name="Evidence", value=discord.utils.escape_markdown(r["evidence"]), inline=False)
    if store.practice_owner is not None:
        embed.set_footer(text="Private practice • Review your own claim below or reopen it with /test pending.")
    data = dict(embed=embed, view=Review(r["id"], store))
    if r["image"]:
        filename = "proof." + r["extension"]
        data["file"] = discord.File(BytesIO(r["image"]), filename=filename)
        embed.set_image(url="attachment://" + filename)
    return data


async def show_review(i, sid, store):
    check_session(i, store)
    shared = staff_channel(i, store)
    await i.response.defer(ephemeral=not shared, thinking=True)
    if shared:
        # The queue and manual reviews use one copy of the evidence.
        msg = await client.post_review(sid)
        if msg is None:
            raise ValueError("That submission was already reviewed.")
        await i.followup.send(f"[Open submission {sid} and review the proof]({msg.jump_url})",
                              ephemeral=False, allowed_mentions=NO_PINGS)
        return
    r = await asyncio.to_thread(store.get, sid)
    if r["status"] != "pending":
        raise ValueError("That submission was already reviewed.")
    await i.followup.send(**proof(r, store), ephemeral=True)


def proof_reminder(store, uid):
    """For private replies only. Leave room for the confirmation on /validate."""
    requests = store.proof_requests(uid)
    if not requests:
        return ""
    text = "⚠️ **More proof requested** • Use /validate again with all evidence for each hunt."
    for index, r in enumerate(requests):
        line = (f"\n**#{r['hunt_id']} {r['name']}** • before <t:{r['deadline']}:f>\n"
                f"{r['reason']}")
        if len(text) + len(line) > 1700:
            text += f"\nSee /submissions for {len(requests)-index} more."
            break
        text += line
    return text


async def notify_hunter(r, note):
    try:
        member = await client.fetch_user(r["discord_id"])
        await member.send(note, allowed_mentions=NO_PINGS)
    except (discord.HTTPException, aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
        LOG.warning("DM for submission %s failed (%s, Discord code %s)",
                    r["id"], type(exc).__name__, getattr(exc, "code", None))
        status = "DM failed" if isinstance(exc, discord.Forbidden) else "DM unconfirmed"
        return f"⚠️ {status}. Contact the hunter directly and ask them to check /submissions."
    return "✉️ DM sent."


async def resolve(i, sid, decision, store, reason=""):
    require_staff(i)
    check_session(i, store)
    shared = staff_channel(i, store)
    await i.response.defer(ephemeral=not shared, thinking=not shared)
    # A private review can finish while the queue is posting its screenshot.
    # Wait for the saved message ID so the decision can remove that attachment.
    async with client.review_lock:
        await asyncio.to_thread(store.decide, sid, i.user.id, decision, reason)
        r = await asyncio.to_thread(store.get, sid)
    note = f"#{r['hunt_id']} {r['name']} • **{decision}**"
    if reason:
        note += "\n" + reason
    if decision == "more proof":
        if store.practice_owner is not None:
            note += "\nResubmit with /test validate."
        else:
            end = store.proof_deadline(r["year"], r["month"], store.user_zone(r["discord_id"]), r["decided"])
            note = (f"⚠️ **More proof requested** • #{r['hunt_id']} {r['name']}\n{r['reason']}\n"
                    f"Use `/validate challenge_id:{r['hunt_id']}` again with all evidence "
                    f"before <t:{int(end.timestamp())}:F>. Check /submissions for updates.")
    if decision == "approved":
        rows = store.page(r["discord_id"], r["year"], r["month"])[r["month"]]
        count = sum(c["earned"] for c in rows)
        note += f"\n{MONTHS[r['month']]} • {count}/10 • {medal(count).title() or 'No medal yet'}"
    if store.practice_owner is not None:
        await i.followup.send(label(store)+note+"\nCheck /test journal or /test submissions.",
                              ephemeral=True, allowed_mentions=NO_PINGS)
        return
    # A failed edit or expired interaction must never prevent the hunter's DM.
    delivery = await notify_hunter(r, f"**A Hunter’s Haven • Submission {sid}**\n{note}")
    receipt = f"Submission {sid} • <@{r['discord_id']}> • reviewed by <@{i.user.id}>\n{note}\n{delivery}"
    updated = False
    if r["message_id"]:
        try:
            msg = client.review_channel().get_partial_message(r["message_id"])
            await msg.edit(content=receipt,
                           view=None, embed=None, attachments=[], allowed_mentions=NO_PINGS)
            updated = True
        except (discord.HTTPException, aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
            LOG.warning("Could not close review post %s", sid)
    if not updated:
        try:
            await client.review_channel().send(receipt, allowed_mentions=NO_PINGS)
            updated = True
        except (discord.HTTPException, aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
            LOG.warning("Could not post staff receipt for submission %s", sid)
    if not shared or not updated:
        await i.followup.send(f"Decision saved. {delivery}", ephemeral=True, allowed_mentions=NO_PINGS)


class Reason(ui.Modal):
    def __init__(self, sid, decision, store):
        super().__init__(title=label(store)+decision.title())
        self.sid, self.decision, self.store = sid, decision, store
        self.reason = ui.TextInput(label="Reason for the hunter", style=discord.TextStyle.paragraph, max_length=400)
        self.add_item(self.reason)

    async def on_submit(self, i):
        await resolve(i, self.sid, self.decision, self.store, self.reason.value)

    async def on_error(self, i, exc):
        await error(i, exc)


class Review(View):
    def __init__(self, sid, store=None):
        store = store if store is not None else db
        test = store.practice_owner is not None
        super().__init__(timeout=600 if test else None)
        for title, action, style in [("Approve","approved",3),("More proof","more proof",2),("Reject","rejected",4)]:
            # Random component IDs in practice never dispatch to a persistent live review.
            button = ui.Button(label=title, style=discord.ButtonStyle(style),
                               custom_id=None if test else f"review:{sid}:{style}")

            async def review(i, decision=action):
                require_staff(i)
                check_session(i, store)
                if decision == "approved":
                    await resolve(i, sid, decision, store)
                else:
                    await i.response.send_modal(Reason(sid, decision, store))
            button.callback = review
            self.add_item(button)


class GuildCommands(app.CommandTree):
    async def interaction_check(self, i):
        # Also guard against leftover global commands from earlier builds.
        if i.guild_id != self.client.server:
            await i.response.send_message("Open the journal in the Haven server.", ephemeral=True)
            return False
        return True


class GuildAccessError(Exception):
    """The logged-in application cannot register commands in the configured server."""


def access_hint(bot, server):
    return (f"Discord 50001 • {bot.user} (application {bot.application_id}) cannot access "
            f"commands for GUILD_ID={server}. Check the server ID and install this application "
            "on that server with Guild Install, bot and applications.commands. "
            "Run python bot.py --check-access to check the configured IDs.")


async def check_access(token, server, channels, hunt_role=0):
    # A plain Client never runs Haven.setup_hook, syncs commands or starts the scheduler.
    async with discord.Client(intents=discord.Intents.none()) as probe:
        await probe.login(token.strip())
        print(f"Logged in as {probe.user} (application {probe.application_id})")
        ok = True
        visible = {}
        try:
            guild = await probe.fetch_guild(server)
            print(f"GUILD_ID={server} • {guild.name}")
            visible = {c.id:c for c in await guild.fetch_channels() if isinstance(c, discord.TextChannel)}
            if hunt_role:
                role = guild.get_role(hunt_role)
                if role is None:
                    print("HUNT_PING_ROLE_ID does not belong to this server.")
                    ok = False
                else:
                    print(f"Hunt notifications for @{role.name} • Role mentionable = {role.mentionable}")
                    target = channels["HUNT_PING_CHANNEL_ID"]
                    channel = visible.get(target)
                    if channel is None:
                        print("The notification channel isn't visible here. Check the server, channel ID and overrides.")
                        ok = False
                    else:
                        member = await guild.fetch_member(probe.user.id)
                        perms = channel.permissions_for(member)
                        if not (perms.view_channel and perms.send_messages and
                                (role.mentionable or perms.mention_everyone)):
                            print("Check View Channel, Send Messages and permission to mention the hunt role.")
                            ok = False
                        elif target == channels["ANNOUNCE_CHANNEL_ID"] and not perms.embed_links:
                            print("Allow Embed Links in the monthly hunts channel.")
                            ok = False
                        else:
                            print(f"Role ping permissions OK in #{channel.name}. No ping sent.")
            await app.CommandTree(probe).fetch_commands(guild=guild)
            print("Server commands are readable.")
        except (discord.Forbidden, discord.NotFound) as exc:
            print(f"GUILD_ID={server} • Cannot read this server or its commands (Discord {exc.code}).")
            ok = False
        for cid in dict.fromkeys(channels.values()):
            keys = [key for key, value in channels.items() if value == cid]
            setting = " / ".join(keys)
            try:
                channel = await probe.fetch_channel(cid)
            except (discord.Forbidden, discord.NotFound) as exc:
                print(f"{setting}={cid} • Copy the channel ID from this server and allow View Channel "
                      f"for the bot in channel permissions (Discord {exc.code}).")
                expected = "hunt-verification" if "REVIEW_CHANNEL_ID" in keys else "monthly-hunts"
                for candidate in visible.values():
                    if candidate.name == expected and candidate.id != cid:
                        print(f"Found #{expected} here with ID {candidate.id}. Verify it before editing .env.")
                ok = False
                continue
            if not isinstance(channel, discord.TextChannel):
                print(f"{setting}={cid} • Expected a server text channel.")
                ok = False
                continue
            print(f"{setting}={cid} • #{channel.name} belongs to server {channel.guild.id}")
            if channel.guild.id != server:
                print("Server ID mismatch. Confirm the intended server before editing .env.")
                ok = False
        return ok


class Haven(discord.Client):
    hunt_role = hunt_channel = 0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.review_lock = asyncio.Lock()

    def configure_hunt_pings(self, role, channel):
        if bool(role) != bool(channel):
            raise SystemExit("Set both HUNT_PING_ROLE_ID and HUNT_PING_CHANNEL_ID or leave both blank.")
        if role and (role == self.server or role in self.roles or channel == self.review_id):
            raise SystemExit("Use a separate member role and keep hunt pings out of the review channel.")
        self.hunt_role, self.hunt_channel = role, channel

    def hunt_mention(self, channel):
        role = channel.guild.get_role(self.hunt_role)
        if not role or not (role.mentionable or channel.permissions_for(channel.guild.me).mention_everyone):
            LOG.warning("Cannot mention hunt role %s in channel %s. Check role and channel permissions.",
                        self.hunt_role, self.hunt_channel)
            return "", NO_PINGS
        return f"<@&{role.id}> ", discord.AllowedMentions(
            roles=[role], users=False, everyone=False, replied_user=False)

    async def close(self):
        for owner in list(sessions.active):
            await sessions.end(owner)
        await super().close()

    def channel(self, cid):
        ch = self.get_channel(cid)
        if not isinstance(ch, discord.TextChannel) or ch.guild.id != self.server:
            raise ValueError("Check the configured server and channel IDs.")
        return ch

    def review_channel(self):
        ch = self.channel(self.review_id)
        if ch.permissions_for(ch.guild.default_role).view_channel:
            raise ValueError("Hide the review channel from @everyone before submitting proof.")
        return ch

    async def setup_hook(self):
        server = discord.Object(id=self.server)
        for r in db.pending():
            if r["message_id"]:
                self.add_view(Review(r["id"]), message_id=r["message_id"])
        tree.copy_global_to(guild=server)
        try:
            await tree.sync(guild=server)
        except discord.Forbidden as exc:
            if exc.code != 50001:
                raise
            raise GuildAccessError(access_hint(self, self.server)) from exc
        self.dispatch_queue.start()
        self.calendar.start()
        self.website.start()

    async def on_ready(self):
        LOG.info("Online as %s. Signed journals: %s", self.user, db.years())

    async def post_review(self, sid):
        async with self.review_lock:
            ch = self.review_channel()
            r = await asyncio.to_thread(db.get, sid)
            if r["status"] != "pending":
                return None
            if r["message_id"]:
                try:
                    return await ch.fetch_message(r["message_id"])
                except discord.NotFound:
                    LOG.info("Reposting deleted proof message for submission %s", sid)
            msg = await ch.send(f"<@&{self.ping}>" if self.ping else None,
                allowed_mentions=discord.AllowedMentions(roles=[discord.Object(self.ping)] if self.ping else False,
                                                        users=False,everyone=False), **proof(r))
            db.posted(sid,msg.id)
            return msg

    @tasks.loop(seconds=15)
    async def dispatch_queue(self):
        await self.wait_until_ready()
        try:
            for entry in db.pending(unposted=True)[:10]:
                try:
                    await self.post_review(entry["id"])
                except discord.HTTPException:
                    LOG.exception("Cannot post review %s. Still available in /pending.", entry["id"])
        except Exception:
            LOG.exception("Review posting failed. Retrying shortly.")

    @tasks.loop(seconds=30)
    async def calendar(self):
        await self.wait_until_ready()
        try:
            for y,m,kind in db.due(self.reminder):
                ch = self.channel(self.announce_id)
                prefix, mentions = "", NO_PINGS
                if self.hunt_role and self.hunt_channel == self.announce_id:
                    prefix, mentions = self.hunt_mention(ch)
                if kind == "release":
                    text = f"🏹 {MONTHS[m]} hunts are open!"
                    embed = listing(y,m,db.page(0,y)[m],db.deadline(y,m))
                else:
                    text = (f"Finish your {MONTHS[m]} hunts before your local month ends. "
                            "Check /challenges for your proof deadline and /validate to submit.")
                    embed = None
                post = await ch.send(prefix + text, embed=embed, allowed_mentions=mentions)
                # Never repeat the full post if the optional notification fails.
                db.announced(y,m,kind)
                if self.hunt_role and self.hunt_channel != self.announce_id:
                    try:
                        alerts = self.channel(self.hunt_channel)
                        prefix, mentions = self.hunt_mention(alerts)
                        if prefix:
                            await alerts.send(f"{prefix}{text}\n{post.jump_url}", allowed_mentions=mentions)
                    except (ValueError, discord.HTTPException):
                        LOG.exception("Hunt update posted but the optional role notification failed.")
        except Exception:
            LOG.exception("Announcement failed. Retrying shortly.")

        # Check independently of public releases, including on the first tick after startup.
        try:
            for event in db.signoff_alerts():
                year, _, kind = event
                if kind == "signoff_reminder":
                    message = (f"📅 **Prepare the {year} hunts**\n"
                               "Please sign off the new season before midnight on 1 January so the hunts open on time.")
                else:
                    message = (f"⚠️ **{year} hunts are on hold**\n"
                               "The live season is unsigned. Signing off will trigger the current month's post.")
                message += ("\nOn the Pi, run `python manage.py status` in the bot folder. "
                            "Once staff approve all 120 hunts, run "
                            f"`python manage.py sign-off {year} challenges-{year}.csv` "
                            "using the approved file. `check` only validates the file.")
                await self.review_channel().send(message, allowed_mentions=NO_PINGS)
                db.announced(*event)
                LOG.info("Posted staff notice %s for %s", kind, year)
        except Exception:
            LOG.exception("Season sign-off notice failed. Retrying shortly.")

    @tasks.loop(minutes=5)
    async def website(self):
        await self.wait_until_ready()
        try:
            await asyncio.to_thread(publish, db)
        except Exception:
            LOG.exception("Website export failed. Retrying in five minutes.")


client = Haven(intents=discord.Intents(guilds=True), allowed_mentions=NO_PINGS)
tree = GuildCommands(client)
tree.error(error)


@tree.command(description="Show your journal in #monthly-hunts or browse another hunter’s journal")
@app.describe(private="Only show this journal to you, including in #monthly-hunts")
async def journal(i: discord.Interaction, user: discord.Member = None, year: int = None, private: bool = False):
    member = user or i.user
    if not year and not db.years() and db.prologue(member.id):
        return await Prologue(i.user.id, member, db).send(i, private=private)
    year = year or db.default_year()
    if year not in db.years():
        raise ValueError("Available years • " + ", ".join(map(str,db.years())))
    shared = share_book(i, member, db, private)
    await i.response.defer(ephemeral=not shared)
    if not user or user.id == i.user.id:
        db.register(i.user.id, year, i.user.display_name)
    v = Book(i.user.id, member, year, shared=shared)
    embed, file = await v.render()
    await i.followup.send(embed=embed,file=file,view=v,ephemeral=not shared,allowed_mentions=NO_PINGS)
    if member.id == i.user.id:
        reminder = proof_reminder(db, i.user.id)
        if reminder:
            await i.followup.send(reminder, ephemeral=True, allowed_mentions=NO_PINGS)


@tree.command(description="Show your Prologue in #monthly-hunts or browse another First Hunter’s archive")
@app.describe(private="Only show this Prologue to you, including in #monthly-hunts")
async def prologue(i: discord.Interaction, user: discord.Member = None, private: bool = False):
    await Prologue(i.user.id, user or i.user, db).send(i, private=private)


@tree.command(description="See the current hunts and your evidence deadline")
async def challenges(i: discord.Interaction):
    y,m = db.current()
    if y not in db.years():
        raise ValueError("No live hunts this month. Use /journal to browse signed years.")
    await i.response.send_message(content=proof_reminder(db, i.user.id) or None,
        embed=listing(y,m,db.page(i.user.id,y)[m],db.deadline(y,m,db.user_zone(i.user.id)),True),
        ephemeral=True, allowed_mentions=NO_PINGS)


@tree.command(description="Submit a hunt with text, a video link or a screenshot")
async def validate(i: discord.Interaction, challenge_id: app.Range[int,1,2147483647],
                   evidence: app.Range[str,1,500] = None, image: discord.Attachment = None):
    client.review_channel()
    await submit_claim(i,db,challenge_id,evidence,image)


async def submit_claim(i, store, challenge_id, evidence, image):
    check_session(i,store)
    await i.response.defer(ephemeral=True)
    raw = ext = None
    if image:
        if image.size > 8*1024*1024:
            raise ValueError("Screenshots must be 8 MiB or smaller.")
        raw = await image.read()
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = "png"
        elif raw.startswith(b"\xff\xd8\xff"):
            ext = "jpg"
        elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
            ext = "webp"
        else:
            raise ValueError("Upload a PNG, JPEG or WebP screenshot.")
    try:
        sid = await asyncio.to_thread(store.submit, i.user.id, i.user.display_name, challenge_id, evidence or "",raw,ext)
    except ValueError as exc:
        if store.practice_owner is None:
            raise
        hint = str(exc).replace("/challenges", "/test journal").replace("/submissions", "/test submissions")
        raise ValueError(label(store) + hint) from exc
    if store.practice_owner is not None:
        r = await asyncio.to_thread(store.get,sid)
        await i.followup.send(**proof(r,store),ephemeral=True)
        return
    confirmation = f"Submission {sid} is queued. Track it with /submissions."
    reminder = proof_reminder(store, i.user.id)
    await i.followup.send(confirmation + ("\n\n" + reminder if reminder else ""),
                          ephemeral=True, allowed_mentions=NO_PINGS)


@tree.command(description="Check your submissions or share a hunter’s history in staff verification")
@app.describe(user="Staff in #hunt-verification can select another hunter")
async def submissions(i: discord.Interaction, user: discord.Member = None):
    shared = staff_channel(i,db)
    if user and user.id != i.user.id and not shared:
        raise ValueError("Only staff in the verification channel can check another hunter’s submissions.")
    v = ListView(i.user.id, shared=shared, target=(user or i.user).id)
    await i.response.send_message(embed=v.render(i),view=v,ephemeral=not shared,allowed_mentions=NO_PINGS)


@tree.command(description="Staff • browse outstanding proof")
async def pending(i: discord.Interaction):
    require_staff(i)
    shared = staff_channel(i,db)
    v = ListView(i.user.id,True,shared=shared)
    await i.response.send_message(embed=v.render(i),view=v,ephemeral=not shared,allowed_mentions=NO_PINGS)


@tree.command(description="Staff • review one hunter’s submission by challenge ID")
async def verify(i: discord.Interaction, user: discord.Member, challenge_id: int):
    require_staff(i)
    for r in db.pending():
        if r["discord_id"] == user.id and r["hunt_id"] == challenge_id:
            return await show_review(i,r["id"],db)
    raise ValueError("No matching pending submission.")


@tree.command(description="See participation and the most completed hunts")
async def journalstats(i: discord.Interaction, year: int = None):
    year = year or db.default_year()
    if year not in db.years():
        raise ValueError("This journal year isn't available.")
    s = db.stats(year)
    desc = (f"**{s['hunters']}** hunters • **{s['total']}** hunts • **{s['medals']}** medals • "
            f"**{s['gold']}** gold months\n\n" + "\n".join(f"{h['name']} • {h['n']}" for h in s['top']))
    await i.response.send_message(
        embed=discord.Embed(title=f"The Haven • {year}", description=desc, color=GREEN),
        ephemeral=i.channel_id != client.announce_id,
    )


@tree.command(description="Set your timezone for deadlines, e.g. Europe/London")
async def timezone(i: discord.Interaction, name: str):
    db.preference(i.user.id,i.user.display_name,tz=name)
    await i.response.send_message(f"Deadlines now use {name}.", ephemeral=True)


@tree.command(description="Share or hide your name, badges and 2026 Prologue. Git history may keep old copies.")
async def sharing(i: discord.Interaction, public: bool):
    r = db.preference(i.user.id,i.user.display_name,share=public)
    msg = "Your journal will be excluded from the next export. Old public copies may remain."
    if public:
        msg = f"Your name, badges and any 2026 totals will be public. Your link ends in #hunter={r['public_id']}."
        if os.getenv("PAGES_REPO"):
            owner, repo = os.environ["PAGES_REPO"].split("/")
            msg += f"\nhttps://{owner}.github.io/{repo}/#hunter={r['public_id']}"
    await i.response.send_message(msg, ephemeral=True)


practice = app.Group(name="test", description="Staff • Practise submissions and reviews in a private 2027 journal")
tree.add_command(practice)


def practice_store(i):
    require_staff(i)
    return sessions.get(i.user.id)


@practice.command(name="start", description="Start or reset your private test journal for a month of 2027")
@app.choices(month=[app.Choice(name=MONTHS[m], value=m) for m in range(1, 13)])
async def test_start(i: discord.Interaction, month: int = 1):
    require_staff(i)
    await i.response.defer(ephemeral=True)
    store = await sessions.start(i.user.id, month, db.tz.key, db.grace.total_seconds()/3600)
    rows = (await asyncio.to_thread(store.page, i.user.id, 2027, month))[month]
    embed = listing(2027, month, rows, store.deadline(2027, month), True, store)
    await i.followup.send(
        f"{label(store)}15 {MONTHS[month]} 2027 • Only you can see these replies.\n"
        f"Try `/test validate challenge_id:{rows[0]['id']} evidence:Practice` and press **Approve**. "
        "Open `/test journal` to see your badge. "
        "Progress clears after 30 minutes of inactivity or with `/test end`.",
        embed=embed, ephemeral=True)


@practice.command(name="validate", description="Submit practice evidence and review it privately")
async def test_validate(i: discord.Interaction, challenge_id: app.Range[int, 1, 2147483647],
                        evidence: app.Range[str, 1, 500] = None, image: discord.Attachment = None):
    await submit_claim(i, practice_store(i), challenge_id, evidence, image)


@practice.command(name="journal", description="Open your simulated month and browse your practice journal")
async def test_journal(i: discord.Interaction):
    store = practice_store(i)
    await i.response.defer(ephemeral=True)
    year, month = store.current()
    view = Book(i.user.id, i.user, year, month, store)
    embed, file = await view.render()
    await i.followup.send(embed=embed, file=file, view=view, ephemeral=True)


@practice.command(name="pending", description="Review outstanding claims in your private test")
async def test_pending(i: discord.Interaction):
    view = ListView(i.user.id, queue=True, store=practice_store(i))
    await i.response.send_message(embed=view.render(i), view=view, ephemeral=True)


@practice.command(name="submissions", description="Check your test history and feedback")
async def test_submissions(i: discord.Interaction):
    view = ListView(i.user.id, store=practice_store(i))
    await i.response.send_message(embed=view.render(i), view=view, ephemeral=True)


@practice.command(name="end", description="Discard your private practice journal and evidence")
async def test_end(i: discord.Interaction):
    require_staff(i)
    await i.response.defer(ephemeral=True)
    ended = await sessions.end(i.user.id)
    await i.followup.send("Practice journal deleted." if ended else "No active test.", ephemeral=True)


def main():
    global db
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-access", action="store_true",
                        help="Check Discord server and channel access without posting or changing commands")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    required = ("DISCORD_TOKEN","GUILD_ID","REVIEW_CHANNEL_ID","ANNOUNCE_CHANNEL_ID")
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise SystemExit("Set these in .env before launch: " + ", ".join(missing))
    client.server, client.review_id, client.announce_id = [int(os.environ[k]) for k in required[1:]]
    client.roles = {int(r) for r in os.getenv("STAFF_ROLE_IDS","").split(",") if r.strip()}
    client.configure_hunt_pings(int(os.getenv("HUNT_PING_ROLE_ID") or 0),
                                int(os.getenv("HUNT_PING_CHANNEL_ID") or 0))
    if args.check_access:
        channels = {"ANNOUNCE_CHANNEL_ID": client.announce_id, "REVIEW_CHANNEL_ID": client.review_id}
        if client.hunt_channel:
            channels["HUNT_PING_CHANNEL_ID"] = client.hunt_channel
        if not asyncio.run(check_access(os.environ["DISCORD_TOKEN"], client.server, channels, client.hunt_role)):
            raise SystemExit("Check the application, server installation and IDs above.")
        return
    client.ping = int(os.getenv("PING_ROLE_ID") or 0)
    client.reminder = int(os.getenv("REMINDER_HOURS","48"))
    if client.server in client.roles:
        raise SystemExit("The @everyone role cannot review submissions.")
    if client.review_id == client.announce_id or (client.ping and client.ping not in client.roles):
        raise SystemExit("Use distinct channels and set the ping role to a staff role.")
    grace = int(os.getenv("GRACE_HOURS","12"))
    if grace < 0 or client.reminder < 0:
        raise SystemExit("GRACE_HOURS and REMINDER_HOURS cannot be negative.")
    db = Journal(tz=os.getenv("TIMEZONE","Europe/London"), grace=grace)
    db.init()
    try:
        client.run(os.environ["DISCORD_TOKEN"],log_level=logging.INFO)
    except GuildAccessError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
