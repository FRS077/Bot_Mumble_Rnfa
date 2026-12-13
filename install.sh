#!/bin/bash
# =============================================================================
#  BOT-RNFA v1.0.0 - Auteur : FRS077 Romuald - 12/12/2026
#  RNFA - https://rnfa.fr - fra485@orange.fr - https://github.com/FRS077
#  Copyright (c) 2026 FRS077 Romuald - Licence MIT
# =============================================================================
# Installation automatique de BOT-RNFA (Debian 13)
# Usage : sudo ./install.sh
set -e

DIR=/opt/mumble_talk_logger
SRC="$(cd "$(dirname "$0")" && pwd)"
SVC_USER=mumble-server

if [ "$(id -u)" -ne 0 ]; then
    echo "Lancer avec sudo : sudo ./install.sh"; exit 1
fi
if ! id "$SVC_USER" >/dev/null 2>&1; then
    echo "L'utilisateur $SVC_USER n'existe pas. Le serveur Mumble est-il installé ?"; exit 1
fi

echo "==> 1/6 Paquets système"
apt-get install -y python3-venv libopus0 openssl >/dev/null

echo "==> 2/6 Copie du script dans $DIR"
mkdir -p "$DIR"
if [ "$SRC" != "$DIR" ]; then
    cp "$SRC/mumble_talk_logger.py" "$DIR/"
fi

echo "==> 3/6 Environnement Python"
[ -d "$DIR/venv" ] || python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install -q --no-deps pymumble
"$DIR/venv/bin/pip" install -q opuslib protobuf 2>/dev/null || true

echo "==> 4/6 Certificat du bot"
if [ -f "$DIR/botmumble.crt" ] && [ -f "$DIR/botmumble.key" ]; then
    echo "    Certificat existant conservé."
else
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
        -subj "/CN=BotMumble" -keyout "$DIR/botmumble.key" -out "$DIR/botmumble.crt" 2>/dev/null
    echo "    Certificat créé (valable 10 ans)."
fi

echo "==> 5/6 Mot de passe Mumble"
if [ -f "$DIR/env" ]; then
    echo "    Fichier env existant conservé."
else
    read -r -s -p "    Mot de passe du serveur Mumble (vide si aucun) : " PW; echo
    printf 'MUMBLE_PASSWORD=%s\n' "$PW" > "$DIR/env"
fi

chown "$SVC_USER:$SVC_USER" "$DIR/botmumble.crt" "$DIR/botmumble.key" "$DIR/env"
chmod 600 "$DIR/botmumble.key" "$DIR/env"
chmod -R o+rX "$DIR/venv" "$DIR/mumble_talk_logger.py"
mkdir -p /var/log/mumble-server
chown "$SVC_USER:$SVC_USER" /var/log/mumble-server 2>/dev/null || true

echo "==> 6/6 Service systemd bot-rnfa"
cp "$SRC/bot-rnfa.service" /etc/systemd/system/bot-rnfa.service
systemctl daemon-reload
systemctl enable bot-rnfa >/dev/null 2>&1
systemctl restart bot-rnfa
sleep 3

echo
systemctl --no-pager --lines=0 status bot-rnfa || true
echo
echo "Dernières lignes du log :"
tail -n 10 /var/log/mumble-server/mumble_talk.log 2>/dev/null || echo "(pas encore de log)"
echo
echo "Installation terminée. Suivre le log : tail -f /var/log/mumble-server/mumble_talk.log"
