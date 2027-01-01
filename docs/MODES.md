# Trois façons d'utiliser Awaike

| | Local avec tableau de bord | Code uniquement | SaaS |
|---|---|---|---|
| Pour | développer, régler, ou une seule application | une application en Python | plusieurs applications ou clients |
| Se branche par | HTTP | un import | HTTP, avec une clé par client |
| Tableau de bord | oui | facultatif | oui, chaque client voit le sien |
| À héberger | un petit service | rien | un serveur et un nom de domaine |

Le moteur, les décisions et les fichiers d'apprentissage sont les mêmes : passer d'un mode à l'autre se fait en recopiant le dossier de données.

## Installer

Depuis ce dépôt :

```bash
python3 -m venv .venv && .venv/bin/pip install .
```

## 1. Local, avec tableau de bord

Le plus simple : `lancer.cmd` (Windows) ou `./lancer.sh` (macOS, Linux), qui installent, démarrent et ouvrent la page. Ou, après l'installation ci-dessus :

```bash
.venv/bin/awaike local
```

Service et tableau de bord sur http://127.0.0.1:8787, joignables depuis cette machine seulement. Les données vont dans `./awaike_donnees` (`--dossier` pour changer). Créer une veille dans la page, puis la brancher dans son onglet « Connexions ».

`--demo` lance la démonstration : trois réseaux de profondeurs différentes y sont mêlés, et comparés en direct (voir [la mesure](RECHERCHE.md#plusieurs-couches-de-neurones)). `python debat/serveur.py` fait la même chose sans installation, avec les données dans `debat/donnees`.

## 2. Code uniquement

Aucun service, aucun port :

```python
from awaike import Awaike

awaike = Awaike("donnees_awaike")                  # sans dossier, rien n'est conservé

def reveiller(r):                                  # appelle ton agent, avec tes clés
    print(r["besoin"], r["indices"], r["derniers"])

veille = awaike.veille("exemples/incident.yaml", au_reveil=reveiller)      # ou un dictionnaire
veille.donner(ping=1, latence=120)
reveil = veille.donner(latence=840, tickets="Le site est très lent")
if reveil:
    veille.retour(reveil["reveil"], utile=True)
awaike.fermer()
```

- `veille.regler(sensibilite=0.7, importances={"latence": 0.9}, valeurs={"maintenance": 1})`, `veille.etat()`, `veille.supprimer()`.
- `veille.brancher("stock", ma_fonction, toutes_les_minutes=10)`, `veille.rejouer(sensibilite=0.3)`, `veille.pause()`, `veille.oubli()`, `veille.passe(csv)`.
- `veille.essayer("Plus tôt", {"sensibilite": 0.8})`, `veille.variantes()`, `veille.comparer()`, `veille.adopter(id)`, `veille.retirer(id)` : voir [les variantes](VEILLES.md#essayer-des-variantes).
- `veille.corriger_mesure("colère", texte, False)` : ce message n'est pas de la colère.
- `awaike.tableau()` ouvre le tableau de bord du programme et rend son adresse.
- Une demande incorrecte lève `awaike.Refus`.
- Module débats : `awaike.creer_partie(agents)`, puis `partie.debattre(faire_parler)` ou `await partie.debattre_async(faire_parler)`. Avec tes signaux : `creer_partie(agents, modele="support", signaux={…})`, `partie.mesurer({"Bob": {"urgence": 1}})`, `partie.plutot(tour, "Ana")`.

Une application dans un autre langage utilise le mode local ou SaaS : le moteur est en Python.

## 3. SaaS

Chaque client a sa clé, ses veilles, ses réponses et ses propres réseaux. Rien n'est partagé entre eux, sauf si un client coche « Apprendre avec les autres » : voir [le socle commun](VEILLES.md#le-socle-commun).

Sur un serveur avec Docker, un nom de domaine pointant vers lui et les ports 80 et 443 ouverts :

```bash
cd deploiement && DOMAINE=awaike.exemple.fr docker compose up -d --build
```

Caddy obtient et renouvelle le certificat HTTPS tout seul. Créer ensuite un client :

```bash
docker compose exec awaike awaike cle creer "Studio A"
```

La clé s'affiche une seule fois ; seule son empreinte est conservée. Le client l'utilise comme `jeton`, et l'entre sur la page pour ouvrir son tableau de bord.

```bash
docker compose exec awaike awaike cle lister
```
```bash
docker compose exec awaike awaike cle revoquer IDENTIFIANT
```

Une clé créée ou révoquée est prise en compte tout de suite. Limites par défaut, par client : 50 veilles, 1 million d'envois par mois (`--evenements` à la création), 50 demandes par seconde. Au-delà, réponse 429.

Sans Docker : `awaike saas`, à placer derrière un serveur HTTPS.

### Déployer à chaque push

Le workflow « Tester et déployer » lance les tests à chaque push sur `main`, puis dépose une demande sur la branche `deploy`. Le serveur la lit chaque minute, construit l'image, redémarre Awaike et remet l'ancienne image si la nouvelle ne répond pas. Le compose, les réglages et les données ne sont pas touchés. `/sante` donne le `commit` en service.

À installer une fois sur le serveur, en root, depuis une copie du dépôt : `bash deploiement/installer.sh`. Ne pas pousser soi-même sur `deploy`.

**Ce qui manque avant de le vendre :** inscription en ligne, paiement, page d'administration, sauvegarde automatique du volume `donnees`, conditions d'utilisation et protection des données (les messages de tes sources passent par le service). Le service tient dans un seul processus : cela convient à un début, pas à une forte charge. Le débit maximal n'a pas été mesuré. Les indices `texte` ne sont pas dans l'image Docker : leurs modèles sont lourds.
