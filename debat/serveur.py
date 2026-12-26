"""Service HTTP : python debat/serveur.py [--port 8787] [--hote 127.0.0.1] [--dossier debat/donnees] [--demo]
Tableau de bord à la même adresse. --demo : de faux joueurs jouent en boucle, rien n'est enregistré.
Contrat complet dans docs/API.md. Un jeton est exigé si la variable VEILLE_JETON est définie."""
import argparse, hmac, json, os, re, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import moteur
from moteur import Refus

LOCAL = ("127.0.0.1", "localhost", "::1")
TAILLE_MAX, PARTIES_MAX, FINIES_MAX = 256 * 1024, 1000, 20
PAGES = {  # le tableau de bord ; ces fichiers ne contiennent aucune donnée de partie
    "/": ("tableau/index.html", "text/html"), "/tableau.js": ("tableau/tableau.js", "text/javascript"), "/moteur.js": ("../poc_taches/front/moteur.js", "text/javascript")}


class Service:
    def __init__(s, dossier=None):
        s.cerveau, s.parties, s.finies, s.verrou = moteur.Cerveau(dossier), {}, {}, threading.Lock()

    def traiter(s, methode, chemin, d, q=None):
        """-> (code, réponse)"""
        if (methode, chemin) == ("GET", "/sante"):
            return 200, {"ok": True, "version": s.cerveau.version, "retours": len(s.cerveau.retours), "parties": len(s.parties)}
        with s.verrou:
            if (methode, chemin) == ("POST", "/parties"):
                if len(s.parties) >= PARTIES_MAX:
                    raise Refus("trop de parties ouvertes : supprimer les parties finies")
                p = moteur.Partie(s.cerveau, d.get("joueurs"), d.get("reglages"))
                s.parties[p.id] = p
                return 201, {"partie": p.id}
            if (methode, chemin) == ("GET", "/parties"):
                return 200, {"parties": [{"partie": p.id, "finie": f, "joueurs": len(p.joueurs), "evenements": p.numero} for f, L in ((False, s.parties), (True, s.finies)) for p in reversed(L.values())]}
            if (methode, chemin) == ("GET", "/reseau"):
                return 200, s.cerveau.etat()
            if (methode, chemin) == ("POST", "/apprendre"):
                return 200, s.cerveau.apprendre()
            if (methode, chemin) == ("POST", "/version"):
                v = d.get("version")
                if isinstance(v, bool) or not isinstance(v, int):
                    raise Refus("« version » doit être un entier")
                s.cerveau.revenir(v)
                return 200, {"version": v}
            m = re.fullmatch(r"/parties/([^/]+)(/evenements|/retours|/suivi|/joueurs)?", chemin)
            if m:
                if (methode, m[2]) == ("GET", "/suivi") and (p := s.parties.get(m[1]) or s.finies.get(m[1])):
                    n = (q or {}).get("depuis", ["0"])[0]
                    if not n.isdecimal():
                        raise Refus("« depuis » doit être un entier")
                    return 200, {**p.suivi(int(n)), "finie": m[1] in s.finies}
                p = s.parties.get(m[1])
                if not p:
                    return 404, {"erreur": "partie inconnue (les parties sont perdues au redémarrage du service)"}
                if (methode, m[2]) == ("POST", "/evenements"):
                    return 200, p.evenement(d)
                if (methode, m[2]) == ("POST", "/retours"):
                    p.retour(d.get("id"), d.get("voulait_parler"))
                    return 200, {"ok": True}
                if (methode, m[2]) == ("POST", "/joueurs"):
                    p.regler(d.get("nom"), d.get("sensibilite"))
                    return 200, {"ok": True}
                if (methode, m[2]) == ("DELETE", None):
                    s.finies[m[1]] = s.parties.pop(m[1])          # les dernières restent consultables dans le tableau de bord
                    while len(s.finies) > FINIES_MAX:
                        del s.finies[next(iter(s.finies))]
                    return 200, {"ok": True}
        return 404, {"erreur": "adresse inconnue, voir docs/API.md"}


def gestionnaire(service, jeton=None):
    class G(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 30

        def _repondre(s, code, d):
            corps = json.dumps(d, ensure_ascii=False).encode()
            s.send_response(code)
            s.send_header("Content-Type", "application/json; charset=utf-8")
            s.send_header("Content-Length", str(len(corps)))
            s.end_headers()
            s.wfile.write(corps)

        def _page(s, chemin):
            fichier, genre = PAGES[chemin]
            with open(os.path.join(ICI, fichier), "rb") as f:
                corps = f.read()
            s.send_response(200)
            for k, v in (("Content-Type", genre + "; charset=utf-8"), ("Content-Length", str(len(corps))), ("Cache-Control", "no-cache"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
                s.send_header(k, v)
            s.end_headers()
            s.wfile.write(corps)

        def _etranger(s):
            """Empêche un autre site, ouvert dans le même navigateur, de lire ou de piloter le service."""
            hote = s.headers.get("Host") or ""
            origine = s.headers.get("Origin")
            return (not jeton and urlsplit("//" + hote).hostname not in LOCAL) or (origine and urlsplit(origine).netloc != hote)

        def _tout(s):
            try:
                n = int(s.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= TAILLE_MAX:
                s.close_connection = True
                return s._repondre(413, {"erreur": "message trop long"})
            brut = s.rfile.read(n)
            if s._etranger():
                return s._repondre(403, {"erreur": "adresse ou origine refusée"})
            u = urlsplit(s.path)
            if s.command == "GET" and u.path in PAGES:
                return s._page(u.path)
            if jeton and not hmac.compare_digest((s.headers.get("Authorization") or "").encode(), f"Bearer {jeton}".encode()):
                return s._repondre(401, {"erreur": "jeton absent ou incorrect"})
            try:
                d = json.loads(brut) if brut else {}
                if not isinstance(d, dict):
                    raise Refus("un objet JSON est attendu")
                r = service.traiter(s.command, u.path, d, parse_qs(u.query))
            except Refus as e:
                r = 400, {"erreur": str(e)}
            except ValueError:
                r = 400, {"erreur": "JSON illisible"}
            except Exception as e:
                print("erreur interne :", repr(e), file=sys.stderr)
                r = 500, {"erreur": "erreur interne du service"}
            s._repondre(*r)

        do_GET = do_POST = do_DELETE = _tout

        def log_message(s, *a):
            pass                                        # pas de contenu de partie dans les journaux

    return G


class Serveur(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(s, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):        # un navigateur fermé en cours de route n'est pas une erreur
            super().handle_error(request, client_address)


def lancer(hote="127.0.0.1", port=8787, dossier=None, jeton=None):
    if hote not in LOCAL and not jeton:
        raise SystemExit("Refus d'écouter hors de cette machine sans jeton : définir VEILLE_JETON.")
    service = Service(dossier)
    srv = Serveur((hote, port), gestionnaire(service, jeton))
    srv.service = service
    return srv


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--hote", default="127.0.0.1")
    a.add_argument("--port", type=int, default=8787)
    a.add_argument("--dossier", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))
    a.add_argument("--demo", action="store_true")
    a = a.parse_args()
    print("Préparation du réseau…", flush=True)
    srv = lancer(a.hote, a.port, None if a.demo else a.dossier, os.environ.get("VEILLE_JETON"))
    if a.demo:
        import partie_simulee
        threading.Thread(target=partie_simulee.demo, args=(srv.service,), daemon=True).start()
    print(f"Prêt. Tableau de bord : http://{a.hote}:{a.port}/", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
