# Module débats : comment la parole est donnée

```mermaid
flowchart LR
  A[Événement du jeu] --> B[9 signaux par joueur]
  P[Personnalité] --> C
  B --> C[Petit réseau : envie de parler]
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

### Ajouter des signaux

Compléter `SIGNAUX` et `Partie.signaux()` dans `debat/moteur.py`. Le réseau et le tableau de bord s'adaptent à leur nombre (vérifié de 9 à 80). Contrôle rapide : dans le tableau de bord, « Tout remettre à zéro » doit donner une envie proche de 0 %.

Changer la liste rend les anciens retours et les anciennes versions du réseau inutilisables : déplacer `debat/donnees/` avant de relancer.

## Le réseau

Une couche de 16 neurones, commune à tous les joueurs. La personnalité est une **entrée**, pas un poids : la changer ne demande aucun entraînement. Les poids viennent d'un pré-entraînement sur des situations tirées au hasard, puis des retours. Un joueur est candidat au-dessus de 50 %.

## L'arbitre

- Une seule parole à la fois, à la plus forte envie ; tirage au sort en cas de quasi-égalité.
- Si personne n'ouvre le débat, il désigne une fois le plus motivé.
- Il propose de clore après un long silence, au temps limite ou au nombre maximal de messages.

## Ce qui a été mesuré

`python debat/partie_simulee.py mesurer` : 8 faux joueurs, 30 débats de contrôle, avant et après apprentissage sur 15 autres débats.

| | Avant | Après |
|---|---|---|
| Réveils inutiles, en part des appels | 25 % | 4 % |
| Messages par débat (limite : 30) | 26 | 30 |

Ces faux joueurs suivent une règle simple : c'est une vérification du mécanisme, **pas une prévision** pour de vrais LLM.

## Limites connues

- Après apprentissage, les faux joueurs parlent jusqu'à la limite de messages : ce sont `sensibilite` et `max_paroles` qui tiennent le débat.
- Les occasions ratées restent invisibles sans `sondage`.
- Au-delà de 0,7 de sensibilité pour tous, beaucoup de réveils sont inutiles (près de la moitié dans la simulation à 0,9).
- Un seul processus, parties en mémoire : prévu pour un test, pas pour une forte charge.
