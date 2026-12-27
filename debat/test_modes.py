"""python debat/test_modes.py : les trois modes (code seul, local, SaaS), le flux en direct et l'installation du paquet."""
import asyncio, http.client, json, os, sys, tempfile, threading, time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
sys.modules["texte"] = sys.modules["moteur"] = "à l'application"             # des modules du même nom chez l'utilisateur
from awaike import Awaike, Refus, _M

assert sys.modules["texte"] == sys.modules["moteur"] == "à l'application"
J, R = [{"nom": "Léa"}, {"nom": "Marc"}, {"nom": "Inès"}], {"silence_secondes": 0.2, "cloture_secondes": 0.4, "max_paroles": 8}
parle = lambda d: {"texte": ("Léa" if d["joueur"] == "Marc" else "Marc") + ", tu es louche."}

# ----- code seul -----
dos = tempfile.mkdtemp()
v = Awaike(dos)
p = v.creer_partie(J, R)
dits = []
assert p.debattre(parle, sur_message=lambda j, m: dits.append(j))["decision"] == "clore" and len(dits) >= 4


async def parle_async(d):
    return parle(d)


assert asyncio.run(p.debattre_async(parle_async))["decision"] == "clore"
p.regler("Marc", 0.2)
p.finir()
for f in (lambda: p.attendre(), lambda: v.creer_partie([]), lambda: v.creer_partie(J).vote("Léa", "Personne")):
    try:
        f()
        assert False
    except Refus:
        pass
v.fermer()
v2 = Awaike(dos)
assert v2.sante()["retours"] >= 8 and v2.sante()["usage"] == v.sante()["usage"] and v2.sante()["conserve"]
print("code seul : tout est bon")


# ----- flux en direct -----
def demande(port, methode, chemin, corps=None, cle=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request(methode, chemin, json.dumps(corps) if corps is not None else None, {"Authorization": f"Bearer {cle}"} if cle else {})
    r = c.getresponse()
    return r if chemin.startswith("/flux") and r.status == 200 else (r.status, json.loads(r.read()))


def suivant(r):
    while True:
        l = r.fp.readline()
        if not l:
            return None
        if l.startswith(b"data: "):
            return json.loads(l[6:])


port = int(v2.tableau(0).split(":")[2].strip("/"))
flux = demande(port, "GET", "/flux")
assert suivant(flux)["suivi"] is None
p = v2.creer_partie(J, R)
e = suivant(flux)
assert e["suivi"]["partie"] == p.id and e["suivi"]["historique"] == []
p.ouvrir()
t = time.time()
assert [h["n"] for h in suivant(flux)["suivi"]["historique"]] == [1] and time.time() - t < 0.5
p.message("Léa", "Marc est un loup")
h = suivant(flux)["suivi"]["historique"]
assert [x["n"] for x in h] == [2] and h[0]["vise"] == {"Marc": "accuse"}             # seulement la nouveauté
flux2 = demande(port, "GET", f"/flux?connue={p.id}&depuis=1")
assert [x["n"] for x in suivant(flux2)["suivi"]["historique"]] == [2]                 # reprise après une coupure
q = v2.creer_partie(J, R)
assert suivant(flux)["suivi"]["partie"] == q.id                                       # suit la partie la plus récente
assert demande(port, "GET", "/flux?depuis=x")[0] == 400
flux.close(), flux2.close()
# une démonstration n'apprend rien et ne compte pas
avant = v2.sante()
_M["partie_simulee"].demo(v2.service, vitesse=400, parties=1)
apres = v2.sante()
assert avant["retours"] == apres["retours"] and avant["usage"] == apres["usage"]
v2.fermer()
print("flux en direct : tout est bon")

# ----- SaaS -----
serveur, comptes = _M["serveur"], _M["comptes"]
dos = tempfile.mkdtemp()
C = comptes.Comptes(dos)
a, b = C.creer("Studio A", {"parties": 2, "evenements_mois": 5}), C.creer("Studio B")
brut = open(os.path.join(dos, "clients.json"), encoding="utf8").read()
assert a not in brut and a.split("_", 2)[2] not in brut
assert os.name == "nt" or oct(os.stat(os.path.join(dos, "clients.json")).st_mode)[-3:] == "600"      # Windows n'a pas ces droits
srv = serveur.lancer(port=0, acces=C)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
assert demande(port, "GET", "/sante") == (200, {"ok": True})                         # rien de plus sans clé
for cle in (None, "x", a[:-1] + ("A" if a[-1] != "A" else "B"), "awk_" + "0" * 12 + "_" + "a" * 43, a.replace(a.split("_")[1], b.split("_")[1])):
    assert demande(port, "GET", "/parties", cle=cle)[0] == 401, cle
id = demande(port, "POST", "/parties", {"joueurs": J}, a)[1]["partie"]
# aucun client ne voit ni ne touche les parties d'un autre
assert demande(port, "GET", "/parties", cle=b)[1] == {"parties": []}
for m, x in (("GET", "/suivi"), ("POST", "/evenements"), ("POST", "/joueurs"), ("DELETE", "")):
    assert demande(port, m, f"/parties/{id}{x}", {"type": "tic"} if m == "POST" else None, b)[0] == 404
flux = demande(port, "GET", f"/flux?partie={id}", cle=b)
assert suivant(flux)["suivi"] is None
flux.close()
# limites
assert demande(port, "POST", "/parties", {"joueurs": J}, a)[0] == 201 and demande(port, "POST", "/parties", {"joueurs": J}, a)[0] == 429
assert [demande(port, "POST", f"/parties/{id}/evenements", {"type": "tic"}, a)[0] for _ in range(6)] == [200] * 5 + [429]
s = demande(port, "GET", "/sante", cle=a)[1]
assert s["nom"] == "Studio A" and list(s["usage"].values())[0]["evenements"] == 5 and s["mode"] == "saas"
# les réseaux sont séparés
x, y = C.trouver(a), C.trouver(b)
x.cerveau.reseau.p["V"] = x.cerveau.reseau.p["V"] * 0
assert (y.cerveau.reseau.p["V"] != 0).any()
# débit, puis révocation prise en compte sans redémarrer, par un autre processus, flux ouvert compris
C.seaux[b.split("_")[1]] = (1, time.monotonic())
assert 429 in [demande(port, "GET", "/sante", cle=b)[0] for _ in range(20)]
flux = demande(port, "GET", "/flux", cle=a)
suivant(flux)
comptes.Comptes(dos).revoquer(a.split("_")[1])
assert demande(port, "GET", "/parties", cle=a)[0] == 401
with x.change:
    x._bouge()
suivant(flux)
assert suivant(flux) is None
assert os.path.exists(os.path.join(dos, "clients", a.split("_")[1], "usage.json"))    # compteurs gardés
srv.shutdown()
print("SaaS : tout est bon")
