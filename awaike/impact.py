"""Chaque changement aide-t-il vraiment ? La veille rejoue tes réponses dans l'ordre, avec et sans lui.
À chaque étape, le réseau n'apprend que des réponses déjà données, puis il est jugé sur les suivantes. Seules les réponses d'une personne servent à juger.
Calcul à la demande sur une copie, hors du verrou : rien ne tourne en continu. Mesures : docs/RECHERCHE.md."""
import copy, math, types

import numpy as np
import veille

A_PARTIR, ETAPES, RISQUE = 20, 10, 0.01             # réponses avant la première mesure ; apprentissages par essai ; part de fausses conclusions acceptée
MINIMUM = 10                                        # comme veilles.A_PARTIR_DE : avant dix réponses, le réseau n'apprend pas


def copier(v):
    """Ce qu'il faut pour mesurer, sans tenir le verrou."""
    ids = [i for i in sorted(v.retours) if i in v.journal.lignes and v.journal[i]["score"] is not None]
    L = [types.SimpleNamespace(X=v.journal[i]["X"].copy(), M=v.journal[i]["M"].copy(), utile=v.retours[i][0], auteur=v.retours[i][1], question=i in v.posees) for i in ids]
    return types.SimpleNamespace(c=copy.deepcopy(v.c), L=L, sensibilite=v.sensibilite, importances=list(v.importances), bornes=v.bornes(), couches=list(v.reseau.couches),
                                 socle=v.socle if v.socle_actuel() else None, llm=[(u, v.retours[i][0]) for i, u in v.avis_llm.items() if v.retours.get(i, (0, ""))[1] == "responsable"])


def _hasard(b, c):
    """Chance qu'un partage au moins aussi inégal arrive par hasard (test des signes)."""
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def _verdict(mieux, moins):
    return "incertain" if _hasard(mieux, moins) > RISQUE else "aide" if mieux > moins else "gene"


def reunir(L):
    """Une seule veille reçoit rarement assez de réponses pour conclure : les mesures de plusieurs veilles d'un même client s'additionnent."""
    L, somme = [m for m in L if m], {}
    if len(L) < 2:
        return None
    for m in L:
        for x in m["leviers"]:
            t = somme.setdefault(x["nom"], {"nom": x["nom"], "avec": {"inutiles": 0, "rates": 0}, "sans": {"inutiles": 0, "rates": 0}, "mieux": 0, "moins": 0})
            for k in ("avec", "sans"):
                for z in t[k]:
                    t[k][z] += x[k][z]
            t["mieux"] += x["mieux"]
            t["moins"] += x["moins"]
    return {"veilles": len(L), "jugees": sum(m["jugees"] for m in L), "leviers": [{**t, "verdict": _verdict(t["mieux"], t["moins"])} for t in somme.values()], "llm": {k: sum(m["llm"][k] for m in L) for k in ("compares", "d_accord")}}


def _suivre(e, garder=lambda l: True, apprend=True, socle=None, couches=None, souffler=lambda: None):
    """-> l'avis du réseau sur chaque réponse d'une personne, avant de l'avoir apprise"""
    r, P = veille.Reseau(e.c, couches or e.couches), {}
    juges = [k for k, l in enumerate(e.L) if l.auteur == "responsable"]
    for lot in np.array_split(juges, min(ETAPES, len(juges))):
        T = [l for l in e.L[:lot[0]] if garder(l)] if apprend else []
        oui = sum(l.utile for l in T)
        if len(T) < MINIMUM or min(oui, len(T) - oui) < 2:
            T = []
        souffler()
        r.neuf()
        if T or socle:
            r.apprendre([l.X for l in T], [l.M for l in T], [float(l.utile) for l in T], e.importances, e.bornes if T else (), poids=[veille.Tache.POIDS[l.auteur] for l in T],
                        socle=socle and (*socle[:3], socle[3](len(T))))
        for k in lot:
            P[int(k)] = r.score(e.L[k].X, e.L[k].M, e.importances, e.sensibilite) > 0.5
    return P


def mesurer(e, masse=lambda n: 3.0 * 20 / (n + 20), souffler=lambda: None):
    """-> {"jugees", "leviers": [{nom, avec, sans, verdict}]} : « avec » et « sans » comptent les réveils inutiles et les besoins ratés, sur les mêmes réponses."""
    socle = (*e.socle, masse) if e.socle is not None else None
    suivre = lambda **k: _suivre(e, **{"socle": socle, "souffler": souffler, **k})
    essais = {"reponses": dict(apprend=False, socle=None)}
    if any(l.question for l in e.L):
        essais["question"] = dict(garder=lambda l: not l.question)
    if any(l.auteur == "llm" for l in e.L):
        essais["llm"] = dict(garder=lambda l: l.auteur != "llm")
    if e.couches != veille.DEPART and e.c.get("couches", "auto") == "auto":
        essais["taille"] = dict(couches=veille.DEPART)
    if socle:
        essais["socle"] = dict(socle=None)
    avec, vrai = suivre(), {k: l.utile for k, l in enumerate(e.L)}
    compte = lambda P: {"inutiles": sum(p and not vrai[k] for k, p in P.items()), "rates": sum(not p and vrai[k] for k, p in P.items())}
    R = []
    for nom, k in essais.items():
        sans = suivre(**k)
        mieux, moins = sum(avec[i] == vrai[i] != sans[i] for i in avec), sum(sans[i] == vrai[i] != avec[i] for i in avec)
        R.append({"nom": nom, "avec": compte(avec), "sans": compte(sans), "mieux": mieux, "moins": moins, "verdict": _verdict(mieux, moins)})
    return {"jugees": len(avec), "leviers": R, "llm": {"compares": len(e.llm), "d_accord": sum(a == b for a, b in e.llm)}}
