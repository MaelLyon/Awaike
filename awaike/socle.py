"""Le socle commun : une veille neuve part des réponses d'autres clients, s'ils sont d'accord et si elle leur ressemble.
Ce qui sert : le genre de chaque indice, son niveau de 0 à 1 (arrondi au dixième), et « utile » ou « inutile ». Jamais un nom, un texte, un mot, une adresse ou une date.
Rien n'est recopié : chaque réponse reste dans le dossier de son client, et sort du calcul dès qu'il retire son accord.
Mesures : docs/RECHERCHE.md."""
import json, os, sys, time

import numpy as np
import veille
from moteur import Refus

CONTRIBUTEURS, PAR_CLIENT = 3, 50                   # clients différents nécessaires ; réponses gardées pour chacun
MASSE, MOITIE, JUGE_APRES = 3.0, 20, 6              # poids du socle ; réponses propres qui le réduisent de moitié ; réponses propres pour le juger
TOUTES_LES_HEURES = 6


def genre(x):
    """Ce que mesure un indice, sans rien dire de quoi."""
    return x["type"], x.get("mesure", "valeur") if x["type"] == "metrique" else "", x.get("effet", "hausse"), x.get("nombre", 1) > 1


def ordre(c):
    """Les indices rangés par genre, puis du plus au moins important : deux veilles qui se ressemblent se lisent alors dans le même ordre."""
    E = list(c["entrees"].values())
    return sorted(range(len(E)), key=lambda i: (genre(E[i]), -E[i].get("importance", 0), i))


def signature(c):
    E = list(c["entrees"].values())
    return tuple(genre(E[i]) for i in ordre(c))


def lignes(v):
    """Les réponses d'une personne, jamais celles d'un LLM, dans l'ordre commun."""
    o = ordre(v.c)
    return [(np.round(v.journal[i]["X"][o], 1), v.journal[i]["M"][o].copy(), utile) for i, (utile, auteur) in sorted(v.retours.items())
            if auteur == "responsable" and i in v.journal.lignes and v.journal[i]["score"] is not None][-PAR_CLIENT:]


def coherentes(L, r, A, S):
    """Des réponses à l'envers (utile quand tout va bien) gâcheraient le départ des autres : elles sont laissées de côté."""
    y = np.array([u for *_, u in L], bool)
    if min(y.sum(), (~y).sum()) < 2:
        return False
    P = _avis(r, r.p0, L, A, S)
    return P[y].mean() > P[~y].mean()


def _avis(r, p, L, A, S):
    X, M = np.array([x for x, *_ in L]), np.array([m for _, m, _ in L])
    return r._avant(p, r.entree(X, M, np.tile(np.asarray(A, float), (len(L), 1)), np.full(len(L), S)))[1]


def reunir(v, clients):
    """clients : [[réponses]], une liste par client, dans l'ordre commun -> (X, M, Y) dans l'ordre de cette veille, ou None"""
    retour = np.argsort(ordre(v.c))
    r, G = veille.Reseau(v.c), []
    for L in clients:
        L = [(x[retour], m[retour], u) for x, m, u in L[-PAR_CLIENT:]]
        if L and coherentes(L, r, v.importances, v.sensibilite):
            G.append(L)
    if len(G) < CONTRIBUTEURS:
        return None
    L = [z for g in G for z in g]
    return np.array([x for x, *_ in L]), np.array([m for _, m, _ in L]), np.array([float(u) for *_, u in L])


def dement(v):
    """Tes propres réponses donnent-elles tort au socle ? Il est alors écarté."""
    L = [(v.journal[i]["X"], v.journal[i]["M"], u) for i, (u, _) in v.retours.items() if i in v.journal.lignes]
    if len(L) < JUGE_APRES:
        return False
    y = np.array([u for *_, u in L], bool)
    q = np.where(y, v.sensibilite, 1 - v.sensibilite)
    r = veille.Reseau(v.c)

    def erreur(p):
        P = _avis(r, p, L, v.importances, v.sensibilite)
        return float(-(q * np.log(np.clip(np.where(y, P, 1 - P), 1e-3, 1))).sum())
    depart = erreur(r.p0)
    r.apprendre([], [], [], v.importances, socle=(*v.socle, MASSE))
    return erreur(r.p) > depart


class Socle:
    """À mélanger avec Service. « voisins » est posé par comptes.py : sans lui (local, code), il n'y a personne avec qui partager."""
    voisins = None

    def _init_socle(s):
        s.accord, s.socle_vu = None, 0
        f = s.dossier and os.path.join(s.dossier, "partage.json")
        if f and os.path.exists(f):
            try:
                with open(f, encoding="utf8") as g:
                    s.accord = json.load(g).get("accord") is True
            except (ValueError, AttributeError):
                s.accord = False                            # dans le doute, rien n'est partagé

    def partager(s, accord):
        if not isinstance(accord, bool):
            raise Refus("« accord » doit être true ou false")
        if not s.voisins:
            raise Refus("le socle commun n'existe qu'en SaaS : ici, il n'y a pas d'autre client")
        with s.verrou:
            s.accord = accord
            if s.dossier:
                f = os.path.join(s.dossier, "partage.json")
                with open(f + ".tmp", "w", encoding="utf8") as g:
                    json.dump({"accord": accord, "quand": round(time.time())}, g)
                os.replace(f + ".tmp", f)
            s._bouge()
        s.envois.submit(s.rafraichir_socle)

    def contributions(s):
        """[(signature, réponses)] de ce client, ou rien sans son accord."""
        with s.verrou:
            return [(signature(v.c), lignes(v)) for v in s.veilles.values() if s.accord and not v.essai and v.reseau]

    def socle_pour(s, v):
        """Lit les autres clients un par un, sans jamais tenir deux verrous à la fois."""
        if not (s.accord and s.voisins and v.reseau):
            return None
        sig, C = signature(v.c), []
        for x in s.voisins():
            L = [z for t, L in x.contributions() if t == sig for z in L]
            if L:
                C.append(L)
        return reunir(v, C) if len(C) >= CONTRIBUTEURS else None

    def rafraichir_socle(s, noms=None):
        """Hors du verrou. Un accord donné ou retiré ailleurs se voit ici, et la veille réapprend sans ce qui a été retiré."""
        with s.verrou:
            if s.ferme:
                return
            L = [v for n, v in s.veilles.items() if not v.essai and v.reseau and (noms is None or n in noms)]
        for v in L:
            try:
                n = s.socle_pour(v)
                with s.verrou:
                    if s.veilles.get(v.nom) is v and not s.ferme and v.poser_socle(n):
                        s._bouge()
            except Exception as e:                          # le socle est un plus : son échec n'arrête rien
                print("socle de", v.nom, ":", repr(e), file=sys.stderr)

    def _tour_socle(s):
        """Appelé par l'horloge, avec le verrou."""
        if not s.ferme and s.voisins and s.accord is not None and (not s.socle_vu or time.monotonic() - s.socle_vu >= 3600 * TOUTES_LES_HEURES):
            s.socle_vu = time.monotonic()
            s.envois.submit(s.rafraichir_socle)
