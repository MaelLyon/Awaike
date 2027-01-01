# Awaike

Un petit réseau de neurones écoute tes sources en permanence, gratuitement, et ne réveille un LLM que lorsqu'il le faut.

Appeler un LLM à chaque nouveauté coûte cher ; une règle fixe se trompe souvent. Awaike croise plusieurs indices (mesures, messages, heure, réglages), décide en moins d'une milliseconde, puis apprend de tes réponses « utile » ou « inutile ».

> **État : preuve de concept.** L'apprentissage n'a été mesuré que sur des données simulées. Un site, une API et un flux RSS réels ont été lus pendant un court essai ; aucun vrai LLM n'a été appelé.

## Installer sur son ordinateur (Python 3.10 ou plus)

```bash
git clone https://github.com/MaelLyon/Awaike.git
```

- **Windows** : double-cliquer sur `lancer.cmd`.
- **macOS, Linux** : `./lancer.sh`

Le premier lancement installe le nécessaire dans le dossier, puis le tableau de bord s'ouvre sur http://127.0.0.1:8787. Tout reste sur la machine : aucun compte, aucune clé, données dans `debat/donnees`. `git pull` met à jour.

Pour essayer, cliquer sur « Démonstration » : trois semaines fictives en une minute.

## Trois façons de l'utiliser

| | Démarrer |
|---|---|
| **Local**, avec tableau de bord | `awaike local` |
| **Code uniquement**, en Python | `from awaike import Awaike` |
| **SaaS**, une clé par client | `awaike saas`, ou Docker avec HTTPS dans [`deploiement/`](deploiement/) |

```python
from awaike import Awaike

awaike = Awaike("donnees_awaike")
veille = awaike.veille("exemples/incident.yaml", au_reveil=appeler_mon_agent)
veille.donner(latence=840, tickets="Le site est très lent")
```

## Documentation

- **[docs/VEILLES.md](docs/VEILLES.md)** : décrire un besoin, recevoir les réveils, apprendre.
- **[docs/RECHERCHE.md](docs/RECHERCHE.md)** : ce qui a été mesuré, gardé et écarté.
- **[docs/CONNECTEURS.md](docs/CONNECTEURS.md)** : sources (site, API, RSS, mail, fichier) et sorties (webhook, Slack, e-mail, Claude…).
- [docs/MODES.md](docs/MODES.md) : les trois modes et leurs limites.
- [docs/API.md](docs/API.md) : le contrat HTTP.
- [docs/IDEES.md](docs/IDEES.md) : idées pour la suite.

## Module débats

Quand plusieurs agents IA écoutent la même conversation, ce module choisit lequel prend la parole, à partir de signaux habituels ou des tiens. Une formule décide ; un réseau ne la corrige que s'il a fait mieux sur des débats jamais vus. Il a son propre tableau de bord, à l'adresse `/debat`. Voir [docs/INTEGRATION.md](docs/INTEGRATION.md) et [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md), écrits à partir d'un premier usage dans un jeu.

## Que contient ce dépôt ?

| Dossier | Rôle |
|---|---|
| [`awaike/`](awaike/) | les veilles, leur tableau de bord, la bibliothèque et la commande `awaike` |
| [`poc_taches/`](poc_taches/) | le réseau, les règles et la lecture des indices |
| [`debat/`](debat/) | le service HTTP, les comptes clients et le module débats |
| [`exemples/`](exemples/) | des veilles prêtes à copier |
| [`veilleur/`](veilleur/) | le premier prototype, archivé |

## Tests

```bash
.venv/bin/python debat/test_veilles.py
```

```bash
.venv/bin/python debat/test_variantes.py
```

```bash
.venv/bin/python debat/test_recherche.py
```
```bash
.venv/bin/python debat/test_assistant.py
```
```bash
.venv/bin/python debat/test_creation.py
```
```bash
.venv/bin/python debat/test_leviers.py
```
```bash
.venv/bin/python debat/test_cas.py
```
```bash
.venv/bin/python recherche/garde.py
```
```bash
.venv/bin/python debat/test_branchements.py        # demande aussi : pip install anthropic aiosmtpd, et openssl
```
```bash
.venv/bin/python debat/test_modes.py
```
```bash
.venv/bin/python debat/test_debat.py
```
```bash
node poc_taches/test_front.js
```

`poc_taches/test_veille.py` se lance depuis son dossier et lit de vrais textes : il lui faut `sentence-transformers`, et il télécharge des modèles au premier lancement.
