"""Chaque réponse d'une personne devient un cas de test : ce que la veille avait reçu, et s'il fallait réveiller.
On le rejoue avec la configuration en service, avec chaque variante, et avec ce qu'un LLM propose.
Une veille a appris de ses propres cas : les réussir montre qu'elle n'a pas reculé, pas qu'elle devinera les suivants (pour cela : impact.py)."""
import copy, datetime as dt, json

import numpy as np

MAXI, RECEPTIONS = 200, 200             # cas rejoués ; données gardées pour un cas
DUREE = dt.timedelta(days=1)            # au plus : au-delà, c'est une habitude, pas un moment


def _fenetre(x):
    if x["type"] == "metrique":
        return x.get("fraicheur_minutes", 60) + {"variation": x.get("sur_minutes", 60), "prevision": max(x.get("dans_minutes", 720) / 2, 60)}.get(x.get("mesure"), 0)
    return x.get("memoire_minutes", 60) if x["type"] in ("mots", "texte") else 0


def photographier(v, l):
    """Ce qui permettra de rejouer ce moment, même quand les données reçues auront été effacées : réceptions récentes, et niveaux lus."""
    debut = l["t"] - min(DUREE, dt.timedelta(minutes=max(map(_fenetre, v.c["entrees"].values()))))
    R = []
    for t, d in reversed(v.recu):
        if t < debut or len(R) == RECEPTIONS:
            break
        if t <= l["t"] and "" not in d:
            R.append([round((t - l["t"]).total_seconds(), 3), d])
    return {"recu": R[::-1], "niveaux": {n: [round(float(x), 4), int(m)] for n, x, m in zip(v.noms, l["X"], l["M"])}}


def lister(v):
    """Les cas, du plus récent au plus ancien. Seules les réponses d'une personne font foi."""
    ids = [i for i in sorted(v.retours, reverse=True) if v.retours[i][1] == "responsable" and i in v.journal.lignes][:MAXI]
    return [{"id": i, "t": v.journal[i]["t"], "attendu": v.retours[i][0], "reveille": v.journal[i]["etat"] in ("réveil", "déjà signalé"), "question": i in v.posees,
             **(v.photos.get(i) or {"recu": [], "niveaux": {n: [float(x), int(m)] for n, x, m in zip(v.noms, v.journal[i]["X"], v.journal[i]["M"])}})} for i in ids]


def essayer(c, L, noms_de, reseau=None, lexiques=None, fabrique=None):
    """c : configuration ; noms_de(racine) -> noms sous lesquels une donnée peut être reconnue ; reseau : poids appris, sinon réseau neuf.
    -> [{id, obtenu (True, False ou None si on ne peut pas savoir), score, raisons, niveaux}]"""
    w, R = fabrique(copy.deepcopy(c)), []
    if w.reseau and reseau:
        if w.reseau.couches != reseau.couches:
            w.reseau.tailler(reseau.couches)
        w.reseau.p = reseau.p
    w.lexiques = {n: x for n, x in (lexiques or {}).items() if n in w.c["entrees"]}
    lire = w.lire
    for z in L:
        w.flux, w.dernier = {n: [] for n in w.noms}, None
        for s, d in z["recu"]:
            w.nourrir(z["t"] + dt.timedelta(seconds=s), {n: x for r, x in d.items() for n in noms_de(r)}, True)
        repris, inconnus = {}, []
        for i, (n, x) in enumerate(w.c["entrees"].items()):
            # un interrupteur ou une habitude ne se relit pas dans les dernières réceptions ; un cas ancien n'a que ses niveaux
            if x["type"] == "manuel" or x.get("mesure") == "inhabituel" or not z["recu"] and x["type"] != "heure":
                if n in z["niveaux"]:
                    repris[i] = z["niveaux"][n]
                elif x["type"] != "manuel":
                    inconnus.append(n)

        def relire(t, fin=False):
            X, M = lire(t, fin)
            for i, (a, b) in repris.items():
                X[i], M[i] = a, b
            return X, M
        w.lire = relire
        r = {"id": z["id"], "obtenu": None, "score": None, "raisons": [], "niveaux": {}}
        if not inconnus:
            l = w.evaluer(z["t"])
            r.update(obtenu=l["etat"] == "réveil", score=None if l["score"] is None else round(float(l["score"]), 3), niveaux={n: round(float(x), 2) for n, x, m in zip(w.noms, l["X"], l["M"]) if m},
                     raisons=w.raisons(l) if w.reseau and l["score"] is not None and z["recu"] else [])
        R.append(r)
    return R


def compter(L, R):
    juges = [(z["attendu"], r["obtenu"]) for z, r in zip(L, R) if r["obtenu"] is not None]
    return {"reussis": sum(a == o for a, o in juges), "total": len(juges), "rates": sum(a and not o for a, o in juges), "inutiles": sum(o and not a for a, o in juges)}


def pour_llm(L, R, maxi=30):
    """Les erreurs d'abord. Des niveaux, jamais un message."""
    K = sorted(zip(L, R), key=lambda k: k[1]["obtenu"] == k[0]["attendu"])
    return [{"niveaux": r["niveaux"], "attendu": "réveiller" if z["attendu"] else "laisser dormir", "obtenu": "réveiller" if r["obtenu"] else "laisser dormir"} for z, r in K if r["obtenu"] is not None][:maxi]


def erreurs(v, maxi=6):
    """Pour la création d'une autre veille : les moments où celle-ci s'est trompée, en niveaux seulement."""
    return [{"niveaux": {n: round(x, 1) for n, (x, m) in z["niveaux"].items() if m}, "attendu": "réveiller" if z["attendu"] else "laisser dormir"} for z in lister(v) if z["attendu"] != z["reveille"]][:maxi]
