#!/bin/bash
# Dambro mailsync: set up on a Mac and copy the whole history of the mailbox's lead email into the master, once.
# Afterwards the mailbox is handed back to Claude: the person's usual reply review reads only new mail, in the chat.
# Run it from Terminal:  bash <the shared folder>/tools/setup-mailsync-mac.command
# It can be run again safely: it reinstalls the tool, keeps the config and the sign-in, and updates the master.
# Nothing is ever sent, moved or deleted in Outlook: mailsync only reads mail (Mail.Read) and writes the master.

SINCE="2026-03-01"          # the first pass reads lead mail from this date (the earliest outreach is 13/03/2026)

say()  { printf "\n\033[1m%s\033[0m\n" "$*"; }
stop() { printf "\n\033[31m%s\033[0m\n" "$*"; exit 1; }

say "Dambro mailsync setup"

# 1. Python: macOS ships it with Apple's developer tools
if [ "$(uname)" = "Darwin" ] && ! xcode-select -p >/dev/null 2>&1; then
  say "Step 1 of 5: Apple's developer tools (they include Python) are not installed yet."
  echo "A window will open: click Install and accept. It takes 5 to 15 minutes."
  echo "When it says the software was installed, run this same command again."
  xcode-select --install >/dev/null 2>&1
  exit 0
fi
command -v python3 >/dev/null 2>&1 || stop "python3 is missing. Install Apple's developer tools (xcode-select --install) and run this again."
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || stop "Python 3.9 or later is needed (python3 --version shows $(python3 --version 2>&1))."
say "Step 1 of 5: Python $(python3 -c 'import platform; print(platform.python_version())') is ready."

# 2. The shared folder and the master
MASTER="$(ls -d "$HOME"/Library/CloudStorage/OneDrive-*/*/db/Dambro_Master_Database.xlsx 2>/dev/null | head -1)"
[ -n "$MASTER" ] || stop "The master database was not found in OneDrive (…/db/Dambro_Master_Database.xlsx). Open OneDrive, make sure the shared Dambro folder is synced, and run this again."
SHARED="$(dirname "$(dirname "$MASTER")")"
[ -f "$SHARED/tools/mailsync.zip" ] || stop "mailsync.zip is missing from $SHARED/tools."
[ -f "$SHARED/tools/mailsync-app.json" ] || stop "mailsync-app.json (the app's IDs) is missing from $SHARED/tools."
say "Step 2 of 5: shared folder found: $SHARED"

# 3. Install the tool and its libraries
rm -rf "$HOME/dambro-mailsync" && mkdir -p "$HOME/dambro-mailsync" || stop "Could not create ~/dambro-mailsync."
unzip -q "$SHARED/tools/mailsync.zip" -d "$HOME/dambro-mailsync" || stop "Could not unzip mailsync.zip (is OneDrive still downloading it?)."
TOOL="$HOME/dambro-mailsync/mailsync-tool"
cd "$TOOL" || stop "The tool folder is missing after unzipping."
python3 -m pip install --user --quiet --disable-pip-version-check -r requirements.txt 2>&1 | grep -v -i "warning" || true
python3 -c 'import openpyxl, msal, requests' 2>/dev/null || stop "The libraries did not install. Check the internet connection and run this again."
say "Step 3 of 5: mailsync installed in ~/dambro-mailsync."

# 4. Configuration: the app's IDs from the shared folder, the master, and the person's name in the master
mkdir -p "$HOME/.dambro" && chmod 700 "$HOME/.dambro"
CONFIG="$HOME/.dambro/config.json"
if [ -f "$CONFIG" ]; then
  say "Step 4 of 5: configuration already present (~/.dambro/config.json), kept."
else
  OWNERS="$(python3 masterdb.py check "$MASTER" 2>/dev/null | python3 -c 'import json,sys; print(", ".join(json.load(sys.stdin)["info"]["owners"]))' 2>/dev/null)"
  echo
  read -r -p "Your name as it appears in the master's Owner column (${OWNERS:-Vittorio, Enrico, Giovanni}): " OWNER
  [ -n "$OWNER" ] || stop "A name is needed."
  python3 - "$SHARED/tools/mailsync-app.json" "$MASTER" "$OWNER" "$CONFIG" <<'PY' || stop "Could not write the configuration."
import json, sys
app, master, owner, path = sys.argv[1:]
ids = json.load(open(app))
json.dump({"client_id": ids["client_id"], "tenant_id": ids["tenant_id"], "master": master, "owner": owner},
          open(path, "w"), indent=1)
PY
  chmod 600 "$CONFIG"
  say "Step 4 of 5: configuration written for $OWNER."
fi

# 5. Sign in (once) and run the first full pass
say "Step 5 of 5: sign in to your Dambro mailbox."
echo "A link and a code will appear below: open the link, enter the code, sign in with your Dambro account and approve read-only access to mail."
python3 -m mailsync login || stop "Sign-in did not complete. Run this again to retry."

say "Ready to copy your lead email into the master (read only; nothing in Outlook is changed)."
echo "Close the master database in Excel on every computer and wait for OneDrive to finish syncing."
read -r -p "Press Enter when the master is closed... " _
python3 -m mailsync run --since "$SINCE" --hand-to-claude
STATUS=$?
if [ $STATUS -eq 0 ]; then
  say "Done. Your email history is in the master. From now on, ask Claude as usual to go through your emails: it reads only the new ones."
  echo "Tell Vittorio it has run: he checks the master."
else
  stop "mailsync stopped without saving (see the message above). Nothing was written to the master. Send Vittorio the output above."
fi
