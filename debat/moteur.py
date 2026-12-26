"""Débat libre entre joueurs IA : à chaque événement, un petit réseau mesure l'envie de parler de chaque joueur,
et un arbitre donne la parole à la plus forte envie. Aucun appel à un LLM ici : c'est l'application qui fait parler le joueur."""
import copy, json, math, os, re, sys, time, unicodedata, uuid

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "poc_taches"))
import veille

# nom du signal : (importance par défaut, sens, explication lisible)
SIGNAUX = {
    "interpelle":      (0.75, "hausse", "on parle de moi ou on me pose une question"),
    "accuse":          (0.90, "hausse", "on m'accuse"),
    "votes":           (0.70, "hausse", "des votes se portent sur moi"),
    "sujet":           (0.60, "hausse", "un joueur qui m'intéresse est en cause"),
    "information":     (0.80, "hausse", "j'ai quelque chose à révéler"),
    "silence":         (0.40, "hausse", "personne ne parle"),
    "attente":         (0.35, "hausse", "je n'ai pas parlé depuis longtemps"),
    "fin_proche":      (0.30, "hausse", "le débat se termine bientôt"),
    "vient_de_parler": (0.90, "baisse", "je viens de parler ou de passer mon tour"),
}
NOMS = list(SIGNAUX)
MEMOIRE = 600          # événements gardés par partie pour le tableau de bord
TONS = {"accuse", "question", "defend", "mentionne"}
REGLAGES = {
    "silence_secondes": 20,    # durée au bout de laquelle le silence compte pleinement
    "cloture_secondes": 40,    # silence au bout duquel on propose de clore le débat
    "max_paroles": 40,         # garde-fou : nombre de messages par débat
    "oubli": 0.6,              # ce qui reste d'une interpellation après chaque nouveau message
    "sondage": 0.0,            # part des décisions où l'on propose de demander à un joueur muet s'il voulait parler
}


class Refus(ValueError):
    """Demande incorrecte : le message est destiné à l'application appelante."""


def nombre(x, bas, haut, nom):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not bas <= x <= haut:
        raise Refus(f"« {nom} » doit être un nombre entre {bas} et {haut}")
    return float(x)


# ---------- réseau ----------
class ReseauDebat(veille.Reseau):
    """Un seul réseau pour tous les joueurs. La personnalité (sensibilité, importances) est une entrée, jamais un poids."""

    def __init__(s, couches=None):
        super().__init__({"entrees": {n: {"effet": e} for n, (_, e, _) in SIGNAUX.items()}}, couches)

    def _tirage(s, g, N):
        """Pré-entraînement : un seul signal fort suffit pour vouloir parler (dans poc_taches, il en faut plusieurs)."""
        k = min(1, 9 / s.n)                 # autant de signaux actifs à la fois quel que soit leur nombre : sinon le réseau ne voit jamais de situation calme
        X = np.where(g.random((N, s.n)) < 1 - 0.3 * k, 0, g.random((N, s.n)))
        X[g.random((N, s.n)) < 0.08 * k] = 1
        M, A, S = np.ones((N, s.n)), g.uniform(0.05, 1, (N, s.n)), g.random(N)
        hausse = s.signe > 0
        r = 1 - np.prod(1 - (X * A)[:, hausse], 1)
        for j in np.flatnonzero(~hausse):
            r = r * (1 - X[:, j] * np.minimum(1, 1.1 * A[:, j]))
        return X, M, A, S, 1 / (1 + np.exp(-12 * (r - (0.8 - 0.6 * S))))

    @staticmethod
    def _descente(p, Z, Y, q, pas, lr, lots=None):
        """Pas plus petits au-delà de 9 signaux : sinon les neurones se figent et l'envie devient la même pour tous."""
        entrees = (p["U0"] if "U0" in p else p["V"]).shape[0]
        return veille.Reseau._descente(p, Z, Y, q, pas, lr * min(1, 37 / entrees), lots)

    def envies(s, X, A, S):
        return s._avant(s.p, s.entree(X, np.ones_like(X), A, S))[1]

    def apprendre(s, X, A, S, Y):
        """Repart du pré-entraînement et relit tous les retours, chacun avec la personnalité du joueur concerné."""
        Xr, Mr, Ar, Sr, Yr = s.rejeu
        X, A, S, Y = (np.asarray(v, float) for v in (X, A, S, Y))
        n = len(Y)
        Z = np.concatenate([s.entree(Xr, Mr, Ar, Sr), s.entree(X, np.ones_like(X), A, S)])
        poids = np.concatenate([np.full(len(Yr), 1 / len(Yr)), np.full(n, 4 / (n + 30))])
        s.p = s._descente(s.p0, Z, np.concatenate([Yr, Y]), poids, 400, 0.01)


class Cerveau:
    """Le réseau partagé par toutes les parties, ses retours et ses versions (conservés sur disque si « dossier »)."""
    MINIMUM = 20

    def __init__(s, dossier=None, couches=None):
        s.reseau, s.dossier, s.retours, s.version, s.controles = ReseauDebat(couches), dossier, [], 0, {}
        if dossier:
            os.makedirs(dossier, exist_ok=True)
            if os.path.exists(s._f("retours.jsonl")):
                with open(s._f("retours.jsonl"), encoding="utf8") as f:
                    s.retours = [json.loads(l) for l in f if l.strip()]
                if any(r["signaux"] != NOMS for r in s.retours):
                    raise RuntimeError("retours.jsonl vient d'une version avec d'autres signaux : déplacez-le")
            for v in s.versions():
                if os.path.exists(s._f(f"debat_v{v:03d}.json")):
                    with open(s._f(f"debat_v{v:03d}.json"), encoding="utf8") as f:
                        s.controles[v] = json.load(f)
            if s.versions():
                s.revenir(s.versions()[-1])

    def _f(s, nom):
        return os.path.join(s.dossier, nom)

    def versions(s):
        return sorted(int(m[1]) for f in os.listdir(s.dossier) if (m := re.fullmatch(r"debat_v(\d+)\.npz", f))) if s.dossier else []

    def etat(s):
        """Le réseau et ses versions, pour le tableau de bord."""
        n = len(s.reseau.couches)
        js = lambda p: {"U": [p[f"U{i}"].tolist() for i in range(n)], "u": [p[f"u{i}"].tolist() for i in range(n)], "V": p["V"].tolist(), "v": float(p["v"])}
        oui = sum(r["Y"] for r in s.retours)
        return {"version": s.version, "versions": [0, *s.versions()], "oui": oui, "non": len(s.retours) - oui, "minimum": s.MINIMUM, "signaux": {k: v[2] for k, v in SIGNAUX.items()}, "importances": [v[0] for v in SIGNAUX.values()], "signe": s.reseau.signe.tolist(),
                "controles": s.controles, "suite": [int(r["Y"]) for r in s.retours[-200:]], "p": js(s.reseau.p), "p0": js(s.reseau.p0) if s.version else None}

    def essai(s):
        """Le même réseau, sans rien enregistrer ni apprendre : pour les démonstrations."""
        c = copy.copy(s)
        c.dossier, c.retours = None, []
        return c

    def _controle(s):
        """Le même entraînement sans un quart des retours, puis jugé sur ce quart jamais vu, face au réseau de départ.
        Note : moyenne des bonnes décisions sur « voulait parler » et sur « a passé », pour que dire toujours oui ne rapporte que 50 %."""
        Y = np.array([r["Y"] for r in s.retours])
        cache = np.zeros(len(Y), bool)
        for v in (True, False):
            cache[np.flatnonzero(Y == v)[::4]] = True
        t = lambda m: [np.array([r[k] for r, x in zip(s.retours, m) if x], float) for k in "XAS"]
        r = copy.copy(s.reseau)
        note = lambda: float(np.mean([((r.envies(*t(cache)) > 0.5) == Y[cache])[Y[cache] == v].mean() for v in (True, False)]))
        r.neuf()
        depart = note()
        r.apprendre(*t(~cache), Y[~cache])
        return {"exemples": int(cache.sum()), "depart": round(depart, 3), "entraine": round(note(), 3)}

    def retour(s, X, A, S, voulait):
        r = {"signaux": NOMS, "X": [round(float(x), 4) for x in X], "A": list(A), "S": S, "Y": bool(voulait)}
        s.retours.append(r)
        if s.dossier:
            with open(s._f("retours.jsonl"), "a", encoding="utf8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def apprendre(s):
        oui = sum(r["Y"] for r in s.retours)
        non = len(s.retours) - oui
        if len(s.retours) < s.MINIMUM or min(oui, non) < 4:
            return {"appris": False, "version": s.version, "raison": f"il faut au moins {s.MINIMUM} retours, dont 4 de chaque sorte ({oui} « voulait parler », {non} « a passé »)"}
        controle = s._controle()
        s.reseau.apprendre(*([r[k] for r in s.retours] for k in "XASY"))
        s.version = max([s.version, *s.versions()]) + 1
        s.controles[s.version] = {**controle, "retours": len(s.retours)}
        if s.dossier:
            np.savez(s._f(f"debat_v{s.version:03d}.npz"), **s.reseau.p)
            with open(s._f(f"debat_v{s.version:03d}.json"), "w", encoding="utf8") as f:
                json.dump(s.controles[s.version], f)
        return {"appris": True, "version": s.version, "retours": len(s.retours), "controle": controle}

    def revenir(s, v):
        """version 0 = pré-entraînement seul"""
        if v == 0:
            s.reseau.neuf()
        elif v in s.versions():
            with np.load(s._f(f"debat_v{v:03d}.npz")) as f:
                p = {k: f[k] for k in f.files}
            tailles = [p[f"U{i}"].shape[1] for i in range(sum(k[0] == "U" for k in p))]
            if tailles != s.reseau.couches:
                s.reseau.tailler(tailles)
            s.reseau.p = p
        else:
            raise Refus(f"version inconnue : {v}")
        s.version = v


# ---------- lecture des messages ----------
def simple(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower().replace("’", "'")) if unicodedata.category(c) != "Mn")


SOUPCON = re.compile(r"\b(loups?|suspecte?s?|louches?|bizarre|menteu\w+|mens|ment|mentir?|accuse\w*|soupconne\w*|coupable|elimin\w+|vote\w* (contre|pour)|mefie\w*)\b")
DEFENSE = re.compile(r"\b(innocente?s?|confiance|villageoise?s?|n'est pas|n'es pas|pas (un |une )?(loup|suspecte?|louche)|defend\w*)\b")


def lire(texte, noms):
    """Lecture de secours, par mots : {joueur: ton}. L'application fait mieux en fournissant « vise »."""
    r = {}
    for phrase in re.findall(r"[^.!?\n]+[.!?]*", simple(texte)):
        for n in noms:
            if re.search(rf"(?<!\w){re.escape(simple(n))}(?!\w)", phrase):
                ton = "defend" if DEFENSE.search(phrase) else "accuse" if SOUPCON.search(phrase) else "question" if "?" in phrase else "mentionne"
                if r.get(n) != "accuse":
                    r[n] = ton
    return r


# ---------- partie ----------
class Joueur:
    def __init__(s, d):
        if not isinstance(d, dict) or not isinstance(d.get("nom"), str) or not d["nom"].strip():
            raise Refus("chaque joueur doit avoir un « nom »")
        inconnus = set(d) - {"nom", "sensibilite", "importances", "humain"}
        if inconnus:
            raise Refus(f"joueur {d['nom']} : champ inconnu {sorted(inconnus)}")
        s.nom, s.vivant, s.humain = d["nom"], True, bool(d.get("humain"))
        s.S = nombre(d.get("sensibilite", 0.5), 0, 1, "sensibilite")
        imp = d.get("importances") or {}
        if not isinstance(imp, dict) or set(imp) - set(NOMS):
            raise Refus(f"« importances » accepte seulement : {', '.join(NOMS)}")
        s.A = [nombre(imp.get(n, SIGNAUX[n][0]), 0.05, 1, n) for n in NOMS]
        s.interets, s.lu = {}, 0
        s.debut()

    def debut(s):
        s.interpelle = s.accuse = s.sujet = s.frein = 0.0
        s.depuis = 0
        s.information = getattr(s, "information", 0.0)


class Partie:
    def __init__(s, cerveau, joueurs, reglages=None, id=None, graine=None):
        if not isinstance(joueurs, list) or len(joueurs) < 2:
            raise Refus("« joueurs » doit être une liste d'au moins deux joueurs")
        L = [Joueur(d) for d in joueurs]
        s.joueurs = {j.nom: j for j in L}
        if len({simple(j.nom) for j in L}) != len(L):
            raise Refus("deux joueurs portent le même nom (majuscules et accents ignorés)")
        r = reglages or {}
        if not isinstance(r, dict) or set(r) - set(REGLAGES):
            raise Refus(f"« reglages » accepte seulement : {', '.join(REGLAGES)}")
        bornes = {"silence_secondes": (0.1, 3600), "cloture_secondes": (0.1, 7200), "max_paroles": (1, 1000), "oubli": (0, 1), "sondage": (0, 1)}
        s.r = {k: nombre(r.get(k, v), *bornes[k], k) for k, v in REGLAGES.items()}
        s.cerveau, s.id = cerveau, id or uuid.uuid4().hex[:12]
        s.g = np.random.default_rng(graine)
        s.debat, s.duree, s.t0, s.dernier, s.paroles = False, None, 0.0, 0.0, 0
        s.ouvert = False
        s.votes, s.messages, s.attendu, s.decisions, s.vus, s.n = {}, [], None, {}, {}, 0
        s.historique, s.lignes, s.numero, s.compte = [], None, 0, {"paroles": 0, "passes": 0, "sondages": 0}

    def _joueur(s, nom, champ="joueur", vivant=True):
        j = s.joueurs.get(nom) if isinstance(nom, str) else None
        if not j:
            raise Refus(f"« {champ} » : joueur inconnu {nom!r}")
        if vivant and not j.vivant:
            raise Refus(f"« {champ} » : {nom} est éliminé")
        return j

    # ----- signaux -----
    def signaux(s, j, t):
        vivants = sum(x.vivant for x in s.joueurs.values())
        contre = sum(c == j.nom for a, c in s.votes.items() if a != j.nom)
        avance = max((t - s.t0) / s.duree if s.duree else 0, s.paroles / s.r["max_paroles"])
        return np.clip([j.interpelle, j.accuse, contre / max(1, vivants / 2), j.sujet, j.information, (t - s.dernier) / s.r["silence_secondes"],
                        j.depuis / max(1, 1.5 * (vivants - 1)), (avance - 0.6) / 0.4, j.frein], 0, 1)

    # ----- événements -----
    def evenement(s, e):
        """Reçoit un événement, renvoie la décision. Un même « id » renvoyé deux fois n'est compté qu'une fois."""
        if not isinstance(e, dict):
            raise Refus("un événement est un objet JSON")
        cle = e.get("id")
        if cle is not None and not isinstance(cle, (str, int)):
            raise Refus("« id » doit être un texte ou un entier")
        if cle is not None and cle in s.vus:
            return s.vus[cle]
        t = nombre(e["quand"], 0, 1e12, "quand") if e.get("quand") is not None else time.time()
        f = {"message": s._message, "passe": s._passe, "vote": s._vote, "elimination": s._elimination, "phase": s._phase,
             "interet": s._interet, "information": s._information, "tic": lambda e, t: None}.get(e.get("type") if isinstance(e.get("type"), str) else None)
        if not f:
            raise Refus("« type » doit être message, passe, vote, elimination, phase, interet, information ou tic")
        avant, s.lignes = s.attendu, None
        f(e, t)
        d = s._decider(t)
        s._retenir(e, t, d, avant)
        if cle is not None:
            s.vus[cle] = d
        return d

    def _retenir(s, e, t, d, avant):
        """Pour le tableau de bord. Les attentes sans rien de neuf ne sont pas gardées."""
        if e["type"] == "tic" and d["decision"] in ("attendre", "hors_debat"):
            return
        s.numero += 1
        h = {"n": s.numero, "t": round(t, 2), "type": e["type"], "decision": {k: d[k] for k in ("decision", "id", "joueur", "envie", "raisons", "raison") if k in d}, "lignes": s.lignes}
        h.update({k: e[k] for k in ("auteur", "joueur", "cible", "pour", "force", "texte", "phase") if e.get(k) is not None})
        if e["type"] == "message":
            voient = s.messages[-1][2]
            h["vise"] = s.vise
            h["prive"] = None if len(voient) == len(s.joueurs) else sorted(voient)
        if avant and e["type"] in ("message", "passe") and s.attendu is not avant:
            h["reponse_a"] = avant["id"]
            s.compte["paroles" if e["type"] == "message" else "passes"] += 1
        s.historique.append(h)
        del s.historique[:-MEMOIRE]

    def suivi(s, depuis=0):
        """État complet, secrets compris : réservé à la personne qui règle le service."""
        return {"partie": s.id, "debat": s.debat, "paroles": s.paroles, "max_paroles": int(s.r["max_paroles"]), "attendu": s.attendu and s.attendu["joueur"], "compte": s.compte, "votes": s.votes,
                "joueurs": [{"nom": j.nom, "vivant": j.vivant, "humain": j.humain, "sensibilite": j.S} for j in s.joueurs.values()], "historique": [h for h in s.historique if h["n"] > depuis]}

    def regler(s, nom, sensibilite):
        s._joueur(nom, "nom", False).S = nombre(sensibilite, 0, 1, "sensibilite")

    def _message(s, e, t):
        j = s._joueur(e.get("auteur"), "auteur")
        texte = e.get("texte")
        if not isinstance(texte, str) or not texte.strip():
            raise Refus("« texte » manque")
        v = e.get("visible_par", "tous")
        if v == "tous":
            public, voient = True, set(s.joueurs)
        elif isinstance(v, list):
            public, voient = False, {s._joueur(n, "visible_par", False).nom for n in v} | {j.nom}
        else:
            raise Refus("« visible_par » doit être \"tous\" ou une liste de joueurs")
        vise = e.get("vise")
        if vise is None:
            vise = lire(texte, [n for n in s.joueurs if n != j.nom])
        elif not isinstance(vise, dict) or not all(isinstance(x, str) and x in TONS for x in vise.values()):
            raise Refus(f"« vise » doit ressembler à {{\"Marc\": \"accuse\"}} ; tons possibles : {', '.join(sorted(TONS))}")
        else:
            for n in vise:
                s._joueur(n, "vise", False)
        s.messages.append((j.nom, texte, voient))
        s.vise = vise
        if not (s.debat and public):                  # la nuit ou en privé : retenu pour la lecture, sans effet sur l'envie de parler
            return
        s.paroles += 1
        s.dernier = t
        for x in s.joueurs.values():
            if x is j:
                continue
            for k in ("interpelle", "accuse", "sujet"):
                setattr(x, k, getattr(x, k) * s.r["oubli"])
            x.frein *= 0.5
            x.depuis += 1
            ton = vise.get(x.nom)
            x.interpelle = max(x.interpelle, {"question": 1, "accuse": 0.6, "mentionne": 0.5, "defend": 0.3}.get(ton, 0))
            x.accuse = max(x.accuse, ton == "accuse")
            x.sujet = max([x.sujet, x.interets.get(j.nom, 0) * 0.5] + [x.interets.get(n, 0) for n in vise if n != x.nom])
        if s.attendu and s.attendu["joueur"] == j.nom:
            s._juger(s.attendu["id"], True)           # il a parlé : le réveil était utile
            s.attendu = None
        j.interpelle = j.accuse = j.sujet = j.information = 0.0
        j.frein, j.depuis = 1.0, 0

    def _passe(s, e, t):
        j = s._joueur(e.get("joueur"))
        if not s.attendu or s.attendu["joueur"] != j.nom:
            raise Refus(f"{j.nom} n'a pas la parole")
        s._juger(s.attendu["id"], False)
        s.attendu = None
        j.interpelle = j.accuse = j.sujet = j.information = 0.0
        j.frein, j.depuis = 1.0, 0

    def _vote(s, e, t):
        a = s._joueur(e.get("auteur"), "auteur")
        if e.get("cible") is None:
            s.votes.pop(a.nom, None)
        else:
            s.votes[a.nom] = s._joueur(e["cible"], "cible").nom

    def _elimination(s, e, t):
        j = s._joueur(e.get("joueur"))
        j.vivant = False
        s.votes = {a: c for a, c in s.votes.items() if j.nom not in (a, c)}
        if s.attendu and s.attendu["joueur"] == j.nom:
            s.attendu = None

    def _phase(s, e, t):
        if e.get("phase") not in ("debat", "autre"):
            raise Refus("« phase » doit être debat ou autre (nuit, vote...)")
        duree = nombre(e["duree"], 1, 86400, "duree") if e.get("duree") is not None else None
        s.debat, s.duree, s.t0, s.dernier, s.paroles, s.votes, s.attendu = e["phase"] == "debat", duree, t, t, 0, {}, None
        s.ouvert = False
        for j in s.joueurs.values():
            j.debut()
            j.depuis = 1.5 * len(s.joueurs)           # personne n'a encore parlé : il faut bien que quelqu'un commence

    def _interet(s, e, t):
        j = s._joueur(e.get("joueur"))
        j.interets[s._joueur(e.get("pour"), "pour", False).nom] = nombre(e.get("force", 1), 0, 1, "force")

    def _information(s, e, t):
        s._joueur(e.get("joueur")).information = nombre(e.get("force", 1), 0, 1, "force")

    # ----- arbitre -----
    def _decider(s, t):
        if not s.debat:
            return {"decision": "hors_debat"}
        if s.attendu:
            return s.attendu                           # une parole est déjà donnée : on attend le message ou « passe »
        if s.paroles >= s.r["max_paroles"] or (s.duree and t - s.t0 >= s.duree):
            return {"decision": "clore", "raison": "limite du débat atteinte"}
        L = [j for j in s.joueurs.values() if j.vivant and not j.humain]
        if not L:
            return {"decision": "attendre", "relancer_dans": s.r["silence_secondes"], "envies": {}}
        X = np.array([s.signaux(j, t) for j in L])
        A, S = np.array([j.A for j in L]), np.array([j.S for j in L])
        P = s.cerveau.reseau.envies(X, A, S)
        envies = {j.nom: round(float(p), 3) for j, p in zip(L, P)}
        s.lignes = {j.nom: {"P": envies[j.nom], "X": [round(float(v), 3) for v in x], "A": j.A, "S": j.S} for j, x in zip(L, X)}
        k = int(s.g.choice(np.flatnonzero((P >= P.max() - 0.02) & ((P > 0.5) == (P.max() > 0.5)))))      # quasi-égalité : tirage au sort
        ouvrir = P[k] <= 0.5 and not s.paroles and not s.ouvert and t - s.dernier >= s.r["cloture_secondes"]
        if P[k] > 0.5 or ouvrir:             # que des timides : l'arbitre désigne une fois le plus motivé pour ouvrir le débat
            s.ouvert, j = s.ouvert or bool(ouvrir), L[k]
            d = {"decision": "parler", "id": s._noter(X[k], j), "joueur": j.nom, "envie": envies[j.nom], "raisons": ["personne n'ouvre le débat"] if ouvrir else s._raisons(X[k], j),
                 "a_lire": [{"auteur": a, "texte": m} for a, m, v in s.messages[j.lu:] if j.nom in v and a != j.nom], "envies": envies}
            j.lu = len(s.messages)
            s.attendu = d
        else:
            silence = t - s.dernier
            if silence >= s.r["cloture_secondes"]:
                return {"decision": "clore", "raison": "plus personne n'a envie de parler", "envies": envies}
            pas = s.r["silence_secondes"] / 4
            d = {"decision": "attendre", "relancer_dans": round(max(0.1, min(pas, s.r["cloture_secondes"] - silence)), 1), "envies": envies}
        if s.r["sondage"] and s.g.random() < s.r["sondage"]:
            muets = [i for i in range(len(L)) if P[i] <= 0.5]
            if muets:
                i = int(s.g.choice(muets))
                s.compte["sondages"] += 1
                d["sondage"] = {"id": s._noter(X[i], L[i]), "joueur": L[i].nom}
        return d

    def _raisons(s, X, j):
        """Les signaux dont le retrait ferait le plus baisser l'envie."""
        r, un = s.cerveau.reseau, lambda x: s.cerveau.reseau.envies(x[None], np.array([j.A]), np.array([j.S]))[0]
        p = un(X)
        b = sorted(((p - un(np.where(np.arange(r.n) == i, 0, X)), i) for i in range(r.n) if X[i] > 0.05 and r.signe[i] > 0), reverse=True)
        return [SIGNAUX[NOMS[i]][2] for x, i in b[:2] if x > 0.01] or [SIGNAUX[NOMS[b[0][1]]][2]] if b else []

    # ----- retours -----
    def _noter(s, X, j):
        s.n += 1
        d = f"{s.id}-{s.n}"
        s.decisions[d] = (X, j.A, j.S)
        return d

    def _juger(s, id, voulait):
        s.cerveau.retour(*s.decisions.pop(id), voulait)

    def retour(s, id, voulait):
        """Réponse à un sondage : le joueur voulait-il parler ?"""
        if not isinstance(voulait, bool):
            raise Refus("« voulait_parler » doit être true ou false")
        if s.attendu and s.attendu["id"] == id:
            raise Refus("cette parole est en cours : envoyer un « message » ou « passe »")
        if id not in s.decisions:
            raise Refus(f"décision inconnue ou déjà jugée : {id}")
        s._juger(id, voulait)
