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

## Refaire les mesures

```bash
python recherche/banc.py --juge "sans apprentissage" "avant cette recherche" "+ deux messages"
```

Environ une minute et demie sur quatre cœurs. Sans `--juge`, ce sont les périodes de mise au point ; `--clients` limite à un métier.
