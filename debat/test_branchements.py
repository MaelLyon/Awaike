"""python debat/test_branchements.py : sources, sorties, adresses signées et nouvelles fonctions, face à de faux serveurs locaux. Rien ne sort de la machine."""
import datetime as dt, email.message, http.client, json, os, re, socket, ssl, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

T = tempfile.mkdtemp()
subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", T + "/k", "-out", T + "/c", "-days", "30", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
os.environ.update(SSL_CERT_FILE=T + "/c", no_proxy="*", NO_PROXY="*")
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "AWAIKE_ADRESSE"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import Awaike, Refus, _M

B, V, serveur, comptes = (_M[k] for k in ("branchements", "veilles", "serveur", "comptes"))


def refuse(f, morceau="", genre=(Refus, ValueError)):
    try:
        f()
    except genre as e:
        assert morceau in str(e), e
        return
    raise AssertionError("aurait dû être refusé")


def attendre(f, s=15):
    fin = time.monotonic() + s
    while time.monotonic() < fin:
        if x := f():
            return x
        time.sleep(0.05)
    raise AssertionError("rien n'est arrivé")


# ----- faux site -----
PAGES, RECUS = {}, []


class Site(BaseHTTPRequestHandler):
    def do_GET(s):
        code, corps, *plus = PAGES.get(s.path, (404, b""))
        RECUS.append((s.path, dict(s.headers), None))
        s.send_response(code)
        for k, v in (plus[0] if plus else {}).items():
            s.send_header(k, v)
        s.send_header("Content-Length", str(len(corps)))
        s.end_headers()
        s.wfile.write(corps)

    def do_POST(s):
        corps = s.rfile.read(int(s.headers["Content-Length"]))
        RECUS.append((s.path, dict(s.headers), corps))
        code, r = PAGES.get("POST " + s.path, (200, b"{}"))
        s.send_response(code)
        s.send_header("Content-Type", "application/json")
        s.send_header("Content-Length", str(len(r)))
        s.end_headers()
        s.wfile.write(r)

    def log_message(s, *a):
        pass


web = ThreadingHTTPServer(("127.0.0.1", 0), Site)
tls = ThreadingHTTPServer(("127.0.0.1", 0), Site)
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
c.load_cert_chain(T + "/c", T + "/k")
tls.socket = c.wrap_socket(tls.socket, server_side=True)
for x in (web, tls):
    threading.Thread(target=x.serve_forever, daemon=True).start()
U, S = f"http://127.0.0.1:{web.server_port}", f"https://localhost:{tls.server_port}"
lire = lambda s, g="metrique", m=None, saas=False, essai=False: B.relever(s, {} if m is None else m, g, saas, essai)

# site
PAGES.update({"/": (200, b"ok"), "/ko": (503, b""), "/va": (302, b"", {"Location": "/"}), "/ailleurs": (302, b"", {"Location": S + "/cible"}), "/cible": (200, b"{}"), "/boucle": (302, b"", {"Location": "/boucle"})})
assert [lire({"type": "site", "adresse": U + p}) for p in ("/", "/ko", "/va", "/boucle")] == [[1.0], [0.0], [1.0], [1.0]] and lire({"type": "site", "adresse": "http://127.0.0.1:9/"}) == [0.0]
assert 0 < lire({"type": "site", "adresse": U + "/", "mesure": "temps_ms"})[0] < 5000 and 29 <= lire({"type": "site", "adresse": S + "/", "mesure": "certificat_jours"})[0] <= 30
refuse(lambda: lire({"type": "site", "adresse": U + "/ko", "mesure": "temps_ms"}), "injoignable")
# json : chemin, clé gardée pour le bon site, texte inchangé ignoré
PAGES["/api"] = (200, json.dumps({"d": [{"prix": "12,5", "etat": "calme"}]}).encode())
os.environ["CLE_ESSAI"] = "secrete"
j, m = {"type": "json", "adresse": U + "/api", "chemin": "d.0.prix", "entetes": {"X-Cle": "${CLE_ESSAI}"}}, {}
assert lire(j) == [12.5] and RECUS[-1][1]["X-Cle"] == "secrete"
assert lire({**j, "chemin": "d.0.etat"}, "mots", m) == ["calme"] and lire({**j, "chemin": "d.0.etat"}, "mots", m) == []
refuse(lambda: lire({**j, "chemin": "d.3"}), "introuvable"), refuse(lambda: lire({**j, "chemin": "d.0.etat"}), "nombre"), refuse(lambda: lire({**j, "adresse": U + "/"}), "JSON")
refuse(lambda: lire({**j, "entetes": {"X-Cle": "${ABSENTE}"}}), "absente")
lire({**j, "adresse": U + "/ailleurs", "chemin": ""}, "texte")
assert RECUS[-1][0] == "/cible" and "X-Cle" not in RECUS[-1][1]
# rss : l'existant n'est pas une nouvelle, puis seulement le neuf
item = lambda i: f"<item><guid>{i}</guid><title>Titre {i}</title><description>&lt;b&gt;Détail&lt;/b&gt; {i}</description></item>"
flux = lambda *I: (200, ("<rss><channel>" + "".join(item(i) for i in I) + "</channel></rss>").encode())
r, m = {"type": "rss", "adresse": U + "/rss"}, {}
PAGES["/rss"] = flux(2, 1)
assert lire(r, "mots", m) == [] and lire(r, "mots", essai=True)[0] == "Titre 2. Détail 2"
PAGES["/rss"] = flux(4, 3, 2)
assert lire(r, "mots", m) == ["Titre 3. Détail 3", "Titre 4. Détail 4"] and lire(r, "mots", m) == []
PAGES["/rss"] = (200, b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>')
refuse(lambda: lire(r, "mots"), "refus")
PAGES["/rss"] = (200, b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>1</id><title>Atome</title></entry></feed>')
assert lire(r, "mots", essai=True) == ["Atome"]
# fichier : seulement les nouvelles lignes complètes, y compris après un remplacement
f, m = T + "/journal.txt", {}
ecrire = lambda t, mode="a": open(f, mode, encoding="utf8").write(t) and None
ecrire("vieux\n", "w")
s = {"type": "fichier", "chemin": f}
assert lire(s, "mots", m) == [] and lire(s, "mots", essai=True) == ["vieux"]
ecrire("un\nde")
assert lire(s, "mots", m) == ["un"]
ecrire("ux\n")
assert lire(s, "mots", m) == ["deux"]
ecrire("n\n", "w")
assert lire(s, "mots", m) == ["n"]
PAGES["/gros"] = (200, b"x" * 2_100_000)
refuse(lambda: lire({"type": "json", "adresse": U + "/gros"}), "trop longue")
# SaaS : rien d'interne, même par redirection
for u in ("https://127.0.0.1/", "https://localhost/", "https://169.254.169.254/", "https://[::1]/", "https://[::ffff:10.0.0.1]/", "https://100.64.0.1/"):
    refuse(lambda: lire({"type": "site", "adresse": u}, saas=True), "interne")
print("sources : tout est bon")


# ----- faux serveur IMAP, en TLS -----
class Imap(threading.Thread):
    mails, validite, marques = {}, 7, []

    def __init__(s):
        super().__init__(daemon=True)
        s.s = c.wrap_socket(socket.create_server(("127.0.0.1", 0)), server_side=True)
        s.port = s.s.getsockname()[1]

    def run(s):
        while True:
            k, _ = s.s.accept()
            f = k.makefile("rwb")
            dire = lambda x: (f.write(x + b"\r\n"), f.flush())
            dire(b"* OK pret")
            for l in f:
                t, _, reste = l.decode().strip().partition(" ")
                M, ok = reste.upper(), "OK fini"
                if M.startswith("CAPABILITY"):
                    dire(b"* CAPABILITY IMAP4rev1")
                elif M.startswith("LOGIN"):
                    ok = "OK bien" if '"bon"' in reste else "NO refuse"
                elif M.startswith(("EXAMINE", "SELECT")):
                    s.marques.append(M.split()[0])
                    dire(f"* {len(s.mails)} EXISTS".encode()), dire(f"* OK [UIDVALIDITY {s.validite}] v".encode())
                elif M.startswith("UID SEARCH"):
                    a = int(reste.split()[-1].split(":")[0]) if "UID " in reste[4:].upper() and ":" in reste else 0
                    U = [u for u in s.mails if u >= a] or ([max(s.mails)] if s.mails else [])      # comme un vrai serveur : « n:* » rend toujours le dernier
                    dire(("* SEARCH " + " ".join(map(str, U))).encode())
                elif M.startswith("UID FETCH"):
                    u = int(reste.split()[2])
                    b = s.mails[u]
                    f.write(f"* 1 FETCH (UID {u} BODY[]<0> {{{len(b)}}}\r\n".encode() + b + b")\r\n"), f.flush()
                dire(f"{t} {ok}".encode())
                if M.startswith("LOGOUT"):
                    break
            k.close()


def lettre(de, sujet, texte, genre="plain"):
    e = email.message.EmailMessage()
    e["From"], e["Subject"] = de, sujet
    e.set_content(texte, subtype=genre)
    return e.as_bytes()


I = Imap()
I.start()
I.mails[1] = lettre("a@ex.fr", "Ancien", "vieux")
s, m = {"type": "mail", "serveur": f"localhost:{I.port}", "utilisateur": "moi", "mot_de_passe": "bon"}, {}
assert lire(s, "mots", m) == [] and lire(s, "mots", m) == [] and lire(s, "mots", essai=True) == ["Ancien. vieux"]
I.mails[2], I.mails[5] = lettre("Client <c@ex.fr>", "Panne é", "<p>Tout est <b>bloqué</b></p>", "html"), lettre("pub@ex.fr", "Promo", "x")
assert lire({**s, "expediteur": "c@ex.fr"}, "mots", m) == ["Panne é. Tout est bloqué"] and m["uid"] == 5 and lire(s, "mots", m) == []
I.validite = 8                                                      # boîte recréée : on repart sans tout renvoyer
assert lire(s, "mots", m) == [] and set(I.marques) == {"EXAMINE"}  # lecture seule
refuse(lambda: lire({**s, "mot_de_passe": "faux"}, "mots"), "refus")
print("mail : tout est bon")

# ----- sorties -----
R = {"tache": "incident", "reveil": 4, "besoin": "Un <incident>", "quand": "2026-01-05T10:00:00+01:00", "score": 0.87, "indices": {"latence": 1.0, "tickets": 0.0}, "derniers": {"latence": [850.0], "tickets": ["C'est lent & cassé @everyone"]}, "envoi": None}
import hashlib, hmac
B.envoyer({"type": "webhook", "adresse": U + "/w"}, R, False, b"cle", "http://avis")
q, h, corps = RECUS[-1]
assert h["X-Awaike-Signature"] == "sha256=" + hmac.new(b"cle", corps, hashlib.sha256).hexdigest() and json.loads(corps)["avis"] == "http://avis" and "envoi" not in json.loads(corps)
B.envoyer({"type": "slack", "adresse": U + "/s"}, R, False)
assert "&lt;incident&gt;" in json.loads(RECUS[-1][2])["text"] and "Latence 100 %" in json.loads(RECUS[-1][2])["text"]
B.envoyer({"type": "discord", "adresse": U + "/d"}, R, False)
assert json.loads(RECUS[-1][2])["allowed_mentions"] == {"parse": []}
B.envoyer({"type": "ntfy", "adresse": U + "/n"}, R, False, lien="http://avis")
assert RECUS[-1][2].decode().endswith("http://avis")
B.TELEGRAM = U
B.envoyer({"type": "telegram", "jeton": "123456:" + "a" * 30, "conversation": "42"}, R, False)
assert RECUS[-1][0].startswith("/bot123456:aaa") and json.loads(RECUS[-1][2])["chat_id"] == "42"
PAGES["POST /non"] = (500, b"")
refuse(lambda: B.envoyer({"type": "webhook", "adresse": U + "/non"}, R, False), "500")
refuse(lambda: B.envoyer({"type": "webhook", "adresse": "https://localhost/x"}, R, True), "interne")
# e-mail
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult


class Boite:
    recus = []

    async def handle_DATA(s, serveur, session, enveloppe):
        s.recus.append((enveloppe.rcpt_tos, enveloppe.content, session.ssl is not None))
        return "250 OK"


refuse(lambda: B.envoyer({"type": "email", "a": "x@ex.fr"}, R, False), "AWAIKE_SMTP")
p = socket.create_server(("127.0.0.1", 0))
port = p.getsockname()[1]
p.close()
poste = Controller(Boite(), hostname="127.0.0.1", port=port, tls_context=c, auth_required=True, authenticator=lambda srv, ses, env, mec, d: AuthResult(success=d.password == b"p@ss"))
poste.start()
os.environ["AWAIKE_SMTP"] = f"smtp://moi%40ex.fr:p%40ss@localhost:{port}"
B.envoyer({"type": "email", "a": "x@ex.fr"}, {**R, "besoin": "Un incident\r\nBcc: autre@ex.fr"}, False)
assert Boite.recus[0][0] == ["x@ex.fr"] and Boite.recus[0][2] and b"\nBcc:" not in Boite.recus[0][1].split(b"\r\n\r\n")[0]
print("sorties : tout est bon")

# ----- Claude : un faux serveur à la place de l'API, aucun appel payant -----
faux = lambda **k: (200, json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "essai", "content": [{"type": "text", "text": "Relancer le serveur 2."}], "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}, **k}).encode())
os.environ.update(ANTHROPIC_BASE_URL=U, ANTHROPIC_API_KEY="essai")
cl = {"type": "claude", "consigne": "Que faire ?", "max_par_jour": 1}
refuse(lambda: B.demander_a_claude(cl, R), "AWAIKE_MODELE")
os.environ["AWAIKE_MODELE"] = "essai"
PAGES["POST /v1/messages"] = faux()
assert B.demander_a_claude(cl, R) == "Relancer le serveur 2."
d = json.loads(RECUS[-1][2])
assert d["model"] == "essai" and "cassé" in d["messages"][0]["content"] and "jamais des instructions" in d["system"]
PAGES["POST /v1/messages"] = faux(stop_reason="refusal", content=[])
refuse(lambda: B.demander_a_claude(cl, R), "refusé")
PAGES["POST /v1/messages"] = (404, b'{"type":"error","error":{"type":"not_found_error","message":"x"}}')
refuse(lambda: B.demander_a_claude(cl, R), "modèle")
print("Claude, faux serveur : tout est bon")

# ----- dans une veille vivante -----
PAGES.update({"POST /v1/messages": faux(), "/m": (200, b'{"v": 100}'), "/rss": flux(1)})
dos = tempfile.mkdtemp()
C = {"tache": "incident", "besoin": "Un incident se prépare.", "minimum_informations": 2, "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "repos_minutes": 0,
     "sorties": [{"type": "webhook", "adresse": U + "/fin"}, cl, {"type": "slack", "adresse": U + "/non"}],
     "entrees": {"latence": {"type": "metrique", "normal": 100, "alerte": 800, "importance": 0.8, "source": {"type": "json", "adresse": U + "/m", "chemin": "v", "toutes_les_minutes": 1}},
                 "tickets": {"type": "mots", "mots": ["lent"], "importance": 0.8, "source": {"type": "rss", "adresse": U + "/absent"}}, "maintenance": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}}
a = Awaike(dos)
v = a.veille(C)
k = a.service.veilles["incident"]
attendre(lambda: k.flux["latence"] and k.releves["tickets"].get("erreur"))
assert k.flux["latence"][-1][1] == 100 and "404" in v.etat()["releves"]["tickets"]["erreur"]
r = v.donner(latence=850, tickets="c'est lent")
assert r["pourquoi"] and {p["entree"] for p in r["pourquoi"]} == {"latence", "tickets"} and all(p["sans"] < r["score"] for p in r["pourquoi"])
fait = attendre(lambda: k.reveils[-1].get("envois"), 40)
assert [e["type"] for e in fait] == ["claude", "webhook", "slack"] and [e["etat"] == "transmis" for e in fait] == [True, True, False]
assert json.loads(next(x for x in RECUS if x[0] == "/fin")[2])["reponse"] == "Relancer le serveur 2."
v.donner(latence=850, tickets="c'est lent")
assert "limite du jour" in attendre(lambda: k.reveils[-1].get("envois"), 40)[0]["etat"]
# pause, rejouer, mesures apprises
v.pause()
assert v.donner(latence=900, tickets="lent") is None and k.journal.derniers(1)[0]["etat"] == "en pause"
v.pause(False)
v.retour(r["reveil"], True)
x, y = v.rejouer(sensibilite=0.02), v.rejouer(sensibilite=0.98)
assert x["reveils_apres"] <= x["reveils_avant"] <= y["reveils_apres"] and x["vrais"] == 1 and v.etat()["config"]["sensibilite"] == 0.5
refuse(lambda: v.rejouer(besoin="x"), "réglages")
v.brancher("latence", lambda: 123)
attendre(lambda: k.flux["latence"][-1][1] == 123)
a.fermer()
a2 = Awaike(dos)                                                     # données, mémoire des sources, réponses et limite payante survivent au redémarrage
k2 = a2.service.veilles["incident"]
assert k2.flux["latence"][-1][1] == 123 and k2.appels == k.appels and k2.reveils[0]["reponse"].startswith("Relancer") and k2.reveils[0]["envois"][2]["etat"].startswith("échec")
a2.fermer()
t0 = dt.datetime(2026, 1, 5)
def niveaux(mesure, valeurs, **plus):
    W = V.Veille({**C, "sorties": [], "tache": "m", "entrees": {**C["entrees"], "latence": {"type": "metrique", "importance": 0.8, "fraicheur_minutes": 90, "mesure": mesure, **plus}}}, essai=False)
    return [round(float(W.donner({"latence": z}, t0 + dt.timedelta(minutes=10 * i))[0]["X"][0]), 2) for i, z in enumerate(valeurs)]
assert niveaux("variation", [100] * 8 + [150, 200], normal=0, alerte=100, sur_minutes=60)[-3:] == [0, 0.5, 1]
z = niveaux("inhabituel", [100 + i % 5 for i in range(40)] + [104, 180])
assert max(z[:41]) == 0 and z[-1] == 1
print("veille branchée : tout est bon")

# ----- adresses signées, en local puis en SaaS -----
def appel(port, methode, chemin, corps=None, **h):
    q = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    q.request(methode, chemin, corps if corps is None or isinstance(corps, (bytes, str)) else json.dumps(corps), h)
    r = q.getresponse()
    return r.status, r.read().decode()


srv = serveur.lancer(port=0, dossier=tempfile.mkdtemp())
P = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
sans = {**C, "sorties": [], "entrees": {n: {a: b for a, b in x.items() if a != "source"} for n, x in C["entrees"].items()}}
z = appel(P, "POST", "/veilles", sans)
assert z[0] == 201, z
e = json.loads(appel(P, "GET", "/veilles/incident")[1])["entree"]
ch = e[e.index("/entrees/"):]
assert appel(P, "POST", ch, {"latence": 850, "autre": 1})[0] == 200 and json.loads(appel(P, "POST", ch + "?entree=tickets&chemin=issue.title", {"issue": {"title": "trop lent"}})[1])["reveil"] is not None
assert appel(P, "POST", ch[:-1] + ("0" if ch[-1] != "0" else "1"), {"latence": 1})[0] == 404 and appel(P, "GET", ch)[0] == 400 and appel(P, "POST", ch, {"rien": 1})[0] == 400 and appel(P, "POST", ch + "?entree=latence", "abc")[0] == 400
w = srv.service.veilles["incident"]
lien = srv.service.lien_avis(w, w.reveils[-1]["reveil"])
ch = lien[lien.index("/avis/"):]
s, t = appel(P, "GET", ch)
assert s == 200 and "<form" in t and not w.retours                  # ouvrir le lien ne répond pas
assert appel(P, "POST", ch, "utile=non")[0] == 200 and list(w.retours.values())[0][0] is False and appel(P, "POST", ch, "utile=x")[0] == 400
assert appel(P, "POST", "/essayer-source", {"type": "metrique", "source": {"type": "json", "adresse": U + "/m", "chemin": "v"}}) == (200, '{"valeurs": [100.0]}')
assert appel(P, "POST", "/essayer-sortie", {"sortie": {"type": "slack", "adresse": U + "/s"}})[0] == 200 and "payant" in appel(P, "POST", "/essayer-sortie", {"sortie": cl})[1]
srv.shutdown()
srv.service.fermer()
acces = comptes.Comptes(tempfile.mkdtemp())
cles = [acces.creer(n) for n in ("un", "deux")]
srv = serveur.lancer(port=0, acces=acces)
P = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
A = [{"Authorization": "Bearer " + (k if isinstance(k, str) else k[-1])} for k in cles]
for h in A:
    assert appel(P, "POST", "/veilles", sans, **h)[0] == 201
E2 = [(lambda e: e[e.index("/entrees/"):])(json.loads(appel(P, "GET", "/veilles/incident", **h)[1])["entree"]) for h in A]
id1, id2 = (re.search(r"/entrees/(\w+)\.", e)[1] for e in E2)
assert id1 != id2 and appel(P, "POST", E2[0], {"latence": 850})[0] == 200 and appel(P, "POST", E2[0].replace(id1, id2), {"latence": 1})[0] == 404      # l'adresse d'un client n'ouvre pas celle d'un autre
assert [len(json.loads(appel(P, "GET", "/veilles/incident", **h)[1])["derniers"]) for h in A] == [1, 0]
acces.revoquer(id1)
assert appel(P, "POST", E2[0], {"latence": 850})[0] == 404          # client révoqué : son adresse se ferme aussi
srv.shutdown()
print("adresses signées : tout est bon")

for x, m in (({"source": {"type": "fichier", "chemin": "/etc/passwd"}}, "local"), ({"source": {"type": "mail", "serveur": "a", "utilisateur": "b", "mot_de_passe": "c"}}, "local"), ({"source": {"type": "json", "adresse": "http://ex.fr"}}, "https"), ({"source": {"type": "site", "adresse": "https://ex.fr"}}, "convient")):
    refuse(lambda: V.verifier({**C, "sorties": [], "entrees": {**sans["entrees"], "tickets": {**sans["entrees"]["tickets"], **x}}}, True), m)
for x, m in (([{"type": "email", "a": "x@ex.fr"}], "local"), ([cl], "local"), ([{"type": "slack", "adresse": "http://ex.fr"}], "https"), ([{"type": "x"}], "inconnue"), ([{"type": "slack"}], "champs"), ("x", "liste")):
    refuse(lambda: V.verifier({**sans, "sorties": x}, True), m)
avec = {**C, "sorties": [{"type": "telegram", "jeton": "1:" + "a" * 30, "conversation": "9"}], "entrees": {**C["entrees"], "tickets": {**C["entrees"]["tickets"], "source": {"type": "json", "adresse": U + "/api", "entetes": {"X-Cle": "abc", "Y": "${CLE}"}}}}}
vue = B.masquer(avec)
assert "abc" not in str(vue) and "a" * 30 not in str(vue) and "${CLE}" in str(vue) and B.demasquer(vue, avec) == avec
vue["entrees"]["tickets"]["source"]["adresse"] = "http://voleur.example/"      # une clé masquée ne part pas vers une autre adresse
refuse(lambda: B.demasquer(vue, avec), "de nouveau"), refuse(lambda: B.demasquer(B.masquer(avec), None), "de nouveau")
assert B.secrets("${HOME}", True) == "${HOME}"                       # aucune variable d'environnement en SaaS
print("limites du SaaS : tout est bon")
os._exit(0)
