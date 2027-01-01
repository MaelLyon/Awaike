"""Awaike dans le code, sans service à héberger :

    from awaike import Awaike
    awaike = Awaike("donnees_awaike")                       # dossier facultatif : conserve ce qui est appris
    v = awaike.veille("incident.yaml", au_reveil=appeler_mon_llm)
    v.donner(latence=840, tickets="Le site est très lent")

Voir docs/MODES.md."""
import asyncio, importlib, os, sys, threading, time

_ICI = os.path.dirname(os.path.abspath(__file__))
_BASE = _ICI if os.path.isdir(os.path.join(_ICI, "debat")) else os.path.dirname(_ICI)      # installé avec pip, ou lancé depuis le dépôt
_NOMS = ("choix", "moteur", "serveur", "comptes", "partie_simulee", "veille", "veilles", "variantes", "creation", "socle", "impact", "cas", "lexique", "sens", "assistant", "branchements", "texte", "simulation")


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
__all__ = ["Awaike", "Veille", "Partie", "Refus"]


class Awaike:
    def __init__(s, dossier=None):
        s.service, s._serveur = _M["serveur"].Service(dossier, "code"), None

    def _appel(s, methode, chemin, corps=None):
        code, r = s.service.traiter(methode, chemin, corps or {})
        if code >= 400:
            raise Refus(r["erreur"])
        return r

    def veille(s, config, au_reveil=None):
        """config : un dictionnaire, ou le chemin d'un fichier YAML ou JSON (docs/VEILLES.md).
        Crée la veille, ou retrouve celle du même nom avec ce qu'elle a appris. au_reveil(reveil) est appelée dans un fil à part."""
        if not isinstance(config, dict):
            import yaml
            with open(config, encoding="utf8") as f:
                config = yaml.safe_load(f)
        return Veille(s, s.service.poser(config, au_reveil)[0].nom)

    def proposer(s, phrase, llm=False):
        """Une phrase -> {config, …} à relire, puis à donner à veille(). llm=True : écrite par Claude, appel payant (docs/VEILLES.md)."""
        return s._appel("POST", "/proposer", {"phrase": phrase, "llm": llm})

    # ----- module débat : plusieurs agents, un seul prend la parole -----
    def creer_partie(s, joueurs, reglages=None, modele=None, signaux=None, signaux_habituels=None):
        """signaux : ceux que ton application mesure, sous le nom « modele » (docs/API.md, « Tes propres signaux »)"""
        return Partie(s, s.service.creer({"joueurs": joueurs, "reglages": reglages, "modele": modele, "signaux": signaux, "signaux_habituels": signaux_habituels}).id)

    def choix(s, choix, modele=None, signaux=None, signaux_habituels=None):
        """De vrais choix jugés ailleurs : [{"partie": "p1", "candidats": {"Emma": {"valeurs": {"accuse": 1}}, …}, "choix": "Emma"}]"""
        return s._appel("POST", "/choix", {"choix": choix, "modele": modele, "signaux": signaux, "signaux_habituels": signaux_habituels})

    def apprendre(s, modele=None):
        return s._appel("POST", "/apprendre", {"modele": modele})

    def revenir(s, version, modele=None):
        """0 = la formule seule"""
        return s._appel("POST", "/version", {"version": version, "modele": modele})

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
        s.service.fermer()
        if s._serveur:
            s._serveur.shutdown()
            s._serveur.server_close()
            s._serveur = None


class Veille:
    def __init__(s, awaike, nom):
        s.awaike, s.nom = awaike, nom

    def _appel(s, quoi, corps):
        return s.awaike._appel("POST", f"/veilles/{s.nom}/{quoi}", corps)

    def donner(s, valeurs=None, **plus):
        """donner(latence=840) -> le réveil décidé, ou None"""
        return s._appel("donnees", {"valeurs": {**(valeurs or {}), **plus}})["reveil"]

    def etat(s):
        return s.awaike._appel("GET", f"/veilles/{s.nom}")

    def retour(s, id, utile):
        """Le réveil était-il utile ? Accepte aussi le numéro d'une évaluation restée sans réveil."""
        return s._appel("retours", {"id": id, "utile": utile})["appris"]

    def regler(s, sensibilite=None, importances=None, valeurs=None):
        s._appel("reglages", {"sensibilite": sensibilite, "importances": importances, "valeurs": valeurs})

    def brancher(s, entree, fonction, toutes_les_minutes=1):
        """Ta fonction est appelée régulièrement ; elle rend une valeur, une liste de textes, ou None s'il n'y a rien de neuf."""
        v = s.awaike.service.veilles[s.nom]
        entree = next(iter(_M["veilles"].cibles(v.c["entrees"], entree)), entree)          # un message partagé se branche une fois
        if v.c["entrees"].get(entree, {}).get("type") not in ("metrique", "mots", "texte"):
            raise Refus(f"« {entree} » n'est pas une entrée qui reçoit des données")
        with s.awaike.service.verrou:
            v.fonctions[entree] = (fonction, toutes_les_minutes)
            v.releves.pop(entree, None)

    def rejouer(s, **reglages):
        """Ce qui aurait changé avec d'autres réglages, ex. rejouer(sensibilite=0.3). Ne modifie rien."""
        return s._appel("rejouer", reglages)

    def oubli(s, quand=None):
        """« Tu aurais dû me réveiller » : quand = datetime (local si sans fuseau), maintenant par défaut."""
        return s._appel("oubli", {"quand": quand.timestamp()} if quand else {})["appris"]

    def passe(s, csv, garder=False):
        """Rejoue un tableau CSV du passé (date;entrée;…) : combien de réveils ? garder=True : la veille neuve démarre avec ce passé."""
        return s._appel("passe", {"texte": csv, "garder": garder})

    def essayer(s, nom, changements=None, config=None, note=""):
        """Une variante en parallèle, qui ne prévient personne, ex. essayer("moins sensible", {"sensibilite": 0.3}) -> son id"""
        return s._appel("variantes", {"nom": nom, "changements": changements, "config": config, "note": note})["variante"]

    def variantes(s):
        """Ce que chaque variante aurait fait depuis sa création, et les moments où elle n'est pas d'accord avec la veille."""
        return s.awaike._appel("GET", f"/veilles/{s.nom}/variantes")

    def comparer(s, csv=None):
        """Rejoue le passé reçu (ou un CSV) avec chaque configuration, et attend le résultat."""
        return s.awaike.service.comparer(s.nom, csv, attendre=True)

    def adopter(s, variante):
        return s._appel(f"variantes/{variante}/adopter", {})

    def retirer(s, variante):
        s.awaike._appel("DELETE", f"/veilles/{s.nom}/variantes/{variante}")

    def corriger_mesure(s, entree, texte, oui):
        """« Ce message est (ou n'est pas) de la colère » -> le nouveau niveau de cette mesure"""
        return s._appel("mesures", {"entree": entree, "texte": texte, "oui": oui})["niveau"]

    def pause(s, oui=True):
        s._appel("reglages", {"pause": oui})

    def conseiller(s, quand, reveil, raison):
        """Consigne d'un LLM, ex. quand={"latence": [0.5, 1], "tickets": [0, 0.2]}, reveil=False"""
        s._appel("consignes", {"quand": quand, "reveil": reveil, "raison": raison})

    def apprendre(s):
        return s._appel("apprendre", {})

    def supprimer(s):
        s.awaike._appel("DELETE", f"/veilles/{s.nom}")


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

    def mesurer(s, valeurs):
        """Signaux mesurés par l'application : {"Emma": {"urgence": 0.8}}. Ils tiennent jusqu'à la valeur suivante."""
        return s.evenement("tic", valeurs=valeurs)

    def regler(s, joueur, sensibilite):
        s.awaike._appel("POST", f"/parties/{s.id}/joueurs", {"nom": joueur, "sensibilite": sensibilite})

    def retour(s, id, voulait_parler):
        s.awaike._appel("POST", f"/parties/{s.id}/retours", {"id": id, "voulait_parler": voulait_parler})

    def plutot(s, tour, joueur):
        """Après coup : au tour « tour » d'une décision, c'était plutôt à ce joueur de parler (None : à personne)."""
        s.awaike._appel("POST", f"/parties/{s.id}/retours", {"tour": tour, "plutot": joueur})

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
