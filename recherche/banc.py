"""Banc d'essai d'Awaike : quatre métiers FICTIFS, une personne imparfaite, et des références simples.
python recherche/banc.py [variante…]      (sans rien : toutes)     Environ une minute sur 4 cœurs.
Les graines 0 à 5 servent à mettre au point ; « --juge » prend des graines jamais regardées pendant la mise au point."""
import datetime as dt, multiprocessing as mp, os, sys, time
os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from awaike import _M

V, sim = _M["veilles"], _M["simulation"]
JOUR, SEMAINES = 144, 6
DEBUT = dt.datetime(2026, 1, 5)
PAS = lambda n: [DEBUT + dt.timedelta(minutes=10 * i) for i in range(n)]


def base(tache, entrees, **k):
    return {"tache": tache, "fuseau": "UTC", "besoin": "x", "minimum_informations": 1, "decision": "reseau", "sensibilite": 0.6, "reveil": "application", "repos_minutes": 180, "entrees": entrees, **k}


# ----- quatre métiers : -> configuration, données par pas, vrai besoin par pas, épisodes -----
def incident(g):
    T, ping, lat, tk, y, vrais = sim.flux(g, SEMAINES)
    return {**V.DEMO, "tache": "incident"}, [{"ping": [float(p)], "latence": [float(l)], "tickets": k} for p, l, k in zip(ping, lat, tk)], y, vrais


QUI = ["Bonjour, ", "", "Madame, Monsieur, ", "Pour info : ", "Urgent : ", "Re : "]
GRAVE = ["ma commande est perdue", "je n'ai jamais reçu mon colis", "je demande un remboursement", "c'est une arnaque", "deux prélèvements au lieu d'un", "le paiement est bloqué", "impossible de payer", "la livraison a encore du retard", "votre service est inacceptable"]
BENIN = ["merci, le paiement n'est plus bloqué", "où trouver ma facture", "je voudrais changer mon adresse", "impossible de venir au salon, bonne journée", "colis bien reçu, parfait", "la notice en français s'il vous plaît", "quels sont vos horaires", "merci pour la livraison rapide", "besoin d'un devis urgent", "je souhaite me désabonner de la lettre"]
FIN = ["", ". Merci", ". Cordialement", ". Que faire ?", " depuis hier", " ce matin"]


def clients(g):
    """Des messages dont les mots choisis au départ ne couvrent qu'une partie, et trompent parfois."""
    n = SEMAINES * 7 * JOUR
    dire = lambda L: str(g.choice(QUI)) + str(g.choice(L)) + str(g.choice(FIN))
    M = [[] for _ in range(n)]
    y, vrais, delai = np.zeros(n, bool), [], g.normal(30, 8, n).clip(5)
    for i in np.flatnonzero(g.random(n) < 0.03):
        M[i].append(dire(BENIN))
    for i in np.flatnonzero(g.random(n) < 0.002):                  # une plainte seule n'est pas une vague
        M[i].append(dire(GRAVE))
    for a in np.sort(g.choice(np.arange(100, n - 30, 40), 4 * SEMAINES, replace=False)):
        b = a + int(g.integers(10, 18))
        vrais.append((a, b))
        y[a:b] = True
        for i in g.integers(a, b, g.integers(2, 5)):
            M[i].append(dire(GRAVE))
        if g.random() < 0.5:
            delai[a:b] += g.uniform(20, 60)
    return base("clients", {"messages": {"type": "mots", "mots": ["bloqué", "impossible", "urgent", "inacceptable"], "importance": 0.9, "memoire_minutes": 90}, "delai_reponse": {"type": "metrique", "normal": 30, "alerte": 90, "importance": 0.4}}), [{"messages": m, "delai_reponse": [float(d)]} for m, d in zip(M, delai)], y, vrais


def trafic(g):
    """Des visites qui changent selon l'heure et le week-end. Vrai besoin : elles s'écartent de leur habitude pendant 2 h."""
    n = SEMAINES * 7 * JOUR
    i = np.arange(n)
    v = 1000 * (1 + 0.8 * np.sin((i % JOUR) / JOUR * 2 * np.pi - 2)) * np.where((i // JOUR) % 7 >= 5, 0.55, 1) * np.exp(g.normal(0, 0.08, n))
    v[g.random(n) < 0.004] *= 0.3                                  # une mesure ratée, sans conséquence
    y, vrais = np.zeros(n, bool), []
    for a in np.sort(g.choice(np.arange(3 * JOUR, n - 30, 40), 4 * SEMAINES, replace=False)):
        b = a + int(g.integers(9, 15))
        v[a:b] *= g.choice([0.35, 2.5])
        vrais.append((a, b))
        y[a:b] = True
    return base("trafic", {"visites": {"type": "metrique", "mesure": "inhabituel", "importance": 0.9}, "promotion": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.8}}), [{"visites": [float(x)]} for x in v], y, vrais


def reserve(g):
    """Un stock (ou un disque) qui descend. Vrai besoin : il sera vide dans moins de 12 h. Un niveau bas mais stable n'est rien."""
    n = SEMAINES * 7 * JOUR
    v, y, vrais, x, i = np.zeros(n), np.zeros(n, bool), [], 90.0, 0
    while i < n:
        vite = g.random() < 0.45
        pente = g.uniform(3, 9) / 6 if vite else g.uniform(0.2, 0.7) / 6    # % perdus par pas
        fond, a = 0 if vite else g.uniform(12, 30), i
        while i < n and x > fond:
            v[i] = x
            x -= pente * g.uniform(0.5, 1.5)
            i += 1
        if vite and i < n:
            d = max(a, i - 72)
            vrais.append((d, i))
            y[d:i] = True
        else:
            for _ in range(int(g.integers(20, 120))):
                if i < n:
                    v[i] = x
                    i += 1
        x = g.uniform(80, 100)
    return base("reserve", {"reste": {"type": "metrique", "normal": 40, "alerte": 5, "importance": 0.9}, "livraison": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.8}}), [{"reste": [float(max(0, z + g.normal(0, 0.5)))]} for z in v], y, vrais


METIERS = {f.__name__: f for f in (incident, clients, trafic, reserve)}


# ----- les mêmes, en plus dur : incident et reserve voyaient déjà 100 % des besoins -----
def incident_discret(g):
    """Une panne qui s'installe à moitié : indices plus faibles, une mesure sur cinq perdue, et des pointes sans gravité."""
    cfg, D, y, vrais = incident(g)
    for i, d in enumerate(D):
        d["latence"] = [] if g.random() < 0.2 else [100 + (d["latence"][0] - 100) * 0.45 + float(g.normal(0, 25))]
        if y[i]:
            d["ping"] = [1.0] if g.random() < 0.6 else d["ping"]
            d["tickets"] = d["tickets"] if g.random() < 0.5 else []
    for a in g.choice(len(D) - 4, 2 * SEMAINES, replace=False):    # une pointe d'une demi-heure, sans personne de gêné
        if not y[a:a + 3].any():
            for d in D[a:a + 3]:
                d["latence"] = [float(g.uniform(350, 600))]
    return cfg, D, y, vrais


def reserve_bruyante(g):
    """Un stock mal mesuré, et des descentes rapides qui s'arrêtent d'elles-mêmes."""
    n = SEMAINES * 7 * JOUR
    v, y, vrais, x, i = np.zeros(n), np.zeros(n, bool), [], 90.0, 0
    while i < n:
        genre = g.choice(["vide", "lent", "arret"], p=[0.35, 0.35, 0.3])
        pente, fond, a = (g.uniform(0.2, 0.7) if genre == "lent" else g.uniform(3, 9)) / 6, 0 if genre == "vide" else g.uniform(12, 45), i
        while i < n and x > fond:
            v[i] = x
            x -= pente * g.uniform(0.2, 1.8)
            i += 1
        if genre == "vide" and i < n:
            d = max(a, i - 72)
            vrais.append((d, i))
            y[d:i] = True
        else:
            for _ in range(int(g.integers(20, 120))):
                if i < n:
                    v[i] = x
                    i += 1
        x = g.uniform(80, 100)
    return base("reserve", {"reste": {"type": "metrique", "normal": 40, "alerte": 5, "importance": 0.9}, "livraison": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.8}}), [{"reste": [] if g.random() < 0.15 else [float(max(0, z + g.normal(0, 3)))]} for z in v], y, vrais


DURS = {f.__name__: f for f in (incident_discret, reserve_bruyante)}
TOUS = {**METIERS, **DURS}


# ----- jouer une période -----
def jouer(metier, graine, variante):
    g = np.random.default_rng([graine, list(TOUS).index(metier)])
    cfg, D, y, vrais = TOUS[metier](g)
    cfg = variante.get("cfg", lambda c: c)(cfg)
    v = V.Veille(cfg, essai=True)
    for k, x in variante.get("veille", {}).items():
        setattr(v, k, x)
    if variante.get("prudent"):
        prudent(v)
    if variante.get("muet"):
        v.apprendre = lambda *a, **k: False
    if "seuil" in variante:                                        # référence : une règle à la main, sans réseau
        v._avis = lambda X, M: float((X * M * (v.reseau.signe > 0)).max() >= variante["seuil"])
    h, W, questions, fins = np.random.default_rng(graine + 999), [], 0, {}
    for a, b in vrais:
        fins.setdefault(b, []).append((a, b))
    for i, (t, d) in enumerate(zip(PAS(len(D)), D)):
        for n, L in d.items():
            for z in L[:-1]:
                v.recevoir(t, n, z)
        valeurs = {n: L[-1] for n, L in d.items() if L}
        l, r = v.donner(valeurs, t) if valeurs else v.battre(t)
        for a, b in fins.get(i, ()) if variante.get("oublis") else ():      # une fois sur deux, la personne signale ce qui a été raté
            if h.random() < 0.5 and not any(a <= w < b for w in W):
                try:
                    v.oubli(DEBUT + dt.timedelta(minutes=10 * int(h.integers(a + 2, b))))
                except V.Refus:
                    pass
        repondre = lambda id, vrai: h.random() < 0.7 and v.juger(id, bool(vrai) ^ bool(h.random() < 0.05))      # oublie 3 fois sur 10, se trompe 1 fois sur 20
        if r:
            W.append(i)
            repondre(l["id"], y[i])
        elif i % JOUR == JOUR - 1:
            for z in v.a_relire_un_peu()[:variante.get("questions", 1)]:
                questions += 1
                repondre(z["id"], y[z["id"]])
    m = len(D) // 2                                                # jugé sur la seconde moitié, une fois l'apprentissage lancé
    w, k = [i for i in W if i >= m], [z for z in vrais if z[0] >= m]
    vus = [min((i - a for i in w if a <= i < b), default=None) for a, b in k]
    return np.array([len(k), sum(x is not None for x in vus), sum(not y[i] for i in w), sum(x or 0 for x in vus) * 10, len(v.retours)])


def prevoir(c):
    return {**c, "entrees": {n: {**x, "mesure": "prevision", "dans_minutes": 480, "normal": 50, "alerte": 0} if n == "reste" else x for n, x in c["entrees"].items()}}


def prudent(v):
    """N'adopte un apprentissage que s'il fait mieux que le réseau de départ sur des réponses cachées (validation croisée)."""
    ordinaire, T = v.apprendre, _M["veille"]

    def apprendre(*a, **k):
        avant, mots, version = v.reseau.p, v.lexiques, v.version
        if not ordinaire(*a, **k):
            return False
        ids = sorted(v.retours)
        y = np.array([v.retours[i][0] for i in ids])
        w = np.where(y, v.sensibilite, 1 - v.sensibilite)
        w = w / w.sum()
        P = np.array([v.reseau._avant(v.reseau.p0, v.reseau.entree(v.journal[i]["X"][None], v.journal[i]["M"][None], np.array(v.importances, float)[None], [v.sensibilite]))[1][0] for i in ids])
        depart = float(-(w * np.log(np.clip(np.where(y, P, 1 - P), 1e-3, 1))).sum())
        if T.comparer_tailles(v, [v.reseau.couches])[0]["erreur"] >= depart:
            v.reseau.p, v.lexiques, v.version = avant, mots, version
            return False
        return True
    v.apprendre = apprendre


def nombre(c, n):
    return {**c, "entrees": {k: {**x, "nombre": n} if k == "messages" else x for k, x in c["entrees"].items()}}


VARIANTES = {
    "un indice à fond": {"seuil": 0.95, "muet": 1},
    "sans apprentissage": {"muet": 1},
    "simple somme": {"cfg": lambda c: {**c, "couches": []}},
    "avant cette recherche": {"veille": {"apprend_mots": False, "saisons": False}},
    "+ heure et jour": {"veille": {"apprend_mots": False}},
    "+ mots appris": {"veille": {"saisons": False}},
    "les deux": {},
    "+ prévision": {"cfg": prevoir},
    "+ oublis signalés": {"cfg": prevoir, "oublis": 1},
    "+ deux messages": {"cfg": lambda c: nombre(prevoir(c), 2), "oublis": 1},
    "+ apprentissage vérifié": {"cfg": lambda c: nombre(prevoir(c), 2), "oublis": 1, "prudent": 1},
    "+ deux questions par jour": {"cfg": lambda c: nombre(prevoir(c), 2), "oublis": 1, "questions": 2},
    "+ apprendre à chaque réponse": {"cfg": prevoir, "oublis": 1, "veille": {"tous_les": 1}},
}


def _un(a):
    metier, graine, nom = a
    try:
        return metier, nom, jouer(metier, graine, VARIANTES[nom])
    except Exception as e:
        return metier, nom, repr(e)


def ecart(L):
    """marge à 95 % sur la moyenne"""
    return 2 * float(np.std(L, ddof=1)) / len(L) ** 0.5


def comparer(noms, graines, metiers):
    t = time.time()
    with mp.get_context("fork").Pool(min(4, os.cpu_count()), maxtasksperchild=1) as p:
        R = p.map(_un, [(m, g, n) for m in metiers for g in graines for n in noms], chunksize=1)
    print(f"{len(graines)} périodes de {SEMAINES} semaines par métier, jugées sur la seconde moitié. Vus = besoins signalés à temps.\n")
    print("| Variante | " + " | ".join(f"{m} : vus, inutiles" for m in metiers) + " | Total vus | Total inutiles | Délai |\n|---|" + "---|" * (len(metiers) + 3))
    for n in noms:
        L, tot, periodes = [], np.zeros(5), {}
        for m in metiers:
            z = [r for a, b, r in R if (a, b) == (m, n)]
            faux = [r for r in z if isinstance(r, str)]
            if faux:
                L.append("erreur " + faux[0][:60])
                continue
            for g, x in zip(graines, z):
                periodes[g] = periodes.get(g, 0) + x
            z = sum(z)
            tot += z
            L.append(f"{z[1] / max(1, z[0]):.0%}, {z[2] / len(graines):.1f}")
        print(f"| {n} | " + " | ".join(L) + f" | **{tot[1] / max(1, tot[0]):.0%}** ± {100 * ecart([x[1] / max(1, x[0]) for x in periodes.values()]):.0f} | **{tot[2] / len(graines):.1f}** ± {ecart([x[2] for x in periodes.values()]):.1f} | {tot[3] / max(1, tot[1]):.0f} min |")
    print(f"\n{time.time() - t:.0f} s")


if __name__ == "__main__":
    A = [a for a in sys.argv[1:] if not a.startswith("--")]
    comparer(A or list(VARIANTES), range(200, 210) if "--juge" in sys.argv else range(6), [m for m in METIERS if f"--{m}" in sys.argv] or list(METIERS))
