# Idées pour la suite

Rien ici n'est commencé. Effort : S (quelques heures), M (quelques jours), L (davantage).

## À faire en premier

| Idée | Ce que ça apporte | Effort |
|---|---|---|
| **Mesurer avant / après sur de vraies parties** : même jeu, avec et sans Awaike, appels et coût par débat | La seule preuve qui compte ; tout ce qui existe est simulé | S |
| **Rejouer une partie** avec d'autres sensibilités ou un autre réseau, sans appeler le LLM | Régler sans payer | M |
| **Reprise après redémarrage** : relire le journal des événements | Une mise à jour ne casse plus les parties en cours | M |
| **Entraînement automatique et prudent** : s'entraîner la nuit, garder la nouvelle version seulement si elle fait mieux sur les cas cachés | Le réseau progresse sans intervention | S |
| **Signaux dans un fichier de configuration**, au lieu du code | Une copie modifiée pour ajouter des signaux ne diverge plus du dépôt | M |

## Pour le jeu

- **Couper la parole** : un joueur très motivé peut interrompre un message en cours d'écriture. (M)
- **Humeur** : tension qui monte ou retombe au fil du débat, en signal d'entrée. (S)
- **Mémoire des relations** : qui a accusé ou défendu qui les jours précédents. (M)
- **Rythme naturel** : délai avant de répondre, selon l'envie et la personnalité. (S)
- **Vote éclair** : le réseau repère que le débat tourne en rond et propose de voter. (M)
- **Narrateur** : réveillé seulement quand il se passe quelque chose d'intéressant. (M)

## Pour l'intelligence

- **Choisir le modèle, pas seulement le joueur** : petit modèle pour une réponse simple, grand modèle pour un moment clé. (M)
- **Comprendre le texte** : un petit modèle local détecte qui est visé, au lieu de chercher les noms. (M)
- **Deviner les occasions ratées** : si un joueur parle longuement dès qu'il a la parole, il attendait sans doute depuis un moment. (M)
- **Réseau avec mémoire** (GRU), qui apprend la dynamique du débat. À comparer au réseau actuel avant de l'adopter. (L)
- **Expliquer chaque décision** : « sans l'accusation, son envie serait de 12 % ». (S)

## Pour le tableau de bord

- Comparer deux parties, ou deux versions du réseau. (M)
- Coût réel en euros, si l'application envoie le nombre de tokens. (S)
- Alertes par e-mail ou webhook. (S)
- Lien de lecture d'une partie finie, sans les secrets, à partager. (M)

## Pour le SaaS

- Inscription, paiement à l'usage, page d'administration. (L)
- Réglages prêts à l'emploi : loup-garou, réunion, salon de discussion, support. (M)
- Moteur en JavaScript, pour le mode « code uniquement » dans un navigateur ou Node. Le calcul du réseau existe déjà dans `moteur.js`. (M)
- Réseau de départ amélioré grâce aux clients volontaires, avec leur accord explicite. (L)

## Au-delà du loup-garou

Partout où plusieurs agents écoutent et où un seul doit réagir : personnages d'un jeu vidéo, réunion entre agents IA, robot de Discord qui sait se taire, modération, surveillance de services (le moteur de tâches de `poc_taches/`).
