#!/usr/bin/env bash
# Only use the private session provided by run-ui-tests.sh.
set -euo pipefail
test -n "${PRODUCTIME_UI_STATUS_FILE:-}" && test -n "${DBUS_SESSION_BUS_ADDRESS:-}" || {
    echo "Run with scripts/run-ui-tests.sh -- scripts/test-package.sh PACKAGE" >&2
    exit 1
}
archive="${1:?Pass the built .tar.gz file}"
root="$(mktemp -d)"
trap 'rm -rf -- "$root"' EXIT
export HOME="$root/home" XDG_CONFIG_HOME="$root/config" XDG_CACHE_HOME="$root/cache"
export XDG_DATA_HOME="$root/share" XDG_STATE_HOME="$root/state"
export GSETTINGS_BACKEND=memory
mkdir -p "$HOME" "$root/src"
tar -xzf "$archive" -C "$root/src" --strip-components=1
cd "$root/src"
test ! -d docs
desktop="$XDG_DATA_HOME/applications/org.productime.Productime.desktop"
db="$XDG_DATA_HOME/productime/productime.db"
scripts/install-local.sh
desktop-file-validate "$desktop"
for size in 64 128 256 512; do
    test -s "$XDG_DATA_HOME/icons/hicolor/${size}x${size}/apps/org.productime.Productime.png"
done
launch_and_quit() {
    gio launch "$desktop"
    gdbus wait --session --timeout 15 org.productime.Productime
    sleep 3
    test -s "$db"
    gapplication action org.productime.Productime quit
    for _ in {1..50}; do
        if ! gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
            --method org.freedesktop.DBus.NameHasOwner org.productime.Productime | grep -q true; then
            return 0
        fi
        sleep 0.1
    done
    return 1
}
launch_and_quit
python3 - "$db" <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as con:
    con.execute("INSERT OR REPLACE INTO app_preferences VALUES ('lightweight_mode', '1')")
PY
scripts/install-local.sh
test -x "$HOME/.local/bin/productime"
launch_and_quit
scripts/install-local.sh --uninstall
test ! -e "$desktop"
test ! -e "$HOME/.local/bin/productime"
python3 - "$db" <<'PY'
import sqlite3
import sys

with sqlite3.connect(sys.argv[1]) as con:
    assert con.execute("SELECT value FROM app_preferences WHERE key='lightweight_mode'").fetchone() == ("1",)
PY
echo "Installed, launched, updated and uninstalled. User data survived."
