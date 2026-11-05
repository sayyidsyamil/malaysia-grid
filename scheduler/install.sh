#!/bin/zsh
# Check daily at 09:00 and at login. run.py --if-due only does work when a new month is complete.
set -eu
DIR=${0:A:h:h}
LABEL=local.malaysia-grid
PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
case $DIR in
  $HOME/Documents*|$HOME/Desktop*|$HOME/Downloads*)
    echo "macOS blocks background jobs from reading $DIR. Move the folder (for example to ~/Developer) and run this again."
    exit 1;;
esac
if [[ ! -x $DIR/.venv/bin/python ]]; then
  echo "Set up first: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
  exit 1
fi
mkdir -p $HOME/Library/LaunchAgents $HOME/Library/Logs
sed -e "s|__DIR__|$DIR|g" -e "s|__HOME__|$HOME|g" $DIR/scheduler/malaysia-grid.plist > $PLIST
launchctl bootout gui/$(id -u)/$LABEL 2>/dev/null || true
launchctl bootstrap gui/$(id -u) $PLIST
echo "Installed $LABEL. Log: ~/Library/Logs/malaysia-grid.log"
