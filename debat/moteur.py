"""Débat libre entre joueurs IA : à chaque événement, une formule mesure l'envie de parler de chaque joueur, un petit réseau
la corrige s'il a prouvé qu'il fait mieux (choix.py), et un arbitre donne la parole à la plus forte envie.
Aucun appel à un LLM ici : c'est l'application qui fait parler le joueur."""
import copy, glob, json, math, os, re, sys, time, unicodedata, uuid

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "poc_taches"))
import choix, veille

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
    "domine":          (0.50, "baisse", "je prends plus de place que les autres"),
}
LEVE_PAR = {"vient_de_parler": ("accuse", "interpelle")}      # un besoin fort lève ce frein : sinon un accusé qui vient de parler ne peut pas répondre
NOMS = list(SIGNAUX)
HABITUEL = "habituel"  # le modèle qui n'a que les signaux ci-dessus
SIGNAUX_MAX = 100
RECENTS = 8            # messages regardés pour savoir qui prend trop de place
TOURS = 500            # tours gardés par partie, pour « c'était plutôt à… »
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
    """Ancien réseau : il imite la formule, sans l'égaler. Les débats ne l'utilisent plus (voir Cerveau) ; il reste ici
    pour les applications qui l'importent directement."""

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


def lire_signaux(signaux, habituels=True):
    """Signaux déclarés par l'application -> {nom: (importance, effet, explication)}, {frein: signaux qui le lèvent}"""
    if not isinstance(signaux, dict):
        raise Refus("« signaux » doit ressembler à {\"urgence\": {\"effet\": \"hausse\", \"importance\": 0.8, \"explication\": \"j'ai une urgence\"}}")
    if not isinstance(habituels, bool):
        raise Refus("« signaux_habituels » doit être true ou false")
    tous, leve = (dict(SIGNAUX), {k: list(v) for k, v in LEVE_PAR.items()}) if habituels else ({}, {})
    for n, d in signaux.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", n):
            raise Refus(f"signal {n!r} : 40 minuscules, chiffres ou « _ » au plus, en commençant par une lettre")
        if n in tous:
            raise Refus(f"signal « {n} » : ce nom est déjà pris par un signal habituel. Choisir un autre nom, ou « signaux_habituels » : false")
        if not isinstance(d, dict) or set(d) - {"effet", "importance", "explication", "leve_par"}:
            raise Refus(f"signal « {n} » : champs possibles : effet, importance, explication, leve_par")
        if d.get("effet", "hausse") not in ("hausse", "baisse"):
            raise Refus(f"signal « {n} » : « effet » doit être hausse ou baisse")
        if not isinstance(d.get("explication", n), str) or not 0 < len(d.get("explication", n)) <= 200:
            raise Refus(f"signal « {n} » : « explication » est une phrase de 200 caractères au plus")
        tous[n] = (nombre(d.get("importance", 0.5), 0.05, 1, f"importance de {n}"), d.get("effet", "hausse"), d.get("explication", n.replace("_", " ")))
        if d.get("leve_par"):
            leve[n] = d["leve_par"]
    if not 1 <= len(tous) <= SIGNAUX_MAX or not any(e == "hausse" for _, e, _ in tous.values()):
        raise Refus(f"il faut de 1 à {SIGNAUX_MAX} signaux, dont au moins un qui donne envie de parler (hausse)")
    for n, L in leve.items():
        if tous[n][1] != "baisse" or not isinstance(L, list) or not all(isinstance(x, str) and x in tous and tous[x][1] == "hausse" for x in L):
            raise Refus(f"signal « {n} » : « leve_par » est une liste de signaux à la hausse, et ne vaut que pour un signal à la baisse")
    return {"signaux": tous, "leve": leve, "libres": list(signaux)}


class Cerveau:
    """Ce qui note l'envie de parler, partagé par toutes les parties qui ont les mêmes signaux. Version 0 : la formule seule.
    Versions suivantes : la formule corrigée par un réseau qui compare les candidats, gardé seulement s'il la bat sur des débats jamais vus.
    Retours, choix et versions sont conservés sur disque si « dossier »."""
    MINIMUM = 20

    def __init__(s, dossier=None, signaux=None, leve=None, libres=(), nom=HABITUEL):
        """libres : les signaux que l'application mesure elle-même ; les autres viennent de Partie.signaux()"""
        s.nom, s.signaux, s.dossier, s.retours, s.choix, s.version, s.controles = nom, dict(signaux or SIGNAUX), dossier, [], [], 0, {}
        s.noms, s.libres = list(s.signaux), list(libres)
        s.signe = np.array([-1.0 if e == "baisse" else 1.0 for _, e, _ in s.signaux.values()])
        s.leve = [(s.noms.index(f), [s.noms.index(x) for x in L]) for f, L in (LEVE_PAR if leve is None else leve).items() if f in s.signaux]
        s.reseau = choix.Reseau(len(s.noms))
        if dossier:
            os.makedirs(dossier, exist_ok=True)
            s.retours, s.choix = s._lire("retours.jsonl"), s._lire("choix.jsonl")
            for v in s._fichiers():
                with open(s._f(f"choix_v{v:03d}.json"), encoding="utf8") as f:
                    d = json.load(f)
                if d.pop("signaux") == s.noms:             # une version apprise avec d'autres signaux ne s'applique plus
                    s.controles[v] = d
            v = s.versions()[-1] if s.versions() else 0
            if os.path.exists(s._f("en_service.json")):
                with open(s._f("en_service.json"), encoding="utf8") as f:
                    v = json.load(f)["version"]
            s.revenir(v if v in s.versions() else 0, noter=False)

    def _f(s, nom):
        return os.path.join(s.dossier, nom)

    def _lire(s, nom):
        """Les lignes d'un fichier d'apprentissage. Les signaux se retrouvent par leur nom : en ajouter ou en retirer ne perd rien."""
        if not os.path.exists(s._f(nom)):
            return []
        with open(s._f(nom), encoding="utf8") as f:
            L = [json.loads(l) for l in f if l.strip()]
        for r in L:
            if "qui" not in r and "Y" in r:                # anciens retours : le joueur seul, sans les autres
                r.update(X=[r["X"]], A=[r["A"]], S=[r["S"]], qui=0)
            if r["signaux"] != s.noms:
                i = {n: k for k, n in enumerate(r["signaux"])}
                r["X"] = [[x[i[n]] if n in i else 0 for n in s.noms] for x in r["X"]]
                r["A"] = [[a[i[n]] if n in i else s.signaux[n][0] for n in s.noms] for a in r["A"]]
                r["signaux"] = s.noms
        return L

    def _fichiers(s):
        return sorted(int(m[1]) for f in glob.glob(s._f("choix_v*.json")) if (m := re.search(r"choix_v(\d+)\.json$", f))) if s.dossier else []

    def versions(s):
        return sorted(s.controles) if s.dossier else []

    # ----- noter -----
    def _leves(s, X):
        """Un frein s'efface devant les besoins qui le lèvent, à la mesure de leur force."""
        X = np.array(X, float)
        for f, L in s.leve:
            if L:
                X[:, f] *= 1 - X[:, L].max(1)
        return X

    def notes(s, X, A, S):
        """Notes des candidats d'un même tour, comparés entre eux : positive, le joueur veut parler."""
        X = s._leves(X)
        n = choix.formule(X, A, S, s.signe)
        return n + s.reseau.corriger(X, n) if s.version else n

    def envies(s, X, A, S):
        return choix.envie(s.notes(X, A, S))

    def etat(s):
        """Les signaux, l'apprentissage et le réseau, pour le tableau de bord."""
        oui = sum(r["Y"] for r in s.retours)
        return {"formule": True, "modele": s.nom, "version": s.version, "versions": [0, *s.versions()], "oui": oui, "non": len(s.retours) - oui, "choix": len(s.choix), "minimum": s.MINIMUM, "minimum_choix": choix.MINIMUM_CHOIX,
                "signaux": {k: v[2] for k, v in s.signaux.items()}, "importances": [v[0] for v in s.signaux.values()], "signe": s.signe.tolist(), "leve": s.leve,
                "controles": s.controles, "suite": [int(r["Y"]) for r in s.retours[-200:]], "correction": {k: v.tolist() for k, v in s.reseau.p.items()} if s.version else None}

    def essai(s):
        """Le même, sans rien enregistrer ni apprendre : pour les démonstrations."""
        c = copy.copy(s)
        c.dossier, c.retours, c.choix = None, [], []
        return c

    # ----- apprendre -----
    def _garder(s, L, nom, r):
        L.append(r)
        if s.dossier:
            with open(s._f(nom), "a", encoding="utf8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    @staticmethod
    def _groupe(X, A, S):
        return {"X": [[round(float(v), 3) for v in x] for x in X], "A": [[round(float(v), 3) for v in a] for a in A], "S": [float(x) for x in S]}

    def retour(s, X, A, S, qui, voulait, partie=None):
        """Le joueur réveillé (rang « qui » dans le groupe) a parlé, ou passé."""
        s._garder(s.retours, "retours.jsonl", {"signaux": s.noms, "partie": partie, **s._groupe(X, A, S), "qui": int(qui), "Y": bool(voulait)})

    def choisir(s, X, A, S, qui, partie=None):
        """C'était à ce candidat de parler (rang dans le groupe), ou à personne (None)."""
        s._garder(s.choix, "choix.jsonl", {"signaux": s.noms, "partie": partie, **s._groupe(X, A, S), "choix": None if qui is None else int(qui)})

    def importer(s, L):
        """De vrais choix jugés ailleurs : [{"partie", "candidats": {nom: {"valeurs", "importances"?, "sensibilite"?}}, "choix": nom ou null}]"""
        if not isinstance(L, list) or not 1 <= len(L) <= 1000:
            raise Refus("« choix » doit être une liste de 1 à 1000 tours")
        pret = []
        for i, d in enumerate(L):
            C = d.get("candidats") if isinstance(d, dict) else None
            if not isinstance(C, dict) or not 1 <= len(C) <= 100 or not all(isinstance(c, dict) for c in C.values()):
                raise Refus(f"tour {i} : « candidats » doit ressembler à {{\"Emma\": {{\"valeurs\": {{\"{s.noms[0]}\": 0.8}}}}}}")
            if "choix" not in d or not (d["choix"] is None or isinstance(d["choix"], str) and d["choix"] in C):
                raise Refus(f"tour {i} : « choix » est le nom d'un candidat, ou null si personne ne devait parler")
            if not isinstance(d.get("partie"), str) or not 0 < len(d["partie"]) <= 100:
                raise Refus(f"tour {i} : « partie » manque. Elle sert à juger le réseau sur des parties qu'il n'a pas vues")
            X = [[v.get(n, 0) for n in s.noms] for v in (s.lire_valeurs(c.get("valeurs", {})) for c in C.values())]
            A = [s.lire_importances(c.get("importances")) for c in C.values()]
            pret.append((X, A, [nombre(c.get("sensibilite", 0.5), 0, 1, "sensibilite") for c in C.values()], None if d["choix"] is None else list(C).index(d["choix"]), d["partie"]))
        for x in pret:
            s.choisir(*x)
        return len(pret)

    def lire_valeurs(s, v, permis=None):
        permis = s.noms if permis is None else permis
        if not isinstance(v, dict) or set(v) - set(permis):
            raise Refus(f"« valeurs » accepte seulement : {', '.join(permis) or 'rien, aucun signal à toi n’est déclaré'}")
        return {n: nombre(x, 0, 1, n) for n, x in v.items()}

    def lire_importances(s, imp):
        imp = imp or {}
        if not isinstance(imp, dict) or set(imp) - set(s.noms):
            raise Refus(f"« importances » accepte seulement : {', '.join(s.noms)}")
        return [nombre(imp.get(n, s.signaux[n][0]), 0.05, 1, n) for n in s.noms]

    def apprendre(s):
        """Entraîne un réseau sur les retours et les choix, et ne le garde que s'il bat la formule sur des débats qu'il n'a pas vus."""
        C, R = s.choix[-choix.MAX_EXEMPLES:], s.retours[-choix.MAX_EXEMPLES:]
        partie = lambda L, x: [r.get("partie") or f"{x}{i}" for i, r in enumerate(L)]         # anciens retours : partie inconnue
        PC, PR, oui = partie(C, "c"), partie(R, "r"), sum(r["Y"] for r in R)
        debats, non, D = len(set(PC)), len(R) - oui, choix.MINIMUM_DEBATS
        if not (len(C) >= choix.MINIMUM_CHOIX and debats >= D) and (len(R) < s.MINIMUM or min(oui, non) < 4 or len(set(PR)) < D):
            return {"appris": False, "version": s.version, "raison": f"il faut au moins {choix.MINIMUM_CHOIX} choix ({len(C)} pour l'instant), ou {s.MINIMUM} retours dont 4 de chaque sorte ({oui} « voulait parler », {non} « a passé »), venus d'au moins {D} parties"}

        def noter(r):
            X = s._leves(r["X"])
            return X, choix.formule(X, r["A"], r["S"], s.signe)
        groupes, seuls = [(*noter(r), r["choix"]) for r in C], [(*noter(r), r["qui"], r["Y"]) for r in R]
        controle = {**choix.comparer(len(s.noms), groupes, seuls, PC, PR), "retours": len(s.retours), "choix": len(s.choix)}
        if not controle["garde"]:
            s.revenir(0)
            pc = lambda x: f"{100 * x:.0f} %"
            if controle["partial"]:
                return {"appris": False, "version": 0, "controle": controle, "raison": f"la formule n'a raison que dans {pc(controle['depart'])} de ces choix, moins que le hasard : ils semblent ne contenir que ses erreurs. Envoyer aussi les tours où le bon joueur a parlé, sinon la comparaison est faussée"}
            return {"appris": False, "version": 0, "controle": controle, "raison": f"le réseau n'a pas battu la formule de façon sûre sur des débats jamais vus ({pc(controle['entraine'])} de bonnes décisions contre {pc(controle['depart'])}) : la formule reste en service"}
        s.reseau.apprendre(groupes, seuls)
        s.version = max([s.version, *s.controles, *s._fichiers()]) + 1
        s.controles[s.version] = controle
        if s.dossier:
            np.savez(s._f(f"choix_v{s.version:03d}.npz"), **s.reseau.p)
            with open(s._f(f"choix_v{s.version:03d}.json"), "w", encoding="utf8") as f:
                json.dump({**controle, "signaux": s.noms}, f)
            s._en_service()
        return {"appris": True, "version": s.version, "retours": len(s.retours), "choix": len(s.choix), "controle": controle}

    def _en_service(s):
        if s.dossier:
            with open(s._f("en_service.json"), "w", encoding="utf8") as f:
                json.dump({"version": s.version}, f)

    def revenir(s, v, noter=True):
        """version 0 = la formule seule"""
        if v == 0:
            s.reseau = choix.Reseau(len(s.noms))
        elif v in s.versions():
            with np.load(s._f(f"choix_v{v:03d}.npz")) as f:
                s.reseau = choix.Reseau(len(s.noms), {k: f[k] for k in f.files})
        else:
            raise Refus(f"version inconnue : {v}")
        s.version = v
        if noter:
            s._en_service()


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
    def __init__(s, d, cerveau):
        if not isinstance(d, dict) or not isinstance(d.get("nom"), str) or not d["nom"].strip():
            raise Refus("chaque joueur doit avoir un « nom »")
        inconnus = set(d) - {"nom", "sensibilite", "importances", "humain"}
        if inconnus:
            raise Refus(f"joueur {d['nom']} : champ inconnu {sorted(inconnus)}")
        s.nom, s.vivant, s.humain = d["nom"], True, bool(d.get("humain"))
        s.S = nombre(d.get("sensibilite", 0.5), 0, 1, "sensibilite")
        s.A = cerveau.lire_importances(d.get("importances"))
        s.interets, s.lu, s.valeurs = {}, 0, {}
        s.debut()

    def debut(s):
        s.interpelle = s.accuse = s.sujet = s.frein = 0.0
        s.depuis = 0
        s.information = getattr(s, "information", 0.0)


class Partie:
    def __init__(s, cerveau, joueurs, reglages=None, id=None, graine=None):
        if not isinstance(joueurs, list) or len(joueurs) < 2:
            raise Refus("« joueurs » doit être une liste d'au moins deux joueurs")
        L = [Joueur(d, cerveau) for d in joueurs]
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
        s.votes, s.messages, s.attendu, s.decisions, s.tours, s.vus, s.n = {}, [], None, {}, {}, {}, 0
        s.recents = []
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
        place = s.recents.count(j.nom) / len(s.recents) if len(s.recents) >= 4 else 0
        egale = 1 / max(3, vivants)                       # à deux, parler une fois sur deux est normal
        v = dict(zip(NOMS, np.clip([j.interpelle, j.accuse, contre / max(1, vivants / 2), j.sujet, j.information, (t - s.dernier) / s.r["silence_secondes"],
                        j.depuis / max(1, 1.5 * (vivants - 1)), (avance - 0.6) / 0.4, j.frein, (place - egale) / (0.5 - egale) if vivants > 2 else 0], 0, 1)))
        return np.array([j.valeurs.get(n, 0) if n in s.cerveau.libres else v[n] for n in s.cerveau.noms], float)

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
        valeurs = s._valeurs(e.get("valeurs"))
        f(e, t)
        for j, v in valeurs:
            j.valeurs.update(v)
        d = s._decider(t)
        s._retenir(e, t, d, avant)
        if cle is not None:
            s.vus[cle] = d
        return d

    def _valeurs(s, d):
        """Signaux mesurés par l'application, joints à n'importe quel événement : {"Emma": {"urgence": 0.8}}. Ils tiennent jusqu'à la valeur suivante."""
        if d is None:
            return []
        if not isinstance(d, dict):
            raise Refus("« valeurs » doit ressembler à {\"Emma\": {\"urgence\": 0.8}}")
        return [(s._joueur(n, "valeurs", False), s.cerveau.lire_valeurs(v, s.cerveau.libres)) for n, v in d.items()]

    def _retenir(s, e, t, d, avant):
        """Pour le tableau de bord. Les attentes sans rien de neuf ne sont pas gardées."""
        if e["type"] == "tic" and d["decision"] in ("attendre", "hors_debat"):
            return
        s.numero += 1
        h = {"n": s.numero, "t": round(t, 2), "type": e["type"], "decision": {k: d[k] for k in ("decision", "id", "joueur", "envie", "raisons", "raison", "tour") if k in d}, "lignes": s.lignes}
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
        return {"partie": s.id, "modele": s.cerveau.nom, "version": s.cerveau.version, "apprentissage": len(s.cerveau.retours) + len(s.cerveau.choix), "debat": s.debat, "paroles": s.paroles, "max_paroles": int(s.r["max_paroles"]), "attendu": s.attendu and s.attendu["joueur"], "compte": s.compte, "votes": s.votes,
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
        s.recents = [*s.recents, j.nom][-RECENTS:]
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
        s.ouvert, s.recents = False, []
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
        N = s.cerveau.notes(X, A, S)
        envies = {j.nom: round(float(p), 3) for j, p in zip(L, choix.envie(N))}
        s.lignes = {j.nom: {"P": envies[j.nom], "X": [round(float(v), 3) for v in x], "A": j.A, "S": j.S} for j, x in zip(L, X)}
        groupe = (X, A, S)
        s.n += 1
        tour = f"{s.id}-{s.n}"
        s.tours[tour] = ([j.nom for j in L], groupe)
        while len(s.tours) > TOURS:
            del s.tours[next(iter(s.tours))]
        k = int(s.g.choice(np.flatnonzero((N >= N.max() - 0.1) & ((N > 0) == (N.max() > 0)))))      # quasi-égalité : tirage au sort
        ouvrir = N[k] <= 0 and not s.paroles and not s.ouvert and t - s.dernier >= s.r["cloture_secondes"]
        if N[k] > 0 or ouvrir:               # que des timides : l'arbitre désigne une fois le plus motivé pour ouvrir le débat
            s.ouvert, j = s.ouvert or bool(ouvrir), L[k]
            s.decisions[tour] = (X[k], groupe, k)
            d = {"decision": "parler", "id": tour, "tour": tour, "joueur": j.nom, "envie": envies[j.nom], "raisons": ["personne n'ouvre le débat"] if ouvrir else s._raisons(groupe, k),
                 "a_lire": [{"auteur": a, "texte": m} for a, m, v in s.messages[j.lu:] if j.nom in v and a != j.nom], "envies": envies}
            j.lu = len(s.messages)
            s.attendu = d
        else:
            silence = t - s.dernier
            if silence >= s.r["cloture_secondes"]:
                return {"decision": "clore", "raison": "plus personne n'a envie de parler", "tour": tour, "envies": envies}
            pas = s.r["silence_secondes"] / 4
            d = {"decision": "attendre", "relancer_dans": round(max(0.1, min(pas, s.r["cloture_secondes"] - silence)), 1), "tour": tour, "envies": envies}
        if s.r["sondage"] and s.g.random() < s.r["sondage"]:
            muets = [i for i in range(len(L)) if N[i] <= 0]
            if muets:
                i = int(s.g.choice(muets))
                s.compte["sondages"] += 1
                s.n += 1
                s.decisions[f"{s.id}-{s.n}"] = (X[i], groupe, i)
                d["sondage"] = {"id": f"{s.id}-{s.n}", "joueur": L[i].nom}
        return d

    def _raisons(s, groupe, k):
        """Les signaux dont le retrait ferait le plus baisser l'envie."""
        c, (X, A, S) = s.cerveau, groupe
        actifs = [i for i in range(len(c.noms)) if X[k, i] > 0.05 and c.signe[i] > 0]
        besoin = lambda x: 1 - np.prod(1 - (x * A[k])[c.signe > 0])
        plein = besoin(X[k])
        b = sorted(((plein - besoin(np.where(np.arange(len(c.noms)) == i, 0, X[k])), X[k, i] * A[k, i], i) for i in actifs), reverse=True)
        dire = lambda i: c.signaux[c.noms[i]][2]
        return [dire(i) for x, _, i in b[:2] if x > 0.01] or [dire(b[0][2])] if b else []

    # ----- retours -----
    def _juger(s, id, voulait):
        _, groupe, k = s.decisions.pop(id)
        s.cerveau.retour(*groupe, k, voulait, s.id)

    def plutot(s, tour, nom):
        """Après coup : à ce tour, c'était plutôt à ce joueur de parler, ou à personne (None)."""
        if not isinstance(tour, str) or tour not in s.tours:
            raise Refus(f"tour inconnu, trop ancien ou déjà jugé : {tour!r}")
        noms, groupe = s.tours[tour]
        if nom is not None and nom not in noms:
            raise Refus(f"« plutot » : {nom!r} n'était pas candidat à ce tour. Choix possibles : {', '.join(noms)}, ou null pour personne")
        del s.tours[tour]
        s.cerveau.choisir(*groupe, None if nom is None else noms.index(nom), s.id)

    def retour(s, id, voulait):
        """Réponse à un sondage : le joueur voulait-il parler ?"""
        if not isinstance(voulait, bool):
            raise Refus("« voulait_parler » doit être true ou false")
        if s.attendu and s.attendu["id"] == id:
            raise Refus("cette parole est en cours : envoyer un « message » ou « passe »")
        if id not in s.decisions:
            raise Refus(f"décision inconnue ou déjà jugée : {id}")
        s._juger(id, voulait)
