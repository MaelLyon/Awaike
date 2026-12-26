# Idées pour la suite

Rien ici n'est commencé. Effort : S (quelques heures), M (quelques jours), L (davantage).

## À faire en premier

| Idée | Ce que ça apporte | Effort |
|---|---|---|
| **Une vraie source, un vrai besoin, pendant deux semaines** | La première preuve hors simulation | M |
| **Écrire la veille à partir d'une phrase** : un LLM propose les indices, on relit, on crée | Plus de formulaire ; un seul appel payant par veille | S |
| **Connecteurs** : boîte mail, RSS, surveillance d'un site, base SQL, Slack | Brancher sans écrire de code | M |
| **Mesurer l'économie** : appels évités et coût, face à un LLM appelé à chaque nouveauté | L'argument de vente | S |
| **Rejouer l'historique** avec d'autres réglages avant de les appliquer | Régler sans attendre le prochain incident | M |

## Mieux décider

- **Tendances** : « monte depuis une heure », « inhabituel pour un lundi », en plus de la valeur instantanée. (M)
- **Normale apprise** : la veille observe une semaine et fixe elle-même `normal` et `alerte`. (M)
- **Vérification en deux temps** : un petit modèle bon marché confirme avant de réveiller le grand. (M)
- **Choisir qui réveiller** : petit ou grand modèle, agent spécialisé, humain. (M)
- **Veilles en chaîne** : le score de l'une devient un indice de l'autre. (S)
- **Expliquer chaque réveil** : « sans les tickets, le score serait de 12 % ». (S)
- **Réseau avec mémoire** (GRU), à comparer au réseau actuel avant de l'adopter. (L)

## Mieux apprendre

- Répondre « utile » ou « inutile » depuis l'e-mail, Slack ou le téléphone. (M)
- Le LLM réveillé juge lui-même si c'était utile ; la personne garde le dernier mot. (S)
- N'adopter une nouvelle version que si elle fait mieux sur des cas cachés. (S)

## Pour le SaaS

- Inscription, paiement à l'usage, page d'administration, sauvegardes. (L)
- Bibliothèque de modèles de veilles, partageables. (M)
- Équipes : plusieurs personnes par client, avec des droits. (M)
- Signature des webhooks, pour que le destinataire vérifie l'expéditeur. (S)

## Où l'utiliser

Exploitation informatique, relation client, stocks, fraude, objets connectés, veille de marché, suivi de projets, agents IA qui doivent savoir se taire.
