#!/bin/sh
# Legt .env mit zufälligen Geheimnissen an. Eine vorhandene Datei bleibt unverändert.
set -eu
cd "$(dirname "$0")"
[ -e .env ] && { echo ".env gibt es schon, nichts geändert."; exit 0; }
umask 077
rnd() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }
cat > .env <<EOF
DB_PASSWORD=$(rnd 24)
SECRET_KEY=$(rnd 32)
SETUP_CODE=$(rnd 12)
APP_PORT=8080
EOF
echo ".env angelegt. Den Code für die Einrichtung zeigt: grep SETUP_CODE .env"
