"""Service HTTP : python debat/serveur.py [--port 8787] [--hote 127.0.0.1] [--dossier debat/donnees]
Contrat complet dans docs/API.md. Un jeton est exigé si la variable VEILLE_JETON est définie."""
import argparse, hmac, json, os, re, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import moteur
from moteur import Refus

LOCAL = ("127.0.0.1", "localhost", "::1")
TAILLE_MAX, PARTIES_MAX = 256 * 1024, 1000


class Service:
    def __init__(s, dossier=None):
        s.cerveau, s.parties, s.verrou = moteur.Cerveau(dossier), {}, threading.Lock()

    def traiter(s, methode, chemin, d):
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
            if (methode, chemin) == ("POST", "/apprendre"):
                return 200, s.cerveau.apprendre()
            if (methode, chemin) == ("POST", "/version"):
                v = d.get("version")
                if isinstance(v, bool) or not isinstance(v, int):
                    raise Refus("« version » doit être un entier")
                s.cerveau.revenir(v)
                return 200, {"version": v}
            m = re.fullmatch(r"/parties/([^/]+)(/evenements|/retours)?", chemin)
            if m:
                p = s.parties.get(m[1])
                if not p:
                    return 404, {"erreur": "partie inconnue (les parties sont perdues au redémarrage du service)"}
                if (methode, m[2]) == ("POST", "/evenements"):
                    return 200, p.evenement(d)
                if (methode, m[2]) == ("POST", "/retours"):
                    p.retour(d.get("id"), d.get("voulait_parler"))
                    return 200, {"ok": True}
                if (methode, m[2]) == ("DELETE", None):
                    del s.parties[m[1]]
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

        def _tout(s):
            try:
                n = int(s.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= TAILLE_MAX:
                s.close_connection = True
                return s._repondre(413, {"erreur": "message trop long"})
            brut = s.rfile.read(n)
            if jeton and not hmac.compare_digest((s.headers.get("Authorization") or "").encode(), f"Bearer {jeton}".encode()):
                return s._repondre(401, {"erreur": "jeton absent ou incorrect"})
            try:
                d = json.loads(brut) if brut else {}
                if not isinstance(d, dict):
                    raise Refus("un objet JSON est attendu")
                r = service.traiter(s.command, s.path.split("?")[0], d)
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


def lancer(hote="127.0.0.1", port=8787, dossier=None, jeton=None):
    if hote not in LOCAL and not jeton:
        raise SystemExit("Refus d'écouter hors de cette machine sans jeton : définir VEILLE_JETON.")
    return ThreadingHTTPServer((hote, port), gestionnaire(Service(dossier), jeton))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--hote", default="127.0.0.1")
    a.add_argument("--port", type=int, default=8787)
    a.add_argument("--dossier", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))
    a = a.parse_args()
    print("Préparation du réseau…", flush=True)
    srv = lancer(a.hote, a.port, a.dossier, os.environ.get("VEILLE_JETON"))
    print(f"Prêt : http://{a.hote}:{a.port}/sante", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
