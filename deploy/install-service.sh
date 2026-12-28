#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $EUID == 0 || ! -x .venv/bin/python || ! -f .env ]]; then
    echo "Run as your normal Pi user after creating .venv and .env." >&2
    exit 1
fi
if [[ ! "$PWD" =~ ^/[a-zA-Z0-9_./-]+$ ]]; then
    echo "Use a simple project path such as ~/HuntersJournal." >&2
    exit 1
fi
if systemctl --user is-active --quiet hunters-journal.service || systemctl --user is-enabled --quiet hunters-journal.service; then
    echo "The user service already exists. Stop and disable it before switching to the system service." >&2
    exit 1
fi
unit=discordhuntersjournal.service
sed -e "s|@USER@|$(id -un)|g" -e "s|@PROJECT@|$PWD|g" "deploy/$unit" |
    sudo tee "/etc/systemd/system/$unit" >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now "$unit"
sudo systemctl status "$unit" --no-pager
