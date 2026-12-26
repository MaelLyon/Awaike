# Awaike

Awaike (« le Veilleur » dans le code et les documents) est une IA « en veille » : un petit réseau de neurones écoute en permanence, gratuitement, et ne réveille un LLM que lorsqu'il y en a besoin.

> **État : preuve de concept.** Les résultats viennent de données simulées. Rien n'a encore tourné avec un vrai LLM ni une vraie source.

## Que contient ce dépôt ?

| Dossier | Rôle | Pour qui |
|---|---|---|
| [`debat/`](debat/) | **Donner la parole à des joueurs IA** (loup-garou…) : service HTTP et clients JavaScript / Python | Une application à brancher |
| [`poc_taches/`](poc_taches/) | Le moteur général : tâches configurables, retours, taille du réseau, page de suivi | Surveillance (pannes, clients…) |
| [`veilleur/`](veilleur/) | Le premier prototype et ses mesures | Archive |

## Brancher une application de jeu

1. **[docs/INTEGRATION.md](docs/INTEGRATION.md)** : le guide pas à pas, à donner à la personne ou à l'IA qui fait l'intégration.
2. [docs/API.md](docs/API.md) : le contrat HTTP complet.
3. [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md) : comment la décision est prise, et ses limites.

## Démarrer (Python 3.10 ou plus)

```bash
python3 -m venv .venv && .venv/bin/pip install -r debat/requirements.txt
```
```bash
.venv/bin/python debat/partie_simulee.py
```
```bash
.venv/bin/python debat/serveur.py
```

La deuxième commande joue un débat entre faux joueurs ; la troisième lance le service et son tableau de bord sur http://127.0.0.1:8787.

## Tableau de bord

Pour le voir vivre sans aucune application, avec de faux joueurs :

```bash
.venv/bin/python debat/serveur.py --demo
```

Puis ouvrir http://127.0.0.1:8787 : envie de parler de chaque joueur, débat en direct avec la raison de chaque prise de parole, appels au LLM, réveils inutiles, réseau de neurones, sensibilité et entraînement.

Sans partie en cours, la page montre quand même le réseau, un curseur par signal pour essayer, et l'entraînement. La partie suivante s'affiche toute seule.

## Tests

```bash
.venv/bin/python debat/test_debat.py
```
```bash
node poc_taches/test_front.js
```

`poc_taches/test_veille.py` lit de vrais textes : il lui faut en plus `sentence-transformers`, et télécharge des modèles au premier lancement.
