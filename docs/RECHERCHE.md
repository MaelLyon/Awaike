# Recherche

`recherche/banc.py` compare des variantes d'Awaike sur quatre métiers **fictifs**, avec une personne imparfaite : elle oublie de répondre 3 fois sur 10 et se trompe 1 fois sur 20.

| Métier | Vrai besoin | Piège |
|---|---|---|
| `incident` | un incident d'environ deux heures | sauvegarde chaque nuit, ticket isolé |
| `clients` | une vague de plaintes | mots choisis incomplets, « plus bloqué, merci » |
| `trafic` | des visites qui sortent de leurs habitudes | écarts normaux entre nuit, jour et week-end |
| `reserve` | un stock vide dans moins de 12 h | un niveau bas mais stable |

Six semaines par période, jugées sur les trois dernières. Les réglages ont été choisis sur six périodes, puis jugés sur deux séries de dix autres ; le tableau vient de la seconde.

## Résultat

| | Besoins vus | Réveils inutiles, les quatre veilles réunies, en trois semaines | Délai moyen |
|---|---|---|---|
| Sans apprentissage, avec les habitudes par heure | 86 % ± 4 | 83,7 ± 5,4 | 55 min |
| Awaike avant cette recherche | 53 % ± 4 | 18,0 ± 7,9 | 68 min |
| **Awaike maintenant** | **87 % ± 4** | **19,7 ± 4,0** | **24 min** |

Par métier, avant puis maintenant (vus, inutiles) :

| | Avant | Maintenant |
|---|---|---|
| `incident` | 96 %, 2,5 | 94 %, 4,7 |
| `clients` | 57 %, 4,2 | 77 %, 5,0 |
| `trafic` | 13 %, 0,7 | 88 %, 6,4 |
| `reserve` | 100 %, 10,6 | 100 %, 3,6 |

## Gardé

- **Habitudes par heure et genre de jour** : l'essentiel du gain, sur `trafic`.
- **Mots appris des réponses** : `clients` passe de 50 à 69 % de besoins vus, sur une première série de dix périodes.
- **Prévision** : prévient plus tôt, avec moins de réveils inutiles, sur `reserve`.
- **Plusieurs messages pour une alerte** : moins de réveils inutiles quand le besoin est une vague.
- **Signaler un oubli** : pas de gain mesurable en moyenne. Gardé parce qu'une personne doit pouvoir corriger un raté.

## Écarté

- **Réapprendre à chaque réponse** au lieu de toutes les cinq : moins de réveils inutiles (17 au lieu de 22,5), mais plus de besoins ratés (83 % vus au lieu de 87 %).
- **N'adopter un apprentissage que s'il fait mieux sur des réponses cachées** : autant de besoins vus, plus de réveils inutiles (20,8 au lieu de 16,8).
- **Deux questions par jour** au lieu d'une : écart dans la marge d'erreur, pour deux fois plus de dérangement.

## Limites

- Les métiers ont été inventés pour cette recherche, en même temps que les solutions. Les chiffres comparent des variantes ; ils ne prédisent pas le résultat sur de vraies données.
- La prévision et le nombre de messages sont des réglages choisis par la personne, pas trouvés par Awaike.
- `incident` n'y gagne rien.
- La phrase transformée en veille suit des règles écrites à la main : elle reconnaît 21 phrases de test sur 21, toutes écrites par l'auteur des règles. Une formulation inattendue tombera à côté ; la page demande donc toujours une relecture.

## Mesurer le sens d'un message

`recherche/sens.py` note deux mesures, colère et urgence, sur 56 messages **écrits pour l'occasion** : 26 pour choisir les réglages, 30 pour juger. « Classement » : 1 = tous les messages concernés passent devant les autres, 0,5 = hasard.

| Sur les 30 messages du jugement | Colère : justes, classement | Urgence : justes, classement |
|---|---|---|
| une seule phrase cherchée | 70 %, 0,68 | 70 %, 0,77 |
| phrases types et contraires, message entier | 83 %, 0,94 | 80 %, 0,89 |
| **gardé** : la même, phrase par phrase | 93 %, 0,94 | 73 %, 0,89 |

- Lire phrase par phrase sert aux longs messages polis qui cachent une urgence. Sur la mise au point, le gain était net pour les deux mesures (92 % et 88 %). Au jugement, il se confirme pour la colère, **pas pour l'urgence**, qui perd deux messages sur 30.
- Une correction ajoutée aux phrases types dégrade le reste (91 → 82 % sur la mise au point, 83 → 80 % au jugement). Elle est donc limitée aux messages très proches : 89 % et 83 %.
- 24 des messages du jugement avaient déjà servi à comparer des formules plus tôt : ces chiffres sont un peu optimistes. Avec 30 messages, un écart de deux ou trois peut être dû au hasard.

## Plusieurs couches de neurones

`recherche/couches.py` compare des profondeurs sur les données fictives de la démonstration : 60 périodes de trois semaines, neuf incidents chacune, réponses toujours justes. Écarts avec le réseau habituel, à 95 %.

| Réseau | Incidents vus | Réveils inutiles en trois semaines | Écart |
|---|---|---|---|
| **une couche de 16 (habituel)** | 95 % | 7,3 | |
| 8 puis 8 | 95 % | 7,6 | +0,3 ± 0,5 |
| 16 puis 16 | 95 % | 10,9 | +3,6 ± 0,8 |
| 16 puis 16 puis 16 | 95 % | 11,2 | +3,9 ± 0,8 |
| 32 puis 16 puis 8 | 95 % | 11,7 | +4,4 ± 1,0 |
| mélange : moyenne de 16, 8-8 et 16-16-16 | 94 % | 7,6 | +0,3 ± 0,5 |

- **Plus de couches n'aide pas ici** : autant d'incidents vus, et environ moitié plus de réveils inutiles dès 16 puis 16.
- **Le mélange fait jeu égal** avec une couche, sans la battre, pour quatre fois plus de poids.
- Le mélange est montré dans la démonstration. Les vraies veilles gardent une couche de 16.
- Cinq indices et quelques dizaines de réponses, c'est peu : la conclusion pourrait changer avec bien plus de données.

## Nombre de neurones, situations écrites d'avance

Mêmes données fictives, une seule couche, 60 périodes de trois semaines : 8, 16, 32 et 64 neurones font jeu égal (7,1 à 7,5 réveils inutiles) ; 0, 2 et 4 en font environ trois de plus. Choisir la taille n'apporte donc rien ici.

Entraîner le réseau neuf sur des situations écrites d'avance (« site en panne : réveille », « ticket isolé : non »), 30 périodes, écart avec le réseau habituel :

| | Réveils inutiles en trois semaines |
|---|---|
| cinq situations de bon sens | 7,8 → 10,4 (+2,6 ± 1,1) |
| les mêmes, plus le piège exact de la simulation | 7,8 → 6,9 (−0,9 ± 1,2) |

**Écarté** : au mieux aucun gain net, au pire du bruit en plus. Les situations écrites par Claude servent donc à vérifier une veille, pas à l'entraîner.

## Question du jour, avis d'un LLM, taille, socle commun

`recherche/leviers.py`, quatre métiers fictifs, périodes de six semaines jugées sur les trois dernières. Écarts à 95 % avec la première ligne de chaque groupe.

| | Besoins vus | Réveils inutiles |
|---|---|---|
| **une question par jour** (gardé), 30 périodes | 81 % | 18,4 |
| aucune question | −3 ± 4 points | +1,7 ± 3,7 |
| deux par jour | +4 ± 3 points | −1,2 ± 2,5 |
| **une personne qui répond 3 fois sur 10**, 30 périodes | 77 % | 26,2 |
| avec un LLM qui se trompe 15 fois sur 100, poids ½ (gardé) | +1 ± 4 points | −9,2 ± 4,0 |
| avec un LLM qui se trompe 30 fois sur 100, poids ½ | +1 ± 5 points | −5,8 ± 5,4 |
| **taille fixe de 16**, 8 périodes | 87 % | 15,8 |
| le plus petit réseau aussi bon | 0 | +0,5 ± 0,8 |
| changer seulement pour un gain net (gardé) | 0 | +0,5 ± 1,0 |
| **veille seule**, 24 périodes | 83 % | 17,9 |
| socle de trois clients du même métier (gardé) | 0 ± 3 points | −3,6 ± 2,4 |
| socle à l'envers, écarté dès 6 réponses | 0 ± 4 points | +1,0 ± 4,7 |

- Une première série, de 8 à 12 périodes, donnait le socle commun meilleur qu'il n'est (−7,5) et laissait l'avis du LLM dans la marge d'erreur. Ces chiffres-ci la remplacent, sauf pour la taille.
- **L'avis du LLM est le gain le plus net** quand la personne répond peu : un tiers de réveils inutiles en moins, s'il se trompe rarement. En contrepartie, −3 ± 3 points de besoins vus les deux premières semaines. Le LLM est simulé : son vrai taux d'erreur se lira dans la mesure ci-dessous.
- **Le socle commun aide** : un cinquième de réveils inutiles en moins, et +6 ± 3 points de besoins vus les deux premières semaines.
- **La question du jour** : l'écart avec « aucune question » reste dans la marge d'erreur. Deux par jour font voir un peu plus de besoins, pour deux fois plus de dérangement : une seule est gardée.
- **Un socle à l'envers fait beaucoup de dégâts au début** : +102 réveils inutiles en deux semaines, avant que les réponses de la personne ne l'écartent. D'où le tri des clients dont les réponses contredisent le bon sens, et les trois clients au minimum. Ce tri est testé (`debat/test_leviers.py`), mais son effet n'a pas été mesuré sur ces périodes.
- **La taille n'apporte rien** ici. La règle prudente est gardée pour les veilles qui auront beaucoup de réponses.

## Mesurer sur de vraies veilles

`awaike/impact.py` rejoue les réponses d'une personne, avec et sans chaque aide (voir [VEILLES.md](VEILLES.md#est-ce-que-ça-aide-vraiment-)). Vérifié sur 72 veilles fictives de six semaines, 39 réponses jugées en moyenne, avec un LLM dont on connaît la qualité :

| LLM simulé | Réponses mieux jugées grâce à lui, moins bien jugées | Verdicts sur 24 veilles |
|---|---|---|
| se trompe 1 fois sur 10 | 46, 36 | 24 « trop tôt » |
| répond au hasard | 44, 49 | 24 « trop tôt » |
| se trompe 9 fois sur 10 | 35, 108 | 2 « ça la gêne », 22 « trop tôt » |

- **Le sens est bon, et aucun verdict sur le LLM n'est faux** ici, mais une veille seule conclut rarement. Un effet modéré demande plusieurs centaines de réponses : d'où l'addition des veilles dans la vue d'ensemble.
- Le même calcul sous-estime sans doute ce qui évite des réveils : on ne juge que les moments où la personne a répondu.

## Garde-fou avant chaque mise en prod

`recherche/garde.py` rejoue dix-huit périodes toujours identiques (six métiers, trois périodes chacun) et bloque le déploiement si une veille voit nettement moins de besoins ou réveille nettement plus pour rien. Vérifié : il refuse une version qui n'apprend pas, et la version d'avant cette recherche. Un petit recul passe à travers : c'est un filet, pas une mesure fine.

```bash
python recherche/garde.py
```

Environ vingt secondes sur quatre cœurs.

Le 1er janvier 2027, `incident` et `reserve` voyaient déjà 100 % des besoins dans ce contrôle : ils ne pouvaient plus montrer un progrès. Deux versions plus dures s'y ajoutent.

| Métier, trois périodes | Besoins vus | Réveils inutiles par période | Sans apprentissage |
|---|---|---|---|
| `incident` | 100 % | 5,7 | 96 %, 14,3 |
| `incident_discret` : indices affaiblis, une mesure sur cinq perdue, pointes sans gravité | 89 % | 11,0 | 63 %, 15,7 |
| `reserve` | 100 % | 3,7 | 100 %, 15,3 |
| `reserve_bruyante` : mesure imprécise, descentes qui s'arrêtent seules | 100 % | 9,0 | 100 %, 13,7 |

Il reste donc de la marge, surtout sur les pannes discrètes. Ces deux métiers ne comptent pas dans les tableaux plus haut.

## Refaire les mesures

```bash
python recherche/couches.py
```

Une à deux minutes sur quatre cœurs.

```bash
python recherche/banc.py --juge "sans apprentissage" "avant cette recherche" "+ deux messages"
```

Environ une minute et demie sur quatre cœurs. Sans `--juge`, ce sont les périodes de mise au point ; `--clients` limite à un métier.

```bash
python recherche/sens.py --juge
```

Mesure du sens, environ une minute ; demande `sentence-transformers`.
