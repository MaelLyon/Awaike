# Veilleur : prototype d'une IA en veille

Un petit réseau (1 922 paramètres) lit un flux d'événements, garde un état interne et décide quand réveiller un LLM.
Entraîné une seule fois, il reçoit ensuite chaque situation à surveiller sous forme de configuration.

## Lancer
```
pip install -r requirements.txt
export VEILLEUR_FORCE=0.8          # encodeur simulé, voir plus bas (0 = vrais vecteurs de mots)
python demo.py                     # un cas déroulé événement par événement
python evaluer.py                  # 5 situations inédites, détecteur contre règles simples
python duel.py 20 large confirme   # ancienne config contre nouvelle, 20 entreprises
python vitesse.py
python entrainer.py 750            # réentraîner (quelques minutes, sans GPU)
```
Options de `duel.py` : nombre d'entreprises, `large` (départ trop large), `confirme` (double lecture), `juge_parfait`.

## Fichiers
- `configs_inedites.yaml` : les situations surveillées, le fichier à modifier
- `detecteur.py` : le réseau ; `entrainer.py` : son entraînement ; `veille.py` : l'exécution en flux
- `simulateur.py`, `corpus.py` : les entreprises et phrases fictives
- `juge.py` : LLM simulé, et adaptateur Claude **non testé** ; `duel.py` : l'amélioration continue

Un signal textuel cité dans une configuration doit exister dans `corpus.py` (description et exemples).

## Ce qui est simulé
- **Toutes les données** : textes, métriques, entreprises. Le même auteur (Claude) a écrit configurations et événements.
- **Les LLM** : le juge connaît la vérité et se trompe dans 5 % des cas.
- **La proposition de réglage** : le duel essaie 50 seuils ; aucun LLM ne rédige la configuration.
- **La qualité de l'encodeur**, si `VEILLEUR_FORCE` > 0 : on rapproche artificiellement les textes de même sens.
  `python mesurer_encodeur.py` donne le taux de phrases rattachées au bon signal.
- **La vérité** est une règle (« k signaux en W jours »), ce qui avantage les règles simples.

Un seul entraînement par niveau d'encodeur : les petits écarts ne sont pas significatifs.

## Brancher un vrai encodeur (testé avec intfloat/multilingual-e5-small)
```
pip install sentence-transformers
export VEILLEUR_ENCODEUR=intfloat/multilingual-e5-small VEILLEUR_FORCE=0
python mesurer_encodeur.py         # 59 % (vecteurs de mots : 33 %)
python entrainer.py 750            # écrit modeles/encodeur_multilingual-e5-small.npz
python evaluer.py
```
- Le préfixe « query: » est ajouté d'office aux modèles dont le nom contient « e5 » ; `VEILLEUR_PREFIXE` le remplace.
- Poids et résultats portent le nom de l'encodeur : `encodeur_0.npz` et `eval_0.0.json` ne sont plus écrasés.
- `entrainer.py N fichier.npz graine` : plusieurs entraînements. `comparer_graines.py` puis `resumer_graines.py` : comparaison
  sur plusieurs tirages, résumé dans `resultats/resume_graines.txt`.
- `mesurer_vps.py torch|onnx|onnx_int8 <fils>` : temps et mémoire. La voie ONNX est mesurée, mais pas branchée dans `vecteurs.py`.

**Piège d'`evaluer.py`** : `seuil_pour` ne descend pas sous la médiane des scores. Si la cible (90 ou 95 %) n'est pas atteinte,
il renvoie ce plancher sans prévenir : les lignes 90 % et 95 % ne sont alors pas à nombre de cas vus égal.
