"""Client Python (3.9+), sans dépendance. À copier dans l'application."""
import json, time, urllib.error, urllib.request, uuid


class Veille:
    def __init__(s, url="http://127.0.0.1:8787", jeton=None, delai=3):
        s.url, s.jeton, s.delai = url, jeton, delai

    def appel(s, methode, chemin, corps=None):
        h = {"Content-Type": "application/json", **({"Authorization": f"Bearer {s.jeton}"} if s.jeton else {})}
        r = urllib.request.Request(s.url + chemin, json.dumps(corps).encode() if corps is not None else None, h, method=methode)
        try:
            with urllib.request.urlopen(r, timeout=s.delai) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{e.code} : {json.load(e).get('erreur')}") from None

    def creer_partie(s, joueurs, reglages=None, **modele):
        """modele : facultatif, modele="mon-jeu", signaux={...}, signaux_habituels=False (docs/API.md, « Tes propres signaux »)"""
        return s.appel("POST", "/parties", {"joueurs": joueurs, "reglages": reglages, **modele})["partie"]

    def evenement(s, partie, **e):
        return s.appel("POST", f"/parties/{partie}/evenements", {"id": str(uuid.uuid4()), **e})

    def retour(s, partie, id, voulait_parler):
        return s.appel("POST", f"/parties/{partie}/retours", {"id": id, "voulait_parler": voulait_parler})

    def plutot(s, partie, tour, joueur):
        """Après coup : à ce tour, c'était plutôt à ce joueur de parler (None : à personne)."""
        return s.appel("POST", f"/parties/{partie}/retours", {"tour": tour, "plutot": joueur})

    def finir(s, partie):
        return s.appel("DELETE", f"/parties/{partie}")

    def apprendre(s, modele=None):
        return s.appel("POST", "/apprendre", {"modele": modele})

    def debattre(s, partie, faire_parler, duree=None, sur_message=lambda joueur, m: None, attendre=time.sleep):
        """Mène un débat complet. faire_parler(decision) appelle le LLM : {"texte": ..., "vise": ...} ou None si le joueur passe."""
        d = s.evenement(partie, type="phase", phase="debat", duree=duree)
        while d["decision"] in ("parler", "attendre"):
            if d["decision"] == "attendre":
                attendre(d["relancer_dans"])
                d = s.evenement(partie, type="tic")
                continue
            m = faire_parler(d)
            if m:
                sur_message(d["joueur"], m)
                d = s.evenement(partie, type="message", auteur=d["joueur"], texte=m["texte"], vise=m.get("vise"))
            else:
                d = s.evenement(partie, type="passe", joueur=d["joueur"])
        s.evenement(partie, type="phase", phase="autre")
        return d
