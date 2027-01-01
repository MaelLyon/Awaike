# Module débats : comment la parole est donnée

```mermaid
flowchart LR
  A[Événement du jeu] --> B[Signaux de chaque joueur]
  P[Personnalité] --> C
  B --> C[Formule, corrigée par un réseau s'il fait mieux]
  C --> D[Arbitre : un seul joueur]
  D --> E[L'application appelle son LLM]
  E -->|parle ou passe| A
  E -->|retour| F[Entraînement]
  F --> C
```

## Les signaux

| Signal | Importance par défaut |
|---|---|
| `accuse` : on m'accuse | 0,90 |
| `information` : j'ai quelque chose à révéler | 0,80 |
| `interpelle` : on parle de moi ou on me questionne | 0,75 |
| `votes` : des votes se portent sur moi | 0,70 |
| `sujet` : un joueur qui m'intéresse est en cause | 0,60 |
| `silence` : personne ne parle | 0,40 |
| `attente` : je n'ai pas parlé depuis longtemps | 0,35 |
| `fin_proche` : le débat se termine bientôt | 0,30 |
| `vient_de_parler` : **freine** | 0,90 |
| `domine` : je prends plus de place que les autres, sur les 8 derniers messages ; **freine** | 0,50 |

Un besoin fort lève le frein `vient_de_parler` : un joueur accusé ou interpellé juste après avoir parlé peut répondre.

Une application peut déclarer ses propres signaux, avec ou à la place de ceux-ci : voir [API.md](API.md#tes-propres-signaux). Rien n'est à changer dans le code.

## La formule

Elle décide seule au départ. Un seul besoin fort suffit, et les freins multiplient :

```
besoin = 1 − produit(1 − signal × importance)     pour les signaux à la hausse
envie  = besoin × produit(1 − signal × importance × 1,1)     pour les signaux à la baisse
```

Un joueur est candidat quand `envie` dépasse 0,8 − 0,6 × `sensibilite`, ce que le tableau de bord montre comme 50 %. La personnalité (sensibilité, importances) est une **entrée** : la changer ne demande aucun entraînement.

## Le réseau

Il ne remplace pas la formule, il la corrige : 8 neurones, qui voient pour chaque candidat ses signaux **et leur écart avec ceux des autres**. Il apprend de deux choses :

- « parle » ou « passe », noté à chaque réveil ;
- « c'était plutôt à Emma », voir [API.md](API.md#apprendre-de-vrais-choix).

À chaque entraînement, il est comparé à la formule sur des parties qu'il n'a pas vues. Il n'est mis en service que s'il gagne dans au moins 95 % des tirages au sort de ces parties ; sinon, la formule reste. `choix.py` contient la formule, le réseau et la comparaison.

## L'arbitre

- Une seule parole à la fois, à la plus forte envie ; tirage au sort en cas de quasi-égalité.
- Si personne n'ouvre le débat, il désigne une fois le plus motivé.
- Il propose de clore après un long silence, au temps limite ou au nombre maximal de messages.

## Ce qui a été mesuré

`python debat/partie_simulee.py mesurer` : 8 faux joueurs, 30 débats de contrôle, avant et après apprentissage sur 15 autres débats.

| | Avant | Après |
|---|---|---|
| Réveils inutiles, en part des appels | 26 % | 8 % |
| Messages par débat (limite : 30) | 26 | 29 |

Ces faux joueurs suivent une règle simple : c'est une vérification du mécanisme, **pas une prévision** pour de vrais LLM.

### Sur de vrais débats : pas encore prouvé

Un jeu entre IA a fourni 94 choix jugés par un LLM, sur 17 vraies parties, avec ses 45 signaux. Chaque partie est jugée par un réseau qui ne l'a pas vue.

| | Même choix que le juge |
|---|---|
| Formule | 37 % |
| Formule corrigée par le réseau entraîné | 45 % (de 41 à 51 % selon le découpage des parties) |
| Ancien réseau, non entraîné, qui imitait la formule | 55 % |

- **Le réseau entraîné fait mieux, mais pas de façon sûre** : 84 % des tirages, pour 95 % demandés. La formule reste donc le départ.
- **L'ancien réseau fait mieux que la formule qu'il imitait.** Mais c'est lui, ou une variante proche, qui donnait la parole dans ces parties, et le juge lit la suite du débat. Quand le juge approuve le joueur appelé, il gagne par 32 à 19 sur 47 ; quand il le désapprouve, seulement par 20 à 16. Une partie de l'écart vient sans doute de là.
- Ces tours sont surtout ceux où plusieurs réglages étaient en désaccord : les pourcentages seraient plus hauts sur un débat entier.

Refaire la mesure : `python debat/choix.py choix.json`.

## Limites connues

- Après apprentissage, les faux joueurs parlent jusqu'à la limite de messages : ce sont `sensibilite` et `max_paroles` qui tiennent le débat.
- Les occasions ratées restent invisibles sans `sondage`.
- Au-delà de 0,7 de sensibilité pour tous, beaucoup de réveils sont inutiles (près de la moitié dans la simulation à 0,9).
- Un seul processus, parties en mémoire : prévu pour un test, pas pour une forte charge.
