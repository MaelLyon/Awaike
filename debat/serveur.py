"""Service HTTP et tableau de bord. Contrat complet dans docs/API.md, modes d'utilisation dans docs/MODES.md.
  python debat/serveur.py [--port 8787] [--hote 127.0.0.1] [--dossier debat/donnees] [--demo]     une seule application
  python debat/serveur.py --saas [...]                                                            plusieurs clients, une clé chacun
En mode simple, un jeton est exigé si la variable VEILLE_JETON est définie."""
import argparse, collections, hmac, html, json, os, re, signal, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
ACCUEIL = next(d for d in (os.path.join(RACINE, "awaike"), RACINE) if os.path.exists(os.path.join(d, "veilles.py")))      # dépôt, ou paquet installé
sys.path[:0] = [ICI, ACCUEIL]
import choix, moteur, partie_simulee, sens, variantes, veilles
import creation, impact, socle
from moteur import Refus

def _commit():
    """La version déployée, écrite par deploiement/tirer.sh au moment de construire. Absente ailleurs."""
    try:
        with open(os.path.join(ACCUEIL, "commit.txt"), encoding="utf8") as f:
            return {"commit": f.read().strip()[:40]}
    except OSError:
        return {}


COMMIT = _commit()
LOCAL = ("127.0.0.1", "localhost", "::1")
MODELES_MAX = 20       # modèles de signaux différents, par application
TAILLE_MAX, FINIES_MAX, FLUX_MAX, OUBLI_PARTIE = 256 * 1024, 20, 20, 6 * 3600
PAGES = {  # le tableau de bord ; ces fichiers ne contiennent aucune donnée de partie
    "/": (ACCUEIL + "/tableau/index.html", "text/html"), "/awaike.js": (ACCUEIL + "/tableau/awaike.js", "text/javascript"), "/awaike.css": (ACCUEIL + "/tableau/awaike.css", "text/css"),
    "/debat": ("tableau/index.html", "text/html"), "/tableau.js": ("tableau/tableau.js", "text/javascript"), "/tableau.css": ("tableau/tableau.css", "text/css"), "/onest.woff2": ("tableau/onest.woff2", "font/woff2"),
    "/moteur.js": ("../poc_taches/front/moteur.js", "text/javascript")}


class Trop(Refus):
    """Limite atteinte (429)."""


class Service(veilles.Veilles, variantes.Variantes, creation.Creations, socle.Socle):
    """Les veilles, les parties du module débat et les compteurs d'UNE application cliente. Utilisable sans HTTP : voir le paquet « awaike »."""

    def __init__(s, dossier=None, mode="local", nom=None, limites=None):
        s.cerveau, s.parties, s.finies, s.verrou = moteur.Cerveau(dossier), {}, {}, threading.Lock()
        s.cerveaux = {moteur.HABITUEL: s.cerveau}
        s.mode, s.nom, s.dossier = mode, nom, dossier
        s.limites = {"parties": 1000, "evenements_mois": None, **(limites or {})}
        s.change, s.numero, s.flux_ouverts = threading.Condition(s.verrou), 0, 0          # réveille les tableaux de bord ouverts
        s.debut, s.durees, s.usage, s.usage_ecrit = time.time(), collections.deque(maxlen=500), {}, True
        if dossier and os.path.exists(os.path.join(dossier, "usage.json")):
            with open(os.path.join(dossier, "usage.json"), encoding="utf8") as f:
                s.usage = json.load(f)
        s.anciennes, s.appels_creation = [], {}             # sans dossier, ces notes restent en mémoire
        s._init_socle()
        s._init_veilles()

    # ----- compteurs -----
    def compter(s, quoi, n=1):
        m = s.usage.setdefault(time.strftime("%Y-%m", time.gmtime()), {"evenements": 0, "paroles": 0, "parties": 0, "entrainements": 0})
        if quoi == "evenements" and s.limites["evenements_mois"] and m["evenements"] + n > s.limites["evenements_mois"]:
            raise Trop("limite mensuelle d'événements atteinte")
        m[quoi] = m.get(quoi, 0) + n
        s.usage_ecrit = False

    def sauver(s):
        with s.verrou:
            for v in s.veilles.values():
                v.garder_donnees()
            if not s.dossier or s.usage_ecrit:
                return
            f = os.path.join(s.dossier, "usage.json")
            with open(f + ".tmp", "w", encoding="utf8") as g:
                json.dump(s.usage, g)
            os.replace(f + ".tmp", f)
            s.usage_ecrit = True

    def sante(s):
        d = sorted(s.durees)
        oui = sum(r["Y"] for r in s.cerveau.retours)
        return {"ok": True, **COMMIT, "version": s.cerveau.version, "retours": len(s.cerveau.retours), "oui": oui, "parties": len(s.parties), "veilles": len(s.veilles), "mode": s.mode, "nom": s.nom, "depuis": round(time.time() - s.debut), "maintenant": round(time.time(), 2),
                "calcul_ms": {"moyen": round(sum(d) / len(d), 2), "p95": round(d[int(len(d) * 0.95)], 2)} if d else None, "usage": s.usage, "limites": s.limites, "conserve": bool(s.dossier), "claude": creation.pret(), "partage": {"accord": s.accord} if s.voisins else None, "impact": impact.reunir([v.impact for v in s.veilles.values() if not v.essai])}

    # ----- modèles du module débats -----
    def modele(s, nom=None, d=None):
        """Le cerveau d'un modèle : ses signaux, ce qu'il a appris. d : une demande qui peut déclarer ses signaux."""
        nom, d = nom or moteur.HABITUEL, d or {}
        if not isinstance(nom, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", nom):
            raise Refus("« modele » : 40 minuscules, chiffres, « - » ou « _ » au plus")
        if d.get("signaux") is None:
            if d.get("signaux_habituels") is not None:
                raise Refus("« signaux_habituels » accompagne « signaux »")
            if nom not in s.cerveaux:
                f = s.dossier and os.path.join(s.dossier, "modeles", nom, "signaux.json")
                if not f or not os.path.exists(f):
                    raise Refus(f"modèle inconnu : {nom}. Le déclarer avec « signaux »")
                with open(f, encoding="utf8") as g:
                    s._ouvrir_modele(nom, json.load(g))
            return s.cerveaux[nom]
        if nom == moteur.HABITUEL:
            raise Refus("avec « signaux », donner un nom au « modele », par exemple \"mon-jeu\"")
        recu = {"signaux": d["signaux"], "habituels": d.get("signaux_habituels", True)}
        if nom not in s.cerveaux or s.cerveaux[nom].declare != recu:
            s._ouvrir_modele(nom, recu, True)
        return s.cerveaux[nom]

    def _ouvrir_modele(s, nom, recu, ecrire=False):
        lus = moteur.lire_signaux(recu["signaux"], recu["habituels"])
        racine = s.dossier and os.path.join(s.dossier, "modeles")
        connus = {*s.cerveaux, *(os.listdir(racine) if racine and os.path.isdir(racine) else [])} - {moteur.HABITUEL}
        if nom not in connus and len(connus) >= MODELES_MAX:
            raise Trop(f"{MODELES_MAX} modèles au plus")
        c = moteur.Cerveau(racine and os.path.join(racine, nom), nom=nom, **lus)
        if not racine and nom in s.cerveaux:            # rien sur disque : on garde ce qui est en mémoire, si les signaux sont les mêmes
            a = s.cerveaux[nom]
            if a.noms == c.noms:
                c.retours, c.choix, c.reseau, c.version, c.controles = a.retours, a.choix, a.reseau, a.version, a.controles
        c.declare = recu
        if racine and ecrire:
            with open(os.path.join(racine, nom, "signaux.json"), "w", encoding="utf8") as f:
                json.dump(recu, f, ensure_ascii=False)
        s.cerveaux[nom] = c

    # ----- parties -----
    def creer(s, d, essai=False):
        with s.verrou:
            return s._creer(d, essai)

    def _creer(s, d, essai=False):
        for p in [p for p in s.parties.values() if time.time() - p.actif > OUBLI_PARTIE]:
            s._finir(p.id)                              # partie abandonnée
        if len(s.parties) >= s.limites["parties"]:
            raise Trop("trop de parties ouvertes : terminer les parties finies")
        c = s.modele(d.get("modele"), d)
        p = moteur.Partie(c.essai() if essai else c, d.get("joueurs"), d.get("reglages"))
        p.essai, p.actif, p.cree = essai, time.time(), time.time()
        if not essai:
            s.compter("parties")
        s.parties[p.id] = p
        s._bouge()
        return p

    def _finir(s, id):
        s.finies[id] = s.parties.pop(id)                # les dernières restent consultables dans le tableau de bord
        while len(s.finies) > FINIES_MAX:
            del s.finies[next(iter(s.finies))]

    def _liste(s):
        return [{"partie": p.id, "finie": f, "essai": p.essai, "cree": round(p.cree), "joueurs": len(p.joueurs), "evenements": p.numero, **p.compte} for f, L in ((False, s.parties), (True, s.finies)) for p in reversed(L.values())]

    def _suivi(s, id, depuis):
        p = s.parties.get(id) or s.finies.get(id)
        return p and {**p.suivi(depuis), "finie": id in s.finies, "essai": p.essai}

    def _bouge(s):
        s.numero += 1
        s.change.notify_all()

    def instant(s, partie, depuis):
        """Ce qu'un tableau de bord doit afficher maintenant (à appeler avec le verrou)."""
        L = s._liste()
        id = partie or next((p["partie"] for p in L if not p["finie"]), L[0]["partie"] if L else None)
        return id, {"service": s.sante(), "parties": L, "suivi": s._suivi(id, depuis(id)) if id else None}

    def instant_veilles(s, nom, vu):
        """Même chose pour les veilles. vu : {veille: dernier numéro déjà envoyé}"""
        v = None if nom == "-" else s.veilles.get(nom) or next(iter(s.veilles.values()), None)      # « - » : la vue d'ensemble
        r = {"service": s.sante(), "demo": s.essai_en_cours, "veilles": [x.resume() for x in s.veilles.values()], "veille": None}
        if v:
            r["complet"], depuis = v not in vu, vu.get(v, -1)
            vu.clear()
            vu[v] = len(v.journal) - 1
            r["veille"] = {**s.vue(v, depuis), "variantes": None if v.essai else variantes.tableau(v), "atelier": s.adresse_atelier(v)}
        return r

    def fermer(s):
        s.ferme = True
        s.lectures.shutdown(wait=False, cancel_futures=True)
        s.envois.shutdown(wait=False)
        s.sauver()

    def lancer_demo(s):
        with s.verrou:
            if any(p.essai for p in s.parties.values()):
                raise Refus("une démonstration est déjà en cours")
        threading.Thread(target=partie_simulee.demo, args=(s,), kwargs={"parties": 1}, daemon=True).start()

    def traiter(s, methode, chemin, d, q=None):
        """-> (code, réponse)"""
        if (methode, chemin) == ("GET", "/sante"):
            with s.verrou:
                return 200, s.sante()
        if (methode, chemin) == ("POST", "/veilles"):
            note = creation.lire_creation(d.pop("creation", None))
            v, neuve = s.poser(d, creation=note)
            return (201 if neuve else 200), {"nom": v.nom, "creee": neuve}
        if (methode, chemin) == ("POST", "/proposer"):
            if not isinstance(d.get("phrase"), str) or not 0 < len(d["phrase"].strip()) <= 1000:
                raise Refus("« phrase » : décrire le besoin en 1000 caractères au plus")
            if not isinstance(d.get("llm", False), bool):
                raise Refus("« llm » doit être true ou false")
            return 200, s.proposer(d["phrase"], d.get("llm", False))
        if (methode, chemin) == ("POST", "/partage"):
            s.partager(d.get("accord"))
            return 200, {"ok": True, "accord": s.accord}
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)/passe", chemin)
        if methode == "POST" and m:
            return 200, s.passe(m[1], d)
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)/cas", chemin)
        if m and methode == "GET":
            return 200, s.cas_de(m[1])
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)/variantes((?:/[a-z0-9]+){0,2})", chemin)
        if m:
            return s.traiter_variantes(methode, m[1], m[2], d)
        if (methode, chemin) == ("GET", "/sens"):
            return 200, {"disponible": veilles.sens_disponible(), "mesures": sens.TOUTES_PRETES}
        if (methode, chemin) == ("POST", "/essayer-mesures"):
            return 200, veilles.essayer_mesures(d)
        if (methode, chemin) == ("POST", "/essayer-source"):
            return 200, s.essayer_source(d)
        if (methode, chemin) == ("POST", "/essayer-sortie"):
            return 200, s.essayer_sortie(d)
        if (methode, chemin) == ("POST", "/demonstration"):
            s.demonstration()
            return 200, {"ok": True}
        if (methode, chemin) == ("POST", "/demo"):
            s.lancer_demo()
            return 200, {"ok": True}
        m = methode == "POST" and re.fullmatch(r"/veilles/([a-z0-9_-]+)/donnees", chemin)
        if m:
            veilles.lire_avant(s.veilles.get(m[1]), d.get("valeurs"))
        with s.verrou:
            r = s._traiter(methode, chemin, d, q or {})
            if methode != "GET" and r[0] < 400:
                s._bouge()
            return r

    def _traiter(s, methode, chemin, d, q):
        if chemin.startswith("/veilles"):
            return s._traiter_veilles(methode, chemin, d, q, entier)
        if (methode, chemin) == ("POST", "/parties"):
            p = s._creer(d)
            return 201, {"partie": p.id, "modele": p.cerveau.nom}
        if (methode, chemin) == ("GET", "/parties"):
            return 200, {"parties": s._liste()}
        if (methode, chemin) == ("GET", "/reseau"):
            return 200, s.modele(q.get("modele", [None])[0]).etat()
        if (methode, chemin) == ("POST", "/apprendre"):
            r = s.modele(d.get("modele")).apprendre()
            if r["appris"]:
                s.compter("entrainements")
            return 200, r
        if (methode, chemin) == ("POST", "/version"):
            v = d.get("version")
            if isinstance(v, bool) or not isinstance(v, int):
                raise Refus("« version » doit être un entier")
            s.modele(d.get("modele")).revenir(v)
            return 200, {"version": v}
        if (methode, chemin) == ("POST", "/choix"):
            c = s.modele(d.get("modele"), d)
            return 200, {"ajoutes": c.importer(d.get("choix")), "choix": len(c.choix)}
        m = re.fullmatch(r"/parties/([^/]+)(/evenements|/retours|/suivi|/joueurs)?", chemin)
        if not m:
            return 404, {"erreur": "adresse inconnue, voir docs/API.md"}
        if (methode, m[2]) == ("GET", "/suivi"):
            r = s._suivi(m[1], entier(q, "depuis"))
            return (200, r) if r else (404, {"erreur": "partie inconnue"})
        p = s.parties.get(m[1])
        if not p:
            return 404, {"erreur": "partie inconnue (les parties sont perdues au redémarrage du service)"}
        if (methode, m[2]) == ("POST", "/evenements"):
            if not p.essai:
                s.compter("evenements")
            t = time.perf_counter()
            paroles, p.actif = p.compte["paroles"], time.time()
            r = p.evenement(d)
            s.durees.append((time.perf_counter() - t) * 1000)
            if not p.essai and p.compte["paroles"] > paroles:
                s.compter("paroles")
            return 200, r
        if (methode, m[2]) == ("POST", "/retours"):
            if "plutot" in d:
                p.plutot(d.get("tour"), d["plutot"])
            else:
                p.retour(d.get("id"), d.get("voulait_parler"))
            return 200, {"ok": True}
        if (methode, m[2]) == ("POST", "/joueurs"):
            p.regler(d.get("nom"), d.get("sensibilite"))
            return 200, {"ok": True}
        if (methode, m[2]) == ("DELETE", None):
            s._finir(m[1])
            return 200, {"ok": True}
        return 404, {"erreur": "adresse inconnue, voir docs/API.md"}


def entier(q, nom):
    n = q.get(nom, ["0"])[0]
    if not re.fullmatch(r"[0-9]{1,12}", n):
        raise Refus(f"« {nom} » doit être un entier")
    return int(n)


class UnSeul:
    """Mode simple : une application, un jeton facultatif."""

    def __init__(s, service, jeton=None):
        s.service, s.jeton, s.ouvert = service, jeton, not jeton

    def trouver(s, porteur):
        return s.service if not s.jeton or hmac.compare_digest(porteur.encode(), s.jeton.encode()) else None

    def valable(s, porteur, service):
        return True

    def par_client(s, id):
        return s.service if id == "-" else None

    def admettre(s, id):
        pass

    def sauver(s):
        s.service.sauver()

    def charger(s):
        pass


def gestionnaire(acces):
    class G(BaseHTTPRequestHandler):
        protocol_version, server_version, sys_version = "HTTP/1.1", "Awaike", ""
        timeout = 30

        def _repondre(s, code, d):
            corps = json.dumps(d, ensure_ascii=False).encode()
            s.send_response(code)
            s.send_header("Content-Type", "application/json; charset=utf-8")
            s.send_header("Content-Length", str(len(corps)))
            s.send_header("Cache-Control", "no-store")
            s.end_headers()
            s.wfile.write(corps)

        def _page(s, chemin):
            fichier, genre = PAGES[chemin]
            with open(os.path.join(ICI, fichier), "rb") as f:
                corps = f.read()
            s.send_response(200)
            for k, v in (("Content-Type", genre + "; charset=utf-8"), ("Content-Length", str(len(corps))), ("Cache-Control", "no-cache"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
                s.send_header(k, v)
            s.end_headers()
            s.wfile.write(corps)

        def _etranger(s):
            """Empêche un autre site, ouvert dans le même navigateur, de lire ou de piloter le service."""
            hote = s.headers.get("Host") or ""
            origine = s.headers.get("Origin")
            return (acces.ouvert and urlsplit("//" + hote).hostname not in LOCAL) or (origine and urlsplit(origine).netloc != hote)

        def _flux(s, service, q):
            """Tableau de bord en direct : une ligne « data: » à chaque changement, un signe de vie toutes les 15 s."""
            partie, id, n = q.get("partie", [""])[0], q.get("connue", [""])[0] or None, entier(q, "depuis")     # connue : partie déjà affichée jusqu'à « depuis »

            def etat():
                nonlocal id, n
                id2, e = service.instant(partie, lambda x: n if x == id else 0)
                if id2 != id:
                    id, n = id2, 0
                if e["suivi"] and e["suivi"]["historique"]:
                    n = e["suivi"]["historique"][-1]["n"]
                return e

            s._pousser(service, etat)

        def _pousser(s, service, produire):
            vu = None
            with service.verrou:
                if service.flux_ouverts >= FLUX_MAX:
                    raise Trop("trop de tableaux de bord ouverts")
                service.flux_ouverts += 1
            try:
                s.close_connection = True
                s.send_response(200)
                for k, v in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("X-Accel-Buffering", "no"), ("Connection", "close")):
                    s.send_header(k, v)
                s.end_headers()
                while acces.valable(s._porteur(), service):          # une clé révoquée ferme aussi les pages ouvertes
                    with service.change:
                        if service.numero == vu:
                            service.change.wait(15)
                        nouveau = service.numero != vu
                        if nouveau:
                            vu = service.numero
                            etat = produire()
                    s.wfile.write(b"data: " + json.dumps(etat, ensure_ascii=False).encode() + b"\n\n" if nouveau else b": vivant\n\n")
                    s.wfile.flush()
                    time.sleep(0.05)                                   # regroupe les rafales
            finally:
                with service.verrou:
                    service.flux_ouverts -= 1

        def _signee(s, u, brut):
            """/entrees/… et /avis/… : pas de clé, mais une adresse signée. -> True si la demande a été traitée"""
            m = re.fullmatch(r"/entrees/(-|[0-9a-f]{12})\.([a-z0-9_-]{1,60})\.([0-9a-f]{40})", u.path)
            t = re.fullmatch(r"/atelier/(-|[0-9a-f]{12})\.([a-z0-9_-]{1,60})\.([0-9a-f]{40})", u.path)
            if t:                                                      # pour un LLM : essayer et comparer, jamais adopter
                service = acces.par_client(t[1])
                if not service or not hmac.compare_digest(service.signer("atelier", t[2]), t[3]):
                    s._repondre(404, {"erreur": "adresse inconnue"})
                    return True
                acces.admettre(t[1])
                d = json.loads(brut) if s.command == "POST" else None
                if s.command not in ("GET", "POST") or s.command == "POST" and (not isinstance(d, dict) or not d):
                    raise Refus("GET pour lire, POST avec un objet JSON pour essayer")
                s._repondre(200, service.atelier_llm(t[2], d))
                return True
            a = re.fullmatch(r"/avis/(-|[0-9a-f]{12})\.([a-z0-9_-]{1,60})\.(\d{1,12})\.([0-9a-f]{40})", u.path)
            if not m and not a:
                return False
            service = acces.par_client((m or a)[1])
            attendu = service and (service.signer("entree", m[2]) if m else service.signer("avis", a[2], int(a[3])))
            if not service or not hmac.compare_digest(attendu, (m or a)[4 if a else 3]):
                s._repondre(404, {"erreur": "adresse inconnue"})
                return True
            acces.admettre((m or a)[1])
            if m:
                if s.command != "POST":
                    raise Refus("envoyer les données avec POST")
                s._repondre(200, service.recevoir_entree(m[2], brut, parse_qs(u.query)))
                return True
            with service.verrou:
                v = service.veilles.get(a[2])
                r = v and next((r for r in v.reveils if r["reveil"] == int(a[3])), None)
                if not r:
                    return s._avis("Ce réveil n'est plus disponible.") or True
                if s.command == "POST":
                    utile = parse_qs(brut.decode("utf8", "replace")).get("utile", [""])[0]
                    if utile not in ("oui", "non"):
                        raise Refus("« utile » doit être oui ou non")
                    v.juger(r["reveil"], utile == "oui")
                    service._bouge()
                    return s._avis("Merci, c'est noté. Awaike en tiendra compte.") or True
            s._avis(r["besoin"], True)                                 # la page demande un clic : l'aperçu automatique d'une messagerie ne répond pas à ta place
            return True

        def _avis(s, texte, question=False):
            corps = ('<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Awaike</title><style>:root{color-scheme:light dark}'
                     'body{font:18px/1.5 system-ui,sans-serif;max-width:34rem;margin:12vh auto;padding:0 20px;background:light-dark(#fbfbf2,#0d1c24);color:light-dark(#13242e,#eaf3f2)}button{font:600 18px system-ui;padding:14px 26px;margin:12px 12px 0 0;border-radius:8px;border:2px solid;background:none;color:inherit;cursor:pointer}</style>'
                     f'<h1>Awaike</h1><p>{html.escape(texte)}</p>' + ('<form method="post"><p>Ce réveil était-il utile ?</p><button name="utile" value="oui">Utile</button><button name="utile" value="non">Inutile</button></form>' if question else "")).encode()
            s.send_response(200)
            for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(corps))), ("Cache-Control", "no-store"), ("Referrer-Policy", "same-origin"), ("X-Content-Type-Options", "nosniff"),
                         ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")):
                s.send_header(k, v)
            s.end_headers()
            s.wfile.write(corps)

        def _porteur(s):
            return (s.headers.get("Authorization") or "").removeprefix("Bearer ")

        def _tout(s):
            try:
                n = int(s.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= (4 * TAILLE_MAX if urlsplit(s.path).path.endswith(("/passe", "/variantes/comparer")) else TAILLE_MAX):
                s.close_connection = True
                return s._repondre(413, {"erreur": "message trop long"})
            brut = s.rfile.read(n)
            if s._etranger():
                return s._repondre(403, {"erreur": "adresse ou origine refusée"})
            u = urlsplit(s.path)
            if s.command == "GET" and u.path in PAGES:
                return s._page(u.path)
            try:
                if s._signee(u, brut):
                    return
                service = acces.trouver(s._porteur())
                if not service:
                    if (s.command, u.path) == ("GET", "/sante") and not s._porteur():
                        return s._repondre(200, {"ok": True, **COMMIT})        # pour la surveillance ; le dépôt est public, sa version aussi
                    return s._repondre(401, {"erreur": "clé absente ou incorrecte"})
                if (s.command, u.path) == ("GET", "/flux"):
                    return s._flux(service, parse_qs(u.query))
                if (s.command, u.path) == ("GET", "/flux-veilles"):
                    nom, vu = parse_qs(u.query).get("veille", [""])[0], {}
                    return s._pousser(service, lambda: service.instant_veilles(nom, vu))
                d = json.loads(brut) if brut else {}
                if not isinstance(d, dict):
                    raise Refus("un objet JSON est attendu")
                r = service.traiter(s.command, u.path, d, parse_qs(u.query))
            except Refus as e:
                r = 429 if isinstance(e, Trop) else 400, {"erreur": str(e)}
            except ValueError:
                r = 400, {"erreur": "JSON illisible"}
            except (ConnectionError, TimeoutError):
                return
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


def lancer(hote="127.0.0.1", port=8787, dossier=None, jeton=None, acces=None):
    """acces : comptes.Comptes pour plusieurs clients ; sinon une seule application."""
    if not acces:
        if hote not in LOCAL and not jeton:
            raise SystemExit("Refus d'écouter hors de cette machine sans jeton : définir VEILLE_JETON.")
        acces = UnSeul(Service(dossier), jeton)
    srv = Serveur((hote, port), gestionnaire(acces))
    srv.acces, srv.service = acces, getattr(acces, "service", None)
    if srv.service and hote in LOCAL and not srv.service.adresse:
        srv.service.adresse = "http://%s:%d" % srv.server_address[:2]
    return srv


def principal(args=None, dossier=os.path.join(ICI, "donnees")):
    a = argparse.ArgumentParser(prog="awaike")
    a.add_argument("--hote", default="127.0.0.1")
    a.add_argument("--port", type=int, default=8787)
    a.add_argument("--dossier", default=dossier)
    a.add_argument("--demo", action="store_true", help="lance la démonstration ; rien n'est enregistré")
    a.add_argument("--ouvrir", action="store_true", help="ouvre le tableau de bord dans le navigateur")
    a.add_argument("--saas", action="store_true", help="plusieurs clients, une clé chacun")
    a = a.parse_args(args)
    print("Préparation du réseau…", flush=True)
    if a.saas:
        import comptes
        acces = comptes.Comptes(a.dossier)
        srv = lancer(a.hote, a.port, acces=acces)
        print(f"Clients actifs : {len(acces.lister())}. Créer une clé : python -m awaike cle creer NOM --dossier {a.dossier}", flush=True)
    else:
        srv = lancer(a.hote, a.port, None if a.demo else a.dossier, os.environ.get("VEILLE_JETON"))
        if a.demo:
            srv.service.demonstration()
            threading.Thread(target=partie_simulee.demo, args=(srv.service,), daemon=True).start()
    threading.Thread(target=srv.acces.charger, daemon=True).start()
    print(f"Prêt. Tableau de bord : http://{a.hote}:{a.port}/", flush=True)
    if a.ouvrir:
        webbrowser.open(f"http://{a.hote}:{a.port}/")

    def arret(*_):
        raise KeyboardInterrupt

    def sauver():
        while True:
            time.sleep(30)
            srv.acces.sauver()

    signal.signal(signal.SIGTERM, arret)
    threading.Thread(target=sauver, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.acces.sauver()


if __name__ == "__main__":
    import serveur                                      # le même module que celui vu par comptes.py
    serveur.principal()
