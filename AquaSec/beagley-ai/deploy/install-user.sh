#!/bin/sh
# Installs a user service only. Do not start automatically or change permissions.
set -eu
test "$(id -u)" -ne 0 || { echo "Use the unprivileged board account" >&2; exit 1; }
test "$#" = 1 || { echo "usage: sh beagley-ai/deploy/install-user.sh /dev/spidevN.M" >&2; exit 2; }
grep -aiq 'BeagleY-AI' /proc/device-tree/model || exit 1
printf '%s\n' "$1" | grep -Eq '^/dev/spidev[0-9]+\.[0-9]+$' || exit 1
test -c "$1" && test -r "$1" && test -w "$1" || { echo "Check SPI node and group access" >&2; exit 1; }
cd "$HOME/AquaSec"
test -f aquasec/beagley.py
/usr/bin/python3 -c 'import sys; assert sys.version_info >= (3, 10)'
if systemctl --user is-active --quiet aquasec-board.service; then
    echo 'Stop the existing bench service before installation' >&2
    exit 1
fi
make -C beagley-ai test
umask 077
mkdir -p "$HOME/.config/aquasec" "$HOME/.config/systemd/user"
envfile="$HOME/.config/aquasec/board.env"
unit="$HOME/.config/systemd/user/aquasec-board.service"
if test -e "$envfile" || test -e "$unit"; then
    echo 'Existing installation found. Preserve it and review changes manually.' >&2
    exit 1
fi
printf 'AQUASEC_SPI=%s\n' "$1" > "$envfile"
install -m 0644 beagley-ai/deploy/aquasec-board.service "$unit"
systemctl --user daemon-reload
echo "Installed. Inspect wiring before starting aquasec-board.service."
