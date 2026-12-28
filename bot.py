"""Discord gateway bot for one Haven server. Importing this file never logs in."""
import asyncio
from io import BytesIO
import logging
import os

import discord
from discord import app_commands as app, ui
from discord.ext import tasks
from dotenv import load_dotenv

from cards import art, card
from database import Journal, MONTHS, ROOT, medal
from publish import publish

LOG = logging.getLogger("haven")
GREEN = 0x286050
NO_PINGS = discord.AllowedMentions.none()
db = Journal()


def staff(i):
    return i.guild_id == client.server and (
        i.permissions.manage_guild or any(r.id in client.roles for r in i.user.roles))


def require_staff(i):
    if not staff(i):
        raise ValueError("Only the events team and server managers can review submissions.")


async def error(i, exc):
    exc = getattr(exc, "original", exc)
    if isinstance(exc, ValueError):
        message = str(exc)
    else:
        LOG.error("Interaction failed", exc_info=exc)
        message = "I couldn't finish that action. Check /submissions or try again."
    send = i.followup.send if i.response.is_done() else i.response.send_message
    await send(message, ephemeral=True)


class View(ui.View):
    async def on_error(self, i, exc, item):
        await error(i, exc)


class Personal(View):
    def __init__(self, owner):
        super().__init__(timeout=600)
        self.owner = owner

    async def interaction_check(self, i):
        if self.owner != i.user.id:
            await i.response.send_message("Open your own copy with a slash command.", ephemeral=True)
            return False
        return True


def listing(year, month, hunts, end, personal=False):
    if not hunts:
        return discord.Embed(title=f"{MONTHS[month]} {year} • Locked",
                             description="Come back soon, hunter. The challenge awaits.", color=GREEN)
    lines = []
    for c in hunts:
        icon = "✅" if personal and c["earned"] else c["icon"]
        lines.append(f"{icon} **#{c['id']}  {c['name']}**\n{c['description']}")
    embed = discord.Embed(title=f"{MONTHS[month]} {year} • Hunts", color=GREEN,
                          description="\n".join(lines))
    embed.add_field(name="Claim a badge", value=f"Use /validate with the hunt ID and proof.\n"
                    f"{'Your' if personal else 'Default'} deadline <t:{int(end.timestamp())}:F> • /timezone to customise.")
    return embed


class Book(Personal):
    def __init__(self, owner, member, year, month=0):
        super().__init__(owner)
        self.member, self.year, self.month = member, year, month
        menu = ui.Select(placeholder="Select month", row=2, options=[
            discord.SelectOption(label=MONTHS[m], value=str(m)) for m in range(1,13)])

        async def select(i):
            await self.open(i, int(menu.values[0]))
        menu.callback = select
        self.add_item(menu)

    async def open(self, i, month):
        await i.response.defer()
        v = Book(self.owner, self.member, self.year, month)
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
        pages = await asyncio.to_thread(db.page, self.member.id, y, m)
        if m:
            tz = await asyncio.to_thread(db.user_zone,self.owner) if pages[m] else None
            embed = listing(y, m, pages[m], db.deadline(y,m,tz), True)
            embed.set_author(name=self.member.display_name)
            tier = medal(sum(h["earned"] for h in pages[m]))
            for hunt in pages[m]:
                button = ui.Button(label=f"#{hunt['id']}", emoji="✅" if hunt["earned"] else "🔒",
                    style=discord.ButtonStyle.success if hunt["earned"] else discord.ButtonStyle.secondary,
                    row=(hunt["slot"]-1)//5)

                async def detail(i, h=hunt):
                    text = f"**#{h['id']} • {h['name']}**\n{h['description']}\n"
                    if h["earned"]:
                        await i.response.send_message(text + "Earned • " + (tier or "bronze").title(),
                           file=discord.File(art(m,h["slot"],tier)), ephemeral=True)
                    else:
                        await i.response.send_message(text+f"Use /validate challenge_id:{h['id']} with evidence.",
                                                      ephemeral=True)
                button.callback = detail
                self.add_item(button)
        else:
            counts = [sum(h["earned"] for h in rows) for rows in pages.values()]
            embed = discord.Embed(title=f"{self.member.display_name} • {y}",
                description=f"**{sum(counts)}/120** hunts • **{sum(n>=3 for n in counts)}** medals • "
                            f"**{counts.count(10)}** gold months\nSelect a month to see the hunts.  🥉 3   🥈 7   🥇 10", color=GREEN)
        embed.set_image(url="attachment://journal.jpg")
        data = await asyncio.to_thread(card, y, pages, m)
        return embed, discord.File(data, filename="journal.jpg")


class ListView(Personal):
    def __init__(self, owner, queue=False, page=0):
        super().__init__(owner)
        self.queue, self.page = queue, page

    def render(self, i):
        if self.queue:
            require_staff(i)
        rows = db.pending() if self.queue else db.history(self.owner)
        pages = max(1, (len(rows)+4)//5)
        self.page = min(self.page, pages-1)
        self.prev.disabled = self.page == 0
        self.next.disabled = self.page >= pages-1
        title = "Awaiting review" if self.queue else "Your submissions"
        embed = discord.Embed(title=f"{title} • {len(rows)}", color=GREEN)
        embed.set_footer(text=f"Page {self.page+1} / {pages}")
        for r in rows[self.page*5:self.page*5+5]:
            if self.queue:
                value = f"<@{r['discord_id']}>"
                button = ui.Button(label=f"Review {r['id']}", row=0)

                async def inspect(i, sid=r["id"]):
                    require_staff(i)
                    await show_review(i, sid)
                button.callback = inspect
                self.add_item(button)
            else:
                value = f"{r['status'].title()} • <t:{r['submitted']}:d>\n{r['reason'] or ''}"
                if r["status"] == "more proof":
                    value += f"\nResubmit with /validate. Extension until <t:{r['decided']+72*3600}:f>."
            embed.add_field(name=f"{r['id']}  •  #{r['hunt_id']}  {r['name']}", value=value, inline=False)
        return embed

    async def move(self, i, delta):
        view = ListView(self.owner, self.queue, self.page+delta)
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


def proof(r):
    embed = discord.Embed(title=f"Review {r['id']}   •   #{r['hunt_id']}  {r['name']}",
        description=f"<@{r['discord_id']}>   •   <t:{r['submitted']}:f>\n{r['description']}", color=GREEN)
    if r["evidence"]:
        embed.add_field(name="Evidence", value=discord.utils.escape_markdown(r["evidence"]), inline=False)
    data = dict(embed=embed, view=Review(r["id"]))
    if r["image"]:
        filename = "proof." + r["extension"]
        data["file"] = discord.File(BytesIO(r["image"]), filename=filename)
        embed.set_image(url="attachment://" + filename)
    return data


async def show_review(i, sid):
    await i.response.defer(ephemeral=True)
    r = await asyncio.to_thread(db.get, sid)
    if r["status"] != "pending":
        raise ValueError("That submission was already reviewed.")
    await i.followup.send(**proof(r), ephemeral=True)


async def resolve(i, sid, decision, reason=""):
    require_staff(i)
    await i.response.defer(ephemeral=True, thinking=True)
    r = await asyncio.to_thread(db.get, sid)
    await asyncio.to_thread(db.decide, sid, i.user.id, decision, reason)
    note = f"#{r['hunt_id']} {r['name']} • **{decision}**"
    if reason:
        note += "\n" + reason
    if decision == "more proof":
        note += "\nUse /validate again with all evidence. You have at least 72 hours."
    if decision == "approved":
        rows = db.page(r["discord_id"], r["year"])[r["month"]]
        count = sum(c["earned"] for c in rows)
        note += f"\n{MONTHS[r['month']]} • {count}/10 • {medal(count).title() or 'No medal yet'}"
    if r["message_id"]:
        try:
            msg = client.review_channel().get_partial_message(r["message_id"])
            await msg.edit(content=f"<@{r['discord_id']}> • reviewed by <@{i.user.id}>\n{note}",
                           view=None, embed=None, attachments=[], allowed_mentions=NO_PINGS)
        except (discord.HTTPException, ValueError):
            LOG.warning("Could not close review post %s", sid)
    result = "Decision saved."
    try:
        member = await client.fetch_user(r["discord_id"])
        await member.send(note, allowed_mentions=NO_PINGS)
    except discord.HTTPException:
        result += " DMs unavailable. The member can check /submissions."
    await i.followup.send(result, ephemeral=True)


class Reason(ui.Modal):
    def __init__(self, sid, decision):
        super().__init__(title=decision.title())
        self.sid, self.decision = sid, decision
        self.reason = ui.TextInput(label="Reason for the hunter", style=discord.TextStyle.paragraph, max_length=400)
        self.add_item(self.reason)

    async def on_submit(self, i):
        await resolve(i, self.sid, self.decision, self.reason.value)

    async def on_error(self, i, exc):
        await error(i, exc)


class Review(View):
    def __init__(self, sid):
        super().__init__(timeout=None)
        for label, action, style in [("Approve","approved",3),("More proof","more proof",2),("Reject","rejected",4)]:
            button = ui.Button(label=label, style=discord.ButtonStyle(style), custom_id=f"review:{sid}:{style}")

            async def review(i, decision=action):
                require_staff(i)
                if decision == "approved":
                    await resolve(i, sid, decision)
                else:
                    await i.response.send_modal(Reason(sid, decision))
            button.callback = review
            self.add_item(button)


class GuildCommands(app.CommandTree):
    async def interaction_check(self, i):
        # Also guard against leftover global commands from earlier builds.
        if i.guild_id != self.client.server:
            await i.response.send_message("Open the journal in the Haven server.", ephemeral=True)
            return False
        return True


class Haven(discord.Client):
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
        await tree.sync(guild=server)
        self.dispatch_queue.start()
        self.calendar.start()
        self.website.start()

    async def on_ready(self):
        LOG.info("Online as %s. Signed journals: %s", self.user, db.years())

    @tasks.loop(seconds=15)
    async def dispatch_queue(self):
        await self.wait_until_ready()
        try:
            ch = self.review_channel()
            for entry in db.pending(unposted=True)[:10]:
                r = await asyncio.to_thread(db.get,entry["id"])
                if r["status"] == "pending":
                    try:
                        msg = await ch.send(f"<@&{self.ping}>" if self.ping else None,
                            allowed_mentions=discord.AllowedMentions(roles=[discord.Object(self.ping)] if self.ping else False,
                                                                    users=False,everyone=False), **proof(r))
                    except discord.HTTPException:
                        LOG.exception("Cannot post review %s. Still available in /pending.", r["id"])
                        continue
                    db.posted(r["id"],msg.id)
        except Exception:
            LOG.exception("Review posting failed. Retrying shortly.")

    @tasks.loop(seconds=30)
    async def calendar(self):
        await self.wait_until_ready()
        try:
            for y,m,kind in db.due(self.reminder):
                ch = self.channel(self.announce_id)
                if kind == "release":
                    await ch.send("🏹 A new month of hunts is open!",
                        embed=listing(y,m,db.page(0,y)[m],db.deadline(y,m)))
                else:
                    await ch.send(f"Finish your {MONTHS[m]} hunts before your local month ends. "
                                  "Check /challenges for your proof deadline and /validate to submit.")
                db.announced(y,m,kind)
        except Exception:
            LOG.exception("Announcement failed. Retrying shortly.")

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


@tree.command(description="Open your journal or another hunter’s journal")
async def journal(i: discord.Interaction, user: discord.Member = None, year: int = None):
    await i.response.defer(ephemeral=True)
    year = year or db.default_year()
    if year not in db.years():
        raise ValueError("Available years • " + ", ".join(map(str,db.years())))
    if not user or user.id == i.user.id:
        db.register(i.user.id, year, i.user.display_name)
    v = Book(i.user.id,user or i.user,year)
    embed, file = await v.render()
    await i.followup.send(embed=embed,file=file,view=v,ephemeral=True)


@tree.command(description="See the current hunts and your evidence deadline")
async def challenges(i: discord.Interaction):
    y,m = db.current()
    if y not in db.years():
        raise ValueError("No live hunts this month. Use /journal to browse signed years.")
    await i.response.send_message(embed=listing(y,m,db.page(i.user.id,y)[m],
        db.deadline(y,m,db.user_zone(i.user.id)),True),ephemeral=True)


@tree.command(description="Submit a hunt with text, a video link or a screenshot")
async def validate(i: discord.Interaction, challenge_id: app.Range[int,1,2147483647],
                   evidence: app.Range[str,1,500] = None, image: discord.Attachment = None):
    client.review_channel()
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
    sid = await asyncio.to_thread(db.submit, i.user.id, i.user.display_name, challenge_id, evidence or "",raw,ext)
    await i.followup.send(f"Submission {sid} is queued. Track it with /submissions.",ephemeral=True)


@tree.command(description="See your submissions and staff feedback")
async def submissions(i: discord.Interaction):
    v = ListView(i.user.id)
    await i.response.send_message(embed=v.render(i),view=v,ephemeral=True)


@tree.command(description="Staff • browse outstanding proof")
async def pending(i: discord.Interaction):
    v = ListView(i.user.id,True)
    await i.response.send_message(embed=v.render(i),view=v,ephemeral=True)


@tree.command(description="Staff • review one hunter’s submission by challenge ID")
async def verify(i: discord.Interaction, user: discord.Member, challenge_id: int):
    require_staff(i)
    for r in db.pending():
        if r["discord_id"] == user.id and r["hunt_id"] == challenge_id:
            return await show_review(i,r["id"])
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


@tree.command(description="Opt into public name and journal export or leave it. Git history may retain old versions.")
async def sharing(i: discord.Interaction, public: bool):
    r = db.preference(i.user.id,i.user.display_name,share=public)
    msg = "Your journal will be excluded from the next export. Old public copies may remain."
    if public:
        msg = f"Your name and earned badges are public on the next export. Your link ends in #hunter={r['public_id']}."
        if os.getenv("PAGES_REPO"):
            owner, repo = os.environ["PAGES_REPO"].split("/")
            msg += f"\nhttps://{owner}.github.io/{repo}/#hunter={r['public_id']}"
    await i.response.send_message(msg, ephemeral=True)


def main():
    global db
    load_dotenv(ROOT / ".env")
    required = ("DISCORD_TOKEN","GUILD_ID","REVIEW_CHANNEL_ID","ANNOUNCE_CHANNEL_ID")
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise SystemExit("Set these in .env before launch: " + ", ".join(missing))
    client.server, client.review_id, client.announce_id = [int(os.environ[k]) for k in required[1:]]
    client.roles = {int(r) for r in os.getenv("STAFF_ROLE_IDS","").split(",") if r.strip()}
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
    client.run(os.environ["DISCORD_TOKEN"],log_level=logging.INFO)


if __name__ == "__main__":
    main()
