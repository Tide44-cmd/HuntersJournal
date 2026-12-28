# Raspberry Pi Zero 2 W setup

Use your normal Pi account. These instructions assume an existing Raspberry Pi OS installation with SSH and Python 3.11 or newer. No change to other bots or their services is needed.

## 1. Discord

In the [Discord Developer Portal](https://discord.com/developers/applications) create or reuse the Journal application. The [avatar and profile text](PROFILE.md) are ready. Install it on your server with Guild Install and the bot and applications.commands scopes. Leave the Interactions Endpoint URL empty. No privileged gateway intents or Administrator permission are needed.

- Give the bot View Channel, Send Messages, Embed Links, Attach Files and Read Message History in #monthly-hunts and #hunt-verification.
- Hide #hunt-verification from @everyone and allow only the bot and trusted staff. Check other role overrides.
- Deny the bot Send Messages in Announcements. The bot only sends scheduled posts to the channel selected by ANNOUNCE_CHANNEL_ID. Use the #monthly-hunts ID here. The name of the setting does not refer to the Announcements channel.
- Enable Developer Mode under Advanced in Discord, then right-click your server and copy the server ID. Copy the two channel IDs and the Moderator and Admin role IDs.
- Stop any older instance of the Journal before starting the new one.

## 2. Clone on your Pi

From your computer run `ssh yourname@raspberrypi.local`. Use your own Pi username and address. On the Pi run

```bash
cd ~
sudo apt update
sudo apt install -y git python3 python3-pip python3-venv sqlite3
git clone --depth 1 https://github.com/Tide44-cmd/HuntersJournal.git
cd ~/HuntersJournal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Use a separate environment for this bot. If a dependency needs compilation on 32-bit Pi OS, install `sudo apt install build-essential python3-dev libjpeg-dev zlib1g-dev` and retry. If the folder already contains a clone, use the update steps below.

## 3. Set local configuration

```bash
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

Set DISCORD_TOKEN and GUILD_ID. Set ANNOUNCE_CHANNEL_ID to #monthly-hunts and REVIEW_CHANNEL_ID to #hunt-verification. Use plain numeric IDs. Put the Moderator and Admin role IDs in STAFF_ROLE_IDS separated by a comma. Members with Manage Server can also review. Leave PING_ROLE_ID blank for silent reviews or set it to one mentionable staff role. Leave PAGES_REPO and PAGES_TOKEN blank unless setting up the [optional website](README.md).

Defaults are Europe/London time, a 12-hour proof grace period and a reminder 48 hours before month end. Save with Ctrl+O, Enter, Ctrl+X. Keep .env and the database on the Pi. Never commit them.

## 4. Check the challenge bank and test

```bash
python manage.py check challenges-2027.csv
python -m unittest discover -s tests -v
python benchmark.py
```

The benchmark measures renders using example progress. It excludes Discord upload time. The bot creates a fresh database if none exists. To migrate an existing installation, restore your private SQLite backup to ~/HuntersJournal/hunters_haven.db before signing off or starting the bot.

After staff approve the challenges, run

```bash
python manage.py sign-off 2027 challenges-2027.csv
python bot.py
```

The bot catches up missed posts for the current signed month on startup. Future months stay sealed. Check /journal and /challenges in #monthly-hunts. When a month is live submit with /validate and check the private channel and /pending from a different staff account. Press Ctrl+C to stop the test.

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
python -m pip install -r requirements.txt
sudo systemctl restart discordhuntersjournal
sudo systemctl status discordhuntersjournal --no-pager
```

Keep a private backup off the device too. Pulling code does not sign off a new bank. Re-run sign-off only for approved changes to future hunts. Released challenges remain frozen.
