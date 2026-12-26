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

## Trois façons de l'utiliser

| | Démarrer |
|---|---|
| **Local**, avec tableau de bord | `awaike local` |
| **Code uniquement**, en Python | `from awaike import Awaike` |
| **SaaS**, une clé par client | `awaike saas`, ou Docker avec HTTPS dans [`deploiement/`](deploiement/) |

Détails et limites de chacune : **[docs/MODES.md](docs/MODES.md)**. Idées pour la suite : [docs/IDEES.md](docs/IDEES.md).

## Essayer (Python 3.10 ou plus)

```bash
python3 -m venv .venv && .venv/bin/pip install .
```
```bash
.venv/bin/awaike local
```

Puis ouvrir http://127.0.0.1:8787 et cliquer sur « Lancer une démonstration ».

## Tableau de bord

Il se met à jour à chaque événement, sans recharger ni interroger le service en boucle.

- **En direct** : appels au LLM et appels évités, qui a la parole et depuis quand, envie de chacun, débat filtrable, retour en arrière.
- **Joueurs** : temps de parole, passes, votes, délai de réponse, sensibilité réglable, qui vise qui.
- **Réseau** : schéma, curseurs d'essai, effet de chaque signal, ce que l'entraînement a changé.
- **Apprentissage** : réveils inutiles au fil du temps, note de chaque version sur des cas cachés.
- **Service** : temps de calcul, consommation du mois, parties, téléchargement.

Des alertes signalent un joueur qui monopolise la parole, un LLM qui ne répond plus, trop de réveils inutiles ou un réseau anormal.

## Tests

```bash
.venv/bin/python debat/test_debat.py
```
```bash
.venv/bin/python debat/test_modes.py
```
```bash
node poc_taches/test_front.js
```

`poc_taches/test_veille.py` lit de vrais textes : il lui faut en plus `sentence-transformers`, et télécharge des modèles au premier lancement.
