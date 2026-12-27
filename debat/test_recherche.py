"""Habitudes par heure et jour, prévision, mots appris, oublis, passé rejoué, raisons en clair."""
import datetime as dt, json, math, os, sys, tempfile, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from awaike import Awaike, Refus, _M
V, B = _M["veilles"], _M["branchements"]
T0 = dt.datetime(2026, 1, 5)
base = lambda E, **k: {"tache": "t", "fuseau": "UTC", "besoin": "Préviens-moi.", "minimum_informations": 1, "decision": "reseau", "sensibilite": 0.6, "reveil": "application", "repos_minutes": 120, "entrees": E, **k}


def refuse(f, morceau=""):
    try:
        f()
    except Refus as e:
        assert morceau in str(e), e
        return
    raise AssertionError("aurait dû être refusé")


# ----- habitudes : trois fois plus de visites le jour que la nuit -----
g = np.random.default_rng(3)
v = V.Veille(base({"visites": {"type": "metrique", "mesure": "inhabituel", "importance": 0.9}}), essai=True)
jour = lambda i: 1000 * (1 + 0.8 * math.sin(i % 48 / 48 * 2 * math.pi - 2)) * math.exp(g.normal(0, 0.05))
for i in range(48 * 14):
    v.donner({"visites": jour(i)}, T0 + dt.timedelta(minutes=30 * i))
assert sum(l["etat"] == "réveil" for l in v.journal.lignes.values()) <= 1
i = 48 * 14 + 4                                     # à 2 h du matin, le niveau normal de midi est anormal
e, r = v.donner({"visites": 1000}, T0 + dt.timedelta(minutes=30 * i))
assert r and "d'habitude à cette heure" in r["raisons"][0], (e, r)
print("habitudes : OK,", r["raisons"][0])

# ----- quatre semaines à la minute : la mémoire reste bornée et l'évaluation rapide -----
v = V.Veille(base({"x": {"type": "metrique", "mesure": "inhabituel", "importance": 0.9}}), essai=True)
v.flux["x"] = [(T0 + dt.timedelta(minutes=k), 5.0 + k % 7) for k in range(40000)]
v.donner({"x": 6}, T0 + dt.timedelta(minutes=40001))
assert len(v.flux["x"]) < 8000 and (v.flux["x"][-1][0] - v.flux["x"][0][0]).days >= 26, len(v.flux["x"])
t = time.perf_counter()
for k in range(20):
    v.donner({"x": 6}, T0 + dt.timedelta(minutes=40002 + k))
print(f"mémoire bornée : OK, {len(v.flux['x'])} valeurs, {(time.perf_counter() - t) * 50:.0f} ms par évaluation")

# ----- prévision -----
stock = {"stock": {"type": "metrique", "mesure": "prevision", "normal": 30, "alerte": 0, "dans_minutes": 600, "importance": 0.9}}
v = V.Veille(base(stock), essai=True)
r = [v.donner({"stock": 100 - 5 * k}, T0 + dt.timedelta(hours=k))[1] for k in range(18)]
k = next(k for k, x in enumerate(r) if x)
assert 7 <= k <= 11 and "à ce rythme" in r[k]["raisons"][0], k       # vide à la vingtième heure : prévenu bien avant
v = V.Veille(base(stock), essai=True)
assert not any(v.donner({"stock": 15}, T0 + dt.timedelta(hours=k))[1] for k in range(40)), "bas mais stable"
refuse(lambda: V.verifier(base({"stock": {**stock["stock"], "dans_minutes": 1}})), "dans_minutes")
print(f"prévision : OK, prévenu {20 - k} h avant, {r[k]['raisons'][0]}")

# ----- plusieurs messages -----
mots = lambda n: V.Veille(base({"m": {"type": "mots", "mots": ["retard"], "nombre": n, "importance": 0.9, "memoire_minutes": 60}}), essai=True)
v = mots(3)
L = [v.donner({"m": f"encore du retard {k}"}, T0 + dt.timedelta(minutes=k))[0]["X"][0] for k in range(3)]
assert [round(x, 2) for x in L] == [0.11, 0.44, 1], L
v = mots(2)
assert not v.donner({"m": "du retard"}, T0)[1] and v.donner({"m": "retard encore"}, T0 + dt.timedelta(minutes=9))[1]
for n in (0, 21, True, 1.5):
    refuse(lambda: V.verifier(base({"m": {"type": "mots", "mots": ["a"], "nombre": n, "importance": 0.9}})), "nombre")
print("plusieurs messages : OK")

# ----- mots appris, conservés, liés à la version, puis oubli -----
with tempfile.TemporaryDirectory() as d:
    a = Awaike(d)
    c = base({"messages": {"type": "mots", "mots": ["bloqué"], "importance": 0.9, "memoire_minutes": 30}}, tache="clients", repos_minutes=1)
    a.veille(c)
    v = a.service.veilles["clients"]
    t = V.MAINTENANT() - dt.timedelta(days=1)
    for k in range(12):
        t += dt.timedelta(minutes=40)
        perdu = ["mon colis est perdu, remboursez-moi", "encore un colis perdu", "colis perdu depuis lundi", "où est mon colis, il est perdu ?"]
        regle = ["paiement plus bloqué, merci beaucoup", "ce n'est plus bloqué, merci", "plus bloqué du tout, parfait", "merci, compte plus bloqué"]
        for texte, vrai in ((perdu[k % 4], True), (regle[k % 4], False)):
            t += dt.timedelta(minutes=40)
            v.donner({"messages": texte}, t)
            v.juger(len(v.journal) - 1, vrai)
    assert v.version >= 1 and v.lexiques["messages"]
    n = v.donner({"messages": "bonjour, votre livreur a perdu mon colis"}, t + dt.timedelta(minutes=40))[0]
    m = v.donner({"messages": "bonne nouvelle, la carte n'est plus bloquée, merci"}, t + dt.timedelta(minutes=80))[0]
    assert n["score"] > 0.5 > m["score"], (n, m)
    vus = v.mots_appris()["messages"]
    assert any("colis" in x or "perdu" in x for x in vus["annoncent"]) and any("merci" in x for x in vus["rassurent"]), vus
    r, version = v.reveils[-1]["raisons"], v.version
    a.fermer()
    a = Awaike(d)
    w = a.service.veilles["clients"]
    assert w.version == version and w.lexiques == v.lexiques and len(w.textes) == len(v.textes)
    w.revenir(0)
    assert not w.lexiques
    w.revenir(version)
    assert w.lexiques == v.lexiques
    h = a.veille(c)
    q = t + dt.timedelta(minutes=100)
    avant = len(w.retours)
    refuse(lambda: h.oubli(dt.datetime(2020, 1, 1)), "aucune évaluation")
    w.donner({"messages": "bonjour"}, q + dt.timedelta(days=0, hours=3))
    h.oubli((q + dt.timedelta(hours=3, minutes=10)).replace(tzinfo=dt.timezone.utc))
    assert len(w.retours) == avant + 1
    a.fermer()
print("mots appris : OK,", vus, r)

# ----- rejouer le passé -----
debut = dt.datetime.now().replace(microsecond=0) - dt.timedelta(days=20)
lignes = ["Date;Visites;Messages"] + [f"{(debut + dt.timedelta(hours=k)):%d/%m/%Y %H:%M};{'9 500' if k in (300, 400) else 1000 + k % 24 * 10 + k % 7},5;{'tout est en panne' if k == 300 else ''}" for k in range(460)] + ["n'importe quoi;12;", "01/01/2026 10:00;pas un nombre;"]
with tempfile.TemporaryDirectory() as d:
    a = Awaike(d)
    c = base({"visites": {"type": "metrique", "mesure": "inhabituel", "importance": 0.9}, "messages": {"type": "mots", "mots": ["panne"], "importance": 0.7}}, tache="p", fuseau="Europe/Paris", sorties=[{"type": "webhook", "adresse": "http://127.0.0.1:9/x"}])
    h = a.veille(c)
    x = h.passe("\n".join(lignes))
    assert (x["lignes"], x["ignorees"], x["garde"]) == (460, 2, False) and 1 <= x["reveils"] <= 3 and h.etat()["reveils"] == 0, x
    assert h.etat()["vierge"]
    y = h.passe("\n".join(lignes), garder=True)
    e = h.etat()
    assert y["reveils"] == x["reveils"] == e["reveils"] == e["a_juger"] and not e["vierge"] and e["liste"][0]["envoi"] == "passé"
    refuse(lambda: h.passe("\n".join(lignes), garder=True), "déjà reçu")
    h.retour(e["liste"][0]["reveil"], True)
    a.fermer()
    a = Awaike(d)
    e = a.service.veilles["p"]
    assert len(e.reveils) == y["reveils"] and len(e.flux["visites"]) > 400 and len(e.retours) == 1      # et la veille continue
    h = a.veille(c)
    for t, m in (("", "CSV"), ("a;b\n1;2", "colonne"), ("date;visites\nx;y", "lisible"), ("date;visites\n2999-01-01;5", "futures")):
        refuse(lambda: h.passe(t), m)
    a.fermer()
print("passé rejoué : OK,", {k: y[k] for k in ("lignes", "ignorees", "reveils", "par_semaine")})
t = time.perf_counter()
a = Awaike()
h = a.veille(c)
h.passe("\n".join(["date,visites"] + [f"{(debut - dt.timedelta(days=60) + dt.timedelta(minutes=10 * k)).isoformat()},{k % 144}" for k in range(9999)]))
print(f"10 000 lignes en {time.perf_counter() - t:.0f} s")

# ----- par HTTP -----
urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
u = a.tableau(port=0)


def post(q, x):
    try:
        with urllib.request.urlopen(urllib.request.Request(u + q, json.dumps(x).encode())) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


code, r = post("proposer", {"phrase": "Préviens-moi si les ventes chutent"})
assert code == 200 and "ventes" in r["config"]["entrees"] and post("veilles", r["config"])[0] == 201
assert post("proposer", {"phrase": ""})[0] == 400 and post("proposer", {"phrase": 3})[0] == 400
nom = r["config"]["tache"]
assert post(f"veilles/{nom}/oubli", {"quand": "x"})[0] == 400 and post("veilles/rien/passe", {"texte": "a"})[0] == 400
post(f"veilles/{nom}/donnees", {"valeurs": {"ventes": 5}})
assert post(f"veilles/{nom}/oubli", {})[0] == 200
assert B.message(v.reveils[-1]).count("\n") >= 1
a.fermer()
print("HTTP : OK")
