"""Awaike dans le code, sans service ni réseau :

    from awaike import Awaike
    veille = Awaike("donnees_awaike")                       # dossier facultatif : conserve ce qui est appris
    partie = veille.creer_partie([{"nom": "Léa"}, {"nom": "Marc", "sensibilite": 0.3}])
    partie.debattre(faire_parler, duree=300)                # faire_parler(decision) -> {"texte": ..., "vise": ...} ou None

Voir docs/MODES.md."""
import asyncio, importlib, os, sys, threading, time

_ICI = os.path.dirname(os.path.abspath(__file__))
_BASE = _ICI if os.path.isdir(os.path.join(_ICI, "debat")) else os.path.dirname(_ICI)      # installé avec pip, ou lancé depuis le dépôt
_NOMS = ("moteur", "serveur", "comptes", "partie_simulee", "veille", "texte")


def _charger():
    """Importe les modules internes sans gêner ceux de l'application qui porteraient le même nom (« moteur », « texte »...)."""
    chemin, avant = list(sys.path), {n: sys.modules.pop(n) for n in _NOMS if n in sys.modules}
    try:
        sys.path.insert(0, os.path.join(_BASE, "debat"))
        importlib.import_module("comptes")
        return {n: sys.modules.pop(n) for n in _NOMS}
    finally:
        sys.path[:] = chemin
        for n in _NOMS:
            sys.modules.pop(n, None)
        sys.modules.update(avant)


_M = _charger()
Refus = _M["moteur"].Refus
__all__ = ["Awaike", "Partie", "Refus"]


class Awaike:
    def __init__(s, dossier=None):
        s.service, s._serveur = _M["serveur"].Service(dossier, "code"), None

    def _appel(s, methode, chemin, corps=None):
        code, r = s.service.traiter(methode, chemin, corps or {})
        if code >= 400:
            raise Refus(r["erreur"])
        return r

    def creer_partie(s, joueurs, reglages=None):
        return Partie(s, s.service.creer({"joueurs": joueurs, "reglages": reglages}).id)

    def apprendre(s):
        return s._appel("POST", "/apprendre")

    def revenir(s, version):
        """0 = réseau de départ"""
        return s._appel("POST", "/version", {"version": version})

    def sante(s):
        return s._appel("GET", "/sante")

    def tableau(s, port=8787, hote="127.0.0.1", jeton=None):
        """Facultatif : ouvre le tableau de bord de ce même programme. -> son adresse"""
        if not s._serveur:
            m = _M["serveur"]
            s._serveur = m.lancer(hote, port, jeton=jeton, acces=m.UnSeul(s.service, jeton) if hote in m.LOCAL or jeton else None)
            threading.Thread(target=s._serveur.serve_forever, daemon=True).start()
        return "http://%s:%d/" % s._serveur.server_address[:2]

    def fermer(s):
        s.service.sauver()
        if s._serveur:
            s._serveur.shutdown()
            s._serveur.server_close()
            s._serveur = None


class Partie:
    def __init__(s, awaike, id):
        s.awaike, s.id = awaike, id

    def evenement(s, type, **e):
        """-> décision : voir docs/API.md"""
        return s.awaike._appel("POST", f"/parties/{s.id}/evenements", {"type": type, **{k: v for k, v in e.items() if v is not None or k == "cible"}})

    def message(s, auteur, texte, vise=None, visible_par=None):
        return s.evenement("message", auteur=auteur, texte=texte, vise=vise, visible_par=visible_par)

    def passe(s, joueur):
        return s.evenement("passe", joueur=joueur)

    def vote(s, auteur, cible):
        return s.evenement("vote", auteur=auteur, cible=cible)

    def elimination(s, joueur):
        return s.evenement("elimination", joueur=joueur)

    def interet(s, joueur, pour, force=1):
        return s.evenement("interet", joueur=joueur, pour=pour, force=force)

    def information(s, joueur, force=1):
        return s.evenement("information", joueur=joueur, force=force)

    def ouvrir(s, duree=None):
        return s.evenement("phase", phase="debat", duree=duree)

    def fermer(s):
        return s.evenement("phase", phase="autre")

    def attendre(s):
        """À appeler après « relancer_dans » secondes sans événement."""
        return s.evenement("tic")

    def regler(s, joueur, sensibilite):
        s.awaike._appel("POST", f"/parties/{s.id}/joueurs", {"nom": joueur, "sensibilite": sensibilite})

    def retour(s, id, voulait_parler):
        s.awaike._appel("POST", f"/parties/{s.id}/retours", {"id": id, "voulait_parler": voulait_parler})

    def finir(s):
        s.awaike._appel("DELETE", f"/parties/{s.id}")

    def _suite(s, d, m):
        return s.message(d["joueur"], m["texte"], m.get("vise")) if m else s.passe(d["joueur"])

    def debattre(s, faire_parler, duree=None, sur_message=lambda joueur, m: None, attendre=time.sleep):
        """Mène un débat complet. faire_parler(decision) appelle le LLM : {"texte": ..., "vise": ...} ou None si le joueur passe."""
        d = s.ouvrir(duree)
        while d["decision"] in ("parler", "attendre"):
            if d["decision"] == "attendre":
                attendre(d["relancer_dans"])
                d = s.attendre()
                continue
            m = faire_parler(d)
            if m:
                sur_message(d["joueur"], m)
            d = s._suite(d, m)
        s.fermer()
        return d

    async def debattre_async(s, faire_parler, duree=None, sur_message=lambda joueur, m: None):
        """Même chose avec un faire_parler asynchrone."""
        d = s.ouvrir(duree)
        while d["decision"] in ("parler", "attendre"):
            if d["decision"] == "attendre":
                await asyncio.sleep(d["relancer_dans"])
                d = s.attendre()
                continue
            m = await faire_parler(d)
            if m:
                sur_message(d["joueur"], m)
            d = s._suite(d, m)
        s.fermer()
        return d
