"""Qui devait parler, dans un groupe ? La formule note chaque candidat seul ; le réseau apprend à la corriger en comparant
les candidats entre eux, à partir de vrais choix (« c'était plutôt à Emma »). Il n'est gardé que s'il la bat sur des débats jamais vus.

  python debat/choix.py choix.json     compare les deux sur un fichier, au format de POST /choix (docs/API.md)"""
import json, os, sys

import numpy as np

NEURONES, PAS, PRUDENCE = 8, 300, 0.03     # prudence : ce que coûte un écart à la formule. Plus haut, il faut plus d'exemples pour s'en éloigner
MAX_EXEMPLES = 1000                        # les plus récents, de chaque sorte
MINIMUM_CHOIX, MINIMUM_DEBATS = 30, 5
MINIMUM_PERSONNE = 5                       # en dessous, le seuil « quelqu'un doit parler » reste celui de la formule
SURETE = 0.95                              # part des tirages où le réseau doit battre la formule pour être gardé


def formule(X, A, S, signe):
    """Note d'un candidat : positive, il veut parler. Un seul besoin fort suffit ; les freins multiplient."""
    X, A, S, h = np.asarray(X, float), np.asarray(A, float), np.asarray(S, float), np.asarray(signe) > 0
    besoin = 1 - np.prod(1 - (X * A)[:, h], 1)
    return 12 * (besoin * np.prod(1 - X[:, ~h] * np.minimum(1, 1.1 * A[:, ~h]), 1) - (0.8 - 0.6 * S))


def envie(note):
    return 1 / (1 + np.exp(-np.clip(note, -30, 30)))


def regard(X, N):
    """Ce que le réseau voit d'un candidat : ses signaux, et leur écart avec ceux des autres candidats."""
    X, N, n = np.asarray(X, float), np.asarray(N, float), len(X)
    if n == 1:
        return np.concatenate([X, 0 * X, [[0.0]]], 1)
    autres = np.array([np.delete(N, i).max() for i in range(n)])
    return np.concatenate([X, X - (X.sum(0) - X) / (n - 1), np.clip((N - autres) / 6, -1, 1)[:, None]], 1)


class Reseau:
    """Note = formule + correction. Sans apprentissage, la correction est nulle : le départ est exactement la formule."""

    def __init__(s, n, p=None):
        g, e = np.random.default_rng(0), 2 * n + 1
        s.p0 = {"U": g.normal(size=(e, NEURONES)) / np.sqrt(e), "u": np.zeros(NEURONES), "V": np.zeros(NEURONES), "W": np.zeros(e), "v": np.zeros(1)}
        s.p = {k: v.copy() for k, v in (p or s.p0).items()}

    def corriger(s, X, N):
        return s._avant(s.p, regard(X, N))[1]

    @staticmethod
    def _avant(p, Z):
        H = np.tanh(Z @ p["U"] + p["u"])
        return H, H @ p["V"] + Z @ p["W"] + p["v"][0]

    def apprendre(s, groupes, seuls):
        """groupes : [(X, notes de la formule, indice choisi ou None)] ; seuls : [(X, notes, rang, oui ou non)], la réponse du joueur réveillé."""
        Z, N, tour, cible, poids = [], [], [], [], []
        for i, (X, n, c) in enumerate(groupes):
            Z.append(regard(X, n)); N.append(n); tour.append(np.full(len(n), i))
            y = np.zeros(len(n))
            if c is not None:
                y[c] = 1
            cible.append(y)
        debut = sum(map(len, N))
        for X, n, k, y in seuls:
            Z.append(regard(X, n)[k:k + 1]); N.append(n[k:k + 1]); cible.append([float(y)])
        Z, N, Y = np.concatenate(Z), np.concatenate(N), np.concatenate(cible)
        tour, G = np.concatenate(tour) if groupes else np.zeros(0, int), len(groupes)
        q = np.full(len(Y), 1 / max(1, G))
        if seuls:                                        # « parle » et « passe » pèsent autant, quel que soit leur nombre ; un vrai choix en dit plus
            oui = Y[debut:] > 0.5
            q[debut:] = np.where(oui, 0.5 / max(1, oui.sum()), 0.5 / max(1, (~oui).sum())) * (0.3 if G else 1)
        seuil = sum(c is None for *_, c in groupes) >= MINIMUM_PERSONNE      # sinon les choix disent qui, jamais s'il fallait parler
        p, m, w = {k: v.copy() for k, v in s.p0.items()}, {k: 0 * v for k, v in s.p0.items()}, {k: 0 * v for k, v in s.p0.items()}
        vides = np.array([c is None for *_, c in groupes], bool)
        for i in range(1, PAS + 1):
            H, c = s._avant(p, Z)
            n = np.clip(N + c, -30, 30)
            P = envie(n)
            if G:                                        # un seul parle, ou personne (note 0)
                e = np.exp(n[:debut])
                P[:debut] = e / (seuil + np.bincount(tour, e, G))[tour]
            d = (P - Y) * q
            if not seuil and G:
                d[:debut][vides[tour]] = 0
            r = (d[:, None] * p["V"]) * (1 - H ** 2)
            grad = {"U": Z.T @ r, "u": r.sum(0), "V": H.T @ d, "W": Z.T @ d, "v": np.array([d.sum()])}
            for k in p:
                grad[k] = grad[k] + PRUDENCE * (p[k] - s.p0[k]) * (1 if k != "v" else 0.1)
                m[k], w[k] = 0.9 * m[k] + 0.1 * grad[k], 0.99 * w[k] + 0.01 * grad[k] ** 2
                p[k] = p[k] - 0.03 * (1 - (i - 1) / PAS) * (m[k] / (1 - 0.9 ** i)) / (np.sqrt(w[k] / (1 - 0.99 ** i)) + 1e-8)
        s.p = p


def choisir(notes):
    """-> rang du candidat retenu, ou None si personne n'a envie de parler"""
    k = int(np.argmax(notes))
    return k if notes[k] > 0 else None


def comparer(n, groupes, seuls, debats_groupes, debats_seuls, plis=5):
    """Chaque débat est jugé par un réseau qui ne l'a pas vu. -> bonnes réponses de la formule et du réseau, et si l'écart est sûr."""
    sur_choix = len(groupes) >= MINIMUM_CHOIX and len(set(debats_groupes)) >= MINIMUM_DEBATS
    L, D = (groupes, debats_groupes) if sur_choix else (seuls, debats_seuls)
    noms = list(dict.fromkeys(D))
    g = np.random.default_rng(0)
    pli = {d: i % plis for i, d in enumerate(g.permutation(np.array(noms, dtype=object)))}
    juste = (lambda x, N: choisir(N) == x[2]) if sur_choix else (lambda x, N: (N[x[2]] > 0) == x[3])
    F, R = np.zeros(len(L)), np.zeros(len(L))
    for k in range(min(plis, len(noms))):
        r = Reseau(n)
        garde = lambda M, E: [x for x, d in zip(M, E) if pli.get(d, -1) != k]
        r.apprendre(garde(groupes, debats_groupes), garde(seuls, debats_seuls))
        for i, (x, d) in enumerate(zip(L, D)):
            if pli[d] == k:
                F[i], R[i] = juste(x, x[1]), juste(x, x[1] + r.corriger(x[0], x[1]))
    if sur_choix:
        w = np.full(len(L), 1 / len(L))
    else:                                                # dire toujours oui ne rapporte que 50 %
        y = np.array([x[3] for x in L], bool)
        w = np.where(y, 0.5 / max(1, y.sum()), 0.5 / max(1, (~y).sum()))
    ecart = np.array([(w * (R - F))[[d == x for d in D]].sum() for x in noms])       # débat par débat : deux tours d'un même débat se ressemblent
    tirages = ecart[g.integers(len(noms), size=(2000, len(noms)))].sum(1)
    surete = float((tirages > 0).mean())
    # moins bien que le hasard : on n'a sans doute envoyé que les erreurs, et n'importe quel réseau semblerait meilleur
    partial = sur_choix and float(w @ F) < np.mean([1 / len(x[1]) for x in L])
    return {"sur": "choix" if sur_choix else "réponses", "exemples": len(L), "debats": len(noms), "depart": round(float(w @ F), 3), "entraine": round(float(w @ R), 3),
            "surete": round(surete, 2), "garde": bool(ecart.sum() > 0 and surete >= SURETE and not partial), "partial": bool(partial)}


def principal(fichier):
    import moteur
    with open(fichier, encoding="utf8") as f:
        d = json.load(f)
    c = moteur.Cerveau(**(moteur.lire_signaux(d["signaux"], d.get("signaux_habituels", True)) if d.get("signaux") else {}))
    print(f"{c.importer(d['choix'])} choix, {len(c.noms)} signaux.")
    r = c.apprendre()
    k = r.get("controle")
    if not k:
        return print("Comparaison impossible :", r["raison"])
    print(f"Sur des parties jamais vues ({k['debats']} parties) : formule {k['depart']:.0%}, réseau {k['entraine']:.0%} de bons choix. Sûreté de l'écart : {k['surete']:.0%}.")
    print("Le réseau bat la formule : il serait gardé." if k["garde"] else "Rien ne prouve que le réseau fait mieux : la formule serait gardée.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    principal(sys.argv[1])
