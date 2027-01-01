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
| `texte` | `cherche` (phrases dont on cherche le sens), `contraire` (phrases de sens opposé), `memoire_minutes` | un texte ; demande `pip install "awaike[texte]"` |
| `heure` | `plage`, ex. `"20:00-07:00"` | rien |
| `manuel` | `valeur` de 0 à 1 | un réglage, ex. « maintenance en cours » |

Chacun accepte `importance` (0 à 1) et `effet` : `hausse` ou `baisse` pour ce qui retient. `alerte` peut être plus petite que `normal`.

Pour ne pas partir de zéro : écrire son besoin en une phrase dans le tableau de bord, ou `POST /proposer`. Des règles simples, sans LLM, proposent une configuration à relire.

### Avec Claude

Si le service a une clé Claude (variables `AWAIKE_MODELE` et `ANTHROPIC_API_KEY`, `pip install "awaike[claude]"`), le bouton devient « Préparer avec Claude » : un ou deux appels payants par veille, 20 par jour et par client au plus (`AWAIKE_CREATIONS_PAR_JOUR`). La lecture gratuite reste proposée, et prend le relais si Claude échoue.

1. Claude choisit les indices, leur importance et la sensibilité. Il n'écrit jamais les poids du réseau.
2. Il imagine 4 à 8 situations. Awaike les fait passer au vrai réseau ; s'il se trompe, Claude corrige une fois. Tu vois le résultat avant de créer.
3. **Il s'améliore avec tes veilles.** Chaque veille garde sa phrase, ce qui avait été proposé, tes corrections et ses résultats (utiles, inutiles, ratés). À la création suivante, Claude reçoit les trois réussites et les trois échecs les plus proches. Les veilles supprimées ou remplacées comptent aussi, dans `recettes.jsonl`.

Claude reçoit la phrase, les réglages (mots choisis compris) et les résultats de ce seul client. Ni messages, ni données, ni adresses de sources, ni mots de passe ; une adresse écrite dans la phrase, elle, est envoyée avec la phrase.

Une `metrique` peut surveiller autre chose que sa valeur, avec `mesure` :

- `variation` : l'écart avec la valeur d'il y a `sur_minutes` (60 par défaut), entre `normal` et `alerte`.
- `inhabituel` : l'écart avec les quatre dernières semaines, à la même heure et le même genre de jour (semaine ou week-end) dès que trois jours sont connus. Rien à régler, mais il faut 20 valeurs avant le premier avis.
- `prevision` : la valeur attendue dans `dans_minutes` (720 par défaut) si la pente récente continue. `alerte` est la limite à ne pas atteindre. Une valeur basse mais stable ne réveille pas.

Pour des `mots`, `nombre: 3` demande trois messages avant l'alerte pleine.

`mots` ne comprend pas le sens : « lent » trouve aussi « le problème de lenteur est réglé ». Les réponses « inutile » limitent l'effet de ces erreurs.

### Plusieurs mesures sur un même message

Les entrées `mots` et `texte` qui portent le même `message` lisent le même texte. On l'envoie une fois, sous ce nom, et une seule source suffit :

```yaml
entrees:
  colère:  {type: texte, message: tickets, cherche: [...], contraire: [...]}
  urgence: {type: texte, message: tickets, cherche: [...], contraire: [...]}
  presse:  {type: mots, message: tickets, mots: [presse hydraulique]}
```

`{"valeurs": {"tickets": "La presse est à l'arrêt, venez vite !"}}` donne trois niveaux de 0 à 1 au réseau. Ils viennent toujours d'un seul et même message : la colère de l'un n'est pas mélangée à l'urgence d'un autre.

- **Mesures prêtes** : colère, urgence, satisfaction, envie de partir (`awaike/sens.py`, `GET /sens`). Pour un autre sens, écrire une dizaine de phrases types et autant de phrases contraires.
- **Un nom de machine, de produit ou de client se cherche avec `mots`**, pas avec `texte` : pour le sens, un compresseur et une presse se ressemblent.
- **Corriger** : « Ce n'en est pas », dans Suivi, vaut pour ce message et ceux qui lui ressemblent beaucoup, pas au-delà (40 corrections au plus par mesure).
- Les mots d'un message partagé ne sont pas ajustés par « utile / inutile », sauf avec `apprend: true`.

### Règle

```yaml
decision: regle
regle: {toutes: [{entree: ping, si: "==", valeur: 0, pendant_minutes: 20}]}    # ou « une »
```

Avec le réseau, **un seul indice fort peut suffire** à réveiller. Pour exiger colère **et** urgence **et** telle machine, choisir « Tous à la fois » dans l'éditeur, ou écrire :

```yaml
decision: regle
regle: {toutes: [{entree: colère, si: ">", valeur: 0.5}, {entree: urgence, si: ">", valeur: 0.5}, {entree: presse, si: ">", valeur: 0.5}]}
```

Pour une `metrique`, `valeur` est la vraie valeur ; pour les autres indices, leur niveau de 0 à 1. Les conditions sur un message partagé doivent être vraies pour un seul et même message. Une règle n'apprend pas des réponses.

## Alimenter

Awaike lit lui-même un site, une API, un flux RSS, une boîte mail ou un fichier : voir [CONNECTEURS.md](CONNECTEURS.md). Sinon, `POST /veilles/{nom}/donnees` à chaque nouveauté. L'avis est recalculé aussitôt, et une fois par minute sans nouvelles : le silence d'une source ou l'heure peuvent aussi compter.

## Être réveillé

- **`application`** : le réveil est dans la réponse à l'envoi de données. S'il peut arriver sans envoi, demander aussi `GET /veilles/{nom}/reveils?apres=N`.
- **`sorties`** : Awaike prévient chaque destination, trois essais au plus.
- **Dans le code** : la fonction `au_reveil`.

Un réveil contient le besoin, les indices et les trois dernières données de chaque source : de quoi écrire le prompt de l'agent.

`pourquoi` explique le réveil : pour chaque indice qui compte, le score qu'on aurait eu sans lui.

Une veille en service n'appelle aucun LLM, sauf si tu ajoutes la sortie `claude`, payante.

## Apprendre

Répondre « utile » ou « inutile » dans le tableau de bord ou par `POST /veilles/{nom}/retours`. Le réseau réapprend tout seul à partir de 10 réponses, dont 2 de chaque sorte, puis toutes les 5. On peut revenir à la version précédente.

Les réveils ne montrent que les fausses alertes. Pour découvrir les **besoins ratés**, le tableau de bord propose des cas laissés dormir de justesse, et un bouton « J'aurais dû être prévenu maintenant ».

Un LLM peut aussi corriger le réseau par une consigne vérifiée : `POST /veilles/{nom}/consignes`, `{"quand": {"tickets": [0.5, 1], "latence": [0, 0.3]}, "reveil": false, "raison": "plaintes isolées"}`.

Les réglages (importance, sensibilité, valeur) sont des entrées du réseau, jamais ses poids : les changer ne demande aucun entraînement et n'efface rien. Avant de les appliquer, le tableau de bord rejoue les dernières évaluations et montre ce qui aurait changé (`POST /veilles/{nom}/rejouer`).

## Essayer des variantes

Une variante est une autre configuration de la même veille. Elle reçoit les mêmes données, note ce qu'elle aurait fait, et ne prévient personne. Cinq au plus par veille.

- **Créer** : onglet Variantes, ou « Tester en parallèle » dans Réglages. Elle ne lit que ce que la veille reçoit déjà.
- **Comparer en direct** : réveils, vrais besoins vus, réveils inutiles, face à la configuration en service. Quand une variante se serait réveillée seule, l'onglet demande s'il le fallait.
- **Comparer sur le passé** : sur les données reçues, ou un fichier CSV. Toutes les configurations partent d'un réseau neuf et apprennent des réponses dans l'ordre, sans voir la suite.
- **Mettre en service** : l'ancienne configuration devient une variante, pour pouvoir revenir. Si les indices changent, la veille prend le réseau de la variante, entraîné sur le passé, et la liste des réveils repart de zéro.
- **Avec un LLM** : l'adresse de l'atelier lui permet de lire, créer et comparer. Il ne peut retirer que ses variantes, et ne peut rien mettre en service.

Une variante qui a les mêmes indices partage le réseau en service. Sinon elle a le sien.

**Vie privée** : pour rejouer le passé, le service garde ce que chaque veille reçoit, messages compris, dans `recu.jsonl` : 30 jours et 10 000 réceptions au plus, sur la machine du service. Supprimer la veille déplace ses fichiers dans `veilles_supprimees`. L'adresse de l'atelier donne accès à des extraits de ces messages : la traiter comme un mot de passe.

## Apprendre plus vite

**Une question par jour.** Quand le réseau hésite et te laisse dormir, la veille garde le cas le plus hésitant de la journée et te demande le lendemain s'il fallait te réveiller. Une seule question à la fois ; « Je ne sais pas » ne lui apprend rien.

**L'avis du LLM réveillé.** Avec la sortie `claude`, Claude dit aussi si le réveil était utile. Un autre agent peut le faire par `POST /veilles/{nom}/retours` avec `"auteur": "llm"`. Cet avis compte moitié moins que le tien, le réveil reste à juger, et ta réponse le remplace. Un message reçu peut chercher à influencer cet avis : c'est une raison de plus pour ne pas le croire autant que toi.

**La taille du réseau.** Avec `couches: auto`, la veille compare quatre réseaux (8, 16, 32 neurones, et 8 puis 8) sur tes réponses, à 40 réponses puis chaque fois qu'elles doublent. Elle n'en change que si un autre fait nettement mieux. L'onglet Réseau dit ce qui a été retenu.

### Tes cas, rejoués comme des tests

Chacune de tes réponses (utile, inutile, oubli signalé, question du jour) devient un cas : ce que la veille avait reçu à ce moment-là, et ce qu'il fallait faire. L'onglet **Cas** les rejoue avec la configuration en service et avec chaque variante, à partir des données brutes : changer un seuil change donc le résultat.

- **« À revoir »** montre d'abord ceux où la veille ferait l'inverse de ta réponse. Ta réponse était fausse : corrige-la. Elle était juste : essaie une variante.
- **Un LLM s'en sert** : pour proposer des variantes, il reçoit ces cas, erreurs d'abord, puis chaque variante affiche son bilan. Pour créer une nouvelle veille, Claude voit les erreurs des précédentes. Ces cas lui sont donnés en niveaux de 0 à 1, sans les messages.
- **Ce que ça ne prouve pas** : la veille a déjà appris de ces réponses. Tout réussir montre qu'elle ne recule pas, pas qu'elle devinera la suite. Pour cela, voir la partie suivante.
- **Ce qui est gardé** : les données reçues avant le cas, un jour et 200 réceptions au plus, messages compris, dans le dossier de la veille. Elles y restent tant que la veille existe, au-delà des 30 jours d'archive.
- **Limites** : les 200 cas les plus récents. Une mesure « inhabituel » et la position d'un interrupteur reprennent leur niveau du moment. Un cas jugé avant cette version n'a que ses niveaux : changer un seuil n'y change rien.

### Est-ce que ça aide vraiment ?

En bas de l'onglet Réveils, à partir de 20 réponses de ta part puis toutes les 20, la veille rejoue tes réponses dans l'ordre, avec et sans chaque aide : tes réponses, la question du jour, l'avis de ton LLM, la taille choisie, le socle commun. À chaque étape, le réseau n'apprend que des réponses déjà données et il est jugé sur les suivantes.

- **Ce qui est compté** : les réveils inutiles et les besoins ratés, toujours les deux. Seules tes réponses jugent, jamais celles d'un LLM.
- **« Trop tôt pour le dire »** est la réponse la plus fréquente : le verdict ne tombe que si le hasard a moins d'une chance sur cent d'expliquer l'écart. Dès que deux veilles sont mesurées, la vue d'ensemble additionne leurs réponses, ce qui aide à conclure.
- **Ton LLM est comparé à toi** : la mesure dit combien de fois vous étiez d'accord.
- **Limites** : on ne juge que des moments où tu as répondu. Un réveil qu'un autre réseau aurait déclenché ailleurs reste invisible. Les mots appris des messages ne sont pas mesurés ici.
- **Rien n'est coupé tout seul** : la mesure informe, tu décides.

### Le socle commun

En SaaS seulement, et seulement si tu coches « Apprendre avec les autres », en bas de la vue d'ensemble. C'est décoché au départ. Sans ton accord, tu ne donnes rien et tu ne reçois rien.

- **Ce qui sert aux autres** : le genre de chaque indice (nombre, mots, horaire…, et s'il réveille ou retient), son niveau de 0 à 1 arrondi au dixième, et ta réponse. Jamais un message, un mot appris, un nom, une adresse, une date, ni l'avis d'un LLM.
- **Qui en profite** : une veille qui a exactement les mêmes genres d'indices, dès que trois autres clients d'accord en ont une. 50 réponses par client au plus, pour que personne ne pèse trop.
- **Tes réponses prennent le dessus** : le socle pèse deux fois moins après 20 réponses. Dès 6 réponses, s'il se trompe plus que le réseau de départ, il est écarté.
- **Rien n'est recopié** : les réponses restent dans le dossier de leur client. Si tu retires ton accord, elles sortent des autres réseaux dans les six heures.
- **Limite** : « mêmes genres d'indices » ne veut pas dire « même métier ». Un réseau garde aussi une trace diffuse de ce qui l'a entraîné, sans qu'on puisse y lire une réponse directement.

## Limites

- 12 indices et 50 veilles par client.
- Changer la liste des indices demande une nouvelle veille.
- Au redémarrage, tout est conservé. Après un arrêt brutal, les 30 dernières secondes de données peuvent manquer.
- Une veille supprimée est mise de côté dans `veilles_supprimees/`, pas effacée.
- L'apprentissage n'a été mesuré que sur des données simulées. Mail, Slack, Discord, Telegram, ntfy, e-mail et Claude n'ont été testés que face à de faux serveurs.

## Ce que la veille apprend

- **L'importance réelle des indices**, par le réseau.
- **Les mots** : dans une entrée `mots`, tes réponses montrent quels mots annoncent un besoin et lesquels rassurent (« plus bloqué, merci »). Les mots choisis au départ servent de point de départ. Pour cela, les messages présents lors des cas jugés sont gardés dans `journal.jsonl`, sur la machine du service.
- **Ce qu'elle a raté** : « J'ai raté quelque chose », ou `POST /veilles/{nom}/oubli`.
- **Ton passé** : `POST /veilles/{nom}/passe` rejoue un tableau CSV (10 000 lignes au plus) et dit quand elle t'aurait réveillé. Avec `garder`, une veille neuve démarre avec ces habitudes, et ses réveils passés peuvent être jugés tout de suite.

Mesures et limites : [RECHERCHE.md](RECHERCHE.md).
