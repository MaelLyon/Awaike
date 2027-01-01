"""python debat/test_debat.py : moteur, service HTTP, clients Python et JavaScript (si node est installé)."""
import json, os, shutil, subprocess, sys, tempfile, threading, urllib.error, urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ICI, os.path.join(ICI, "clients")]
import moteur, serveur, partie_simulee as simuler
from moteur import Cerveau, Partie, Refus, lire
from veille_client import Veille

J = [{"nom": "Léa"}, {"nom": "Marc"}, {"nom": "Inès"}, {"nom": "Zoé"}]
C = Cerveau()


def refuse(f, *a, **k):
    try:
        f(*a, **k)
    except Refus:
        return True
    return False


def partie(joueurs=J, **r):
    p = Partie(C, joueurs, r)
    p.evenement({"type": "phase", "phase": "debat", "quand": 0})
    return p


def dit(p, auteur, texte, t=1, **k):
    return p.evenement({"type": "message", "auteur": auteur, "texte": texte, "quand": t, **k})


# l'ancien réseau, importé directement par des applications : il reste juste quel que soit le nombre de signaux
import numpy as np

origine = dict(moteur.SIGNAUX)
for n in (10, 20, 44, 80):
    moteur.SIGNAUX.update({f"autre_{i}": (0.5, "baisse" if i % 9 == 0 else "hausse", f"autre signal {i}") for i in range(n - len(origine))})
    r, A = moteur.ReseauDebat(), [[v[0] for v in moteur.SIGNAUX.values()]]
    X = np.zeros((1, n))
    calme = r.envies(X, A, [0.5])[0]
    X[0, moteur.NOMS.index("accuse")] = 1
    accuse = r.envies(X, A, [0.5])[0]
    X[0, moteur.NOMS.index("vient_de_parler")] = 1
    freine = r.envies(X, A, [0.5])[0]
    assert calme < 0.15 and accuse > 0.65 and freine < 0.2, (n, calme, accuse, freine)
    g = np.random.default_rng(0)                          # et il le reste après un entraînement
    Xr = np.where(g.random((60, n)) < min(0.3, 3 / n), g.random((60, n)), 0)
    Xr[:, moteur.NOMS.index("accuse")] = np.arange(60) % 2
    r.apprendre(Xr, A * 60, [0.5] * 60, np.arange(60) % 2)
    X[:] = 0
    calme = r.envies(X, A, [0.5])[0]
    X[0, moteur.NOMS.index("accuse")] = 1
    assert calme < 0.2 and r.envies(X, A, [0.5])[0] > 0.6, (n, calme)
    moteur.SIGNAUX.clear()
    moteur.SIGNAUX.update(origine)

# lecture de secours
N = ["Marc", "Léa", "Jean", "Jean-Paul"]
assert lire("Marc est louche. Lea, tu en penses quoi ?", N) == {"Marc": "accuse", "Léa": "question"}
assert lire("Je fais confiance à Marc", N) == {"Marc": "defend"} and lire("Marcel est là", N) == {}

# l'accusé prend la parole, puis répondre éteint l'envie
p = partie()
d = dit(p, "Léa", "Marc est un loup")
assert d["decision"] == "parler" and d["joueur"] == "Marc" and "on m'accuse" in d["raisons"], d
assert d["a_lire"] == [{"auteur": "Léa", "texte": "Marc est un loup"}]
assert p.evenement({"type": "tic", "quand": 2})["id"] == d["id"]                         # une seule parole à la fois
d2 = dit(p, "Marc", "Mais non", 3, vise={})
assert d2.get("joueur") != "Marc" and C.retours[-1]["Y"] is True
# passer : retour négatif, et on ne redonne pas la parole au même joueur
p = partie()
d = dit(p, "Léa", "Marc est un loup")
d = p.evenement({"type": "passe", "joueur": "Marc", "quand": 2})
assert C.retours[-1]["Y"] is False and d.get("joueur") != "Marc"
assert refuse(p.evenement, {"type": "passe", "joueur": "Marc"})
# personnalité, sans apprentissage
p = partie()
dit(p, "Léa", "x", vise={"Marc": "mentionne"})
x, m = p.signaux(p.joueurs["Marc"], 1), p.joueurs["Marc"]
envies = [C.envies(x[None], [m.A], [S])[0] for S in (0.1, 0.3, 0.5, 0.7)]
assert envies == sorted(envies) and envies[0] < 0.5 < envies[2], envies
# secret : un message privé n'est jamais donné aux autres
p = Partie(C, J)
assert dit(p, "Léa", "On élimine Inès", visible_par=["Léa", "Zoé"])["decision"] == "hors_debat"
p.evenement({"type": "phase", "phase": "debat", "quand": 0})
d = dit(p, "Léa", "Inès ?", vise={"Inès": "accuse"})
assert d["joueur"] == "Inès" and d["a_lire"] == [{"auteur": "Léa", "texte": "Inès ?"}]
dit(p, "Inès", "Quoi ?", 2, vise={"Zoé": "accuse"})
d = p.evenement({"type": "tic", "quand": 3})
assert d["joueur"] == "Zoé" and "On élimine Inès" in [m["texte"] for m in d["a_lire"]]
# votes, élimination, joueur humain, doublon, silence
p = partie()
for a in ("Léa", "Inès"):
    d = p.evenement({"type": "vote", "auteur": a, "cible": "Marc", "quand": 1})
assert d["joueur"] == "Marc"
d = p.evenement({"type": "elimination", "joueur": "Marc", "quand": 1})
assert "Marc" not in d.get("envies", {}) and refuse(dit, p, "Marc", "Je reviens")
p = partie([{"nom": "Léa"}, {"nom": "Marc", "humain": True}])
assert dit(p, "Léa", "Marc est un loup")["decision"] == "attendre"
p = partie()
a, b = (dit(p, "Léa", "Marc est un loup", id="m1") for _ in range(2))
assert a == b and len(p.messages) == 1
p = partie([{"nom": n, "sensibilite": 0} for n in ("Léa", "Marc")])      # que des timides : l'arbitre fait ouvrir une fois, puis on clôt
assert p.evenement({"type": "tic", "quand": 1})["decision"] == "attendre"
d = p.evenement({"type": "tic", "quand": 41})
assert d["decision"] == "parler" and d["raisons"] == ["personne n'ouvre le débat"]
assert p.evenement({"type": "passe", "joueur": d["joueur"], "quand": 42})["decision"] == "clore"
# refus clairs
p = partie()
for e in ([], {}, {"type": []}, {"type": "message", "auteur": "X", "texte": "a"}, {"type": "message", "auteur": "Léa"}, {"type": "message", "auteur": "Léa", "texte": "a", "vise": {"Marc": "hait"}},
          {"type": "message", "auteur": "Léa", "texte": "a", "visible_par": "loups"}, {"type": "phase", "phase": "nuit"}, {"type": "tic", "quand": "hier"}, {"type": "tic", "id": {}},
          {"type": "interet", "joueur": "Léa", "pour": "Marc", "force": 3}):
    assert refuse(p.evenement, e), e
assert not p.messages
for j in (None, [], J[:1], J + [{"nom": "lea"}], [{"nom": "a"}, {"nom": "b", "sensibilite": 2}], [{"nom": "a"}, {"nom": "b", "role": "loup"}]):
    assert refuse(Partie, C, j), j
# sondage
p = partie(sondage=1)
d = dit(p, "Léa", "Marc est un loup")
n = len(C.retours)
p.retour(d["sondage"]["id"], True)
assert len(C.retours) == n + 1 and refuse(p.retour, d["sondage"]["id"], True) and refuse(p.retour, d["id"], True)

# apprentissage, versions, redémarrage
dos = tempfile.mkdtemp()
c = Cerveau(dos)
assert not c.apprendre()["appris"] and c.apprendre()["version"] == 0
for i in range(8):
    simuler.debat(c, i)
r = c.apprendre()
assert (r["appris"], r["version"], r["retours"]) == (True, 1, len(c.retours)) and r["controle"]["entraine"] > r["controle"]["depart"], r
c2 = Cerveau(dos)
assert c2.controles[1]["retours"] == len(c.retours) and c2.version == 1 and len(c2.retours) == len(c.retours) and (c2.reseau.p["V"] == c.reseau.p["V"]).all()
c2.revenir(0)
assert not c2.reseau.p["V"].any() and refuse(c2.revenir, 9) and Cerveau(dos).version == 0        # le retour à la formule survit au redémarrage
# un retour enregistré par une ancienne version, sans les autres joueurs ni tous les signaux, reste lisible
with open(os.path.join(dos, "retours.jsonl"), "w", encoding="utf8") as f:
    f.write(json.dumps({"signaux": ["accuse", "disparu"], "X": [0.7, 1], "A": [0.9, 0.5], "S": 0.5, "Y": True}) + "\n")
v = Cerveau(dos).retours[0]
assert v["X"][0][moteur.NOMS.index("accuse")] == 0.7 and sum(v["X"][0]) == 0.7 and v["qui"] == 0 and len(v["A"][0]) == len(moteur.NOMS)
shutil.rmtree(dos)

# un besoin fort lève le frein : accusé juste après avoir parlé, Marc peut répondre
p = partie()
dit(p, "Marc", "Bonjour", vise={})
assert dit(p, "Léa", "x", 2, vise={"Marc": "mentionne"})["envies"]["Marc"] < 0.5
p = partie()
dit(p, "Marc", "Bonjour", vise={})
d = dit(p, "Léa", "x", 2, vise={"Marc": "accuse"})
assert d["joueur"] == "Marc" and d["envie"] > 0.9, d
# deux joueurs qui accaparent le débat laissent la place, à besoin égal
p = partie()
for i in range(6):
    dit(p, ("Léa", "Marc")[i % 2], "x", i, vise={})
DOMINE = moteur.NOMS.index("domine")
assert [p.signaux(p.joueurs[n], 6)[DOMINE] > 0.9 for n in ("Léa", "Marc", "Inès", "Zoé")] == [True, True, False, False]
d = dit(p, "Léa", "x", 7, vise={"Marc": "accuse", "Zoé": "accuse"})
assert d["joueur"] == "Zoé" and d["envies"]["Marc"] < d["envies"]["Zoé"], d
p = partie(J[:2])
for i in range(6):
    dit(p, ("Léa", "Marc")[i % 2], "x", i, vise={})
assert p.signaux(p.joueurs["Léa"], 6)[DOMINE] == 0                                            # à deux, rien d'anormal

# signaux libres : un autre usage que le jeu, avec ou sans les signaux habituels
METIER = {"competence": {"importance": 0.9, "explication": "c'est mon domaine"}, "occupe": {"effet": "baisse", "importance": 0.9, "leve_par": ["urgence"]}, "urgence": {"importance": 0.9}}
K = Cerveau(**moteur.lire_signaux(METIER, False), nom="support")
p = Partie(K, J)
p.evenement({"type": "phase", "phase": "debat", "quand": 0})
d = p.evenement({"type": "tic", "quand": 1, "valeurs": {"Zoé": {"competence": 1}, "Inès": {"competence": 1, "occupe": 1}}})
assert d["joueur"] == "Zoé" and d["raisons"] == ["c'est mon domaine"] and d["envies"]["Inès"] < 0.1, d
p.evenement({"type": "passe", "joueur": "Zoé", "quand": 2, "valeurs": {"Zoé": {"competence": 0}, "Inès": {"urgence": 1}}})
assert p.attendu["joueur"] == "Inès", p.attendu                                          # l'urgence lève « occupé », et « competence » tenait encore
for e in ({"valeurs": []}, {"valeurs": {"Zoé": {"accuse": 1}}}, {"valeurs": {"Zoé": {"competence": 2}}}, {"valeurs": {"Max": {}}}):
    assert refuse(p.evenement, {"type": "tic", "quand": 3, **e}), e
assert refuse(partie().evenement, {"type": "tic", "valeurs": {"Léa": {"accuse": 1}}})       # un signal habituel est mesuré par Awaike
assert Cerveau(**moteur.lire_signaux(METIER)).noms == moteur.NOMS + list(METIER)
for x in ([], {}, {"A": {}}, {"a": 1}, {"a": {"effet": "haut"}}, {"a": {"importance": 0}}, {"a": {"poids": 1}}, {"a": {"effet": "baisse"}}, {"a": {"leve_par": ["a"]}}, {"a": {}, "b": {"effet": "baisse", "leve_par": ["c"]}}):
    assert refuse(moteur.lire_signaux, x, False), x
assert refuse(moteur.lire_signaux, {"accuse": {}}) and moteur.lire_signaux({"accuse": {}}, False)["libres"] == ["accuse"]

# « c'était plutôt à Emma » : noté avec tous les candidats du tour
p = partie()
d = dit(p, "Léa", "Marc est un loup")
n = len(C.choix)
assert refuse(p.plutot, d["tour"], "Max") and refuse(p.plutot, "x", None)
p.plutot(d["tour"], "Inès")
assert len(C.choix) == n + 1 and C.choix[-1]["choix"] == 2 and len(C.choix[-1]["X"]) == 4 and refuse(p.plutot, d["tour"], "Inès")


# le réseau apprend à comparer les candidats, et n'est gardé que s'il bat la formule sur des parties jamais vues
def choix_simules(juge, n=240):
    g, L = np.random.default_rng(1), []
    for i in range(n):
        X = np.where(g.random((5, 3)) < 0.5, 0, g.random((5, 3)))
        L.append({"partie": f"p{i // 12}", "candidats": {f"j{k}": {"valeurs": dict(zip(METIER, map(float, X[k])))} for k in range(5)}, "choix": juge(X, g)})
    return L


K = Cerveau(**moteur.lire_signaux(METIER, False))
K.importer(choix_simules(lambda X, g: f"j{np.argmax(X[:, 0] - 0.8 * X[:, 2])}"))          # ce juge-là préfère les compétents qui ne sont pas pressés
r = K.apprendre()
assert r["appris"] and r["controle"]["sur"] == "choix" and r["controle"]["entraine"] > r["controle"]["depart"] + 0.2, r
assert K.envies([[0, 0, 0]] * 3, [[0.9, 0.9, 0.9]] * 3, [0.5] * 3).max() < 0.2               # jamais « personne » dans ces choix : le calme reste calme
K = Cerveau(**moteur.lire_signaux(METIER, False))
K.importer(choix_simules(lambda X, g: f"j{g.integers(5)}"))                                # un juge qui tire au sort n'apprend rien
r = K.apprendre()
assert not r["appris"] and K.version == 0 and "formule" in r["raison"], r
K = Cerveau(**moteur.lire_signaux(METIER, False))
formule = lambda X: int(np.argmax(moteur.choix.formule(X, [[0.9, 0.9, 0.9]] * 5, [0.5] * 5, [1, -1, 1])))
K.importer(choix_simules(lambda X, g: f"j{(formule(X) + 1) % 5}"))                         # seulement des erreurs : la comparaison serait faussée
assert "que ses erreurs" in K.apprendre()["raison"] and K.version == 0
L = choix_simules(lambda X, g: None, 2)
for x in ([], [{}], [{**L[0], "choix": "j9"}], [{**L[0], "partie": None}], [L[0], {**L[1], "candidats": {"a": {"valeurs": {"z": 1}}}}]):
    assert refuse(K.importer, x), x
print("moteur : tout est bon")

# service HTTP et clients
srv = serveur.lancer(port=0, jeton="secret")
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"


def brut(chemin, corps, jeton="secret"):
    try:
        with urllib.request.urlopen(urllib.request.Request(url + chemin, corps, {"Authorization": f"Bearer {jeton}"})) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


assert [brut("/sante", None), brut("/sante", None, "faux"), brut("/parties", b"{"), brut("/parties", b"[1]"), brut("/parties/x/evenements", b"{}"), brut("/rien", b"{}")] == [200, 401, 400, 400, 404, 404]
v = Veille(url, "secret")
dites = []


def faux_llm(d):
    assert d["raisons"] and "a_lire" in d
    if len(dites) % 4 == 3:
        dites.append(None)
        return None
    dites.append(d["joueur"])
    return {"texte": f"{'Marc' if d['joueur'] != 'Marc' else 'Léa'}, tu es louche."}


REG = {"silence_secondes": 0.4, "cloture_secondes": 0.8, "max_paroles": 12}
id = v.creer_partie(J, REG)
assert v.debattre(id, faux_llm)["decision"] == "clore" and len([x for x in dites if x]) >= 4
v.finir(id)
try:
    v.evenement(id, type="tic"); assert False
except RuntimeError as e:
    assert "404" in str(e)
# un modèle à soi, par HTTP : il garde ses signaux et ses choix, séparés du modèle habituel
id = v.creer_partie(J, modele="support", signaux=METIER, signaux_habituels=False)
d = v.evenement(id, type="phase", phase="debat", quand=0, valeurs={"Zoé": {"competence": 1}})
d = v.evenement(id, type="tic", quand=1)
assert d["joueur"] == "Zoé", d
v.plutot(id, d["tour"], "Léa")
e = v.appel("GET", "/reseau?modele=support")
assert list(e["signaux"]) == list(METIER) and e["choix"] == 1 and v.appel("GET", "/reseau")["choix"] == 0
assert v.appel("GET", f"/parties/{id}/suivi")["modele"] == "support" and v.apprendre("support")["appris"] is False
r = v.appel("POST", "/choix", {"modele": "support", "choix": choix_simules(lambda X, g: None, 3)})
assert r == {"ajoutes": 3, "choix": 4}, r
v.finir(id)
for corps in ({"signaux": METIER}, {"modele": "inconnu"}, {"modele": "../x", "signaux": METIER}, {"modele": "habituel", "signaux": METIER}):
    assert brut("/parties", json.dumps({"joueurs": J, **corps}).encode()) == 400, corps
# sur disque, le modèle se retrouve sans redonner ses signaux ; en ajouter un garde les choix
dos = tempfile.mkdtemp()
s1 = serveur.Service(dos)
s1.traiter("POST", "/choix", {"modele": "support", "signaux": METIER, "signaux_habituels": False, "choix": choix_simules(lambda X, g: "j0", 3)})
s2 = serveur.Service(dos)
assert len(s2.modele("support").choix) == 3 and s2.modele("support").leve
assert len(s2.modele("support", {"signaux": {**METIER, "calme": {}}, "signaux_habituels": False}).choix[0]["X"][0]) == 4
shutil.rmtree(dos)
print("service et client Python : tout est bon")
if shutil.which("node"):
    js = """import { Veille } from %s; const v = new Veille({ url: %s, jeton: 'secret' }); let n = 0;
    const p = await v.creerPartie(%s, %s), vus = [];
    const d = await v.debattre(p, { faireParler: async d => ++n %% 4 ? { texte: (d.joueur === 'Marc' ? 'Léa' : 'Marc') + ', tu es louche.' } : null, surMessage: j => vus.push(j) });
    if (d.decision !== 'clore' || vus.length < 4) throw Error(JSON.stringify(d)); await v.finir(p);
    const e = await v.evenement(p, { type: 'tic' }).catch(e => e); if (e.code !== 404) throw Error('404 attendu');""" % (json.dumps("file://" + os.path.join(ICI, "clients", "veille.mjs")), json.dumps(url), json.dumps(J), json.dumps(REG))
    subprocess.run(["node", "--input-type=module", "-e", js], check=True, timeout=60)
    print("client JavaScript : tout est bon")
# tableau de bord
import http.client


def http_brut(chemin, port=srv.server_address[1], methode="GET", **h):
    c = http.client.HTTPConnection("127.0.0.1", port)
    c.request(methode, chemin, headers={k.replace("_", "-"): x for k, x in h.items()})
    r = c.getresponse()
    return r.status, r.read().decode()


assert [http_brut(x)[0] for x in ("/debat", "/tableau.js", "/moteur.js", "/parties", "/reseau", "/moteur.py", "/../moteur.py")] == [200, 200, 200, 401, 401, 401, 401]
id = v.creer_partie(J)
v.evenement(id, type="message", auteur="Léa", texte="secret", visible_par=["Zoé"])
v.evenement(id, type="phase", phase="debat", quand=0)
d = v.evenement(id, type="message", auteur="Léa", texte="Marc est un loup", quand=1)
v.evenement(id, type="passe", joueur="Marc", quand=2)
e = v.appel("GET", f"/parties/{id}/suivi")
h = e["historique"]
assert [x["type"] for x in h] == ["message", "phase", "message", "passe"] and h[0]["prive"] == ["Léa", "Zoé"] and h[2]["prive"] is None
assert h[2]["lignes"]["Marc"]["P"] == d["envie"] and h[3]["reponse_a"] == d["id"] and e["compte"] == {"paroles": 0, "passes": 1, "sondages": 0}
assert [x["n"] for x in v.appel("GET", f"/parties/{id}/suivi?depuis=3")["historique"]] == [4]
v.appel("POST", f"/parties/{id}/joueurs", {"nom": "Marc", "sensibilite": 0.1})
assert v.appel("GET", f"/parties/{id}/suivi")["joueurs"][1]["sensibilite"] == 0.1
v.finir(id)
n = v.appel("GET", "/reseau")          # suffit à dessiner le réseau sans aucune partie
assert len(n["signaux"]) == len(n["signe"]) == len(n["importances"]) == len(moteur.NOMS) and n["formule"] and n["correction"] is None
assert v.appel("GET", f"/parties/{id}/suivi")["finie"]
# sans jeton : seule cette machine, et aucune autre page web, peut lire ou piloter le service
libre = serveur.lancer(port=0)
threading.Thread(target=libre.serve_forever, daemon=True).start()
q = libre.server_address[1]
assert http_brut("/parties", q)[0] == 200 and http_brut("/parties", q, Host="pirate.example")[0] == 403
assert http_brut("/apprendre", q, "POST", Origin="http://pirate.example")[0] == 403 and http_brut("/apprendre", q, "POST", Origin=f"http://127.0.0.1:{q}")[0] == 200
simuler.demo(libre.service, vitesse=400, parties=1)
assert len(libre.service.finies) == 1
libre.shutdown()
print("tableau de bord : tout est bon")
srv.shutdown()
assert_hote = False
try:
    serveur.lancer("0.0.0.0", 0)
except SystemExit:
    assert_hote = True
assert assert_hote
