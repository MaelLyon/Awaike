# POC : veille par tâches configurables

Installation : `pip install numpy pyyaml`, plus `sentence-transformers` pour lire de vrais textes. Pour l'intégration à un jeu, voir [`../debat`](../debat) et [`../docs`](../docs).

flux -> entrées de 0 (normal) à 1 (alerte) -> réseau de la tâche, ou règle oui/non -> vérification (option) -> agent LLM ou workflow n8n
- `taches/*.yaml` : une tâche par fichier, écrite à la main ou par un LLM ; `valider` refuse les fichiers ambigus.
- `veille.py` : moteur, réseau, retours, versions des poids ; `texte.py` : lecture locale des textes.
- `python simuler.py [graine] [jours] [pause]` : toutes les tâches écoutent cinq fausses sources, en accéléré.
- `sources.yaml` : quelle source alimente quelle entrée ; `connecteurs.py` : traduction des réponses ; `monde.py` : entreprise et API fictives.
- `python demo.py`, `python demo.py mesurer`, `python test_veille.py`

## Réglages et poids
- **Réglages manuels = entrées du réseau** : `sensibilite`, `importance` de chaque entrée, entrées `type: manuel` (ex. maintenance). `regler()` les change à tout moment sans toucher aux poids.
- **Poids = entraînement** : pré-entraînement sur des situations et réglages tirés au hasard, puis `retour()` et `consigne()`, puis `apprendre()`.
- **Le LLM** ne modifie pas les nombres : il propose des consignes lisibles (`valider_consigne` en contrôle le format), transformées en exemples. `llm_simule` joue son rôle.
- **Taille du réseau** : `couches: auto` laisse le LLM choisir (départ : 1 couche de 16) ; `[16, 8]` l'impose. `llm_choisit_taille` essaie plusieurs tailles sur des réponses mises de côté et garde la plus petite qui fait aussi bien que la meilleure. `python mesurer_taille.py` compare avec une taille fixe.
- `a_relire()` propose des cas ignorés à faire juger, seul moyen de trouver les cas ratés. `python mesurer_llm.py` : effet des consignes avec peu de retours.

**Simulé :** toutes les données, les retours (toujours justes ici) et l'agent LLM. **Pas encore fait :** connecteurs réels, comparaison de deux configurations, journal conservé après redémarrage.

## Page de suivi (`front/`)
`python exporter_front.py [graine] [jours]` prépare le flux, puis `python -m http.server -d front` et http://localhost:8000.
La page rejoue un flux simulé : le moteur y est réécrit en JavaScript (`moteur.js`). `node test_front.js` vérifie qu'il décide et apprend comme `veille.py`.
La section « Dans le réseau » dessine ce qui circule à un instant donné (`trajet`), la force des liaisons et ce que l'entraînement a changé (`liaisons`).
