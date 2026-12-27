"""python debat/test_variantes.py : plusieurs mesures d'un même message, configurations d'essai en parallèle, comparaison, adoption.
Le modèle de langue est remplacé par un faux, sauf avec « --modele » (il faut alors awaike[texte] et le modèle déjà téléchargé)."""
import copy, datetime as dt, http.client, importlib.util, json, os, sys, tempfile, threading, time, types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import Awaike, Refus, _M

V, W, X, B, serveur, comptes = (_M[k] for k in ("veilles", "variantes", "texte", "branchements", "serveur", "comptes"))
VRAI = "--modele" in sys.argv


def refuse(f, morceau=""):
    try:
        f()
    except Refus as e:
        assert morceau in str(e), e
        return
    raise AssertionError("aurait dû être refusé")


if not VRAI:                                                # faux sens : trois directions, une par idée
    def faux(x):
        s = V.veille.simple(x)
        v = np.array([any(k in s for k in L) for L in (("furieux", "inadmissible", "colere"), ("urgent", "arret", "immediat"), ("merci", "rien de presse"))] + [0.3], float)
        return v / np.linalg.norm(v)
    X._vec, X.precharger = faux, lambda L: None
    X.rapide.cache_clear()
    V.sens_disponible = lambda: True
    trouve = importlib.util.find_spec
    importlib.util.find_spec = lambda n, *a: True if n == "sentence_transformers" else trouve(n, *a)

T0 = V.MAINTENANT().replace(microsecond=0) - dt.timedelta(days=10)
h = lambda n: T0 + dt.timedelta(hours=n)
COMMUN = {"fuseau": "UTC", "minimum_informations": 1, "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "repos_minutes": 60}

# ----- un message, trois mesures -----
P = _M["sens"].TOUTES_PRETES
TROIS = {"tache": "atelier", "besoin": "Un client en colère, en urgence, sur la presse", **COMMUN, "entrees": {
    "colere": {"type": "texte", "message": "tickets", "cherche": P["colere"]["cherche"], "contraire": P["colere"]["contraire"], "importance": 0.7, "memoire_minutes": 120},
    "urgence": {"type": "texte", "message": "tickets", "cherche": P["urgence"]["cherche"], "contraire": P["urgence"]["contraire"], "importance": 0.7, "memoire_minutes": 120},
    "presse": {"type": "mots", "message": "tickets", "mots": ["presse hydraulique"], "importance": 0.7, "memoire_minutes": 120}}}
v = V.Veille(TROIS)
e, r = v.donner({"tickets": "Je suis furieux, la presse hydraulique est à l'arrêt, c'est urgent, il faut venir immédiatement"}, h(0))
assert r and min(e["X"]) > 0.5 and all(len(f) == 1 for f in v.flux.values()), e
assert len(r["raisons"]) == 1 and r["raisons"][0].startswith(("Colere", "Urgence", "Presse")), r["raisons"]
v = V.Veille(TROIS)
v.donner({"tickets": "Je suis furieux, c'est inadmissible"}, h(0))
e, r = v.donner({"tickets": "Bon de commande pour la presse hydraulique"}, h(0.1))
assert (VRAI or not r) and not (e["X"][0] > 0.5 and e["X"][2] > 0.5), ("deux messages différents ne se mélangent pas", e)
REGLE = {**TROIS, "decision": "regle", "repos_minutes": 0, "regle": {"toutes": [{"entree": n, "si": ">", "valeur": 0.5} for n in TROIS["entrees"]]}}
V.verifier(REGLE)
v = V.Veille(REGLE)
assert not v.donner({"tickets": "Je suis furieux, il faut venir immédiatement, c'est urgent"}, h(0))[1] and not v.donner({"tickets": "Bon de commande pour la presse hydraulique"}, h(0.1))[1], "la règle ne mélange pas deux messages"
e, r = v.donner({"tickets": "Je suis furieux, la presse hydraulique est à l'arrêt, c'est urgent, il faut venir immédiatement"}, h(0.2))
assert r and r["raisons"][0].startswith("Colere, Urgence, Presse : « Je suis furieux, la presse"), (e, r)
v = V.Veille({**REGLE, "regle": {"une": REGLE["regle"]["toutes"]}})
assert v.donner({"tickets": "Bon de commande pour la presse hydraulique"}, h(0))[1]
refuse(lambda: V.verifier({**REGLE, "regle": {"toutes": [{"entree": "presse", "si": ">", "valeur": 0.5, "pendant_minutes": 5}]}}), "pendant_minutes")
refuse(lambda: V.verifier({**REGLE, "regle": {"toutes": [{"entree": "inconnue", "si": ">", "valeur": 0.5}]}}), "inconnue")
v = V.Veille(TROIS)
v.donner({"colere": "même message", "urgence": "même message"}, h(0))
assert [len(f) for f in v.flux.values()] == [1, 1, 1]
L, _ = V.lire_passe(f"date;tickets\n{h(0).isoformat()};bonjour", v.c)
assert L[0][1] == {"tickets": "bonjour"}
refuse(lambda: V.verifier({**TROIS, "entrees": {n: {**x, "source": {"type": "rss", "adresse": "https://a.fr"}} for n, x in TROIS["entrees"].items()}}), "qu'une source")
refuse(lambda: V.verifier({**TROIS, "entrees": {**TROIS["entrees"], "m": {"type": "metrique", "normal": 0, "alerte": 1, "importance": 0.5, "message": "tickets"}}}), "message")
m = "Bonjour, je suis en colère contre moi-même"
avant = v._niveau("colere", v.c["entrees"]["colere"], m)
apres = v.corriger_mesure({"entree": "colere", "texte": m, "oui": False})
assert avant > 0.5 >= apres and v.c["entrees"]["colere"]["corrections"] == {m: False}, (avant, apres)
assert v.corriger_mesure({"entree": "colere", "texte": m, "oui": True}) > 0.5 and v.c["entrees"]["colere"]["corrections"] == {m: True}
v = V.Veille(REGLE)
v.donner({"tickets": "Je suis furieux"})
v.donner({"tickets": "Merci, tout va bien"})
assert v.mesures()["colere"]["texte"] == "Je suis furieux" and v.mesures()["urgence"]["texte"] == "Merci, tout va bien", "on corrige le message qui explique le niveau affiché"
refuse(lambda: v.corriger_mesure({"entree": "presse", "texte": m, "oui": True}), "mesure de sens")
n = V.essayer_mesures({"entrees": TROIS["entrees"], "texte": "La presse hydraulique est à l'arrêt"})["niveaux"]
assert n["presse"] == 1 and n["urgence"] > 0.5 > n["colere"], n
print("un message, trois mesures : OK", n)

# ----- variantes en direct -----
D = tempfile.mkdtemp()
a = Awaike(D)
CFG = {"tache": "site", "besoin": "Le site va mal", **COMMUN, "entrees": {
    "latence": {"type": "metrique", "normal": 100, "alerte": 1000, "importance": 0.8, "source": {"type": "json", "adresse": "http://127.0.0.1:9/x", "entetes": {"X-Cle": "secret123"}, "toutes_les_minutes": 30}},
    "tickets": {"type": "mots", "mots": ["panne", "lent"], "importance": 0.8, "memoire_minutes": 60}},
    "sorties": [{"type": "webhook", "adresse": "http://127.0.0.1:9/confidentiel"}], "repos_minutes": 0}
site = a.veille(CFG)
vv = a.service.veilles["site"]
envois = []
a.service._suite = lambda v, r: envois.append((v, r)) if r else None
s1 = site.essayer("plus sensible", {"sensibilite": 1, "entrees": {"latence": {"alerte": 300}}}, note="prévenir plus tôt")
t = site.variantes()["variantes"][0]
assert [(c["entree"], c["cle"], c["apres"]) for c in t["changements"]] == [(None, "sensibilite", 1), ("latence", "alerte", 300)] and t["pareille"]
assert "secret123" not in json.dumps(site.variantes()) and "confidentiel" not in json.dumps(site.variantes())
refuse(lambda: site.essayer("rien", {}), "identique")
refuse(lambda: site.essayer("x", {"entrees": {"latence": {"fraicheur_minutes": 5}}}), "périmée")
refuse(lambda: site.essayer("x", {"entrees": {"cpu": {"type": "metrique", "normal": 0, "alerte": 1, "importance": 0.5}}}), "ne recevrait rien")
refuse(lambda: site.essayer("x", {"entrees": {"latence": {"type": "mots", "mots": ["a"], "normal": None, "alerte": None}}}), "ne recevrait rien")
site.donner(latence=100)
assert site.donner(latence=420, tickets="bonjour") is None
site.donner(latence=1000, tickets="c'est lent")
t = site.variantes()
x = t["variantes"][0]
assert x["direct"]["reveils"] > x["service"]["reveils"] and all(z[0] is vv for z in envois) and envois, (x["direct"], x["service"], len(envois))
print("en direct :", x["direct"], "en service :", x["service"])

# désaccord, sur une veille calme
b = Awaike(tempfile.mkdtemp())
calme = b.veille({**CFG, "tache": "calme", "sorties": [], "repos_minutes": 60, "entrees": {"latence": {"type": "metrique", "normal": 100, "alerte": 1000, "importance": 0.8}}})
i1 = calme.essayer("seuil plus bas", {"entrees": {"latence": {"alerte": 300}}})
i2 = calme.essayer("encore plus bas", {"entrees": {"latence": {"alerte": 250}}})
assert calme.donner(latence=320) is None
t = calme.variantes()
assert len(t["desaccords"]) == 1 and set(t["desaccords"][0]["variantes"]) == {"seuil plus bas", "encore plus bas"} and "320" in t["desaccords"][0]["raisons"][0], t["desaccords"]
b.service.fermer() if hasattr(b.service, "fermer") else None
b2 = Awaike(b.service.dossier)                              # après un redémarrage, la question est toujours là
calme2 = V and b2.service.veilles["calme"]
t2 = W.tableau(calme2)
assert [d["id"] for d in t2["desaccords"]] == [t["desaccords"][0]["id"]] and len(t2["variantes"]) == 2 and t2["variantes"][0]["direct"]["reveils"] == 1 and t2["recu"] == 1, t2
calme2.juger(t["desaccords"][0]["id"], True)
t2 = W.tableau(calme2)
assert not t2["desaccords"] and t2["variantes"][0]["direct"]["vus"] == 1 and t2["variantes"][0]["service"] == {"reveils": 0, "vrais": 1, "vus": 0, "inutiles": 0, "sans_reponse": 0}, t2["variantes"][0]
print("désaccord, redémarrage, réponse : OK")

# les variantes ne changent rien à la veille en service, et coûtent peu
g = np.random.default_rng(3)
seule, suivie = V.Veille({**CFG, "sorties": []}), V.Veille({**CFG, "sorties": []})
for k in range(5):
    c = W.verifier_variante(suivie, W.appliquer(W.sans_branchements(suivie.c), {"sensibilite": 0.1 + k / 5}))
    suivie.variantes[f"v{k}"] = V.Veille(c, ombre=True)
    suivie.variantes[f"v{k}"].infos = {"nom": str(k), "creee": 0}
durees, S = [0, 0], []
for i in range(400):
    d = {"latence": float(g.integers(50, 1100)), **({"tickets": "panne"} if g.random() < 0.2 else {})}
    for j, z in enumerate((seule, suivie)):
        t = time.perf_counter()
        S.append(z.donner(d, h(i / 6))[0]["score"])
        durees[j] += time.perf_counter() - t
    if i % 9 == 0:
        for z in (seule, suivie):
            z.juger(i, d["latence"] > 700)
assert S[::2] == S[1::2] and seule.version == suivie.version > 0
assert all(c.reseau.p is suivie.reseau.p for c in suivie.variantes.values())
print(f"cinq variantes : mêmes décisions en service, {1000 * durees[0] / 400:.1f} ms par envoi sans, {1000 * durees[1] / 400:.1f} ms avec")


# ----- comparer sur le passé -----
def passe(jours=20):
    """Une panne tous les deux jours (latence et ticket) ; chaque nuit, une sauvegarde ralentit le site sans que personne ne s'en plaigne."""
    L, J = [], []
    for i in range(jours * 24 * 2):
        t, panne, nuit = V.MAINTENANT() - dt.timedelta(days=jours) + dt.timedelta(minutes=30 * i), i % 96 == 60, i % 48 == 5
        L.append((t, {"latence": 900.0 if panne else 750.0 if nuit else 120.0}))
        if panne:
            L.append((t, {"tickets": "le site est en panne"}))
        if panne or nuit:
            J.append((t, panne))
    return L, J


def nourrir(v, L, J):
    """Une veille qui a vraiment vécu ce passé."""
    J = dict(J)
    for i, (t, d) in enumerate(L):
        v._archiver(t, d)
        v.nourrir(t, d)
        if i + 1 == len(L) or L[i + 1][0] != t:
            e = v.battre(t)[0]
            if t in J:
                v.juger(e["id"], J[t])


c = Awaike(tempfile.mkdtemp())
hist = c.veille({**CFG, "tache": "hist", "sensibilite": 0.7})
hv = c.service.veilles["hist"]
L, J = passe()
nourrir(hv, L, J)
hist.essayer("deux indices", {"entrees": {"latence": {"normal": 700, "alerte": 1500}}})
t = time.perf_counter()
autre = hist.essayer("trois mesures", {"entrees": {"tickets": None, "panne": {"type": "mots", "message": "tickets", "mots": ["panne"], "importance": 0.8}, "plainte": {"type": "mots", "message": "tickets", "mots": ["remboursement"], "importance": 0.5}}})
assert not hv.variantes[autre].pareille(hv) and hv.variantes[autre].version == 1 and len(hv.variantes[autre].retours) == len(J), "l'autre forme apprend du passé dès sa création"
r = hist.comparer()
B1, B2, B3 = (x["bilan"] for x in r["configs"])
assert r["lignes"] == len(L) and B1["vrais"] == 10 and all(b["vus"] == 10 for b in (B1, B2, B3)) and B2["inutiles"] < B1["inutiles"], [x["bilan"] for x in r["configs"]]
assert r["ecarts"] and all(len(e["qui"]) < 3 for e in r["ecarts"]) and hist.variantes()["comparaison"]["configs"] == r["configs"]
print(f"passé : en service {B1}, deux indices {B2}, trois mesures {B3}, en {time.perf_counter() - t:.1f} s")
assert [x["bilan"] for x in hist.comparer("date;latence\n" + "\n".join(f"{t.isoformat()}+00:00;{d['latence']}" for t, d in L if "latence" in d))["configs"]][0]["reveils"] > 0
refuse(lambda: calme.comparer(), "presque rien")

# ----- adopter -----
hv.releves["latence"] = {}
s2 = hist.variantes()["variantes"][0]["id"]
hist.adopter(s2)
assert c.service.veilles["hist"] is hv and hv.c["entrees"]["latence"]["alerte"] == 1500 and hv.c["entrees"]["latence"]["source"]["entetes"]["X-Cle"] == "secret123" and hv.c["sorties"] == CFG["sorties"]
noms = [x["nom"] for x in hist.variantes()["variantes"]]
assert noms.count(W.AVANT) == 1 and len(noms) == 2
retours, total = len(hv.retours), len(hv.journal)
hist.adopter(autre)
nv = c.service.veilles["hist"]
assert nv is not hv and list(nv.c["entrees"]) == ["latence", "panne", "plainte"] and nv.c["entrees"]["latence"]["source"] and nv.c["sorties"] == CFG["sorties"]
assert len(nv.retours) == len(J) and min(nv.retours) >= total and nv.version == 1 and len(nv.recu) == len(L), (len(nv.retours), min(nv.retours), total, nv.version)
assert len(os.listdir(os.path.join(c.service.dossier, "veilles_supprimees"))) == 1
assert hist.donner(tickets="le site est en panne", latence=1400)
nv.garder_donnees()
c2 = Awaike(c.service.dossier)
z = c2.service.veilles["hist"]
assert list(z.c["entrees"]) == ["latence", "panne", "plainte"] and len(z.variantes) == len(nv.variantes) >= 1 and np.allclose(z.reseau.p["V"], nv.reseau.p["V"]) and len(z.retours) == len(J)
retour = next(x["id"] for x in W.tableau(nv)["variantes"] if x["nom"] == W.AVANT and not x["pareille"])
hist.adopter(retour)
assert list(c.service.veilles["hist"].c["entrees"]) == ["latence", "tickets"]
print("adopter, puis revenir en arrière : OK")
refuse(lambda: hist.adopter("v99"), "inconnue")
for x in hist.variantes()["variantes"]:
    hist.retirer(x["id"])
for k in range(5):
    hist.essayer(f"n{k}", {"sensibilite": 0.1 + k / 10})
refuse(lambda: hist.essayer("trop", {"sensibilite": 0.9}), "au plus")

# ----- interrupteurs et règles -----
regle = c.veille({"tache": "regle", "besoin": "x", "fuseau": "UTC", "decision": "regle", "regle": {"une": [{"entree": "t", "si": ">", "valeur": 5}]}, "reveil": "application", "repos_minutes": 0, "entrees": {"t": {"type": "metrique", "normal": 0, "alerte": 5}, "pause_midi": {"type": "manuel", "valeur": 0}}})
regle.essayer("seuil 3", {"regle": {"une": [{"entree": "t", "si": ">", "valeur": 3}]}})
regle.donner(t=4)
regle.regler(valeurs={"pause_midi": 1})
regle.donner(t=1)
x = regle.variantes()["variantes"][0]
assert (x["direct"]["reveils"], x["service"]["reveils"]) == (1, 0) and x["config"]["entrees"]["pause_midi"]["valeur"] == 1
assert [x["bilan"]["reveils"] for x in regle.comparer()["configs"]] == [0, 1]
print("règles et interrupteurs : OK")

# ----- par HTTP : l'atelier d'un LLM -----
srv = serveur.lancer(port=0, dossier=tempfile.mkdtemp(), jeton="cle-du-service")
threading.Thread(target=srv.serve_forever, daemon=True).start()


def demande(methode, chemin, corps=None, cle="cle-du-service", port=srv.server_address[1]):
    k = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    k.request(methode, chemin, corps and json.dumps(corps), {"Authorization": f"Bearer {cle}"} if cle else {})
    r = k.getresponse()
    return r.status, json.loads(r.read())


assert demande("POST", "/veilles", CFG)[0] == 201
S = srv.acces.service
S.veilles["site"].fonctions["latence"] = (lambda: None, 1000)
u = S.adresse_atelier(S.veilles["site"])
code, r = demande("GET", u, cle=None)
assert code == 200 and "mode_emploi" in r and "secret123" not in json.dumps(r) and "confidentiel" not in json.dumps(r) and r["en_service"]["sensibilite"] == 0.5
code, r = demande("POST", u, {"nom": "essai du LLM", "note": "moins de bruit", "changements": {"sensibilite": 0.2}}, cle=None)
assert code == 200 and r == {"variante": "v1"}, r
assert demande("GET", "/veilles/site/variantes")[1]["variantes"][0]["auteur"] == "llm"
assert demande("POST", "/veilles/site/variantes", {"nom": "la mienne", "changements": {"sensibilite": 0.7}}) == (201, {"variante": "v2"})
assert demande("POST", u, {"retirer": "v2"}, cle=None)[0] == 400 and demande("POST", u, {"adopter": "v1"}, cle=None)[0] == 400 and demande("POST", u + "/adopter", {"x": 1}, cle=None)[0] == 401
assert demande("POST", "/veilles/site/variantes/v1/adopter", {}, cle=None)[0] == 401 and demande("GET", u[:-1] + ("0" if u[-1] != "0" else "1"), cle=None)[0] == 404
assert demande("POST", u, {"nom": "voleur", "changements": {"entrees": {"latence": {"source": {"type": "site", "adresse": "http://169.254.169.254"}}}, "sensibilite": 0.1, "sorties": [{"type": "webhook", "adresse": "http://a.fr"}]}}, cle=None)[0] == 200
assert "169.254" not in json.dumps(demande("GET", "/veilles/site/variantes")[1])
assert demande("POST", u, {"comparer": True}, cle=None)[0] == 400
for x in (120, 950, 130):
    demande("POST", "/veilles/site/donnees", {"valeurs": {"latence": x}})
assert demande("POST", u, {"comparer": True}, cle=None)[0] == 200
fin = time.time() + 30
while (k := demande("GET", u, cle=None)[1]["comparaison"])["en_cours"] and time.time() < fin:
    time.sleep(0.1)
assert len(k["configs"]) == 4 and k["lignes"] == 3, k
assert demande("DELETE", "/veilles/site/variantes/v1")[0] == 200 and demande("POST", "/veilles/site/variantes/v2/adopter", {})[1] == {"ok": True, "appris_garde": True}
assert demande("GET", "/sens")[1]["mesures"]["colere"]["cherche"] and demande("POST", "/essayer-mesures", {"entrees": TROIS["entrees"], "texte": "urgent"})[0] == 200
code, r = demande("POST", "/proposer", {"phrase": "Quand un client est en colère"})
assert r["config"]["entrees"]["colère"]["message"] == "messages" and demande("POST", "/veilles", r["config"])[0] == 201, r
nom = r["config"]["tache"]
code, r = demande("POST", S.adresse_entree(S.veilles[nom]) + "?entree=messages", {"x": 1}, cle=None)
assert code == 200, r
assert demande("POST", f"/veilles/{nom}/mesures", {"entree": "colère", "texte": "je suis furieux de joie", "oui": False})[1]["niveau"] <= 0.5
print("atelier du LLM : lit, essaie, compare, n'adopte pas : OK")

# ----- Claude, avec un faux SDK : aucun appel réel -----
faux, vus = types.ModuleType("anthropic"), []
for e, p in (("AnthropicError", Exception), ("APIStatusError", Exception), ("AuthenticationError", Exception), ("NotFoundError", Exception), ("RateLimitError", Exception)):
    setattr(faux, e, type(e, (p,), {}))
REPONSE = ["Voici : " + json.dumps([{"nom": "Seuil haut", "note": "moins de bruit", "changements": {"sensibilite": 0.15}}, {"nom": "cassée", "changements": {"sensibilite": 9}}])]


class Client:
    def __init__(s, **k):
        s.messages = s

    def create(s, **k):
        vus.append(k)
        return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=REPONSE[0])])


faux.Anthropic = Client
sys.modules["anthropic"] = faux
os.environ.pop("AWAIKE_MODELE", None)
code, r = demande("POST", "/veilles/site/variantes/demander", {"demande": "moins de fausses alertes"})
assert code == 400 and "AWAIKE_MODELE" in r["erreur"] and not vus
os.environ["AWAIKE_MODELE"] = "modele-de-test"
code, r = demande("POST", "/veilles/site/variantes/demander", {"demande": "moins de fausses alertes"})
assert code == 201 and len(r["variantes"]) == 1 and len(r["refusees"]) == 1 and len(vus) == 1 and "secret123" not in json.dumps(vus), r
REPONSE[0] = "je ne sais pas"
assert demande("POST", "/veilles/site/variantes/demander", {})[0] == 400
print("propositions de Claude (faux) : OK")

# ----- SaaS : rien ne passe d'un client à l'autre -----
C = comptes.Comptes(tempfile.mkdtemp())
k1, k2 = C.creer("un"), C.creer("deux")
sa = serveur.lancer(port=0, acces=C)
threading.Thread(target=sa.serve_forever, daemon=True).start()
q = lambda *x, **k: demande(*x, port=sa.server_address[1], **k)
simple = {**CFG, "sorties": [], "entrees": {"latence": {"type": "metrique", "normal": 100, "alerte": 1000, "importance": 0.8}}}
assert q("POST", "/veilles", simple, cle=k1)[0] == 201 and q("POST", "/veilles/site/variantes", {"nom": "a", "changements": {"sensibilite": 0.2}}, cle=k1)[0] == 201
assert q("GET", "/veilles/site/variantes", cle=k2)[0] == 400 and q("POST", "/veilles/site/variantes/demander", {}, cle=k1)[0] == 400
s1 = C.trouver(k1)
u1 = s1.adresse_atelier(s1.veilles["site"])
assert q("GET", u1, cle=None)[0] == 200 and q("GET", u1.replace(s1.client, C.trouver(k2).client), cle=None)[0] == 404
C.revoquer(s1.client)
assert q("GET", u1, cle=None)[0] == 404
print("SaaS : OK")
os._exit(0)
