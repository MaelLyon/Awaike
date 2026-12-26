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

```bash
.venv/bin/awaike local
```

Service et tableau de bord sur http://127.0.0.1:8787, joignables depuis cette machine seulement. Les données vont dans `./awaike_donnees` (`--dossier` pour changer). Ensuite, suivre [INTEGRATION.md](INTEGRATION.md) à partir de l'étape 2.

`--demo` fait jouer de faux joueurs en boucle. Le bouton « Lancer une démonstration » en joue une seule, sans rien enregistrer.

`python debat/serveur.py` fait la même chose sans installation, avec les données dans `debat/donnees`.

## 2. Code uniquement

Aucun service, aucun port, aucun appel réseau :

```python
from awaike import Awaike

veille = Awaike("donnees_awaike")            # sans dossier, rien n'est conservé
partie = veille.creer_partie([
    {"nom": "Léa", "sensibilite": 0.7},
    {"nom": "Marc", "sensibilite": 0.3},
])

def faire_parler(d):                         # appelle ton LLM
    r = mon_llm(d["joueur"], d["a_lire"], d["raisons"])
    return None if r["passe"] else {"texte": r["texte"], "vise": r["vise"]}

partie.debattre(faire_parler, duree=300, sur_message=lambda joueur, m: print(joueur, m["texte"]))
partie.finir()
veille.apprendre()                           # après quelques parties
veille.fermer()
```

- Avec un LLM asynchrone : `await partie.debattre_async(faire_parler)`.
- Avec des humains ou des votes : `partie.ouvrir()`, `message()`, `vote()`, `passe()`, `elimination()`, `interet()`, `information()`, `attendre()`, `fermer()`. Chacun rend la décision décrite dans [API.md](API.md). Une demande incorrecte lève `awaike.Refus`.
- Pour voir ce qui se passe : `veille.tableau()` ouvre le tableau de bord du programme et rend son adresse.

Une application JavaScript doit utiliser le mode local ou SaaS : le moteur est en Python.

## 3. SaaS

Chaque client a sa clé, ses parties, ses retours et son propre réseau. Rien n'est partagé entre eux.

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

Une clé créée ou révoquée est prise en compte tout de suite. Limites par défaut, par client : 100 parties ouvertes, 1 million d'événements par mois (`--parties` et `--evenements` à la création), 50 demandes par seconde. Au-delà, réponse 429. Une partie sans événement depuis 6 heures est fermée à la création d'une autre.

Sans Docker : `awaike saas`, à placer derrière un serveur HTTPS.

**Ce qui manque avant de le vendre :** inscription en ligne, paiement, page d'administration, sauvegarde automatique du volume `donnees`, conditions d'utilisation et protection des données (les messages des joueurs passent par le service). Le service tient dans un seul processus et les parties en cours sont perdues au redémarrage : cela convient à un début, pas à une forte charge. Le débit maximal n'a pas été mesuré.
