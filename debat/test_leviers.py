"""Les quatre leviers, et la mesure de ce qu'ils apportent : question du jour, avis d'un LLM, taille du réseau, socle commun entre clients d'accord."""
import copy, datetime as dt, json, os, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from awaike import _M
V, B, S, W, C = (_M[k] for k in ("veilles", "branchements", "socle", "veille", "comptes"))
Refus = _M["moteur"].Refus
CFG = {"tache": "site", "besoin": "Un incident", "minimum_informations": 1, "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "repos_minutes": 0, "entrees": {
    "latence": {"type": "metrique", "normal": 100, "alerte": 700, "importance": 0.9, "fraicheur_minutes": 30}, "tickets": {"type": "mots", "mots": ["lent"], "importance": 0.6, "memoire_minutes": 5}}}
T0 = dt.datetime(2026, 3, 2)
H = lambda h: T0 + dt.timedelta(hours=h)


def refuse(f, mot):
    try:
        f()
    except Refus as e:
        assert mot in str(e), e
    else:
        raise AssertionError(f"aurait dû être refusé : {mot}")


# ----- une question par jour, la plus hésitante -----
def niveau_pour(v, mini, maxi):
    return next(x for x in range(100, 700, 5) if mini < v._avis(np.array([(x - 100) / 600, 0]), np.ones(2)) <= maxi)


with tempfile.TemporaryDirectory() as d:
    v = V.Veille(copy.deepcopy(CFG), d)
    un_peu, presque = niveau_pour(v, 0.2, 0.25), niveau_pour(v, 0.4, 0.5)
    v.donner({"latence": 100}, H(0))
    a = v.donner({"latence": presque, "tickets": "SECRET bonjour"}, H(3))[0]
    v.donner({"latence": un_peu}, H(5))
    assert v.question is None and v.candidat["id"] == a["id"]
    v.garder_donnees()
    v = V.Veille(copy.deepcopy(CFG), d)                         # un déploiement ne fait pas oublier la journée
    v.donner({"latence": 100}, H(25))
    assert v.question["id"] == a["id"] and "Latence" in v.question["raisons"][0] and v.resume()["question"] and v.candidat is None, v.question
    refuse(lambda: v.passer(999), "plus posée")
    v.juger(a["id"], True)
    assert v.question is None and v.retours[a["id"]] == (True, "responsable")
    b = v.donner({"latence": presque}, H(30))[0]
    v.donner({"latence": 100}, H(50))
    v.garder_donnees()
    v = V.Veille(copy.deepcopy(CFG), d)
    assert v.question["id"] == b["id"]
    v.passer(b["id"])
    assert v.question is None and b["id"] not in v.retours
    r = v.donner({"latence": 700}, H(60))[1]                     # juste avant un réveil : le même événement, pas une question
    v.donner({"latence": presque}, H(60) + dt.timedelta(minutes=20))
    assert r and v.candidat is None
print("question du jour : OK")

# ----- l'avis d'un LLM -----
assert B.lire_avis("Relancer.\nAVIS : utile") == ("Relancer.", True) and B.lire_avis("Rien.\n**AVIS : inutile**") == ("Rien.", False)
assert B.lire_avis("Bof\nAVIS : incertain.") == ("Bof", None) and B.lire_avis("L'avis : utile ou non ?") == ("L'avis : utile ou non ?", None)
v = V.Veille(copy.deepcopy(CFG))
r = v.donner({"latence": 700}, H(0))[1]
v.juger(r["reveil"], False, "llm")
x = v.detail()["liste"][0]
assert x["utile"] is None and x["avis_llm"] is False and v.resume()["a_juger"] == 1
v.juger(r["reveil"], True)
v.juger(r["reveil"], False, "llm")
x = v.detail()["liste"][0]
assert x["utile"] is True and x["avis_llm"] is None and v.resume()["a_juger"] == 0 and v.retours[r["reveil"]] == (True, "responsable")
# même réponse, moitié moins de poids : le réseau bouge dans le même sens, mais moins
X, M = np.array([[1., 0]] * 6), np.ones((6, 2))
s = []
for poids in (None, [0.5] * 6):
    n = W.Reseau(CFG)
    n.apprendre(X, M, [0] * 6, [0.9, 0.6], poids=poids)
    s.append(n.score(X[0], M[0], [0.9, 0.6], 0.5))
assert s[0] < s[1] < W.Reseau(CFG).score(X[0], M[0], [0.9, 0.6], 0.5), s
svc = _M["serveur"].Service()
svc.poser({**copy.deepcopy(CFG), "sorties": [{"type": "claude", "consigne": "Que faire ?"}]})
v = svc.veilles["site"]
avant, B.demander_a_claude = B.demander_a_claude, lambda x, r: "Rien de grave.\nAVIS : inutile"
r = svc.traiter("POST", "/veilles/site/donnees", {"valeurs": {"latence": 700}})[1]["reveil"]
for _ in range(100):
    if v.reveils[-1].get("envois"):
        break
    time.sleep(0.05)
assert v.retours[r["reveil"]] == (False, "llm") and v.reveils[-1]["reponse"] == "Rien de grave."
B.demander_a_claude = avant
svc.fermer()
print("avis d'un LLM : OK")


# ----- la taille du réseau -----
def remplir(v, n, besoin, g, auteur="responsable"):
    """Des cas jugés, sans passer par l'horloge."""
    for _ in range(n):
        X = np.round(g.random(2), 3)
        l = dict(id=len(v.journal), t=H(len(v.journal)), X=X, M=np.ones(2), etat="dort", score=v._avis(X, np.ones(2)))
        v.journal.append(l)
        v.juger(l["id"], bool(besoin(X)), auteur)


v = V.Veille(copy.deepcopy(CFG))
remplir(v, 39, lambda X: X[0] > 0.5, np.random.default_rng(1))
assert v.taille_a_essayer() is None
remplir(v, 1, lambda X: X[0] > 0.5, np.random.default_rng(2))
e = v.taille_a_essayer()
assert len(e.retours) == 40 and v.palier == 80 and v.taille_a_essayer() is None
E = lambda ecart, marge: [{"couches": [16], "poids": 9, "erreur": 0.3, "ecart": ecart, "marge": marge}, {"couches": [8], "poids": 5, "erreur": 0.3 - ecart, "ecart": 0, "marge": 0}]
assert not v.adopter_taille(e, E(0.05, 0.04)) and v.reseau.couches == [16] and v.essai_taille["garde"] == [16]      # un écart dans la marge ne suffit pas
version = v.version
assert v.adopter_taille(e, E(0.2, 0.04)) and v.reseau.couches == [8] and v.version > version and v.detail()["apprentissage"]["taille"]["garde"] == [8]
fixe = V.Veille({**copy.deepcopy(CFG), "couches": [8]})
remplir(fixe, 45, lambda X: X[0] > 0.5, np.random.default_rng(3))
assert fixe.taille_a_essayer() is None                          # une taille choisie par la personne n'est pas touchée
R = W.comparer_tailles(e, [[16], [8]])                          # la vraie mesure, sur la copie
assert {tuple(x["couches"]) for x in R} == {(16,), (8,)}
print("taille du réseau : OK")

# ----- le socle commun -----
with tempfile.TemporaryDirectory() as d:
    comptes = C.Comptes(d)
    besoin, g = lambda X: X[0] > 0.45, np.random.default_rng(5)      # chez tous : la latence compte, les tickets non
    K = [comptes.trouver(comptes.creer(f"client {i}")) for i in range(6)]
    for i, k in enumerate(K[:4]):
        c = copy.deepcopy(CFG)
        c["entrees"] = {f"SECRET{i}_b": c["entrees"]["tickets"], f"SECRET{i}_a": c["entrees"]["latence"]} if i % 2 else {f"SECRET{i}_a": c["entrees"]["latence"], f"SECRET{i}_b": c["entrees"]["tickets"]}
        k.poser(c)
        remplir(k.veilles["site"], 40, (lambda X: X[1] > 0.45) if i % 2 else besoin, g)
    attendre = lambda k: (k.envois.submit(lambda: 0).result(), [f.result() for f in [k.envois.submit(time.sleep, 0.05) for _ in range(4)]], k.rafraichir_socle())
    neuf = K[4]
    neuf.poser(copy.deepcopy(CFG))
    n = neuf.veilles["site"]
    juste = lambda v, L=[np.array([a, b]) for a in (0.1, 0.3, 0.7, 0.9) for b in (0.1, 0.9)]: np.mean([(v._avis(X, np.ones(2)) > 0.5) == besoin(X) for X in L])
    depart = juste(n)
    assert n.socle is None and n.version == 0 and all(not k.contributions() for k in K)      # personne n'a dit oui
    for k in K[:3]:
        k.partager(True)
    attendre(neuf)
    assert n.socle is None                                      # trois clients partagent, mais celui-ci n'a pas dit oui
    neuf.partager(True)
    attendre(neuf)
    assert n.socle is not None and n.version == 1 and juste(n) > depart and n.detail()["apprentissage"]["socle"], (depart, juste(n))
    assert "SECRET" not in repr([k.contributions() for k in K]) and {type(z) for k in K for _, L in k.contributions() for l in L for z in l} == {np.ndarray, bool}
    v1 = n.version
    attendre(neuf)
    assert n.version == v1                                      # rien de neuf ailleurs : rien n'est réappris
    n.garder_donnees()
    n2 = V.Veille(copy.deepcopy(CFG), n.dossier, saas=True)
    n2.poser_socle(n.socle)
    assert n2.version == v1 and np.allclose(n2.reseau.p["V"], n.reseau.p["V"])      # ni après un redémarrage

    # l'avis d'un LLM ne part jamais chez les autres
    llm = V.Veille(copy.deepcopy(CFG))
    remplir(llm, 5, besoin, g, "llm")
    assert S.lignes(llm) == []

    # un client retire son accord : ils ne sont plus que deux, la veille repart sans eux
    K[0].partager(False)
    assert not K[0].contributions()
    attendre(neuf)
    assert n.socle is None and n.version == 2 and all(np.array_equal(n.reseau.p[k], n.reseau.p0[k]) for k in n.reseau.p)
    K[0].partager(True)

    # un client qui répond à l'envers est laissé de côté : sans lui, ils ne sont pas trois
    faux = K[5]
    faux.poser(copy.deepcopy(CFG))
    remplir(faux.veilles["site"], 40, lambda X: X.max() < 0.45, g)
    K[2].partager(False)
    faux.partager(True)
    attendre(neuf)
    assert n.socle is None and len(faux.contributions()[0][1]) == 40
    K[2].partager(True)
    attendre(neuf)
    assert len(n.socle[2]) == 120

    # tes propres réponses lui donnent tort : il est écarté
    assert n.socle_actuel() is not None
    remplir(n, 10, lambda X: X[1] > 0.6 and X[0] < 0.45, g)
    assert S.dement(n) and n.socle_actuel() is None

    # une autre forme de veille n'en profite pas ; l'accord survit à un redémarrage ; hors SaaS, rien
    c = copy.deepcopy(CFG)
    c["tache"], c["entrees"]["nuit"] = "autre", {"type": "heure", "plage": "20:00-07:00", "importance": 0.3}
    neuf.poser(c)
    assert neuf.veilles["autre"].socle is None
    relu = _M["serveur"].Service(neuf.dossier, "saas")
    relu.fermer()
    assert relu.accord is True and neuf.sante()["partage"] == {"accord": True}
    refuse(lambda: neuf.partager("oui"), "accord")
    refuse(lambda: _M["serveur"].Service().traiter("POST", "/partage", {"accord": True}), "SaaS")

    # tous rafraîchissent en même temps : aucun verrou croisé
    F = [threading.Thread(target=k.rafraichir_socle) for k in K]
    [f.start() for f in F]
    [f.join(60) for f in F]
    assert not any(f.is_alive() for f in F)
    for k in K:
        k.fermer()
print("socle commun : OK")

# ----- chaque changement aide-t-il ? -----
I = _M["impact"]
assert I._hasard(0, 0) == 1 and I._hasard(5, 5) == 1 and abs(I._hasard(0, 8) - 2 / 256) < 1e-12


def cas(n, besoin, g, llm=None):
    """n réponses d'une personne ; llm : ce qu'un LLM dit d'autres cas, jamais jugés par elle"""
    v = V.Veille(copy.deepcopy(CFG))
    for _ in range(n):
        remplir(v, 1, besoin, g)
        if llm:
            remplir(v, 2, llm, g, "llm")
    return v


tickets = lambda X: X[1] > 0.45                                 # au départ, la veille croit surtout la latence : elle a tout à apprendre
levier = lambda r, nom: next(x for x in r["leviers"] if x["nom"] == nom)
r = I.mesurer(I.copier(cas(80, tickets, np.random.default_rng(1))))
x = levier(r, "reponses")
assert r["jugees"] == 80 and x["verdict"] == "aide" and x["mieux"] > x["moins"] and [z["nom"] for z in r["leviers"]] == ["reponses"], r
x = levier(I.mesurer(I.copier(cas(80, tickets, np.random.default_rng(2), llm=lambda X: not tickets(X)))), "llm")
assert x["verdict"] == "gene" and sum(x["sans"].values()) < sum(x["avec"].values()), x      # un LLM qui répond à l'envers est démasqué
x = levier(I.mesurer(I.copier(cas(40, tickets, np.random.default_rng(3), llm=tickets))), "llm")
assert x["verdict"] != "gene", x
with tempfile.TemporaryDirectory() as d:
    v = V.Veille(copy.deepcopy(CFG), d)
    remplir(v, 19, tickets, np.random.default_rng(4))
    assert v.impact_a_mesurer() is None
    v.donner({"latence": 100}, H(500))
    i = v.journal.derniers(1)[0]["id"]
    v.question = {"id": i}
    v.juger(i, False, "llm")
    assert v.impact_a_mesurer() is None                         # l'avis d'un LLM ne juge personne
    v.juger(i, True)
    e = v.impact_a_mesurer()
    assert len(e.L) == 20 and sum(l.question for l in e.L) == 1 and e.llm == [(False, True)] and v.a_mesurer == 40 and v.impact_a_mesurer() is None
    v.impact = {**I.mesurer(e), "t": 0}
    v.garder_donnees()
    w = V.Veille(copy.deepcopy(CFG), d)
    assert w.posees == {i} and w.avis_llm == {i: False} and w.retours[i] == (True, "responsable") and w.a_mesurer == 40
    assert w.detail()["apprentissage"]["impact"] == json.loads(json.dumps(v.impact)) and {x["nom"] for x in w.impact["leviers"]} == {"reponses", "question"}
a = {"jugees": 30, "leviers": [{"nom": "llm", "avec": {"inutiles": 1, "rates": 0}, "sans": {"inutiles": 5, "rates": 1}, "mieux": 5, "moins": 0, "verdict": "incertain"}], "llm": {"compares": 4, "d_accord": 3}}
assert I.reunir([a, None]) is None
z = I.reunir([a, a])                                            # seules, elles ne prouvent rien ; ensemble, si
assert z["leviers"][0]["verdict"] == "aide" and z["leviers"][0]["sans"] == {"inutiles": 10, "rates": 2} and z["jugees"] == 60 and z["llm"] == {"compares": 8, "d_accord": 6} and a["leviers"][0]["mieux"] == 5
print("mesure de l'impact : OK")
