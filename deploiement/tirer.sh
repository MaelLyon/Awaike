#!/usr/bin/env bash
# Déploie Awaike depuis git, sur le VPS : un timer systemd lance ceci chaque minute (deploiement/installer.sh).
# Personne ne se connecte au VPS : il lit la branche « deploy » du dépôt public, où GitHub dépose une demande une fois
# les tests passés (.github/workflows/deployer.yml) : un commit dont le parent est la version à déployer.
# L'image est construite à part ; le compose du VPS, ses réglages et le volume de données ne sont jamais modifiés.
# Si la nouvelle version ne répond pas, l'ancienne image est remise. Journal : journalctl -u awaike-deploiement
set -euo pipefail

CONTENEUR=${CONTENEUR:-awaike-awaike-1}
DEPOT=${DEPOT:-https://github.com/MaelLyon/Awaike.git}
ETAT=${ETAT:-/var/lib/awaike-deploiement}
MOI=${MOI:-/usr/local/bin/awaike-deploiement}
PAUSE=${PAUSE:-5}
GIT=$ETAT/depot.git

mkdir -p "$ETAT"
exec 9> "$ETAT/verrou"
flock -n 9 || exit 0

[ -d "$GIT" ] || git init -q --bare "$GIT"
# Aucune demande encore, ou GitHub injoignable un instant : la minute suivante fera l'affaire.
git -C "$GIT" fetch -q --depth 2 "$DEPOT" +refs/heads/deploy:refs/heads/deploy 2> /dev/null || exit 0
demande=$(git -C "$GIT" rev-parse refs/heads/deploy)
[ "$demande" != "$(cat "$ETAT/derniere" 2> /dev/null || true)" ] || exit 0
# Un seul processeur : si AI Arena construit ses images, on laisse passer.
if grep -q '"state": "building"' "${VOISIN:-/opt/ai-arena/deploy-status/deploy-status.json}" 2> /dev/null; then exit 0; fi
version=$(git -C "$GIT" rev-parse "$demande^1")
echo "$demande" > "$ETAT/derniere"                 # chaque demande n'est traitée qu'une fois ; relancer le workflow en fait une autre
echo "Déploiement de ${version:0:7}."

# Ce qui tourne dit lui-même d'où il vient : projet, fichiers compose, image.
lire() { docker inspect -f "$1" "$CONTENEUR"; }
projet=$(lire '{{index .Config.Labels "com.docker.compose.project"}}')
service=$(lire '{{index .Config.Labels "com.docker.compose.service"}}')
dossier=$(lire '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
fichiers=$(lire '{{index .Config.Labels "com.docker.compose.project.config_files"}}')
image=$(lire '{{.Config.Image}}')
avant=$(lire '{{.Image}}')
[ -n "$projet" ] && [ -n "$service" ] && [ -n "$fichiers" ] && [ -n "$image" ] || { echo "« $CONTENEUR » ne vient pas de docker compose : rien n'est fait."; exit 1; }
compose=(docker compose -p "$projet" --project-directory "$dossier")
IFS=, read -ra L <<< "$fichiers"
for f in "${L[@]}"; do compose+=(-f "$f"); done

source=$(mktemp -d "$ETAT/source.XXXXXX")
trap 'rm -rf "$source"' EXIT
git -C "$GIT" archive "$demande" | tar -x -C "$source"
echo "$version" > "$source/awaike/commit.txt"      # affiché par /sante : on sait quelle version répond

# Construite sous un autre nom pendant que l'ancienne tourne. Le réseau manque parfois un instant : trois essais.
construite=non
for essai in 1 2 3; do
  if docker build -q -f "$source/deploiement/Dockerfile" -t awaike:nouvelle "$source"; then construite=oui; break; fi
  echo "Construction, essai $essai : échec."
  sleep "$PAUSE"
done
[ "$construite" = oui ] || { echo "La construction a échoué : rien n'a changé."; exit 1; }

relancer() { "${compose[@]}" up -d --no-build --no-deps "$service"; }
repond() {                                         # $1 : version attendue, vide pour l'ancienne
  local sante
  for _ in $(seq 1 30); do
    sante=$(docker exec "$CONTENEUR" python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8787/sante', timeout=3).read().decode())" 2> /dev/null || true)
    case "$sante" in *'"ok"'*"$1"*) return 0 ;; esac
    sleep "$PAUSE"
  done
  return 1
}

docker tag "$avant" awaike:secours
docker tag awaike:nouvelle "$image"
if relancer && repond "$version"; then
  install -m 755 "$source/deploiement/tirer.sh" "$MOI.new" && mv "$MOI.new" "$MOI"      # les prochains suivent le script de cette version
  docker image prune -f > /dev/null
  echo "En service : ${version:0:7}."
  exit 0
fi
echo "La version ${version:0:7} ne répond pas : retour à la précédente."
docker logs --tail 30 "$CONTENEUR" 2>&1 || true
docker tag awaike:secours "$image"
relancer && repond "" && echo "La version précédente est de nouveau en service." || echo "ATTENTION : la version précédente ne répond pas non plus."
exit 1
