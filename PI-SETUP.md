# Raspberry Pi Zero 2 W setup

Use your normal Pi account. These instructions assume an existing Raspberry Pi OS installation with SSH and Python 3.11 or newer. No change to other bots or their services is needed.

## 1. Discord

In the [Discord Developer Portal](https://discord.com/developers/applications) create or reuse the Journal application. The [avatar and profile text](PROFILE.md) are ready. Install it on your server with Guild Install and the bot and applications.commands scopes. Leave the Interactions Endpoint URL empty. No privileged gateway intents or Administrator permission are needed.

- Give the bot View Channel, Send Messages, Embed Links, Attach Files and Read Message History in #monthly-hunts and #hunt-verification.
- Hide #hunt-verification from @everyone and allow only the bot and trusted staff. Check other role overrides.
- Deny the bot Send Messages in Announcements. Use #monthly-hunts for ANNOUNCE_CHANNEL_ID. Optionally give the bot View Channel and Send Messages in a dedicated hunt notification channel.
- Enable Developer Mode under Advanced in Discord, then right-click your server and copy the server ID. Copy the two channel IDs and the Moderator and Admin role IDs.
- Stop any older instance of the Journal before starting the new one.

## 2. Clone on your Pi

From your computer run `ssh yourname@raspberrypi.local`. Use your own Pi username and address. On the Pi run

```bash
cd ~
pwd
sudo apt update
sudo apt install -y git python3 python3-pip python3-venv sqlite3
git clone --depth 1 https://github.com/Tide44-cmd/HuntersJournal.git "$HOME/HuntersJournal"
cd ~/HuntersJournal
pwd
ls -a
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --only-binary=pillow -r requirements.txt
python -m pip check
```

The first `pwd` prints your home directory. The second should print that path followed by `/HuntersJournal`. You should see `bot.py`, `practice.py` and `requirements.txt` there. The final argument to `git clone` fixes the destination even if you start inside another bot's folder. [Git's depth option](https://git-scm.com/docs/git-clone) limits the history to one commit. You get all current files and can still pull updates. If you already cloned the repository, skip cloning and use step 7 for updates.

Use a separate environment for this bot. The [pip binary option](https://pip.pypa.io/en/stable/cli/pip_install/#cmdoption-only-binary) asks for a prebuilt Pillow package so the Pi can skip compiling the image library. If you see a Pillow name mismatch or a missing JPEG error followed by `No module named 'discord'`, run the three pip commands above again with the updated requirements. A failed install can leave discord.py uninstalled. Keep your existing .env.

Only if pip reports no matching Pillow wheel after the upgrade, install the [build dependencies](https://pillow.readthedocs.io/en/stable/installation/building-from-source.html) including FreeType for the journal fonts. This slower fallback lets the Pi build Pillow locally.

```bash
sudo apt update
sudo apt install -y build-essential python3-dev libjpeg-dev zlib1g-dev libfreetype6-dev
MAX_CONCURRENCY=1 python -m pip install --no-cache-dir -r requirements.txt
python -m pip check
```

## 3. Set local configuration

```bash
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

Set DISCORD_TOKEN and GUILD_ID. Set ANNOUNCE_CHANNEL_ID to #monthly-hunts and REVIEW_CHANNEL_ID to #hunt-verification. Use plain numeric IDs. Put the Moderator and Admin role IDs in STAFF_ROLE_IDS separated by a comma. Members with Manage Server can also review. Leave PING_ROLE_ID blank for silent reviews or set it to one mentionable staff role. Leave PAGES_REPO and PAGES_TOKEN blank unless setting up the [optional website](README.md).

Defaults are Europe/London time, a 12-hour proof grace period and a reminder 48 hours before month end. Save with Ctrl+O, Enter, Ctrl+X. Keep .env and the database on the Pi. Never commit them.

### Optional monthly role pings

For A Hunter's Haven, set `ANNOUNCE_CHANNEL_ID=1587255879798104296` in .env, then run `python manage.py haven-pings`. This sets `HUNT_PING_ROLE_ID=1466157287197507696` and `HUNT_PING_CHANNEL_ID=1587255879798104296`. The full monthly post and mention appear together in #monthly-hunts. The default schedule opens each signed month at midnight Europe/London and reminds members 48 hours before the next month begins. No ping goes to Announcements. Run `python bot.py --check-access` to confirm the permission check before restarting.

Add these two lines to your existing .env with `nano .env`. Fill in both numeric IDs when ready. Leaving both blank keeps member pings off.

```dotenv
HUNT_PING_ROLE_ID=
HUNT_PING_CHANNEL_ID=
```

Use a separate member role. Keep it out of STAFF_ROLE_IDS and PING_ROLE_ID, which are for reviewers. Give members access to the new channel and #monthly-hunts. [Discord requires](https://docs.discord.com/developers/resources/message) a mentionable role or permission for the bot to mention all roles in that channel. If needed, scope that permission to the bot in the new channel alone.

When a month opens or its deadline reminder goes out, #monthly-hunts gets the full post. The notification channel gets a role mention and a link. If the two channel IDs match, the bot mentions the role on the full post once. Test sessions never send notifications. Failed optional pings are logged and the full post is never repeated for them.

## 4. Check the challenge bank and test

```bash
python bot.py --check-access
python manage.py check challenges-2027.csv
python -m unittest discover -s tests -v
python benchmark.py
```

The access check logs in, reads the server, slash commands and configured channels, checks the configured hunt role and channel permissions, then exits. It never posts, syncs commands or starts the scheduler. This checks permissions without testing delivery.

### If Discord reports 403 Missing Access (50001) during command sync

1. Compare the application ID from the check with the Journal app under General Information in the [Developer Portal](https://discord.com/developers/applications). If it belongs to another bot, correct DISCORD_TOKEN privately on the Pi.
2. In Discord, enable Developer Mode under User Settings → Advanced. Right-click the **server icon**, choose **Copy Server ID**, and compare it with GUILD_ID in `nano .env`. The channel IDs and role IDs are separate. Each accessible channel should report that same server ID.
3. Check the app's Installation page. Enable Guild Install and select the bot and applications.commands scopes for Guild Install. Save and use the application's install link to **Add to Server** for the intended server. An installation on a personal account alone is insufficient. [Discord installation guide](https://docs.discord.com/developers/quick-start/getting-started) · [Command authorization](https://docs.discord.com/developers/interactions/application-commands)
4. Run `python bot.py --check-access` again. If a channel fails, check its ID and the bot's View Channel permission. When the checks pass, run `python bot.py` to register commands.

The benchmark measures renders using example progress. It excludes Discord upload time. The bot creates a fresh database if none exists. To migrate an existing installation, restore your private SQLite backup to ~/HuntersJournal/hunters_haven.db before signing off or starting the bot.

### Try the bot before January

Run `python bot.py` and keep the SSH window open. If the service is already running, use that instance instead. You can practise before signing off the year. Keep the Pi clock at its real time.

1. In Discord, use a Moderator, Admin or Manage Server account. Run `/test start` in #monthly-hunts. This opens a private journal set to 15 January 2027. You can choose another month from the optional month menu.
2. For January, run `/test validate challenge_id:1 evidence:Practice`. For other months, choose an ID from the list. You can also attach a sample screenshot.
3. Press **Approve** on the private review. Open `/test journal` to see your earned badge and use **Overview** to check monthly progress. Try approving the first three hunts for a bronze medal. Select **Prologue** to preview the fictional 2026 record and **First Hunter badge** to download the stag.
4. Submit another hunt. Reopen it with `/test pending`, choose **More proof** or **Reject**, and give a reason. Check `/test submissions`, then try the same ID again with new evidence.
5. Run `/test end` to discard the temporary journal. Starting another test also resets your progress. Sessions expire after 30 minutes of inactivity or a bot restart. If the buttons time out first, reopen the view with `/test pending` or `/test journal`.

**Use the /test prefix throughout.** Ordinary commands always reach the live journal. Practice runs privately per staff member. It skips staff channel posts, pings, DMs and website updates. Use sample evidence because replies and uploads still pass through Discord. Ending a session deletes the bot's temporary database. Earlier replies may still be visible to you.

### Prepare the live season

Press Ctrl+C to stop a foreground bot. After staff approve the challenges, run

```bash
python manage.py sign-off 2027 challenges-2027.csv
python bot.py
```

The bot catches up missed posts for the current signed month on startup. Future months stay sealed. Check /journal and /challenges in #monthly-hunts. Live submissions require a different reviewer. Press Ctrl+C to stop a foreground bot before installing the service.

### Annual sign-off reminders

The bot posts in the private #hunt-verification channel without pinging any roles. On 18 December at 09:00 in the configured timezone it reminds staff if the next year is unsigned. If the current year is unsigned at startup or rolls over without sign-off, it warns staff that releases are on hold. It catches up after downtime and remembers each notice once per season across restarts.

For example, to prepare 2028 with the service running, put the new CSV in the bot folder and run

```bash
cd ~/HuntersJournal
source .venv/bin/activate
python manage.py status
python manage.py check challenges-2028.csv
```

`check` only validates the file. If 2028 is missing from the signed years and staff approve the list, run

```bash
python manage.py sign-off 2028 challenges-2028.csv
python manage.py status
```

Confirm 2028 appears in the signed years. If January has already started, sign-off can trigger the current month's public release and role ping within 30 seconds. Leave the service running.

## 5. Enable automatic startup

```bash
bash deploy/install-service.sh
```

Run this as your usual Pi user. The installer uses sudo to install discordhuntersjournal.service and start it. It uses the current account and the checkout's own .venv. If you previously installed the alternate user service and want to switch, run `systemctl --user disable --now hunters-journal.service` first. Only run one instance.

## 6. Check and edit

```bash
cd ~/HuntersJournal
source .venv/bin/activate
sudo systemctl status discordhuntersjournal --no-pager
sudo journalctl -u discordhuntersjournal -n 50 -f
```

Ctrl+C exits the log viewer. To edit configuration use `nano .env` and then `sudo systemctl restart discordhuntersjournal`. Use `sudo systemctl stop discordhuntersjournal` to stop it.

## 7. Back up and update

```bash
cd ~/HuntersJournal
source .venv/bin/activate
umask 077
mkdir -p ~/journal-backups
sqlite3 hunters_haven.db ".backup '$HOME/journal-backups/journal-$(date +%Y%m%d-%H%M%S).db'"
git pull --ff-only origin master
python -m pip install --only-binary=pillow -r requirements.txt
python -m pip check
sudo systemctl restart discordhuntersjournal
sudo systemctl status discordhuntersjournal --no-pager
```

Keep a private backup off the device too. Pulling code does not sign off a new bank. Re-run sign-off only for approved changes to future hunts. Released challenges remain frozen.

## Connect the Pi to GitHub Pages

The [Haven website](https://tide44-cmd.github.io/HuntersJournal-Web/) uses the separate HuntersJournal-Web repository. In its [Pages settings](https://github.com/Tide44-cmd/HuntersJournal-Web/settings/pages), the source should be **Deploy from a branch**, branch **gh-pages**, folder **/ (root)**. Keep gh-pages as the default branch too. The bot updates data.json on the default branch.

1. Open [GitHub's fine-grained token form](https://github.com/settings/personal-access-tokens/new). Name the token `HuntersJournal Pi`, choose your account as resource owner and pick an expiry date.
2. Under **Only select repositories**, select **HuntersJournal-Web** alone. Set **Repository permissions → Contents → Read and write**. Leave other permissions at their defaults. Generate the token and copy it privately. [GitHub token instructions](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) and [Contents permissions](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents)
3. SSH to the Pi and open the existing configuration.

```bash
ssh yourname@raspberrypi.local
cd ~/HuntersJournal
source .venv/bin/activate
git pull --ff-only origin master
python -m pip install --only-binary=pillow -r requirements.txt
chmod 600 .env
nano .env
```

4. Edit the existing lines below. Replace the placeholder with the token and leave DISCORD_TOKEN intact. Save with Ctrl+O, Enter and Ctrl+X. Keep the token off GitHub and out of chat.

```dotenv
PAGES_REPO=Tide44-cmd/HuntersJournal-Web
PAGES_TOKEN=replace_with_your_fine_grained_token
```

5. Run `python manage.py status` and `python manage.py publish`. Publishing syncs the public snapshot immediately. It includes opted-in names, earned badges and Prologue totals. No change means no commit and does not prove write access. Check [site deployments](https://github.com/Tide44-cmd/HuntersJournal-Web/actions) after a real change. `python manage.py export` only writes a local copy.
6. Run `python bot.py --check-access`. If the server and role are readable but both channels return 50001, verify each channel ID directly in that server. Check channel and category permission overrides. Give the Journal bot View Channel, Send Messages, Embed Links, Attach Files and Read Message History in both. Keep @everyone denied View Channel in the verification channel. If you change ANNOUNCE_CHANNEL_ID, update HUNT_PING_CHANNEL_ID to match.
7. Restart the existing service with `sudo systemctl restart discordhuntersjournal` or start a single foreground bot with `python bot.py`. Check the logs with `sudo journalctl -u discordhuntersjournal -n 40 --no-pager`. The bot checks every five minutes. Refresh the site after GitHub finishes deploying.

An empty feed displays a cover. When staff approve the 2027 bank, run `python manage.py sign-off 2027 challenges-2027.csv` once. Future months remain sealed until their release dates. Practice sessions stay private. Once public sharing is wanted, each hunter can use `/sharing public:True`. Withdrawing public sharing removes that hunter from later snapshots. Earlier commits can remain accessible.

## Import the First Hunters

Fill a private copy of the supplied First Hunters workbook. In Discord, enable Developer Mode and right-click each member to copy their **User ID**. Paste it as text into column A, keeping every digit. Column B is an optional private reminder. Fill C–L with whole hunt counts from January through October 2026. Use 0 for a confirmed zero. A blank leaves any saved count untouched. M–O calculate the workbook totals, active months and months entered. Use one row per person. A positive total unlocks the Prologue.

Keep the original worksheet name and headings. Save as an Excel .xlsx file. From your computer in the folder containing the completed workbook, replace the SSH username and host as needed.

```bash
scp First-Hunters-2026.xlsx yourname@raspberrypi.local:~/First-Hunters-2026.xlsx
```

On the Pi, use your private home directory for the workbook. Check the proposed changes before applying.

```bash
cd ~/HuntersJournal
source .venv/bin/activate
chmod 600 ~/First-Hunters-2026.xlsx
python manage.py prologue ~/First-Hunters-2026.xlsx
```

After checking the preview and backing up your database as in step 7, save the changes.

```bash
python manage.py prologue ~/First-Hunters-2026.xlsx --apply
```

The importer validates the whole workbook first. It rejects duplicate or numeric IDs, formulas in counts and out-of-range totals. A correction replaces the selected month's count, and repeating a file never adds its totals twice. Omitted people keep their records. If a record is assigned to the wrong ID, enter explicit zeros for that ID and the correct totals for the intended ID. Reopen `/journal` or `/prologue` in Discord. No restart is needed. Public sharing includes the archive on the next export, including for members who previously opted in. Keep the workbook off GitHub.
