# API d'Awaike

JSON en UTF-8, 256 Ko au maximum par requête. Si `VEILLE_JETON` est défini, ou en mode SaaS, ajouter `Authorization: Bearer <jeton ou clé>` à chaque requête.

Erreurs : `{"erreur": "explication"}` avec 400 (demande incorrecte), 401 (clé), 403 (adresse ou origine refusée), 404 (inconnu), 413 (trop long), 429 (limite atteinte : réessayer plus tard), 500.

## Veilles

| Requête | Corps | Réponse |
|---|---|---|
| `POST /veilles` | une configuration, voir [VEILLES.md](VEILLES.md) | `201 {nom, creee}` ; `200` si la veille existait : elle est mise à jour |
| `GET /veilles` | | `{veilles: [{nom, besoin, dernier, reveils, a_juger}]}` |
| `GET /veilles/{nom}` | | tout : configuration, historique, réveils, apprentissage |
| `DELETE /veilles/{nom}` | | `{ok}` |
| `POST /veilles/{nom}/donnees` | `{valeurs: {latence: 840, tickets: "…"}}` | `{evaluation, reveil}` ; `reveil` vaut `null` s'il n'y a rien à faire |
| `GET /veilles/{nom}/reveils?apres=N` | | `{reveils}` dont le numéro dépasse N, 50 derniers au plus |
| `POST /veilles/{nom}/retours` | `{id, utile, auteur?}` | `{ok, appris}` ; `id` : numéro d'un réveil ou d'une évaluation. `auteur` : `responsable` (l'emporte) ou `llm` |
| `POST /veilles/{nom}/reglages` | `{sensibilite?, repos_minutes?, pause?, importances?, valeurs?}` | `{ok}` |
| `POST /veilles/{nom}/mesures` | `{entree, texte, oui}` : ce message a ce sens, ou non | `{niveau}` |
| `GET /sens` | | `{disponible, mesures}` : les mesures de sens prêtes |
| `POST /essayer-mesures` | `{entrees, texte}` | `{niveaux}`, sans rien enregistrer |
| `GET /veilles/{nom}/variantes` | | variantes, désaccords, dernière comparaison |
| `POST /veilles/{nom}/variantes` | `{nom, note?, changements ou config, id?}` ; `id` pour modifier | la variante |
| `POST /veilles/{nom}/variantes/comparer` | `{}`, ou `{texte}` : un CSV | la comparaison se fait en arrière-plan |
| `POST /veilles/{nom}/variantes/{id}/adopter` | `{}` | `{ok, appris_garde}` |
| `DELETE /veilles/{nom}/variantes/{id}` | | `{ok}` |
| `POST /veilles/{nom}/variantes/demander` | `{demande}` ; **appel payant** à Claude, absent en SaaS | `{variantes}` |
| `GET` et `POST /atelier/…` | adresse signée, sans clé, pour un LLM : le `GET` donne le mode d'emploi | |
| `POST /veilles/{nom}/rejouer` | mêmes champs | `{evaluations, reveils_avant, reveils_apres, vrais, vrais_gardes, inutiles, inutiles_evites}` ; ne modifie rien |
| `POST /veilles/{nom}/oubli` | `{quand?}` en secondes (epoch), maintenant par défaut | `{evaluation, appris}` : elle aurait dû réveiller à ce moment |
| `POST /veilles/{nom}/passe` | `{texte, garder?}`, un CSV `date;entrée;…` de 1 Mo au plus | `{lignes, ignorees, depuis, jusque, reveils, par_semaine, exemples, garde}` ; chaque ligne compte comme un envoi de données |
| `POST /proposer` | `{phrase, llm?}` | `{config, compris, reconnu, auteur}` ; ne crée rien. Sans `llm`, aucun appel. Avec `llm: true`, un ou deux appels **payants** à Claude ajoutent `situations`, `explication` et `exemples` ; s'ils échouent, `repli` dit pourquoi et les règles répondent |
| `POST /veilles`, champ `creation` | `{phrase, auteur, proposee}` | facultatif : garde ce qui avait été proposé, pour que Claude voie ensuite tes corrections |
| `POST /essayer-source` | `{type, source, veille?}` | `{valeurs}` |
| `POST /essayer-sortie` | `{sortie, veille?}` | `{ok}` ; refusé pour `claude`, payant |
| `POST /entrees/{adresse signée}?entree=&chemin=` | données d'un autre outil | `{ok, reveil}` ; sans clé, l'adresse suffit |
| `POST /veilles/{nom}/question` | `{passer: id}` | « je ne sais pas » à la `question` du jour, donnée par `GET /veilles/{nom}` ; pour répondre, `/retours` avec cet `id` |
| `GET /veilles/{nom}/cas` | | `{configs: [{id, nom, reussis, total, rates, inutiles}], cas: [{id, t, attendu, obtenus: {id de configuration: true, false ou null}, score, raisons, niveaux}]}` : tes réponses rejouées comme des tests ; `null` = impossible à rejouer |
| `POST /partage` | `{accord}` | SaaS : `true` pour contribuer au socle commun et en profiter, `false` pour en sortir |
| `POST /veilles/{nom}/consignes` | `{quand, reveil, raison}` | `{ok, version}` |
| `POST /veilles/{nom}/apprendre` | | `{appris, version}` |
| `POST /veilles/{nom}/version` | `{version}` | `{version}` (0 = réseau de départ) |
| `GET /veilles/{nom}/reseau` | | les poids |
| `GET /flux-veilles?veille={nom}` | | flux continu (`text/event-stream`) pour le tableau de bord |
| `POST /demonstration` | | `{ok}` : données fictives, rien n'est enregistré |

```json
{
  "tache": "incident_technique",
  "besoin": "Préviens-moi si un incident technique se prépare.",
  "quand": "2026-12-27T00:16:50+01:00",
  "reveil": 9,
  "score": 0.99,
  "indices": {"ping": 1.0, "latence": 1.0, "tickets": 1.0, "maintenance": 0.0},
  "pourquoi": [{"entree": "latence", "sans": 0.41}],
  "raisons": ["Latence à 840 (normal : 100, alerte : 800)."],
  "derniers": {"latence": [170, 180, 850], "tickets": ["Le site est très lent"]}
}
```

`etat` d'une évaluation : `dort`, `réveil`, `déjà signalé`, `en pause`, `pas assez d'informations`, `rejeté à la vérification`.

# Module débats

| Requête | Corps | Réponse |
|---|---|---|
| `GET /sante` | | `{ok, version, retours, parties, mode, usage, limites, calcul_ms…}` (`impact` : ce que chaque aide apporte, dès deux veilles mesurées ; pour une seule, `apprentissage.impact` dans `GET /veilles/{nom}`) ; seulement `{ok}` sans clé quand il en faut une |
| `POST /parties` | `{joueurs, reglages?, modele?, signaux?, signaux_habituels?}` | `201 {partie, modele}` ; voir [Tes propres signaux](#tes-propres-signaux) |
| `POST /parties/{partie}/evenements` | un événement | une décision |
| `POST /parties/{partie}/retours` | `{id, voulait_parler}` | `{ok}` (réponse à un sondage) |
| `POST /parties/{partie}/retours` | `{tour, plutot}` | `{ok}` : à ce `tour`, c'était plutôt à ce joueur de parler (`null` : à personne). Voir [Apprendre de vrais choix](#apprendre-de-vrais-choix) |
| `POST /choix` | `{choix, modele?, signaux?, signaux_habituels?}` | `{ajoutes, choix}` : de vrais choix jugés ailleurs, 1000 tours et 256 Ko au plus par envoi |
| `DELETE /parties/{partie}` | | `{ok}` |
| `GET /debat` | | son tableau de bord (page web) ; celui des veilles est sur `/` |
| `GET /parties` | | `{parties: [{partie, finie, essai, joueurs, evenements, paroles, passes}]}` |
| `GET /flux?partie=&connue=&depuis=` | | flux continu (`text/event-stream`) : l'état complet à chaque changement. Sans `partie`, suit la plus récente. `connue` et `depuis` évitent de renvoyer ce qui est déjà reçu. **Secrets compris** |
| `POST /demo` | | `{ok}` : une partie entre faux joueurs, non enregistrée |
| `GET /parties/{partie}/suivi?depuis=N` | | état et événements après le numéro N, **secrets compris** |
| `POST /parties/{partie}/joueurs` | `{nom, sensibilite}` | `{ok}` : change la sensibilité en cours de partie |
| `GET /reseau?modele=` | | version, retours, choix, correction apprise, et pour chaque signal : phrase, sens, importance par défaut |
| `POST /apprendre` | `{modele?}` | `{appris, version, raison?, controle?}` ; `controle` : bonnes décisions sur des débats cachés, avec la formule (`depart`) et le réseau (`entraine`). S'il ne la bat pas de façon sûre, `appris` vaut `false` et la formule décide |
| `POST /version` | `{version, modele?}` | `{version}` (0 = la formule seule) |

Sans jeton, le service ne répond qu'aux adresses `localhost` et `127.0.0.1`. Avec ou sans jeton, il refuse les requêtes venant d'une autre page web.

Les parties sont en mémoire : un redémarrage les perd. Les 20 dernières parties finies et les 600 derniers événements de chacune restent consultables dans le tableau de bord. Les retours et les versions du réseau sont conservés dans le dossier de données.

## Joueur

| Champ | |
|---|---|
| `nom` | obligatoire, unique (majuscules et accents ignorés) |
| `sensibilite` | 0 à 1, 0,5 par défaut |
| `importances` | facultatif : poids souhaité d'un signal pour ce joueur, de 0,05 à 1, ex. `{"accuse": 1, "silence": 0.1}` |
| `humain` | `true` : jamais désigné |

## Réglages d'une partie

| Champ | Défaut | |
|---|---|---|
| `silence_secondes` | 20 | durée au bout de laquelle le silence compte pleinement |
| `cloture_secondes` | 40 | silence au bout duquel le débat est à clore |
| `max_paroles` | 40 | nombre maximal de messages par débat |
| `oubli` | 0,6 | ce qui reste d'une interpellation après chaque nouveau message |
| `sondage` | 0 | part des décisions qui proposent un sondage |

## Événements

Champs communs, facultatifs : `id` (le même `id` renvoyé deux fois ne compte qu'une fois : utile pour réessayer sans risque) et `quand` (secondes ; heure du service par défaut. En fournir un pour **tous** les événements d'une partie, ou pour aucun) et `valeurs` (tes propres signaux, voir plus bas).

| `type` | Champs |
|---|---|
| `phase` | `phase` : `debat` ou `autre` ; `duree` en secondes, facultatif. Remet les votes et les interpellations à zéro |
| `message` | `auteur`, `texte`, `vise?`, `visible_par?` (`"tous"` ou liste de noms) |
| `passe` | `joueur` : celui qui a la parole n'a rien à dire |
| `vote` | `auteur`, `cible` (ou `null`) |
| `elimination` | `joueur` |
| `interet` | `joueur`, `pour`, `force` 0 à 1 : il soupçonne ou protège quelqu'un |
| `information` | `joueur`, `force` 0 à 1 : il a quelque chose à révéler, jusqu'à ce qu'il parle |
| `tic` | rien : redemander une décision après une attente |

`vise` : `{"Marc": "accuse"}`, tons `accuse`, `question`, `defend`, `mentionne`. Sans ce champ, le service cherche les noms et quelques mots français dans le texte. C'est un secours : il ne comprend ni l'ironie, ni « celui qui a voté en dernier ». Envoyer `{}` si personne n'est visé.

## Tes propres signaux

Les signaux habituels viennent des événements : accusé, interpellé, silencieux… Ton application peut ajouter les siens, jusqu'à 100 en tout, sans toucher au code d'Awaike :

```json
{
  "joueurs": [{"nom": "Ana"}, {"nom": "Bob"}],
  "modele": "support-client",
  "signaux": {
    "competence": {"importance": 0.9, "explication": "c'est mon domaine"},
    "urgence": {"importance": 0.8, "explication": "un client attend"},
    "occupe": {"effet": "baisse", "importance": 0.9, "leve_par": ["urgence"]}
  }
}
```

| Champ | Défaut | |
|---|---|---|
| `effet` | `hausse` | `hausse` donne envie de parler, `baisse` retient |
| `importance` | 0,5 | 0,05 à 1. Un joueur peut avoir la sienne, dans ses `importances` |
| `explication` | le nom | phrase reprise dans `raisons` et dans le tableau de bord |
| `leve_par` | | pour une `baisse` : les besoins qui effacent ce frein, à la mesure de leur force |

Joindre ensuite leurs valeurs, de 0 à 1, à n'importe quel événement. Elles tiennent jusqu'à la valeur suivante ; 0 au départ :

```json
{"type": "tic", "valeurs": {"Bob": {"competence": 0.7, "occupe": 1}}}
```

- `modele` est obligatoire avec `signaux` : il garde les signaux, les retours et le réseau, à part du modèle habituel. 20 modèles au plus. Ensuite, son nom suffit.
- `"signaux_habituels": false` : seulement les tiens. Utile si ton application calcule déjà tout.
- Ajouter ou retirer un signal garde les retours et les choix ; le réseau, lui, est à entraîner de nouveau.

## Apprendre de vrais choix

« Parle » ou « passe » dit si le réveil était utile, pas qui a été oublié. Un juge, humain ou LLM, peut le dire : chaque décision prise pendant un débat porte un `tour`.

```json
{"tour": "a1b2c3d4e5f6-7", "plutot": "Emma"}
```

Les 500 derniers tours d'une partie ouverte peuvent être jugés. Après coup, ou depuis une autre application, envoyer les tours entiers à `POST /choix` :

```json
{"modele": "support-client", "choix": [
  {"partie": "p1", "candidats": {"Ana": {"valeurs": {"urgence": 1}}, "Bob": {"valeurs": {"competence": 0.7}}}, "choix": "Ana"}
]}
```

**Juger des débats entiers, y compris les tours où le bon joueur a parlé.** Avec seulement les erreurs, n'importe quel réseau semblerait meilleur ; Awaike refuse alors de conclure. Il faut 30 choix venus de 5 parties. `partie` sert à juger le réseau sur des parties qu'il n'a pas vues.

`python debat/choix.py choix.json` fait la comparaison sur un fichier de ce format, sans service.

## Décisions

| `decision` | Que faire |
|---|---|
| `parler` | Appeler le LLM de `joueur`, puis envoyer son `message` ou `passe` |
| `attendre` | Envoyer un `tic` dans `relancer_dans` secondes, sauf autre événement d'ici là |
| `clore` | Terminer le débat, passer au vote |
| `hors_debat` | Rien : événement enregistré |

```json
{
  "decision": "parler",
  "id": "a1b2c3d4e5f6-7",
  "tour": "a1b2c3d4e5f6-7",
  "joueur": "Marc",
  "envie": 0.98,
  "raisons": ["on m'accuse", "je n'ai pas parlé depuis longtemps"],
  "a_lire": [{"auteur": "Léa", "texte": "Marc est un loup"}],
  "envies": {"Léa": 0.0, "Marc": 0.98, "Inès": 0.31}
}
```

`envies` sert au suivi et au réglage. Il ne doit jamais être montré aux joueurs.

Tant que ce joueur n'a ni parlé ni passé, toute autre requête renvoie **la même décision, avec le même `id`**. Si le LLM échoue, envoyer `passe` débloque la partie, mais compte comme un réveil inutile.

## Exemple

```bash
curl -s localhost:8787/parties -d '{"joueurs":[{"nom":"Léa"},{"nom":"Marc"},{"nom":"Inès"}]}'
```

Avec l'identifiant reçu à la place de `PARTIE` :

```bash
curl -s localhost:8787/parties/PARTIE/evenements -d '{"type":"phase","phase":"debat"}'
```
```bash
curl -s localhost:8787/parties/PARTIE/evenements -d '{"type":"message","auteur":"Léa","texte":"Marc est un loup"}'
```
