#!/usr/bin/env bash
# Attend que le site réponde avec cette version. Certaines machines de GitHub ne joignent pas le VPS : on le signale sans conclure.
set -uo pipefail
site=${SITE:?} version=${GITHUB_SHA:?} joint=non
for _ in $(seq 1 "${ESSAIS:-100}"); do
  if sante=$(curl -fsS --max-time 10 "$site/sante" 2> /dev/null); then
    joint=oui
    case "$sante" in *"$version"*) echo "En service : ${version:0:7}."; exit 0 ;; esac
  fi
  sleep "${PAUSE:-10}"
done
[ "$joint" = oui ] || { echo "::warning::Le VPS n'est pas joignable depuis cette machine : déploiement demandé, résultat inconnu."; exit 0; }
echo "::error::Le site répond, mais pas avec cette version. Sur le VPS : journalctl -u awaike-deploiement"
exit 1
