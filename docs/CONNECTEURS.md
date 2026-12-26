# Connecteurs

Tout se branche dans l'onglet **Connexions** d'une veille, avec un bouton « Essayer ». La même chose s'écrit dans la configuration.

## Entrées

Chaque indice `metrique`, `mots` ou `texte` accepte une `source`, lue toutes les `toutes_les_minutes` (5 par défaut, 1 au moins).

| `type` | Champs | Donne | SaaS |
|---|---|---|---|
| `site` | `adresse`, `mesure` : `disponible` (1 ou 0), `temps_ms`, `certificat_jours` | un nombre | oui |
| `json` | `adresse`, `chemin` (ex. `donnees.0.prix`), `entetes` | un nombre ou un texte | oui |
| `rss` | `adresse` d'un flux RSS ou Atom | chaque nouvel article | oui |
| `mail` | `serveur` IMAP, `utilisateur`, `mot_de_passe`, `dossier`, `expediteur` | chaque nouveau message | non |
| `fichier` | `chemin` | chaque nouvelle ligne | non |

```yaml
latence: {type: metrique, normal: 300, alerte: 3000, importance: 0.8, source: {type: site, adresse: "https://exemple.fr", mesure: temps_ms}}
```

- À la première lecture d'un flux, d'une boîte ou d'un fichier, ce qui existe déjà est ignoré.
- La boîte mail est ouverte en lecture seule : aucun message n'est marqué comme lu.
- Une source en panne s'affiche dans le tableau de bord et n'arrête pas les autres.

### Recevoir d'un autre outil

L'onglet Connexions donne une adresse à coller dans GitHub, Stripe, n8n… `?entree=tickets&chemin=issue.title` choisit l'indice et la partie du JSON à garder. Cette adresse suffit pour envoyer des données : ne pas la publier. Elle ne permet ni de lire, ni de modifier la veille.

### Dans le code

```python
veille.brancher("stock", lambda: base.lire_stock(), toutes_les_minutes=10)
```

La fonction rend une valeur, une liste de textes, ou `None` s'il n'y a rien de neuf.

## Sorties

`sorties` est une liste de cinq éléments au plus. Chaque envoi est tenté trois fois.

| `type` | Champs | SaaS |
|---|---|---|
| `webhook` | `adresse` | oui |
| `slack`, `discord`, `ntfy` | `adresse` | oui |
| `telegram` | `jeton`, `conversation` | oui |
| `email` | `a` ; demande la variable `AWAIKE_SMTP` | non |
| `claude` | `consigne`, `max_par_jour` (20 par défaut) | non |

**`claude` est payant** : chaque réveil fait un appel facturé sur ton compte, jusqu'à la limite du jour. Rien n'est appelé tant que cette sortie n'est pas ajoutée. Sa réponse accompagne les autres messages. Il faut :

```bash
pip install ".[claude]"
```

puis `AWAIKE_MODELE` (le nom du modèle) et des identifiants : une connexion `ant auth login`, ou `ANTHROPIC_API_KEY`.

### Répondre depuis le message

Les messages contiennent un lien « Était-ce utile ? ». La page demande un clic, pour que l'aperçu automatique d'une messagerie ne réponde pas à ta place. En local, le lien ne marche que sur la machine du service ; ailleurs, définir `AWAIKE_ADRESSE`.

### Vérifier un webhook

L'en-tête `X-Awaike-Signature` vaut `sha256=` suivi du HMAC-SHA256 du corps. Le secret est dans l'onglet Connexions.

```python
import hashlib, hmac
bon = hmac.compare_digest(signature, "sha256=" + hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest())
```

## Mots de passe

- Écrire `${NOM}` pour lire une variable d'environnement au lieu d'enregistrer le secret (local et code seulement).
- Sinon, il est enregistré dans `config.json`, lisible par le seul compte du service, mais **pas chiffré**. L'API, la page et l'export affichent `•••`.
- Changer l'adresse d'une source oblige à ressaisir son mot de passe.

## Variables du service

| Variable | |
|---|---|
| `AWAIKE_ADRESSE` | adresse publique, ex. `https://awaike.exemple.fr`, pour les liens et l'adresse de réception |
| `AWAIKE_SMTP` | `smtp://utilisateur:motdepasse@serveur:587` (caractères spéciaux encodés : `@` devient `%40`) |
| `AWAIKE_SMTP_DE` | expéditeur, si ce n'est pas l'utilisateur |
| `AWAIKE_MODELE` | modèle appelé par la sortie `claude` |

En SaaS, seules les adresses `https` publiques sont acceptées, redirections comprises.
