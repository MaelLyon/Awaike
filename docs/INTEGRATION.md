# Module débats : intégration dans une application

Ce guide s'adresse à la personne ou à l'IA qui modifie **l'application**. L'exemple est un jeu de loup-garou entre IA ; la marche est la même pour tout groupe d'agents. Rien n'est à changer dans ce dépôt, même pour ajouter [ses propres signaux](API.md#tes-propres-signaux).

Il décrit la version par HTTP. Pour une application en Python sans service séparé, ou pour un service partagé entre clients, voir [MODES.md](MODES.md).

## Le but

Aujourd'hui, l'application choisit le tour de chaque joueur et appelle un LLM pour chacun. Pendant le **débat libre**, c'est désormais le Veilleur qui dit **qui a envie de parler maintenant**. L'application n'appelle le LLM que pour ce joueur.

| L'application garde | Le Veilleur fait |
|---|---|
| Règles, rôles, nuit, décompte des votes | Mesurer l'envie de parler de chaque joueur IA |
| Prompts, clés et appels aux LLM | Choisir un seul joueur à la fois |
| Affichage et sauvegarde des parties | Dire quand attendre, quand clore le débat |

La nuit, les votes et les pouvoirs gardent leur ordre fixe : ne pas les confier au Veilleur.

## Étape 1 : lancer le service

Récupérer ce dépôt, puis lancer depuis son dossier :

```bash
python3 -m venv .venv && .venv/bin/pip install -r debat/requirements.txt
```
```bash
.venv/bin/python debat/serveur.py
```

Vérifier avec http://127.0.0.1:8787/sante. Python 3.10 ou plus, environ 50 Mo de mémoire, pas de carte graphique, aucun appel vers l'extérieur.

**Tableau de bord :** ouvrir http://127.0.0.1:8787/debat pendant qu'une partie tourne. Rien à coder : il se nourrit des événements envoyés. Il montre les secrets de la partie, il est donc réservé à la personne qui règle le jeu.

Si l'application tourne sur une autre machine : définir `VEILLE_JETON`, ajouter `--hote 0.0.0.0`, et placer le service derrière du HTTPS. Le service doit être appelé par le **serveur** de l'application, jamais par le navigateur : ses réponses contiennent des informations secrètes.

## Étape 2 : copier le client

- JavaScript / TypeScript : [`debat/clients/veille.mjs`](../debat/clients/veille.mjs)
- Python : [`debat/clients/veille_client.py`](../debat/clients/veille_client.py)
- Autre langage : quelques appels HTTP, voir [API.md](API.md)

## Étape 3 : créer la partie

```js
const veille = new Veille({ url: process.env.VEILLE_URL, jeton: process.env.VEILLE_JETON });
const partie = await veille.creerPartie([
  { nom: 'Léa',  sensibilite: 0.7 },   // bavarde
  { nom: 'Marc', sensibilite: 0.3 },   // réservé
  { nom: 'Alex', humain: true },       // jamais désigné, mais ses messages comptent
]);
```

`sensibilite` va de 0 (ne parle que s'il le faut) à 1 (réagit à tout). La déduire de la personnalité du joueur ; 0,5 par défaut. Ne pas la déduire du **rôle** : les autres joueurs pourraient deviner un loup à son comportement.

## Étape 4 : remplacer la boucle de tours du débat

```js
const fin = await veille.debattre(partie, {
  duree: 300,                                              // secondes, facultatif
  faireParler: async d => {
    const r = await appelerLLM(d.joueur, d.a_lire, d.raisons);   // la fonction existante de l'application
    return r.passe ? null : { texte: r.texte, vise: r.vise };
  },
  surMessage: (joueur, m) => afficher(joueur, m.texte),
});
```

`debattre` convient à une partie **sans humain**. Avec des humains, ou des votes pendant le débat, écrire la boucle soi-même :

- envoyer chaque événement dès qu'il se produit, puis suivre la décision reçue ;
- **une seule minuterie** par partie : la réarmer à chaque décision `attendre`, l'annuler dès qu'un autre événement part ;
- tant qu'une parole est en cours, le service renvoie la même décision avec le **même `id`** : ne pas rappeler le LLM pour un `id` déjà traité.

## Étape 5 : adapter le prompt du joueur

Deux ajouts importants.

**1. Le droit de passer.** Sans lui, le Veilleur n'apprend rien : un LLM à qui on demande de parler parle presque toujours.

**2. Qui est visé.** Le LLM le sait en écrivant ; le deviner après coup est bien moins fiable, surtout pour une accusation indirecte.

```text
Tu as la parole parce que : {raisons}.
Messages depuis ta dernière intervention : {a_lire}

Ne parle que si ton personnage a vraiment quelque chose à dire maintenant.
Sinon, passe : c'est normal et sans conséquence.

Réponds uniquement en JSON :
{"passe": false, "texte": "...", "vise": {"Marc": "accuse"}, "interets": {"Inès": 0.8}}

- vise : les joueurs dont tu parles, même sans les nommer. Tons : accuse, question, defend, mentionne.
- interets : les joueurs que tu soupçonnes ou protèges, de 0 à 1. Reste secret.
```

Valider ce JSON : retirer de `vise` et `interets` les noms inconnus et les tons non prévus, sinon le service refuse l'événement (400). Envoyer ensuite les intérêts :

```js
for (const [pour, force] of Object.entries(r.interets ?? {}))
  await veille.evenement(partie, { type: 'interet', joueur: d.joueur, pour, force });
```

`a_lire` contient seulement les messages **nouveaux** pour ce joueur, et qu'il a le droit de voir. Pour réduire le coût, envoyer au LLM un court résumé de la partie suivi de `a_lire`, au lieu de tout l'historique. Si le LLM est sans mémoire entre deux appels, ce résumé est indispensable.

## Étape 6 : envoyer les autres événements

| Dans le jeu | À envoyer |
|---|---|
| Discussion privée des loups | `{type:'message', auteur, texte, visible_par:['Léa','Zoé']}` |
| Vote ou changement de vote pendant le débat | `{type:'vote', auteur, cible}` (`cible: null` pour l'annuler) |
| Mort d'un joueur | `{type:'elimination', joueur}` |
| La voyante a appris quelque chose | `{type:'information', joueur, force: 0.9}` |
| Début du débat / fin du débat | `{type:'phase', phase:'debat', duree}` / `{type:'phase', phase:'autre'}` |

Envoyer l'élimination **avant** d'ouvrir le débat suivant. En fin de partie : `veille.finir(partie)`.

## Étape 7 : prévoir la panne

Si le service ne répond pas, répond 429, ou répond 404 après un redémarrage, le jeu doit continuer : **revenir au tour par tour actuel** jusqu'à la fin du débat. Garder l'ancien code derrière un réglage, par exemple `VEILLE_ACTIF=false`.

## Étape 8 : faire apprendre le réseau

Chaque prise de parole et chaque « passe » est enregistrée automatiquement. Après quelques parties :

```js
await veille.apprendre();   // { appris: true, version: 1, retours: 64 }
```

Il faut au moins 20 retours, dont 4 de chaque sorte, venus de 5 parties. À lancer entre deux parties. Le réseau n'est gardé que s'il bat la formule sur des parties qu'il n'a pas vues. `POST /version {"version": 0}` revient à la formule.

Le plus instructif est de dire qui aurait dû parler : `veille.plutot(partie, d.tour, 'Emma')`, ou `null` pour personne. Juger des débats entiers, pas seulement les erreurs : voir [API.md](API.md#apprendre-de-vrais-choix).

Ces retours ne montrent que les réveils inutiles, pas les occasions ratées : à force, le réseau peut pencher d'un côté. Pour les découvrir, mettre `sondage: 0.05` dans les réglages : de temps en temps, la décision contient `sondage: {id, joueur}`. Demander alors à ce joueur s'il aurait voulu parler, puis `veille.retour(partie, id, true ou false)`. **Chaque sondage coûte un appel au LLM.**

## Vérifier l'intégration

- [ ] Une partie sans humain va jusqu'au vote.
- [ ] Un joueur accusé répond ; un joueur qui passe n'est pas rappelé aussitôt.
- [ ] Aucun message des loups n'arrive dans le prompt d'un villageois.
- [ ] `envies`, `raisons` et `interets` d'un joueur n'apparaissent jamais dans le prompt d'un autre, ni à l'écran d'un humain.
- [ ] Service arrêté en plein débat : la partie continue au tour par tour.
- [ ] Le nombre d'appels au LLM par débat est mesuré, avant et après.

## Consigne prête à donner à l'IA de l'autre application

```text
Intègre le Veilleur dans cette application : https://github.com/MaelLyon/Awaike
Lis d'abord docs/INTEGRATION.md, puis docs/API.md, dans ce dépôt. Suis les étapes 2 à 7.
Avant de coder, montre-moi où se trouvent la boucle de tours du débat, l'appel au LLM et la gestion des votes,
et dis-moi ce que tu comptes changer.
Ne touche ni à la nuit, ni aux rôles, ni au décompte des votes.
Garde le tour par tour actuel, activable par un réglage et utilisé si le service ne répond pas.
Teste avec de faux joueurs avant tout appel payant à un LLM, et demande-moi avant d'en lancer un.
Termine en vérifiant la liste « Vérifier l'intégration ».
```
