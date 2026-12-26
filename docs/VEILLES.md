# Les veilles

Une veille décrit un **besoin** et les **indices** à écouter. Elle les croise en permanence, sans appeler de LLM, et ne réveille quelqu'un que lorsqu'il le faut.

```mermaid
flowchart LR
  A[Tes sources] -->|données| B[Indices de 0 à 1]
  R[Réglages : importance, sensibilité] --> C
  B --> C[Petit réseau ou règle]
  C -->|plus de 50 %| D[Réveil : LLM, application, n8n]
  D -->|utile ou inutile| E[Apprentissage]
  E --> C
```

## Créer

Dans le tableau de bord (« Nouvelle veille », avec des modèles), dans le code, ou par `POST /veilles`. Exemple complet : [`exemples/incident.yaml`](../exemples/incident.yaml).

| Champ | |
|---|---|
| `tache` | nom court : minuscules sans accent, chiffres, `_`, `-` |
| `besoin` | la demande, en une phrase ; transmise au LLM réveillé |
| `entrees` | 1 à 12 indices, voir plus bas |
| `minimum_informations` | nombre de sources qui doivent avoir donné des nouvelles ; en dessous, rien ne se passe |
| `decision` | `reseau`, ou `regle` pour un simple oui / non |
| `sensibilite` | 0 = déranger moins, 1 = rater moins |
| `sorties` | qui prévenir : webhook, Slack, e-mail… voir [CONNECTEURS.md](CONNECTEURS.md) |
| `reveil` | `application`, ou `webhook` avec une adresse `webhook` : écriture courte d'une seule sortie |
| `pause` | `true` : les sources ne sont plus lues, personne n'est prévenu |
| `repos_minutes` | silence après un réveil, 60 par défaut |
| `couches` | `auto`, ou par exemple `[16, 8]` |
| `fuseau` | pour les heures, `Europe/Paris` par défaut |

### Indices

| `type` | Champs | Reçoit |
|---|---|---|
| `metrique` | `normal`, `alerte`, `fraicheur_minutes` | un nombre |
| `mots` | `mots` (débuts de mots ou expressions), `memoire_minutes` | un texte |
| `texte` | `cherche` (phrases dont on cherche le sens), `memoire_minutes` | un texte ; demande `pip install "awaike[texte]"` |
| `heure` | `plage`, ex. `"20:00-07:00"` | rien |
| `manuel` | `valeur` de 0 à 1 | un réglage, ex. « maintenance en cours » |

Chacun accepte `importance` (0 à 1) et `effet` : `hausse` ou `baisse` pour ce qui retient. `alerte` peut être plus petite que `normal`.

Une `metrique` peut surveiller autre chose que sa valeur, avec `mesure` :

- `variation` : l'écart avec la valeur d'il y a `sur_minutes` (60 par défaut), entre `normal` et `alerte`.
- `inhabituel` : l'écart avec les 7 derniers jours. Rien à régler, mais il faut 20 valeurs avant le premier avis. Ne tient pas compte de l'heure : en simulation, des pics ×4 sont tous vus sur une valeur stable, mais un sur deux seulement si elle triple entre la nuit et le jour.

`mots` ne comprend pas le sens : « lent » trouve aussi « le problème de lenteur est réglé ». Les réponses « inutile » limitent l'effet de ces erreurs.

### Règle

```yaml
decision: regle
regle: {toutes: [{entree: ping, si: "==", valeur: 0, pendant_minutes: 20}]}    # ou « une »
```

## Alimenter

Awaike lit lui-même un site, une API, un flux RSS, une boîte mail ou un fichier : voir [CONNECTEURS.md](CONNECTEURS.md). Sinon, `POST /veilles/{nom}/donnees` à chaque nouveauté. L'avis est recalculé aussitôt, et une fois par minute sans nouvelles : le silence d'une source ou l'heure peuvent aussi compter.

## Être réveillé

- **`application`** : le réveil est dans la réponse à l'envoi de données. S'il peut arriver sans envoi, demander aussi `GET /veilles/{nom}/reveils?apres=N`.
- **`sorties`** : Awaike prévient chaque destination, trois essais au plus.
- **Dans le code** : la fonction `au_reveil`.

Un réveil contient le besoin, les indices et les trois dernières données de chaque source : de quoi écrire le prompt de l'agent.

`pourquoi` explique le réveil : pour chaque indice qui compte, le score qu'on aurait eu sans lui.

Awaike n'appelle aucun LLM, sauf si tu ajoutes la sortie `claude`, payante.

## Apprendre

Répondre « utile » ou « inutile » dans le tableau de bord ou par `POST /veilles/{nom}/retours`. Le réseau réapprend tout seul à partir de 10 réponses, dont 2 de chaque sorte, puis toutes les 5. On peut revenir à la version précédente.

Les réveils ne montrent que les fausses alertes. Pour découvrir les **besoins ratés**, le tableau de bord propose des cas laissés dormir de justesse, et un bouton « J'aurais dû être prévenu maintenant ».

Un LLM peut aussi corriger le réseau par une consigne vérifiée : `POST /veilles/{nom}/consignes`, `{"quand": {"tickets": [0.5, 1], "latence": [0, 0.3]}, "reveil": false, "raison": "plaintes isolées"}`.

Les réglages (importance, sensibilité, valeur) sont des entrées du réseau, jamais ses poids : les changer ne demande aucun entraînement et n'efface rien. Avant de les appliquer, le tableau de bord rejoue les dernières évaluations et montre ce qui aurait changé (`POST /veilles/{nom}/rejouer`).

## Limites

- 12 indices et 50 veilles par client.
- Changer la liste des indices demande une nouvelle veille.
- Au redémarrage, tout est conservé. Après un arrêt brutal, les 30 dernières secondes de données peuvent manquer.
- Une veille supprimée est mise de côté dans `veilles_supprimees/`, pas effacée.
- L'apprentissage n'a été mesuré que sur des données simulées. Mail, Slack, Discord, Telegram, ntfy, e-mail et Claude n'ont été testés que face à de faux serveurs.
