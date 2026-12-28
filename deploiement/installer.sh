#!/usr/bin/env bash
# À lancer une seule fois sur le VPS, en root : ensuite, chaque push sur main se déploie tout seul (voir tirer.sh).
set -euo pipefail
for x in git curl docker flock; do command -v "$x" > /dev/null || { echo "Il manque « $x »."; exit 1; }; done
install -m 755 "$(dirname "$0")/tirer.sh" /usr/local/bin/awaike-deploiement
cat > /etc/systemd/system/awaike-deploiement.service <<'U'
[Unit]
Description=Déploie Awaike depuis git
After=docker.service network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/awaike-deploiement
TimeoutStartSec=1800
Nice=10
U
cat > /etc/systemd/system/awaike-deploiement.timer <<'U'
[Unit]
Description=Lit chaque minute les demandes de déploiement d'Awaike

[Timer]
OnBootSec=2min
OnUnitInactiveSec=1min

[Install]
WantedBy=timers.target
U
systemctl daemon-reload
systemctl enable --now awaike-deploiement.timer
echo "Installé. Journal : journalctl -u awaike-deploiement"
