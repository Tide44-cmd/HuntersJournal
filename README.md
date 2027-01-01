# The Hunter’s Journal

A Discord bot for A Hunter’s Haven. Hunters tackle ten Xbox challenges each month, submit proof and collect illustrated badges. The events team reviews each claim. The bot keeps the annual journal, announces new hunts and updates a read-only website.

![Annual journal with sample progress](preview/annual.jpg)

![January with all ten approved hunts](preview/january.jpg)

**[Set up the bot on Raspberry Pi](PI-SETUP.md)** · [Discord and GitHub descriptions](PROFILE.md) · [Badge artwork](art/README.md)

## How the hunt works

1. Staff prepare all 120 challenges in a CSV and sign off the year. At midnight on the first of each month in the configured server timezone, ten hunts open. A reminder goes out 48 hours before the next month by default. The bot checks every 30 seconds, catches up the current month after downtime and records sent announcements.
2. A member opens `/challenges`, then uses `/validate challenge_id:1 evidence:…` with a short explanation, a link, a screenshot, or a combination. Screenshots can be PNG, JPEG or WebP up to 8 MiB. Use a link for video. The bot never downloads links supplied as text.
3. A private staff channel receives each submission. **Approve** awards the badge immediately. **More proof** requests a new submission with a reason and at least 72 hours to respond. **Reject** records a reason. Hunters can retry before the deadline. A reviewer cannot decide their own claim. A second click or an old button cannot award double credit.
4. The bot DMs the decision and records the send result in #hunt-verification. **DM sent** means Discord accepted the message. It cannot confirm the hunter saw it. If the DM failed or is unconfirmed, contact the hunter directly and ask them to open `/submissions`.
5. **More proof** DMs include the reason, hunt ID and deadline. Hunters also see private reminders on their own `/journal`, `/challenges` and successful `/validate` replies, even if they missed the DM. Resubmit all evidence for that hunt with `/validate`. Its reminder clears on resubmission or expiry. The deadline is the later of the normal submission deadline and 72 hours after review.

| Approved this month | Monthly medal | Earned hunt badges |
|---|---|---|
| 0 | None | None |
| 1–2 | None | Bronze |
| 3–6 | Bronze | Bronze |
| 7–9 | Silver | Silver |
| 10 | Gold | Gold |

Open [the draft chapters](preview/chapters.html) in a browser to see all twelve chapters with hunt descriptions. [The member preview](preview/index.html) shows fictional progress and locked months. [The badge gallery](preview/badges.html) compares the three tiers. Keep the preview folder beside web/ when viewing locally.

The monthly medal uses that month's first hunt illustration, even if the first hunt is still locked. It represents the number of approved hunts in the month. Each filled diamond on the parchment represents one approval. Earned badges upgrade together and unearned badges stay faded. [August shows seven silver badges and three unearned ones](preview/august.jpg). The three illustrations below show the same hunt at each tier.

<img src="web/badges/001-bronze.png" width="180" alt="Bronze wolf"> <img src="web/badges/001-silver.png" width="180" alt="Silver wolf"> <img src="web/badges/001-gold.png" width="180" alt="Gold wolf">

## Commands

Set [optional role pings](PI-SETUP.md#optional-monthly-role-pings) for monthly releases and reminders with `HUNT_PING_ROLE_ID` and `HUNT_PING_CHANNEL_ID`. These never grant review access. Use `python bot.py --check-access` on the Pi to check the logged-in application, server and channels without posting.

| Command | Who | What it does |
|---|---|---|
| `/journal [user] [year] [private]` | Everyone | Show your journal in #monthly-hunts. Use `private:True` to browse privately. |
| `/prologue [user] [private]` | Everyone | Show your First Hunter parchment in #monthly-hunts. Use `private:True` for a private copy. |
| `/challenges` | Everyone | Show the ten current challenges, IDs and your deadline. |
| `/validate challenge_id [evidence] [image]` | Everyone | Submit at least one kind of proof. |
| `/submissions [user]` | Everyone | See your own feedback. In #hunt-verification staff can share any hunter’s history with the team. |
| `/timezone name` | Everyone | Set an IANA timezone, e.g. America/Chicago. |
| `/sharing public` | Everyone | Opt in or out of public web journals. Default is off. |
| `/journalstats [year]` | Everyone | Show community totals and top hunts. Public only in #monthly-hunts, private elsewhere. |
| `/pending` | Staff | Browse pending submissions, oldest first. |
| `/verify user challenge_id` | Staff | Link to the team’s evidence post in #hunt-verification or open a private review elsewhere. |
| `/test start [month]` | Staff | Start a fresh private simulation on the 15th of a 2027 month. Defaults to January. |
| `/test validate challenge_id [evidence] [image]` | Staff | Submit practice evidence and review your own claim privately. |
| `/test pending` · `/test submissions` | Staff | Reopen a practice review or read the results. |
| `/test journal` · `/test end` | Staff | View your simulated progress or delete your test journal. |

### Who can see Discord replies

- **#monthly-hunts** shows your own journal and Prologue to the channel. Only you can change the displayed page. A shared chapter shows approved hunts and a count. Looking up another hunter here gives you a private copy. Sharing a Discord post leaves your website preference unchanged.
- **#hunt-verification** shares staff journal lookups, the pending queue, review links and submission histories with the team. Staff can refresh or page through shared lists. Use `/submissions user:@Hunter` for approvals, pending claims and feedback, or `/journal user:@Hunter` to view earned badges. A decision replaces the original proof with the hunter, reviewer, hunt and outcome. Keep the channel restricted to staff and the bot.
- **Elsewhere** journals and review tools reply privately. Evidence receipts, personal deadlines, badge downloads, settings and test sessions stay private in every channel.

**[Practise before launch](PI-SETUP.md#try-the-bot-before-january)** with `/test start`, then `/test validate challenge_id:1 evidence:Practice`. Press **Approve** and check `/test journal`. Practice reads the 2027 CSV into a separate temporary database per staff member, even before live sign-off. It skips channel posts, DMs and public exports. Starting again, ending the session, restarting the bot or leaving it idle for 30 minutes clears practice progress. Commands without the `/test` prefix always use the live journal.

Releases follow the server clock. Hunters should finish the activity in the challenge month. The proof deadline is the next local midnight after that month plus 12 hours by default. Staff verify completion dates from evidence. An unset timezone uses the server timezone. A timezone change affects open and past deadline calculations.

## The Prologue

![A fictional hunter's January to October 2026 record](preview/legacy.jpg)

One or more recorded hunts in January–October 2026 unlocks the **First Hunter** badge and Prologue button in Discord. This archive stays separate from annual scores and medals. A dash indicates a missing record. Open [the local website preview](preview/prologue.html) in a browser from a checkout or run `/test start`, then `/test journal` and select **Prologue**. Both examples use fictional totals.

Use the [workbook import instructions](PI-SETUP.md#import-the-first-hunters) to preview and apply verified totals. The spreadsheet's optional name column stays private. Hunters with public sharing enabled appear under their Discord display name in the **Hall of the First Hunters**. They can link directly to their Prologue. Use `/sharing public:False` to withdraw from future exports.

## Prepare a season

The 2027 draft and sample previews are public in this repository. The release schedule controls what appears in Discord and the live web export. For surprise challenges keep a separate working copy outside Git. The supplied `challenges-2027.csv` is a draft. Check availability, difficulty, proof rules and wording with your team. In a UTF-8 CSV editor keep months 1–12 and slots 1–10, one row per pair. Name, description and emoji must be nonempty single lines up to 50, 250 and 12 characters. The artwork stays with the slot. The displayed ID is a unique database ID across years.

```sh
python manage.py check challenges-2027.csv
# Only once the events team has approved the contents
python manage.py sign-off 2027 challenges-2027.csv
python manage.py status
```

First sign-off replaces the old unsigned placeholders, preserving IDs and existing member records. A slot with a recorded submission cannot be replaced. Re-run sign-off with an amended file for future slots only. Once a signed month opens its content is frozen. For 2028 supply a new bank and change the year argument. Keep the same database to preserve earlier years. The bot will start without a signed bank, but it will not release placeholders.

## Optional GitHub Pages companion

[The Haven website](https://tide44-cmd.github.io/HuntersJournal-Web/) publishes from the root of the [gh-pages branch](https://github.com/Tide44-cmd/HuntersJournal-Web/tree/gh-pages). Follow [Connect the Pi to GitHub Pages](PI-SETUP.md#connect-the-pi-to-github-pages) to link this bot. The cover remains visible until a signed journal or shared Prologue is available.

The public site serves static files. No connection to the Pi, open ports or browser credentials are needed. The bot writes `web/data.json` every five minutes when changed. Run `python manage.py export` for a local refresh. To test locally run `python -m http.server 8000 --bind 127.0.0.1 --directory web` and open [the local site](http://127.0.0.1:8000).

1. Run `python deploy/package.py` and extract HuntersJournal-Pages.zip, which includes an empty data.json for first launch, or use your local web export. Use a separate, dedicated Pages repository. Put only the **contents of web/** at its root, including badges and the icon licence. Initialise its default branch and select that branch and root in [Pages settings](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
2. For automatic refresh create a fine-grained personal access token restricted to that one site repository with Contents read/write. The default branch must allow this account to commit. Set `PAGES_REPO=owner/repository` and `PAGES_TOKEN` in the Pi's private .env. Restart the bot. The [GitHub contents API](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents) uploads only changed data.json. Leave both values blank for local-only mode.
3. Verify the site at https://OWNER.github.io/REPOSITORY/ after Pages builds. Users who opt in can copy a share link. The supplied link assumes the standard project Pages URL.

The snapshot includes released challenges, aggregate counts, and an opt-in hunter’s display name, random public key, approved hunt IDs and any 2026 monthly totals. **Opting out removes the profile from the next snapshot, but old Git commits, caches and copies can retain it.** All members can still view journals within Discord. Never put workbooks, the database, draft bank, .env, preview data or source directory in the Pages repo. Badge artwork is public even for future months.

The private database holds Discord IDs, submissions, evidence text, decisions, staff IDs, reasons and timestamps. Pending screenshots are stored locally for retries. On review the bot clears the image column and tries to remove the Discord attachment. Backups, Discord copies and SQLite free space may retain data. Restrict the database and backups to trusted staff.

## Development

Python 3.11+ with SQLite. Use `python -m venv .venv`, activate it and run `python -m pip install -r requirements.txt`. Copy .env.example to .env, configure the server and run `python bot.py`. The app targets one server per database. It uses guild commands and needs no privileged gateway intents.

```sh
python -m unittest discover -s tests -v
python preview.py
```

Tests use isolated databases with separate fixtures for fresh installs and legacy upgrades. The preview uses fictional members and the draft CSV. See [Pi setup](PI-SETUP.md) for smoke testing, service logs and backups.
