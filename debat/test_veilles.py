"""python debat/test_veilles.py : les veilles, dans le code, par HTTP et en SaaS. Sources et webhooks simulés."""
import datetime as dt, http.client, json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import Awaike, Refus, _M

B_, V, serveur, comptes = _M["branchements"], _M["veilles"], _M["serveur"], _M["comptes"]
C = {"tache": "incident", "besoin": "Préviens-moi si un incident se prépare.", "minimum_informations": 2, "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "repos_minutes": 0, "entrees": {
    "latence": {"type": "metrique", "normal": 100, "alerte": 800, "importance": 0.8}, "tickets": {"type": "mots", "mots": ["lent", "ne répond"], "importance": 0.8}, "maintenance": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}}


def refuse(f, morceau=""):
    try:
        f()
    except Refus as e:
        assert morceau in str(e), e
        return
    raise AssertionError("aurait dû être refusé")


# ----- dans le code -----
dos, recus = tempfile.mkdtemp(), []
a = Awaike(dos)
v = a.veille(C, au_reveil=recus.append)
assert v.donner(latence=110, tickets="Merci, tout va bien") is None
r = v.donner(latence=850, tickets="Le site ne répond plus")
assert r["indices"] == {"latence": 1.0, "tickets": 1.0, "maintenance": 0.0} and r["derniers"]["latence"] == [110.0, 850.0] and r["quand"][-6] == "+"
time.sleep(0.1)
assert recus[0]["reveil"] == r["reveil"]
v.regler(valeurs={"maintenance": 1})
assert v.donner(latence=850) is None                                  # la maintenance retient
v.regler(valeurs={"maintenance": 0}, sensibilite=0.6)
for f, m in ((lambda: v.donner(latence="haute"), "nombre"), (lambda: v.donner(inconnue=1), "inconnue"), (lambda: v.donner(maintenance=1), "reglages"), (lambda: v.donner(latence=float("nan")), "nombre"), (lambda: v.donner(), "valeurs"),
             (lambda: v.retour(999, True), "inconnu"), (lambda: v.regler(sensibilite=3), "sensibilite"), (lambda: v.regler(valeurs={"x": 1}), "entrées"), (lambda: a.veille({**C, "tache": "../x"}), "tache"), (lambda: a.veille({**C, "entrees": [1]}), "mal formée"),
             (lambda: a.veille({**C, "entrees": {**C["entrees"], "autre": {"type": "metrique", "normal": 0, "alerte": 1, "importance": 1}}}), "autre nom"), (lambda: a.veille({**C, "repos_minutes": "x"}), "durées"), (lambda: a.veille({**C, "tache": "b", "fuseau": "Mars/Base"}), "")):
    refuse(f, m)
# apprentissage : la latence seule est ici un vrai besoin, les tickets seuls jamais
W = V.Veille({**C, "tache": "appris"}, tempfile.mkdtemp())
t0, score = dt.datetime(2026, 1, 5), lambda x, l, m: x._avis(V.np.array([l, m, 0.0]), V.np.ones(3))
avant = score(W, 1, 0)
for i in range(10):
    vrai = i % 2 == 0
    l, _ = W.donner({"latence": 900 if vrai else 90, "tickets": "ok" if vrai else "c'est lent"}, t0 + dt.timedelta(hours=3 * i))
    appris = W.juger(l["id"], vrai)
assert appris and W.version == 1 and score(W, 1, 0) > max(0.5, avant) and score(W, 0, 1) < 0.2 and score(W, 0, 0) < 0.1
W.conseiller({"quand": {"tickets": [0.5, 1], "latence": [0, 0.3]}, "reveil": False, "raison": "plaintes isolées"})
W2 = V.Veille(W.c, W.dossier)                                         # tout revient après un redémarrage
assert W2.version == 2 and W2.retours == W.retours and len(W2.consignes) == 1 and len(W2.journal) == 10 and abs(score(W2, 1, 0) - score(W, 1, 0)) < 1e-9 and W2.detail()["apprentissage"]["accord"] > 0.9
# une heure locale : 22 h à Paris en janvier = 21 h UTC
N = V.Veille({**C, "tache": "nuit", "entrees": {**C["entrees"], "nuit": {"type": "heure", "plage": "22:00-07:00", "importance": 0.3}}})
assert [N.donner({"latence": 1}, dt.datetime(2026, 1, 5, h, 0))[0]["X"][3] for h in (20, 21)] == [0, 1]
# une règle : la source muette ou en panne depuis 20 minutes
G = V.Veille({"tache": "regle", "besoin": "x", "decision": "regle", "regle": {"toutes": [{"entree": "ping", "si": "==", "valeur": 0, "pendant_minutes": 20}]}, "reveil": "application", "entrees": {"ping": {"type": "metrique", "normal": 1, "alerte": 0}}})
assert [bool(G.donner({"ping": 0}, t0 + dt.timedelta(minutes=m))[1]) for m in (0, 10, 20)] == [False, False, True] and not G.battre(t0 + dt.timedelta(minutes=25))[1]
J = V.Journal(5)
J.precieuses.add(1)
for i in range(20):
    J.append({"id": i})
assert sorted(J.lignes) == [1, 15, 16, 17, 18, 19]
a.fermer()
b = Awaike(dos)
assert b.veille(C).etat()["liste"][0]["reveil"] == r["reveil"]
b.fermer()
print("veilles dans le code : tout est bon")

# ----- webhook -----
hook = []


class H(BaseHTTPRequestHandler):
    def do_POST(s):
        hook.append((s.path, json.loads(s.rfile.read(int(s.headers["Content-Length"])))))
        s.send_response(200 if len(hook) > 1 else 500)
        s.end_headers()

    def log_message(s, *x):
        pass


h = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=h.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{h.server_address[1]}/w?cle=1"
c = Awaike()
w = c.veille({**C, "reveil": "webhook", "webhook": url})
w.donner(latence=900, tickets="lent")
time.sleep(3.5)                                                       # premier essai refusé, second accepté
assert len(hook) == 2 and hook[1][0] == "/w?cle=1" and hook[1][1]["indices"]["latence"] == 1 and w.etat()["liste"][0]["envoi"] == "transmis"
for u in (url, "https://127.0.0.1/", "https://localhost/", "https://10.0.0.1/", "https://169.254.169.254/latest", "https://[::1]/", "https://[::ffff:10.0.0.1]/", "file:///etc/passwd"):
    try:
        B_.requete(u, True, b"{}")
        assert False, u
    except ValueError as e:
        assert "refusée" in str(e) or "attendue" in str(e), (u, e)
print("webhooks : tout est bon")


# ----- HTTP et SaaS -----
def demande(port, methode, chemin, corps=None, cle=None, brut=False):
    k = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    k.request(methode, chemin, json.dumps(corps) if corps is not None else None, {"Authorization": f"Bearer {cle}"} if cle else {})
    x = k.getresponse()
    return x if brut else (x.status, json.loads(x.read()))


def suivant(x):
    while l := x.fp.readline():
        if l.startswith(b"data: "):
            return json.loads(l[6:])


dos = tempfile.mkdtemp()
K = comptes.Comptes(dos)
A, B = K.creer("A"), K.creer("B")
srv = serveur.lancer(port=0, acces=K)
threading.Thread(target=srv.serve_forever, daemon=True).start()
p = srv.server_address[1]
assert demande(p, "POST", "/veilles", C, A) == (201, {"nom": "incident", "creee": True}) and demande(p, "POST", "/veilles", C, A)[0] == 200
assert demande(p, "GET", "/veilles", cle=B)[1] == {"veilles": []} and demande(p, "GET", "/veilles/incident", cle=B)[0] == 404 and demande(p, "GET", "/veilles")[0] == 401
assert demande(p, "POST", "/veilles", {**C, "tache": "h", "reveil": "webhook", "webhook": "http://x.fr"}, A)[0] == 400
flux = demande(p, "GET", "/flux-veilles", cle=A, brut=True)
e = suivant(flux)
assert e["complet"] and e["veille"]["nom"] == "incident"
code, x = demande(p, "POST", "/veilles/incident/donnees", {"valeurs": {"latence": 900, "tickets": "très lent"}}, A)
assert code == 200 and x["evaluation"]["etat"] == "réveil" and x["reveil"]["reveil"] == 0
e = suivant(flux)
assert not e["complet"] and [z["id"] for z in e["veille"]["historique"]] == [0] and e["veille"]["liste"][0]["utile"] is None
assert demande(p, "POST", "/veilles/incident/retours", {"id": 0, "utile": True}, A)[0] == 200 and suivant(flux)["veille"]["liste"][0]["utile"] is True
assert demande(p, "GET", "/veilles/incident/reveils", cle=A)[1]["reveils"][0]["reveil"] == 0 and demande(p, "GET", "/veilles/incident/reveils?apres=0", cle=A)[1]["reveils"] == []
assert demande(p, "GET", "/veilles/incident/reseau", cle=A)[1]["p"]["V"] and demande(p, "POST", "/veilles/incident/donnees", {"valeurs": [1]}, A)[0] == 400
flux.close()
K2 = comptes.Comptes(dos)
K2.charger()                                                          # après un redémarrage, sans attendre le client
assert list(K2.services[A.split("_")[1]].veilles) == ["incident"]
assert demande(p, "DELETE", "/veilles/incident", cle=A)[0] == 200 and demande(p, "GET", "/veilles", cle=A)[1] == {"veilles": []}
assert os.listdir(os.path.join(dos, "clients", A.split("_")[1], "veilles_supprimees"))
srv.shutdown()
print("veilles par HTTP et en SaaS : tout est bon")

# ----- démonstration : un mélange de réseaux de profondeurs différentes -----
a = Awaike()
a.service.demonstration(pas=0, semaines=1)
while a.service.essai_en_cours:
    time.sleep(0.1)
d = a.service.veilles["demonstration"]
D, W = d.detail(), d.poids()
assert [x["couches"] for x in D["duel"]["reseaux"]] == [[16], [8, 8], [16, 16, 16], None] and D["duel"]["incidents"] == 3
assert abs(sum(x["avis"] for x in D["duel"]["reseaux"][:3]) / 3 - D["duel"]["reseaux"][3]["avis"]) < 0.002          # l'avis suivi est la moyenne
assert D["duel"]["reseaux"][3]["inutiles"] + D["duel"]["reseaux"][3]["vus"] <= D["reveils"] and all(x["vus"] <= 3 for x in D["duel"]["reseaux"])
assert [[len(u) for u in r["p"]["u"]] for r in W["melange"]] == [[16], [8, 8], [16, 16, 16]]
assert d.version and all((r.p["V"] != r.p0["V"]).any() for r in d.reseau.reseaux)                                    # chacun a appris
a.fermer()
print("démonstration avec plusieurs couches : tout est bon")
