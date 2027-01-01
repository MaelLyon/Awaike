"""Le cœur d'Awaike : des veilles vivantes. Une veille décrit un besoin et des sources ; elle reçoit des données, décide seule
s'il faut réveiller un LLM, une application ou un workflow, puis apprend des réponses « utile » ou « inutile ».
Le réseau, les règles et la validation viennent de poc_taches/veille.py."""
import collections, copy, csv, datetime as dt, hashlib, hmac, importlib.util, json, math, os, re, secrets, shutil, sys, threading, time, types, weakref
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import assistant, branchements, cas, impact, lexique, sens, simulation, socle, texte, veille
from moteur import Refus

ENTREES_MAX, VEILLES_MAX, HISTORIQUE, REVEILS = 12, 50, 300, 50
A_PARTIR_DE = 10                        # apprentissage automatique : dès 10 réponses, puis toutes les Veille.tous_les
PASSE_MAX = 10000                       # lignes d'un fichier du passé
OUBLI = 60                              # minutes autour du moment indiqué pour un réveil manqué
MESURES = ("valeur", "variation", "inhabituel", "prevision")
GARDE = {"metrique": 5000, "texte": 200, "mots": 1000}
ARCHIVE, ARCHIVE_JOURS = 10000, 30       # réceptions gardées pour rejouer le passé avec une autre configuration
MESSAGES = ("mots", "texte")
RECUES = ("metrique", *MESSAGES)
TAILLES, PALIER = ([8], [16], [32], [8, 8]), 40      # réseaux comparés sur tes réponses, à 40 réponses, puis chaque fois qu'elles doublent
FENETRE = dt.timedelta(days=1)          # une question par jour au plus : la plus hésitante de la journée
MAINTENANT = lambda: dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)      # heures internes en UTC


EPOQUE = dt.datetime(1970, 1, 1)


def epoque(t):
    return round(t.replace(tzinfo=dt.timezone.utc).timestamp(), 2)


def instant(t):
    """Sans arrondi : de quoi dire ce qui est venu avant ou après un changement."""
    return (t - EPOQUE).total_seconds()


def racine(E, n):
    """Le message que lit une entrée : le sien, ou celui qu'elle partage avec d'autres mesures."""
    return E[n].get("message", n) if n in E else n


def cibles(E, cle):
    """Les entrées nourries par une donnée arrivée sous ce nom d'entrée, ou de message partagé."""
    r = racine(E, cle)
    return [n for n, x in E.items() if x["type"] in RECUES and (n == cle or racine(E, n) == r)]


def cles(E, r):
    """Tous les noms sous lesquels cette donnée est connue, le plus général d'abord."""
    return [r] + [n for n in cibles(E, r) if n != r]


def _phrases(n, x):
    for k in ("cherche", "contraire"):
        L = x.get(k, [])
        L = [L] if isinstance(L, str) else L
        if not isinstance(L, list) or len(L) > 40 or not all(isinstance(z, str) and z.strip() and len(z) <= 1000 for z in L):
            raise Refus(f"{n} : « {k} » doit être une liste de 40 phrases au plus, de 1000 caractères chacune")
        if k in x:
            x[k] = L
    C = x.get("corrections", {})
    if not isinstance(C, dict) or len(C) > 40 or not all(0 < len(k) <= 1000 and isinstance(v, bool) for k, v in C.items()):
        raise Refus(f"{n} : « corrections » associe 40 messages au plus à true ou false")


def verifier(cfg, saas=False):
    """Configuration venue d'un client ou d'un LLM : tout ce qui est douteux est refusé avec une explication."""
    try:
        cfg = json.loads(json.dumps(cfg, allow_nan=False))
        for x in cfg["entrees"].values():
            if x.get("mesure") == "inhabituel":             # la normale est apprise, pas déclarée
                x["normal"], x["alerte"] = 0, 1
        veille.valider(cfg)
        E = cfg["entrees"]
        ZoneInfo(cfg.get("fuseau", "Europe/Paris"))
        durees = [cfg.get("repos_minutes", 60)] + [x.get(k, 60) for x in E.values() for k in ("memoire_minutes", "fraicheur_minutes", "sur_minutes", "dans_minutes")]
        durees += [x.get("pendant_minutes", 0) for x in (next(iter(cfg["regle"].values())) if cfg["decision"] == "regle" else [])]
    except ValueError as e:
        raise Refus(str(e))
    except Exception:
        raise Refus("configuration mal formée : voir docs/VEILLES.md")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", str(cfg["tache"])):
        raise Refus("« tache » : minuscules sans accent, chiffres, _ et - seulement, 60 au plus")
    if not isinstance(cfg["besoin"], str) or len(cfg["besoin"]) > 500 or not all(0 < len(n) <= 60 for n in E):
        raise Refus("« besoin » (500 caractères au plus) ou nom d'entrée (60 au plus) incorrect")
    if len(E) > ENTREES_MAX:
        raise Refus(f"{ENTREES_MAX} entrées au plus par veille")
    if not all(isinstance(m, (int, float)) and not isinstance(m, bool) and 0 <= m <= 525600 for m in durees):
        raise Refus("les durées en minutes doivent être entre 0 et 525600")
    c = cfg.get("couches", "auto")
    if c != "auto" and (len(c) > 3 or any(n > 64 for n in c)):
        raise Refus("« couches » : 3 couches de 64 neurones au plus")
    if any(x["type"] == "texte" for x in E.values()) and not importlib.util.find_spec("sentence_transformers"):
        raise Refus("les entrées « texte » demandent des modèles de langue locaux (pip install \"awaike[texte]\") ; « mots » fonctionne sans")
    sources = [racine(E, n) for n, x in E.items() if "source" in x]
    if len(sources) != len(set(sources)):
        raise Refus("des mesures d'un même message ne peuvent avoir qu'une source en tout")
    for n, x in E.items():
        if x["type"] == "texte":
            _phrases(n, x)
        if "message" in x and (x["type"] not in MESSAGES or not isinstance(x["message"], str) or not 0 < len(x["message"]) <= 60):
            raise Refus(f"{n} : « message » (60 caractères au plus) est le nom d'un message lu par plusieurs mesures « mots » ou « texte »")
        if "message" in x and x["message"] in E and E[x["message"]]["type"] not in MESSAGES:
            raise Refus(f"{n} : « {x['message']} » n'est pas une entrée de messages")
        if "apprend" in x and (x["type"] != "mots" or not isinstance(x["apprend"], bool)):
            raise Refus(f"{n} : « apprend » doit être true ou false, pour des mots")
        if x.get("mesure", "valeur") not in MESURES or (x["type"] != "metrique" and "mesure" in x):
            raise Refus(f"{n} : « mesure » doit être {', '.join(MESURES)}, pour une métrique")
        if "nombre" in x and (x["type"] != "mots" or isinstance(x["nombre"], bool) or not isinstance(x["nombre"], int) or not 1 <= x["nombre"] <= 20):
            raise Refus(f"{n} : « nombre » (de messages) doit être entre 1 et 20, pour des mots")
        if x.get("mesure") == "prevision" and not 10 <= x.get("dans_minutes", 720) <= 43200:
            raise Refus(f"{n} : « dans_minutes » doit être entre 10 et 43200")
        if "source" in x:
            branchements.verifier_source(n, x, saas)
    branchements.verifier_sorties(cfg.get("sorties", []), saas)
    if not isinstance(cfg.get("pause", False), bool):
        raise Refus("« pause » doit être true ou false")
    if saas and cfg["reveil"] in ("webhook", "workflow_n8n") and not cfg.get("webhook", "").startswith("https://"):
        raise Refus("« webhook » doit être une adresse https")
    return cfg


def _pente(f, dans):
    """Droite robuste sur la période récente (médiane des pentes) -> valeur attendue, ou None s'il manque du recul"""
    f = f[-400:]
    t = np.array([(u - f[-1][0]).total_seconds() / 60 for u, _ in f])
    v = np.array([z for _, z in f])
    if len(v) < 6 or -t[0] < 20:
        return None
    i = np.linspace(0, len(v) - 1, min(len(v), 40)).astype(int)
    t, v = t[i], v[i]
    a, b = np.triu_indices(len(v), 1)
    ok = t[b] - t[a] >= -t[0] / 4                           # deux points trop proches ne donnent que du bruit
    p = np.median((v[b] - v[a])[ok] / (t[b] - t[a])[ok]) if ok.any() else 0
    return float(np.median(v - p * t) + p * dans)


def nombre(v):
    """1234.5 -> « 1 234,5 »"""
    v = float(v) + 0.0
    t = f"{v:,.0f}" if abs(v) >= 100 or v == round(v) else f"{v:,.2f}".rstrip("0").rstrip(".")
    return ("0" if t == "-0" else t).replace(",", "\u202f").replace(".", ",")


def duree(m):
    return f"{m:g} min" if m < 90 else f"{m / 60:.0f} h" if m < 2880 else f"{m / 1440:.0f} jours"


def lire_passe(texte, cfg):
    """Un tableau CSV : une colonne de dates, puis une colonne par indice -> [(instant UTC, {entrée: valeur})], lignes ignorées"""
    if not isinstance(texte, str) or not texte.strip():
        raise Refus("« texte » doit contenir un tableau CSV")
    L = texte.lstrip("\ufeff").strip().splitlines()
    if len(L) > PASSE_MAX + 1:
        raise Refus(f"{PASSE_MAX} lignes au plus")
    sep = max(";\t,", key=L[0].count)
    R = list(csv.reader(L, delimiter=sep))
    slug = lambda z: re.sub(r"[^a-z0-9]+", "_", veille.simple(z)).strip("_")
    E = {racine(cfg["entrees"], n): x for n, x in cfg["entrees"].items() if x["type"] in RECUES}       # une colonne par message partagé
    noms = {**{slug(n): racine(cfg["entrees"], n) for n, x in cfg["entrees"].items() if x["type"] in RECUES}, **{slug(n): n for n in E}}
    colonnes = {i: noms[slug(c)] for i, c in enumerate(R[0]) if i and slug(c) in noms}
    if not colonnes and len(E) == 1 and len(R[0]) == 2:
        colonnes = {1: next(iter(E))}
    if not colonnes:
        raise Refus("aucune colonne reconnue. La première ligne doit être : date" + sep + sep.join(E))
    zone, bons, ignorees = ZoneInfo(cfg.get("fuseau", "Europe/Paris")), [], 0
    for r in R[1:]:
        try:
            t = _date(r[0].strip(), zone)
            v = {}
            for i, n in colonnes.items():
                z = r[i].strip() if i < len(r) else ""
                if z:
                    v[n] = branchements.convertir(re.sub(r"[\s\u202f]", "", z).replace(",", ".") if E[n]["type"] == "metrique" else z[:5000], E[n]["type"])
            if v:
                bons.append((t, v))
        except (ValueError, IndexError, OverflowError):
            ignorees += 1
    if not bons:
        raise Refus("aucune ligne lisible. Dates acceptées : 2026-01-31 14:30 ou 31/01/2026 14:30")
    return sorted(bons, key=lambda z: z[0]), ignorees


def _date(z, zone):
    if re.fullmatch(r"\d{9,11}(\.\d+)?", z):
        return dt.datetime.fromtimestamp(float(z), dt.timezone.utc).replace(tzinfo=None)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?", z)
    d = dt.datetime(int(m[3]), int(m[2]), int(m[1]), *(int(k or 0) for k in m.groups()[3:])) if m else dt.datetime.fromisoformat(z.replace("Z", "+00:00"))
    return (d if d.tzinfo else d.replace(tzinfo=zone)).astimezone(dt.timezone.utc).replace(tzinfo=None)


def sorties_de(cfg):
    """« reveil: webhook » est l'écriture courte d'une sortie webhook."""
    return ([{"type": "webhook", "adresse": cfg["webhook"]}] if cfg["reveil"] in ("webhook", "workflow_n8n") and cfg.get("webhook") else []) + cfg.get("sorties", [])


class Journal:
    """Les dernières évaluations, plus toutes celles qui ont été jugées. Les numéros ne sont jamais réutilisés."""

    def __init__(s, garder=2000):
        s.lignes, s.total, s.garder, s.precieuses = {}, 0, garder, set()

    def __len__(s):
        return s.total

    def __getitem__(s, i):
        return s.lignes[i]

    def append(s, l):
        s.lignes[l["id"]], s.total = l, l["id"] + 1
        vieux = l["id"] - s.garder
        if vieux in s.lignes and vieux not in s.precieuses:
            del s.lignes[vieux]

    def derniers(s, n, depuis=-1):
        return [s.lignes[i] for i in range(max(depuis + 1, s.total - n, 0), s.total) if i in s.lignes]


def forme(c):
    """Ce qui oblige à un autre réseau quand on le change."""
    return [(n, x["type"], x.get("effet", "hausse")) for n, x in c["entrees"].items()], c["decision"], c.get("couches", "auto")


class Veille(veille.Tache):
    tous_les = 5
    apprend_mots = saisons = True                           # débrayables, pour mesurer ce que chacun apporte (recherche/banc.py)

    def __init__(s, cfg, dossier=None, essai=False, saas=False, ombre=False):
        s.ombre, s.variantes, s.infos, s.comparaison = ombre, {}, {}, None      # variantes : les mêmes données, d'autres réglages, et personne de prévenu
        s.cas_vus = None                                        # derniers cas rejoués (variantes.py)
        s.duel = None                                           # démonstration : ce que chaque réseau du mélange aurait fait seul
        s.question = s.candidat = s.fenetre = None              # le cas où le réseau a le plus hésité : à demander à la personne
        s.socle, s.palier, s.essai_taille, s.marque_socle = None, PALIER, None, None
        s.photos, s.posees, s.avis_llm, s.impact, s.a_mesurer = {}, set(), {}, None, impact.A_PARTIR      # pour mesurer ce que chaque changement apporte (impact.py)
        s.quand, s.recu, s.choisis = [], collections.deque(maxlen=ARCHIVE), {}
        s.essai, s.saas, s.reveils, s.nouveau, s.au_reveil = essai, saas, [], None, None
        s.vus, s.creation = None, None                      # creation : la phrase de départ et ce qui avait été proposé (creation.py)
        s.lexiques, s.textes = {}, {}                       # mots appris ; messages présents lors des cas jugés
        s.releves, s.memoires, s.fonctions, s.appels, s.modifiee = {}, {}, {}, {}, False      # état des sources ; appels payants du jour
        super().__init__(verifier(cfg, saas), dossier, dict.fromkeys(("agent_llm", "workflow_n8n", "application", "webhook"), s._noter))
        s.journal = Journal()
        if dossier:
            s._relire()
            s._relire_donnees()
            s._relire_creation()
            s._garder_config()
            if not ombre:
                s._relire_archive()
                s._relire_variantes()

    nom = property(lambda s: s.c["tache"])

    # ----- disque -----
    def _f(s, nom):
        return os.path.join(s.dossier, nom)

    def _garder_config(s):
        if s.dossier:
            with open(os.open(s._f("config.json.tmp"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f:      # elle peut contenir des mots de passe
                json.dump(s.c, f, ensure_ascii=False, indent=1)
            os.replace(s._f("config.json.tmp"), s._f("config.json"))

    def garder_creation(s, d):
        s.creation = d
        if s.dossier and d:
            with open(os.open(s._f("creation.json"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f:
                json.dump(d, f, ensure_ascii=False)

    def _relire_creation(s):
        if os.path.exists(s._f("creation.json")):
            try:
                with open(s._f("creation.json"), encoding="utf8") as f:
                    s.creation = json.load(f)
            except ValueError:                              # une note abîmée ne gêne pas la veille
                print(f"creation.json de « {s.nom} » illisible", file=sys.stderr)

    def _archiver(s, t, d):
        """Ce qui a été reçu, tel quel, pour pouvoir rejouer le passé avec d'autres réglages."""
        if s.essai or s.ombre:
            return
        s.recu.append((t, d))
        if s.dossier:
            with open(os.open(s._f("recu.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf8") as f:
                f.write(json.dumps([(t - EPOQUE).total_seconds(), d], ensure_ascii=False) + "\n")      # sans arrondi : une réponse ne doit pas passer avant sa donnée

    def _relire_archive(s):
        if not os.path.exists(s._f("recu.jsonl")):
            return
        limite, n = MAINTENANT() - dt.timedelta(days=ARCHIVE_JOURS), 0
        with open(s._f("recu.jsonl"), encoding="utf8") as f:
            for l in f:
                n += 1
                try:
                    t, d = json.loads(l)
                except ValueError:                          # ligne coupée par un arrêt brutal
                    continue
                t = EPOQUE + dt.timedelta(seconds=t)
                if t >= limite:
                    s.recu.append((t, d))
        if n > len(s.recu):
            s._refaire_archive()

    def _refaire_archive(s):
        if s.dossier:
            with open(os.open(s._f("recu.jsonl.tmp"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f:
                f.writelines(json.dumps([(t - EPOQUE).total_seconds(), d], ensure_ascii=False) + "\n" for t, d in s.recu)
            os.replace(s._f("recu.jsonl.tmp"), s._f("recu.jsonl"))

    def purger(s, t):
        """Au-delà de 30 jours, ou deux fois trop long, le fichier est réécrit."""
        limite, n = t - dt.timedelta(days=ARCHIVE_JOURS), len(s.recu)
        while s.recu and s.recu[0][0] < limite:
            s.recu.popleft()
        if len(s.recu) < n or s.dossier and os.path.exists(s._f("recu.jsonl")) and s.compte_archive() > 2 * ARCHIVE:
            s._refaire_archive()

    def compte_archive(s):
        with open(s._f("recu.jsonl"), "rb") as f:
            return sum(1 for _ in f)

    def _relire_variantes(s):
        base = s._f("variantes")
        for id in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            d = os.path.join(base, id)
            try:
                with open(os.path.join(d, "variante.json"), encoding="utf8") as f:
                    infos = json.load(f)
                with open(os.path.join(d, "config.json"), encoding="utf8") as f:
                    c = json.load(f)
                c = Veille(c, d, saas=s.saas, ombre=True)
                c.infos = infos
                s.variantes[id] = c
            except Exception as e:                          # une variante abîmée n'empêche pas la veille de tourner
                print(f"variante « {id} » de « {s.nom} » non chargée : {e}", file=sys.stderr)
        f = s._f("comparaison.json")
        if os.path.exists(f):
            with open(f, encoding="utf8") as g:
                s.comparaison = json.load(g)

    def garder_donnees(s):
        """Les dernières données reçues et la mémoire des sources : une mise à jour du service ne remet pas la veille à zéro."""
        for c in s.variantes.values():
            c.garder_donnees()
        if s.dossier and s.modifiee:
            s.modifiee = False
            with open(s._f("donnees.json.tmp"), "w", encoding="utf8") as f:
                json.dump({"flux": {n: [[epoque(t), v] for t, v in L] for n, L in s.flux.items()}, "memoires": s.memoires, "appels": s.appels, "question": s.question, "candidat": s.candidat, "fenetre": s.fenetre, "palier": s.palier, "socle": s.marque_socle, "essai_taille": s.essai_taille, "impact": s.impact, "a_mesurer": s.a_mesurer}, f, ensure_ascii=False)
            os.replace(s._f("donnees.json.tmp"), s._f("donnees.json"))

    def _relire_donnees(s):
        if os.path.exists(s._f("donnees.json")):
            with open(s._f("donnees.json"), encoding="utf8") as f:
                d = json.load(f)
            for n, L in d["flux"].items():
                if n in s.flux:
                    s.flux[n] = [(dt.datetime.fromtimestamp(t, dt.timezone.utc).replace(tzinfo=None), v) for t, v in L]
            s.memoires, s.appels = d["memoires"], d["appels"]
            s.question, s.candidat = ({**q} if (q := d.get(k)) and q["id"] in s.journal.lignes and q["id"] not in s.retours else None for k in ("question", "candidat"))
            s.fenetre, s.palier, s.essai_taille = d.get("fenetre"), d.get("palier", PALIER), d.get("essai_taille")
            s.marque_socle, s.impact, s.a_mesurer = d.get("socle"), d.get("impact"), d.get("a_mesurer", impact.A_PARTIR)

    def _ecrire(s, genre, l, **plus):
        if s.dossier:
            d = {"genre": genre, "id": l["id"], "t": l["t"].isoformat(), "X": [round(float(x), 4) for x in l["X"]], "M": [int(m) for m in l["M"]], "score": l["score"], "etat": l["etat"], **plus}
            with open(s._f("journal.jsonl"), "a", encoding="utf8") as f:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")

    def _relire(s):
        if not os.path.exists(s._f("journal.jsonl")):
            return
        with open(s._f("journal.jsonl"), encoding="utf8") as f:
            for l in f:
                if not l.strip():
                    continue
                d = json.loads(l)
                if d.get("textes"):
                    s.textes[d["id"]] = d["textes"]
                if d["genre"] == "suite":                   # ce qu'est devenu un réveil
                    for r in s.reveils[-10:]:
                        if r["reveil"] == d["id"]:
                            r.update(d["suite"])
                    continue
                if d["genre"] == "consigne":
                    s.consignes.append(d["consigne"])
                    continue
                e = {"id": d["id"], "t": dt.datetime.fromisoformat(d["t"]), "X": np.array(d["X"], float), "M": np.array(d["M"], float), "score": d["score"], "etat": d["etat"]}
                total = s.journal.total
                s.journal.precieuses.add(e["id"])
                s.journal.append(e)
                s.journal.total = max(total, e["id"] + 1)
                if d["genre"] == "temoin":                  # une variante a réveillé ici : la question peut encore être posée
                    continue
                if d["genre"] == "reveil":
                    s.dernier = e["t"]
                    s.quand.append(e["t"])
                    s.reveils.append({**d["dossier"], "envoi": d.get("envoi")})
                else:
                    s.retours[d["id"]] = (d["utile"], d["auteur"])
                    if d.get("photo"):
                        s.photos[d["id"]] = d["photo"]
                    if d.get("question"):
                        s.posees.add(d["id"])
                    if "llm" in d:
                        s.avis_llm[d["id"]] = d["llm"]
        del s.reveils[:-REVEILS]

    # ----- données et décision -----
    def _garde(s, x):
        return max(super()._garde(x), 2880 if x["type"] == "mots" else 0, {"variation": x.get("sur_minutes", 60) + x.get("fraicheur_minutes", 60), "inhabituel": (28 if s.saisons else 7) * 1440, "prevision": max(x.get("dans_minutes", 720) / 2, 60) + x.get("fraicheur_minutes", 60)}.get(x.get("mesure"), 0))

    def _metrique(s, x, f, l, t):
        m = x.get("mesure", "valeur")
        if m == "variation":                                # différence avec la valeur d'il y a « sur_minutes »
            avant = [v for u, v in f if t - u >= dt.timedelta(minutes=x.get("sur_minutes", 60))]
            return (1, np.clip((l[-1] - avant[-1] - x["normal"]) / (x["alerte"] - x["normal"]), 0, 1)) if avant else (0, 0)
        if m == "inhabituel":                               # écart à ce que la veille a vu depuis 7 jours, insensible à quelques valeurs folles
            v = s._comparables(f)
            if len(v) < 20:
                return 0, 0
            milieu = np.median(v)
            ecart = max(1.4826 * np.median(np.abs(v - milieu)), 0.02 * abs(milieu), 1e-9)
            return 1, np.clip((abs(l[-1] - milieu) / ecart - 3) / 5, 0, 1)
        if m == "prevision":                                # la valeur attendue dans « dans_minutes », si la pente récente continue
            attendu = _pente(f, x.get("dans_minutes", 720))
            if attendu is None:
                return 0, 0
            bientot, la = ((z - x["normal"]) / (x["alerte"] - x["normal"]) for z in (attendu, l[-1]))
            return 1, 1.0 if la >= 1 else np.clip(bientot, 0, 1) * np.clip((bientot - la) / 0.2, 0, 1)      # bas mais stable : rien ne s'annonce
        return super()._metrique(x, f, l, t)

    def _comparables(s, f):
        """Les valeurs passées à la même heure, et le même genre de jour, dès qu'on en a vu trois jours ; sinon toutes."""
        v = np.array([v for _, v in f[:-1]])
        if not s.saisons or len(v) < 20:
            return v
        zone = ZoneInfo(s.c.get("fuseau", "Europe/Paris"))
        decale = f[-1][0].replace(tzinfo=dt.timezone.utc).astimezone(zone).utcoffset().total_seconds()
        T = np.array([(u - EPOQUE).total_seconds() for u, _ in f]) + decale
        J, h = T // 86400, T % 86400
        proche = np.abs((h[:-1] - h[-1] + 43200) % 86400 - 43200) <= 2700
        proche &= J[:-1] != J[-1]                           # pas l'heure qui précède : une anomalie installée n'est pas une habitude
        meme = proche & (((J[:-1] + 3) % 7 >= 5) == ((J[-1] + 3) % 7 >= 5))
        for choix in (meme, proche):
            if choix.sum() >= 12 and len(np.unique(J[:-1][choix])) >= 3:
                return v[choix] if choix.sum() >= 20 else np.resize(v[choix], 20)
        return v

    def _mots(s, n, x, texte):
        return lexique.niveau(texte, x["mots"], s.lexiques.get(n) if s._apprend(x) else None)

    @staticmethod
    def _apprend(x):
        """Plusieurs mesures d'un même message ne doivent pas toutes apprendre la même chose : chacune garde son sens."""
        return x["type"] == "mots" and x.get("apprend", "message" not in x)

    def _niveau(s, n, x, m):
        return s._mots(n, x, m) if x["type"] == "mots" else s._sens(x, m)

    def lire(s, t, fin=False):
        """Les mesures d'un même message vont ensemble : la colère de l'un ne s'ajoute pas à l'urgence d'un autre. Le message le plus parlant est retenu."""
        X, M = super().lire(t, fin)
        E, groupes = s.c["entrees"], {}
        for i, (n, x) in enumerate(E.items()):
            if x["type"] in MESSAGES and x.get("nombre", 1) == 1:
                groupes.setdefault(racine(E, n), []).append((i, n, x))
        s.choisis = {}
        for r, G in groupes.items():
            if len(G) < 2 or not s.reseau or fin:
                continue
            L = {}
            for i, n, x in G:
                d = dt.timedelta(minutes=x.get("memoire_minutes", 60))
                for u, m in s.flux[n]:
                    if t - u <= d:
                        L.setdefault((u, m), np.zeros(len(X)))[i] = s._niveau(n, x, m)
            if not L:
                continue
            Z = np.tile(X, (len(L), 1))
            for i, *_ in G:
                Z[:, i] = [v[i] for v in L.values()]
            P = s.reseau._avant(s.reseau.p, s.reseau.entree(Z, np.tile(M, (len(L), 1)), np.tile(s.importances, (len(L), 1)), np.full(len(L), s.sensibilite)))[1]
            k = max(range(len(L)), key=lambda k: (round(float(P[k]), 4), Z[k].sum(), k))
            X, s.choisis[r] = Z[k], list(L)[k][1]
        return X, M

    def _condition(s, c, cs, mode, t):
        """« Toutes » : les conditions sur un même message doivent être vraies pour un seul et même message."""
        E, r = s.c["entrees"], racine(s.c["entrees"], c["entree"])
        seule = lambda z: E[z["entree"]]["type"] in MESSAGES and E[z["entree"]].get("nombre", 1) == 1 and racine(E, z["entree"]) == r
        vraie = lambda z, niveau: veille.OPS[z["si"]](niveau, z["valeur"])
        G = [z for z in cs if seule(z)]
        if mode != "toutes" or not seule(c) or all(vraie(z, 0) for z in G):     # « aucun message de ce genre » se lit sur l'ensemble
            return super()._condition(c, cs, mode, t)
        L = [m for z in G for u, m in s.flux[z["entree"]] if t - u <= dt.timedelta(minutes=E[z["entree"]].get("memoire_minutes", 60))]
        for m in reversed(list(dict.fromkeys(L))):
            if all(vraie(z, s._niveau(z["entree"], E[z["entree"]], m)) for z in G):
                s.choisis[r] = m
                return True
        return False

    def _ensemble(s, x, niveaux):
        """« nombre » messages francs font une alerte pleine ; en dessous, le niveau reste bas (1 sur 2 : 25 %). Un seul suffit par défaut."""
        n = x.get("nombre", 1)
        return max(niveaux, default=0) if n == 1 else min(1.0, sum(sorted(niveaux)[-n:]) / n) ** 2

    def _heure(s, t):
        return t.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo(s.c.get("fuseau", "Europe/Paris"))).time()

    def donner(s, valeurs, t=None):
        """{entrée: valeur} -> (évaluation, réveil ou None)"""
        if not isinstance(valeurs, dict) or not valeurs:
            raise Refus("« valeurs » doit ressembler à {\"latence\": 120}")
        E, recu = s.c["entrees"], {}
        for n, v in valeurs.items():
            qui = [n] if n in E else cibles(E, n)
            genre = E[qui[0]]["type"] if qui else None
            if genre is None:
                raise Refus(f"entrée inconnue « {n} » ; connues : {', '.join(dict.fromkeys(racine(E, z) for z in s.noms))}")
            if genre in ("heure", "manuel"):
                raise Refus(f"« {n} » ne reçoit pas de données ({genre})" + (" : utiliser /reglages" if genre == "manuel" else ""))
            if genre == "metrique" and not (isinstance(v, (int, float)) and math.isfinite(v)):
                raise Refus(f"« {n} » attend un nombre")
            if genre != "metrique" and not (isinstance(v, str) and v.strip() and len(v) <= 5000):
                raise Refus(f"« {n} » attend un texte de 5000 caractères au plus")
            recu.setdefault(racine(E, n), []).append(float(v) if genre == "metrique" else v)
        t = t or MAINTENANT()
        for i in range(max(map(len, recu.values()))):       # un même message donné sous deux noms ne compte qu'une fois
            d = {r: L[i] for r, L in recu.items() if i < len(L) and L[i] not in L[:i]}
            if d:
                s._archiver(t, d)
                s.nourrir(t, d)
                for c in s.variantes.values():
                    c.nourrir(t, {k: v for r, v in d.items() for k in cles(E, r)}, 1)
        return s.battre(t)

    def nourrir(s, t, d, alias=False):
        """{entrée ou message partagé: valeur}. « alias » : les noms viennent d'une autre configuration, chacune ne prend que ce qu'elle connaît."""
        E, fait = s.c["entrees"], set()
        for cle, v in d.items():
            for n in cibles(E, cle):
                if alias and (n in fait or isinstance(v, str) != (E[n]["type"] != "metrique")):
                    continue
                fait.add(n)
                s._ranger(t, n, v)
        s.modifiee = True

    def _ranger(s, t, n, v):
        s.recevoir(t, n, v)
        f = s.flux[n]
        if len(f) > 8000 and s.c["entrees"][n].get("mesure") == "inhabituel":      # quatre semaines d'habitudes : au-delà de deux jours, une valeur toutes les dix minutes suffit
            recent = t - dt.timedelta(days=2)
            anciens = {int((u - EPOQUE).total_seconds() // 600): (u, z) for u, z in f if u < recent}
            f[:] = [*anciens.values(), *(e for e in f if e[0] >= recent)]
        del f[:-(10000 if s.c["entrees"][n].get("mesure") == "inhabituel" else GARDE[s.c["entrees"][n]["type"]])]

    def battre(s, t=None):
        """Réévalue maintenant : une absence de nouvelles, une durée ou une heure peuvent suffire à changer l'avis."""
        s.nouveau, t = None, t or MAINTENANT()
        if s.c.get("pause"):
            X, M = s.lire(t)
            l = dict(id=len(s.journal), t=t, X=X, M=M, etat="en pause", score=s._avis(X, M) if s.reseau else None)
            s.journal.append(l)
            return s._ligne(l), None
        l = s.evaluer(t)
        if s._battre_variantes(t) and not s.nouveau:
            s.journal.precieuses.add(l["id"])
            s._ecrire("temoin", l)
        if s.nouveau:
            r = {**s.nouveau, "quand": l["t"].replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo(s.c.get("fuseau", "Europe/Paris"))).isoformat(timespec="seconds"), "t": epoque(l["t"]), "score": l["score"] and round(l["score"], 3), "pourquoi": s.pourquoi(l), "raisons": s.raisons(l), "envoi": None}
            s.reveils.append(r)
            del s.reveils[:-REVEILS]
            s.quand.append(l["t"])
            del s.quand[:-5000]
            s.journal.precieuses.add(l["id"])
            s._ecrire("reveil", l, dossier=r)
            return s._ligne(l), r
        s._hesiter(l)
        return s._ligne(l), None

    def _hesiter(s, l):
        """Retient le cas laissé dormir où le réseau a le plus hésité ; un jour plus tard, le demande. Une question à la fois."""
        if s.essai or s.ombre or not s.reseau:
            return
        t = epoque(l["t"])
        if s.fenetre is None:
            s.fenetre, s.modifiee = t, True
        if t - s.fenetre >= FENETRE.total_seconds():
            s.fenetre, s.modifiee = t, True
            if s.candidat:
                s.question, s.candidat = s.candidat, None       # celle d'hier, restée sans réponse, laisse la place
        if l["etat"] != "dort" or l["score"] is None or not 0.15 < l["score"] <= 0.5 or s.candidat and l["score"] < s.candidat["score"] + 0.02:
            return
        if any(abs(l["t"] - u) <= dt.timedelta(minutes=60) for u in s.quand[-3:]):
            return                                              # le même événement a déjà réveillé
        s.candidat, s.modifiee = {"id": l["id"], "t": t, "score": round(float(l["score"]), 3), "raisons": s.raisons(l) or [f"{branchements.clair(n)} : niveau {round(100 * float(x))} %." for n, x in zip(s.noms, l["X"]) if x > 0.05][:3]}, True
        s.journal.precieuses.add(l["id"])
        s.textes.setdefault(l["id"], s._messages(l["t"]))       # si elle est posée demain, les messages d'aujourd'hui seront peut-être partis
        s._ecrire("temoin", l, textes=s.textes[l["id"]])

    def passer(s, id):
        """« Je ne sais pas » : la question s'en va, rien n'est appris."""
        if not s.question or s.question["id"] != id:
            raise Refus("cette question n'est plus posée")
        s.question, s.modifiee = None, True

    # ----- socle commun et taille -----
    def poser_socle(s, n):
        """-> True s'il a changé. Le réseau réapprend aussitôt, avec ou sans lui."""
        pareil = n is None and s.socle is None and s.marque_socle is None or n is not None and s.socle is not None and all(np.array_equal(a, b) for a, b in zip(n, s.socle))
        if pareil:
            return False
        s.socle, marque = n, n and hashlib.sha256(b"".join(a.tobytes() for a in n)).hexdigest()[:16]
        if marque == s.marque_socle:                            # après un redémarrage : le réseau relu l'a déjà appris
            return True
        s.marque_socle, s.modifiee = marque, True
        if s.apprendre():
            return True
        if s.socle:
            s.reseau.apprendre([], [], [], s.importances, socle=s.socle_actuel())
        else:
            s.reseau.neuf()
        s.garder_version(max(s.toutes_versions()) + 1)
        return True

    def socle_actuel(s):
        if s.socle is None or socle.dement(s):
            return None
        return (*s.socle, socle.MASSE * socle.MOITIE / (len(s.retours) + socle.MOITIE))

    def taille_a_essayer(s):
        """Assez de réponses pour comparer plusieurs réseaux ? -> une copie à mesurer hors du verrou"""
        oui, non = s._comptes()
        if s.essai or s.ombre or not s.reseau or s.c.get("couches", "auto") != "auto" or oui + non < s.palier or min(oui, non) < 8:
            return None
        while s.palier <= oui + non:
            s.palier *= 2
        s.modifiee = True
        ids = [i for i in s.retours if i in s.journal.lignes]
        return types.SimpleNamespace(c=copy.deepcopy(s.c), retours={i: s.retours[i] for i in ids}, journal={i: dict(s.journal[i]) for i in ids}, sensibilite=s.sensibilite, importances=list(s.importances), bornes=lambda b=s.bornes(): b, couches=list(s.reseau.couches))

    def adopter_taille(s, essai, E):
        """Change seulement si un autre réseau fait nettement mieux que l'actuel : sinon, un écart de hasard suffirait."""
        actuel, mieux = next(e for e in E if e["couches"] == essai.couches), min(E, key=lambda e: e["erreur"])
        change = mieux is not actuel and actuel["ecart"] > 2 * actuel["marge"] and s.reseau.couches == essai.couches and s.c.get("couches", "auto") == "auto"
        s.essai_taille, s.modifiee = {"reponses": len(essai.retours), "compares": [e["couches"] for e in E], "avant": essai.couches, "garde": mieux["couches"] if change else essai.couches}, True
        if change:
            s.taille(mieux["couches"])
        return change

    def impact_a_mesurer(s):
        """Vingt réponses de plus depuis la dernière mesure ? -> une copie à rejouer hors du verrou"""
        n = sum(a == "responsable" for _, a in s.retours.values())
        if s.essai or s.ombre or not s.reseau or n < s.a_mesurer:
            return None
        s.a_mesurer, s.modifiee = n + impact.A_PARTIR, True
        return impact.copier(s)

    def pareille(s, mere):
        """Mêmes entrées, même décision : elle partage alors le réseau de la veille en service, comme si on l'avait adoptée."""
        return forme(s.c) == forme(mere.c)

    def _battre_variantes(s, t):
        """-> au moins une variante aurait réveillé maintenant"""
        r = False
        for c in s.variantes.values():
            try:
                if c.reseau and s.reseau and c.pareille(s):
                    if c.reseau.couches != s.reseau.couches:
                        c.reseau.tailler(s.reseau.couches)
                    c.reseau.p, c.lexiques, c.version = s.reseau.p, s.lexiques, s.version
                r = c.battre(t)[1] is not None or r
            except Exception as e:                          # un essai raté ne doit jamais gêner la veille en service
                print("variante", c.infos.get("nom"), "de", s.nom, ":", repr(e), file=sys.stderr)
        return r

    def pourquoi(s, l):
        """Pour chaque indice qui compte : ce que serait le besoin de réveil sans lui."""
        if not s.reseau or l["score"] is None:
            return []
        P = [(s._avis(np.where(np.arange(len(l["X"])) == i, 0, l["X"]), l["M"]), n) for i, n in enumerate(s.noms) if l["X"][i] * l["M"][i] > 0.05]
        return [{"entree": n, "sans": round(p, 3)} for p, n in sorted(P, key=lambda x: -abs(l["score"] - x[0])) if abs(l["score"] - p) > 0.02][:4]

    def raisons(s, l):
        """Ce qui compte en ce moment, dit simplement, avec les vraies valeurs."""
        P = [p["entree"] for p in s.pourquoi(l) if abs(l["score"] - p["sans"]) > 0.08]
        if not P or l["etat"] in ("réveil", "déjà signalé"):        # plusieurs indices forts : en enlever un seul ne change rien
            P += [n for i, n in enumerate(s.noms) if l["X"][i] * l["M"][i] > 0.5 and s.c["entrees"][n].get("effet") != "baisse" and n not in P]
        E, R, faits = s.c["entrees"], [], set()
        for n in P:                                         # plusieurs mesures du même message : une seule phrase
            m = s.choisis.get(racine(E, n))
            if m is None:
                R.append(s._raconter(n, l["t"]))
            elif racine(E, n) not in faits:
                faits.add(racine(E, n))
                noms = [branchements.clair(z) for z in P if racine(E, z) == racine(E, n) and E[z].get("effet") != "baisse"] or [branchements.clair(n)]
                R.append(f"{', '.join(noms)} : « {m[:200]} ».")
        return R[:3]

    def _raconter(s, n, t):
        x, f, nom = s.c["entrees"][n], s.flux[n], branchements.clair(n)
        retient = " Cela retient la veille." if x.get("effet") == "baisse" else ""
        if x["type"] == "heure":
            return f"{nom} : on est entre {x['plage'].replace('-', ' et ')}.{retient}"
        if x["type"] == "manuel":
            return f"{nom} : activé à {round(x['valeur'] * 100)} %.{retient}"
        if not f:
            return f"{nom} : pas de nouvelle.{retient}"
        if x["type"] != "metrique":
            d = dt.timedelta(minutes=x.get("memoire_minutes", 60))
            L = [v for u, v in f if t - u <= d] or [f[-1][1]]
            v = max(reversed(L), key=lambda z: s._niveau(n, x, z))
            autres = sum(s._mots(n, x, z) > 0.5 for z in L) - 1 if x["type"] == "mots" else 0
            return f"{nom} : « {v[:200]} »" + (f" et {autres} autre{'s' * (autres > 1)}" if autres > 0 else "") + f".{retient}"
        v, m = f[-1][1], x.get("mesure", "valeur")
        if m == "inhabituel":
            c = s._comparables(f)
            quand = "d'habitude à cette heure" if len(c) != len(f) - 1 else "d'habitude"
            return f"{nom} à {nombre(v)}, contre {nombre(np.median(c)) if len(c) else '?'} {quand}.{retient}"
        if m == "variation":
            avant = [z for u, z in f if t - u >= dt.timedelta(minutes=x.get("sur_minutes", 60))]
            return f"{nom} à {nombre(v)}, contre {nombre(avant[-1]) if avant else '?'} il y a {duree(x.get('sur_minutes', 60))}.{retient}"
        if m == "prevision":
            p = _pente(f, x.get("dans_minutes", 720))
            return f"{nom} à {nombre(v)} ; à ce rythme, {'?' if p is None else nombre(p)} dans {duree(x.get('dans_minutes', 720))} (limite : {nombre(x['alerte'])}).{retient}"
        return f"{nom} à {nombre(v)} (normal : {nombre(x['normal'])}, alerte : {nombre(x['alerte'])}).{retient}"

    def mots_appris(s):
        """{entrée: {annoncent, rassurent}} : les morceaux appris, remis en mots lisibles."""
        if s.vus and s.vus[0] is s.lexiques:
            return s.vus[1]
        entiers = {}
        for T in s.textes.values():
            for L in T.values():
                for z in L:
                    for m in re.findall(r"[^\W_]+", z.lower()):
                        entiers.setdefault(veille.simple(m)[:6], m)
        mettre = lambda k: " ".join(entiers.get(p, p) for p in k.split())
        r = {}
        for n, W in s.lexiques.items():
            L = sorted(W.items(), key=lambda z: -abs(z[1]))
            r[n] = {cle: list(dict.fromkeys(mettre(k) for k, w in L if w * signe > 0.25))[:8] for cle, signe in (("annoncent", 1), ("rassurent", -1))}
        for x in r.values():                                # une paire n'apporte rien si ses deux mots sont déjà montrés
            for cle, L in x.items():
                x[cle] = [m for m in L if " " not in m or not set(m.split()) <= set(L)]
        s.vus = s.lexiques, {n: x for n, x in r.items() if x["annoncent"] or x["rassurent"]}
        return s.vus[1]

    def rejouer(s, d):
        """Que se serait-il passé avec d'autres réglages ? Compare les mêmes évaluations, avec le réseau d'aujourd'hui. Rien n'est modifié."""
        if not s.reseau:
            raise Refus("cette veille suit une règle : il n'y a pas de réglage à essayer")
        L = [l for _, l in sorted(s.journal.lignes.items()) if l["score"] is not None]

        def passer(c):
            if not L:
                return [], []
            X, M = np.array([l["X"] for l in L]), np.array([l["M"] for l in L])
            for i, x in enumerate(c["entrees"].values()):
                if x["type"] == "manuel" and x["valeur"] != s.c["entrees"][s.noms[i]]["valeur"]:
                    X[:, i] = x["valeur"]
            A = np.tile([x.get("importance", 0) for x in c["entrees"].values()], (len(L), 1))
            P = s.reseau._avant(s.reseau.p, s.reseau.entree(X, M, A, np.full(len(L), c["sensibilite"])))[1]
            reveils, dernier = [], None
            for l, p in zip(L, P):
                if p > 0.5 and (dernier is None or l["t"] - dernier >= dt.timedelta(minutes=c.get("repos_minutes", 60))):
                    dernier = l["t"]
                    reveils.append(l["id"])
            return reveils, P
        (avant, _), (apres, P) = passer(s.c), passer(s._reglee(d))
        juges = [(p > 0.5, s.retours[l["id"]][0]) for l, p in zip(L, P) if l["id"] in s.retours]
        return {"evaluations": len(L), "depuis": epoque(L[0]["t"]) if L else None, "reveils_avant": len(avant), "reveils_apres": len(apres), "scores": [round(float(p), 2) for p in P[-HISTORIQUE:]],
                "vrais": sum(v for _, v in juges), "vrais_gardes": int(sum(p and v for p, v in juges)), "inutiles": sum(not v for _, v in juges), "inutiles_evites": int(sum(not p and not v for p, v in juges))}

    def _noter(s, dossier):
        s.nouveau = dossier

    # ----- retours et réglages -----
    def juger(s, id, utile, auteur="responsable"):
        if isinstance(id, bool) or not isinstance(id, int) or id not in s.journal.lignes:
            raise Refus("« id » inconnu ou trop ancien")
        if not isinstance(utile, bool):
            raise Refus("« utile » doit être true ou false")
        if auteur not in ("responsable", "llm"):
            raise Refus("« auteur » doit être responsable ou llm")
        avant = s.retours.get(id)
        s.retour(id, utile, auteur)
        if auteur == "responsable" and s.question and s.question["id"] == id:
            s.question, s.modifiee = None, True
            s.posees.add(id)
        if auteur == "llm":
            s.avis_llm[id] = utile
        s.journal.precieuses.add(id)
        s.textes.setdefault(id, s._messages(s.journal[id]["t"]))
        neuve = auteur == "responsable" and id not in s.photos and not s.essai and not s.ombre
        if neuve:
            s.photos[id] = cas.photographier(s, s.journal[id])
        s._ecrire("retour", s.journal[id], utile=s.retours[id][0], auteur=s.retours[id][1], textes=s.textes[id], **({"question": True} if id in s.posees else {}), **({"llm": s.avis_llm[id]} if id in s.avis_llm else {}), **({"photo": s.photos[id]} if neuve else {}))
        for c in s.variantes.values():
            c.juger_comme(s, s.journal[id]["t"], utile, auteur)
        oui, non = s._comptes()
        corrige = avant and avant[0] != s.retours[id][0]        # tu contredis le LLM, ou toi-même : le nombre de réponses ne bouge pas, mais il faut réapprendre
        return s.apprendre() if s.reseau and min(oui, non) >= 2 and oui + non >= A_PARTIR_DE and (corrige or (oui + non) % s.tous_les == 0) else False

    def juger_comme(s, mere, t, utile, auteur):
        """Une variante d'une autre forme a son propre réseau : elle apprend des mêmes réponses."""
        if not s.pareille(mere):
            l = next((l for l in reversed(s.journal.lignes.values()) if l["t"] == t), None)
            if l:
                s.juger(l["id"], utile, auteur)

    def oubli(s, quand, auteur="responsable"):
        """« Tu aurais dû me réveiller vers telle heure » : le cas le plus parlant de ce moment devient un vrai besoin."""
        L = [l for l in s.journal.lignes.values() if abs((l["t"] - quand).total_seconds()) <= OUBLI * 60]
        if not L and abs((MAINTENANT() - quand).total_seconds()) <= OUBLI * 60:
            X, M = s.lire(MAINTENANT())                     # rien encore : la situation du moment fait l'affaire
            L = [dict(id=len(s.journal), t=MAINTENANT(), X=X, M=M, etat="dort", score=s._avis(X, M) if s.reseau else None)]
            s.journal.append(L[0])
        if not L:
            raise Refus("aucune évaluation gardée autour de ce moment")
        if any(l["etat"] == "réveil" for l in L):
            raise Refus("la veille t'a réveillé à ce moment-là : réponds plutôt à ce réveil")
        l = max(L, key=lambda l: (l["score"] or 0, l["X"].sum(), -abs((l["t"] - quand).total_seconds())))
        return s._ligne(l), s.juger(l["id"], True, auteur)

    def _messages(s, t):
        """Ce que la veille avait sous les yeux à cet instant."""
        r = {}
        for n, x in s.c["entrees"].items():
            if s._apprend(x):
                d = dt.timedelta(minutes=x.get("memoire_minutes", 60))
                L = [v for u, v in s.flux[n] if dt.timedelta(0) <= t - u <= d][-10:]
                if L:
                    r[n] = L
        return r

    def apprendre(s, minimum=A_PARTIR_DE):
        """Les mots d'abord, puis le réseau. Il s'entraîne sur l'avis de mots appris sans le cas jugé : sinon il leur ferait trop confiance."""
        if not s.reseau or (len(s.retours) < minimum and not s.consignes):
            return False
        if not s.apprend_mots or not any(s.textes.values()):
            return super().apprendre(minimum)
        ids, X0 = list(s.retours), {}
        plis = {i: k % 4 for k, i in enumerate(sorted(ids, key=lambda i: (s.retours[i][0], i)))}
        exemples = lambda n, sauf=None: [(z, s.retours[i][0], (1 / len(T[n]) if s.retours[i][0] else 1.0) * s.POIDS[s.retours[i][1]]) for i, T in s.textes.items() if i in s.retours and n in T and plis[i] != sauf for z in T[n]]
        lexiques = {}
        for j, (n, x) in enumerate(s.c["entrees"].items()):
            if not s._apprend(x):
                continue
            lexiques[n] = lexique.apprendre(exemples(n), x["mots"])
            for k in range(4):
                W = lexique.apprendre(exemples(n, k), x["mots"])
                for i in ids:
                    if plis[i] == k and n in s.textes.get(i, {}):
                        X = X0.setdefault(i, s.journal[i]["X"].copy())
                        X[j] = s._ensemble(x, [lexique.niveau(z, x["mots"], W) for z in s.textes[i][n]])
        avant = {i: s.journal[i]["X"] for i in X0}
        for i, X in X0.items():
            s.journal[i]["X"] = X
        try:
            fait = super().apprendre(minimum)
        finally:
            for i, X in avant.items():
                s.journal[i]["X"] = X
        if fait:
            s.lexiques = lexiques
            s._garder_lexique()
        return fait

    def _garder_lexique(s):
        if s.dossier:
            with open(s._f(f"lexique_{s.version:03d}.json"), "w", encoding="utf8") as f:
                json.dump(s.lexiques, f, ensure_ascii=False)

    def garder_version(s, n):
        """Le réseau et les mots du moment deviennent la version n, sur disque."""
        s.version = n
        if s.dossier:
            np.savez(s._f(f"{s.nom}_v{n:03d}.npz"), **s.reseau.p)
            s._garder_lexique()

    def revenir(s, v):
        super().revenir(v)
        f = s.dossier and os.path.join(s.dossier, f"lexique_{v:03d}.json")
        s.lexiques = {}
        if v and f and os.path.exists(f):
            with open(f, encoding="utf8") as g:
                s.lexiques = json.load(g)

    def vierge(s):
        """Rien reçu, rien jugé : son passé peut encore être rempli."""
        return not s.essai and not s.retours and not s.reveils and not any(s.flux.values())

    def _comptes(s):
        oui = sum(v for v, _ in s.retours.values())
        return oui, len(s.retours) - oui

    def conseiller(s, consigne):
        """Un LLM ajuste les poids par une consigne vérifiée."""
        if not s.reseau:
            raise Refus("cette veille suit une règle : elle n'apprend pas")
        try:
            s.consigne(json.loads(json.dumps(consigne, allow_nan=False)))
        except (ValueError, TypeError, AttributeError) as e:
            raise Refus(str(e))
        if s.dossier:
            with open(s._f("journal.jsonl"), "a", encoding="utf8") as f:
                f.write(json.dumps({"genre": "consigne", "consigne": s.consignes[-1]}, ensure_ascii=False) + "\n")
        s.apprendre()

    def ajuster(s, d):
        """Réglages manuels : ce sont des entrées du réseau, ses poids ne bougent pas."""
        s.remplacer(s._reglee(d))
        if d.get("valeurs"):                                # un interrupteur fait partie du passé, et vaut aussi pour les variantes
            s._archiver(MAINTENANT(), {"": d["valeurs"]})
            for c in s.variantes.values():
                c.basculer(d["valeurs"])

    def basculer(s, valeurs):
        for n, v in valeurs.items():
            if s.c["entrees"].get(n, {}).get("type") == "manuel":
                s.c["entrees"][n]["valeur"] = v
        s._garder_config()

    def corriger_mesure(s, d):
        """« Ce message-là n'est pas de la colère » : retenu pour lui et ceux qui lui ressemblent beaucoup."""
        n, m, oui = d.get("entree"), d.get("texte"), d.get("oui")
        x = s.c["entrees"].get(n) if isinstance(n, str) else None
        if not x or x["type"] != "texte":
            raise Refus("« entree » doit être une mesure de sens de cette veille")
        if not isinstance(m, str) or not m.strip() or len(m) > 1000 or not isinstance(oui, bool):
            raise Refus("attendu : entree, texte (1000 caractères au plus) et oui (true ou false)")
        c = copy.deepcopy(s.c)
        x = c["entrees"][n]
        L = {k: v for k, v in x.get("corrections", {}).items() if k != m}
        x["corrections"] = dict([*L.items(), (m, oui)][-40:])       # au-delà, la plus ancienne s'en va
        s.remplacer(c)
        return s._niveau(n, x, m)

    def _reglee(s, d):
        inconnus = set(d) - {"sensibilite", "importances", "valeurs", "repos_minutes", "pause"}
        if inconnus or not all(isinstance(d.get(k) or {}, dict) and set(d.get(k) or {}) <= set(s.noms) for k in ("importances", "valeurs")):
            raise Refus("réglages acceptés : sensibilite, repos_minutes, pause, importances et valeurs, avec les entrées de cette veille")
        c = copy.deepcopy(s.c)
        for k in ("sensibilite", "repos_minutes", "pause"):
            if d.get(k) is not None:
                c[k] = d[k]
        for cle, k in (("importance", "importances"), ("valeur", "valeurs")):
            for n, x in (d.get(k) or {}).items():
                c["entrees"][n][cle] = x
        return verifier(c, s.saas)

    def remplacer(s, cfg):
        """Nouvelle configuration. L'apprentissage n'est gardé que si les entrées restent les mêmes."""
        cfg = verifier(cfg, s.saas)
        if forme(cfg) != forme(s.c):
            raise Refus("les entrées, leur effet ou le type de décision ont changé : supprimer cette veille, ou créer la nouvelle sous un autre nom")
        for n, x in cfg["entrees"].items():
            if x.get("source") != s.c["entrees"][n].get("source"):
                s.releves.pop(n, None)
                s.memoires.pop(n, None)
        s.c, s.sensibilite, s.verif = cfg, cfg.get("sensibilite", 0.5), cfg.get("verification") in (True, "oui")
        s.importances = [x.get("importance", 0) for x in cfg["entrees"].values()]
        s.vus = None
        s._garder_config()

    def version_en_service(s, v):
        if isinstance(v, bool) or not isinstance(v, int) or not s.reseau or v not in s.toutes_versions():
            raise Refus("version inconnue")
        s.revenir(v)

    def toutes_versions(s):
        return sorted({0, s.version, *(s.versions() if s.dossier else [])})

    def a_relire_un_peu(s):
        """Les cas laissés dormir de justesse : seul moyen de découvrir un besoin raté."""
        vus, r = [], []
        for l in sorted((l for l in s.journal.derniers(500) if l["score"] is not None and 0.15 < l["score"] <= 0.5 and l["id"] not in s.retours), key=lambda l: -l["score"]):
            if all(abs(l["X"] - x).max() > 0.15 for x in vus):
                vus.append(l["X"])
                r.append(s._ligne(l))
            if len(r) == 3:
                break
        return r

    # ----- pour l'application et le tableau de bord -----
    def _ligne(s, l):
        return {"id": l["id"], "t": epoque(l["t"]), "etat": l["etat"], "score": None if l["score"] is None else round(l["score"], 3), "X": [round(float(x), 3) for x in l["X"]], "M": [int(m) for m in l["M"]]}

    def _repondu(s, r):
        """L'avis d'un LLM ne remplace pas le tien : la question reste posée."""
        return s.retours.get(r["reveil"], (None, None))[1] == "responsable"

    def resume(s):
        l = s.journal.derniers(1)
        return {"nom": s.nom, "besoin": s.c["besoin"], "decision": s.c["decision"], "essai": s.essai, "dernier": s._ligne(l[0]) if l else None, "reveils": len(s.reveils), "a_juger": sum(not s._repondu(r) for r in s.reveils), "question": s.question, "pause": s.c.get("pause", False),
                "scores": [None if l["score"] is None else round(l["score"], 2) for l in s.journal.derniers(60)], "en_attente": [{**r, "avis_llm": s.retours.get(r["reveil"], (None,))[0]} for r in reversed(s.reveils) if not s._repondu(r)][:5],
                "sources": sum("source" in x for x in s.c["entrees"].values()), "en_panne": [n for n, r in s.releves.items() if r.get("erreur")]}

    def progres(s):
        """Part de réveils utiles au début et maintenant, telle que tu l'as vécue : l'avis d'avant ta réponse, pas celui d'après."""
        J = [v for i, (v, _) in sorted(s.retours.items()) if i in s.journal.lignes and s.journal[i]["etat"] == "réveil"]
        return {"debut": sum(J[:8]) / 8, "recent": sum(J[-8:]) / 8} if len(J) >= 16 else None

    def detail(s, depuis=-1):
        oui, non = s._comptes()
        J = [(s.journal[i], v) for i, (v, _) in s.retours.items() if i in s.journal.lignes and s.journal[i]["score"] is not None]
        accord = sum((s._avis(l["X"], l["M"]) > 0.5) == v for l, v in J) / len(J) if s.reseau and J else None
        return {**s.resume(), "config": branchements.masquer(s.c), "progres": s.progres(), "historique": [s._ligne(l) for l in s.journal.derniers(HISTORIQUE, depuis)], "derniers": {n: [{"t": epoque(t), "v": v if isinstance(v, float) else v[:300]} for t, v in f[-5:]] for n, f in s.flux.items() if f},
                "liste": [{**r, "utile": s.retours[r["reveil"]][0] if s._repondu(r) else None, "avis_llm": s.retours[r["reveil"]][0] if r["reveil"] in s.retours and not s._repondu(r) else None} for r in reversed(s.reveils)], "a_relire": s.a_relire_un_peu() if s.reseau else [], "consignes": s.consignes[-20:], "pourquoi": s.pourquoi(s.journal.derniers(1)[0]) if s.journal.derniers(1) else [], "raisons": s.raisons(s.journal.derniers(1)[0]) if s.journal.derniers(1) else [], "mots_appris": s.mots_appris(), "vierge": s.vierge(),
                "nourries": {n: racine(s.c["entrees"], n) for n, x in s.c["entrees"].items() if x["type"] in RECUES}, "niveaux": s.mesures(),
                "releves": {n: {k: r.get(k) for k in ("dernier", "erreur")} for n, r in s.releves.items()},
                "duel": s.duel, "apprentissage": {"oui": oui, "non": non, "minimum": A_PARTIR_DE, "accord": accord, "version": s.version, "versions": s.toutes_versions(), "socle": s.socle is not None, "taille": s.essai_taille, "impact": s.impact, "impact_des": s.a_mesurer} if s.reseau else None}

    def mesures(s):
        """Pour chaque mesure de sens : le message qui explique son niveau (à défaut le dernier lu), à corriger au besoin."""
        r, t = {}, MAINTENANT()
        for n, x in s.c["entrees"].items():
            if x["type"] == "texte" and s.flux[n]:
                m = s.choisis.get(racine(s.c["entrees"], n))
                if m is None:
                    L = [v for u, v in s.flux[n] if t - u <= dt.timedelta(minutes=x.get("memoire_minutes", 60))]
                    m = max(reversed(L), key=lambda v: s._niveau(n, x, v), default=None)
                    if m is None or s._niveau(n, x, m) <= 0.5:
                        m = s.flux[n][-1][1]
                r[n] = {"texte": m[:1000], "niveau": round(s._niveau(n, x, m), 3)}
        return r

    def poids(s):
        if not s.reseau:
            return {"version": 0, "p": None}
        def js(p):
            n = sum(k[0] == "U" for k in p)
            return {"U": [p[f"U{i}"].tolist() for i in range(n)], "u": [p[f"u{i}"].tolist() for i in range(n)], "V": p["V"].tolist(), "v": float(p["v"])}
        L = [{"p": js(r.p), "p0": js(r.p0) if s.version else None} for r in getattr(s.reseau, "reseaux", [s.reseau])]
        return {"version": s.version, **L[0], "melange": L if len(L) > 1 else None, "signe": s.reseau.signe.tolist()}


def sens_disponible():
    return bool(importlib.util.find_spec("sentence_transformers"))


def lire_avant(v, valeurs):
    """Le modèle de langue lit les nouveaux messages avant la prise du verrou : un long mail ne fait pas attendre les autres veilles."""
    if v and isinstance(valeurs, dict) and any(x["type"] == "texte" for x in v.c["entrees"].values()):
        L = [z for m in valeurs.values() if isinstance(m, str) and len(m) <= 5000 for z in texte.morceaux(m)]
        if L:
            texte.precharger(L)


def essayer_mesures(d):
    """{entrees, texte} -> le niveau de chaque mesure pour ce message. Rien n'est gardé."""
    E, m = d.get("entrees"), d.get("texte")
    if not isinstance(E, dict) or not isinstance(m, str) or not 0 < len(m.strip()) <= 5000:
        raise Refus("attendu : entrees et texte (5000 caractères au plus)")
    c = verifier({"tache": "essai", "besoin": "essai", "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "entrees": {n: {**{k: v for k, v in x.items() if k != "source"}, "importance": 0.5} for n, x in E.items() if isinstance(x, dict) and x.get("type") in MESSAGES}})
    preparer({**c, "decision": "regle"})
    return {"niveaux": {n: round(lexique.niveau(m, x["mots"], None) if x["type"] == "mots" else texte.corrige(texte.niveau(m, x["cherche"], x.get("contraire", ())), m, x.get("corrections")), 3) for n, x in c["entrees"].items()}}


def preparer(cfg):
    """La partie lente, à faire hors du verrou : pré-entraînement du réseau, chargement du modèle de langue."""
    if cfg["decision"] == "reseau":
        veille.Reseau(cfg)                                  # remplit le cache
    phrases = [q for x in cfg["entrees"].values() if x["type"] == "texte" for k in ("cherche", "contraire") for q in x.get(k, [])]
    try:
        if phrases:
            texte.precharger(phrases + texte.BANALES)
    except Exception as e:
        raise Refus(f"le modèle de langue local ne se charge pas ({type(e).__name__}). Il se télécharge une fois, depuis huggingface.co")


class Veilles:
    """Partie « veilles » d'un service : à mélanger avec Service, qui fournit verrou, compteurs et réveil des tableaux de bord."""

    def _init_veilles(s):
        s.veilles, s.ferme, s.horloge, s.essai_en_cours, s.client, s.adresse = {}, False, None, False, "-", os.environ.get("AWAIKE_ADRESSE", "").rstrip("/")
        s.lectures, s.envois, s.purge, s.atelier = ThreadPoolExecutor(4), ThreadPoolExecutor(4), weakref.WeakKeyDictionary(), threading.Lock()
        s.secret, s.taille_en_cours = secrets.token_bytes(32), False
        if s.dossier:
            f = os.path.join(s.dossier, "secret")
            if not os.path.exists(f):
                os.makedirs(s.dossier, exist_ok=True)
                with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as g:
                    g.write(s.secret)
            with open(f, "rb") as g:
                s.secret = g.read()
        base = s.dossier and os.path.join(s.dossier, "veilles")
        for nom in sorted(os.listdir(base)) if base and os.path.isdir(base) else []:
            f = os.path.join(base, nom, "config.json")
            if os.path.exists(f):
                try:
                    with open(f, encoding="utf8") as g:
                        c = json.load(g)                # refermé avant de créer la veille, qui réécrit ce fichier : Windows le refuse s'il est ouvert
                    s.veilles[nom] = Veille(c, os.path.join(base, nom), saas=s.mode == "saas")
                except Exception as e:                      # une veille abîmée n'empêche pas les autres
                    print(f"veille « {nom} » non chargée : {e}", flush=True)
        if s.veilles:
            s._lancer_horloge()
        for v in s.veilles.values():
            if any(x["type"] == "texte" for x in v.c["entrees"].values()):
                threading.Thread(target=lambda c=v.c: s._prechauffer(c), daemon=True).start()
                break

    def _prechauffer(s, c):
        try:
            preparer(c)
        except Refus as e:
            print(e, file=sys.stderr)

    def _lancer_horloge(s):
        if not s.horloge:
            s.horloge = threading.Thread(target=s._battre, daemon=True)
            s.horloge.start()

    def _battre(s):
        garde = time.monotonic()
        while not s.ferme:
            time.sleep(2)
            with s.verrou:
                garder = time.monotonic() - garde >= 15
                garde = time.monotonic() if garder else garde
                s._tour_socle()
                for v in list(s.veilles.values()):
                    if s.ferme or v.essai:
                        continue
                    try:
                        s._battre_une(v)
                        s._essayer_tailles(v)
                        s._mesurer_impact(v)
                        if garder:
                            v.garder_donnees()
                        if MAINTENANT() - s.purge.get(v, EPOQUE) > dt.timedelta(hours=6):
                            s.purge[v] = MAINTENANT()
                            v.purger(MAINTENANT())
                    except Exception as e:                  # une veille en difficulté n'arrête pas les autres
                        print("veille", v.nom, ":", repr(e), file=sys.stderr)

    def _essayer_tailles(s, v):
        """Une vingtaine de secondes de calcul, dans un fil à part, une veille à la fois."""
        essai = None if s.taille_en_cours else v.taille_a_essayer()
        if not essai:
            return
        s.taille_en_cours = True

        def travail():
            try:
                L = [list(c) for c in TAILLES]
                E = veille.comparer_tailles(essai, L + [essai.couches] * (essai.couches not in L), souffler=lambda: time.sleep(0.02))
                with s.verrou:
                    if not s.ferme and s.veilles.get(v.nom) is v and v.c["entrees"].keys() == essai.c["entrees"].keys():
                        v.adopter_taille(essai, E)
                        s._bouge()
            except Exception as e:
                print("taille de", v.nom, ":", repr(e), file=sys.stderr)
            finally:
                s.taille_en_cours = False
        threading.Thread(target=travail, daemon=True).start()

    def _mesurer_impact(s, v):
        """Une dizaine d'apprentissages par changement, dans un fil à part, jamais en même temps qu'un essai de taille."""
        e = None if s.taille_en_cours else v.impact_a_mesurer()
        if not e:
            return
        s.taille_en_cours = True

        def travail():
            try:
                r = impact.mesurer(e, souffler=lambda: time.sleep(0.05))
                with s.verrou:
                    if not s.ferme and s.veilles.get(v.nom) is v:
                        v.impact, v.modifiee = {**r, "t": epoque(MAINTENANT())}, True
                        s._bouge()
            except Exception as x:
                print("impact de", v.nom, ":", repr(x), file=sys.stderr)
            finally:
                s.taille_en_cours = False
        threading.Thread(target=travail, daemon=True).start()

    def _battre_une(s, v):
        for n, x in v.c["entrees"].items():
            source = v.fonctions.get(n) or x.get("source")
            r = v.releves.setdefault(n, {}) if source else None
            if source and not v.c.get("pause") and not r.get("en_cours") and time.monotonic() >= r.get("prochain", 0):
                r.update(en_cours=True, prochain=time.monotonic() + 60 * (source[1] if isinstance(source, tuple) else source.get("toutes_les_minutes", 5)))
                s.lectures.submit(s._relever, v, n, source, x["type"])
        l = v.journal.derniers(1)
        if not l or (MAINTENANT() - l[0]["t"]).total_seconds() >= 60:
            s._suite(v, v.battre()[1])
            s._bouge()

    def _relever(s, v, n, source, genre):
        """Une source lue par Awaike. Les erreurs s'affichent dans le tableau de bord et n'arrêtent rien."""
        memoire, L, erreur = copy.deepcopy(v.memoires.get(n, {})), [], None
        try:
            if isinstance(source, tuple):
                x = source[0]()
                L = [branchements.convertir(z, genre) for z in (x if isinstance(x, list) else [] if x is None else [x])]
            else:
                L = branchements.relever(source, memoire, genre, s.mode == "saas")
            lire_avant(v, dict(enumerate(L)))
        except Exception as e:
            erreur = str(e)[:200] or type(e).__name__
        with s.verrou:
            r = v.releves.get(n)
            if s.veilles.get(v.nom) is not v or r is None or (v.fonctions.get(n) or v.c["entrees"][n].get("source")) != source:
                return                                      # supprimée ou modifiée entre-temps
            r.update(en_cours=False, dernier=round(time.time()), erreur=erreur)
            if erreur is None:
                v.memoires[n], v.modifiee = memoire, True
            for x in L:
                try:
                    s.compter("evenements")
                    s._suite(v, v.donner({n: x})[1])
                except Refus as e:
                    r["erreur"] = str(e)
            s._bouge()

    # ----- adresses publiques : réception de données et avis, protégées par une signature -----
    def signer(s, *quoi):
        return hmac.new(s.secret, ":".join(map(str, quoi)).encode(), hashlib.sha256).hexdigest()[:40]

    def adresse_entree(s, v):
        return f"{s.adresse}/entrees/{s.client}.{v.nom}.{s.signer('entree', v.nom)}"

    def vue(s, v, depuis=-1):
        return {**v.detail(depuis), "entree": s.adresse_entree(v), "signature": s.signer("webhook", v.nom)}

    def lien_avis(s, v, id):
        return f"{s.adresse}/avis/{s.client}.{v.nom}.{id}.{s.signer('avis', v.nom, id)}" if s.adresse else None

    def recevoir_entree(s, nom, brut, q):
        """Une notification d'un autre service. ?entree=tickets&chemin=issue.title choisit quoi en garder."""
        texte = brut.decode("utf8", "replace")
        try:
            d = json.loads(texte)
        except ValueError:
            d = texte
        entree, chemin = (q.get(k, [""])[0] for k in ("entree", "chemin"))
        if entree:
            try:
                lire_avant(s.veilles.get(nom), {entree: branchements.extraire(d, chemin)})
            except ValueError:                              # l'erreur est expliquée juste après
                pass
        with s.verrou:
            v = s.veilles.get(nom)
            if not v:
                raise Refus("veille inconnue")
            E = v.c["entrees"]
            try:
                if entree:
                    if entree not in E and not cibles(E, entree):
                        raise Refus(f"entrée inconnue « {entree} »")
                    valeurs = {entree: branchements.convertir(branchements.extraire(d, chemin), E[cibles(E, entree)[0]]["type"] if cibles(E, entree) else E[entree]["type"])}
                else:
                    d = d.get("valeurs", d) if isinstance(d, dict) else {}
                    valeurs = {n: branchements.convertir(x, E[(cibles(E, n) or [n])[0]]["type"]) for n, x in d.items() if n in E or cibles(E, n)}
            except ValueError as e:
                raise Refus(str(e))
            if not valeurs:
                raise Refus("aucune entrée reconnue : ajouter ?entree=NOM à l'adresse")
            s.compter("evenements")
            r = v.donner(valeurs)[1]
            s._suite(v, r)
            s._bouge()
            return {"ok": True, "reveil": r and r["reveil"]}

    def essayer_source(s, d):
        x = {"type": d.get("type"), "source": d.get("source"), "fraicheur_minutes": 525600}
        if x["type"] not in ("metrique", "mots", "texte"):
            raise Refus("« type » doit être metrique, mots ou texte")
        v = s.veilles.get(d["veille"]) if isinstance(d.get("veille"), str) else None
        x = branchements.demasquer({"entrees": {"essai": x}}, v and v.c)["entrees"]["essai"]
        branchements.verifier_source("essai", x, s.mode == "saas")
        try:
            return {"valeurs": branchements.relever(x["source"], {}, x["type"], s.mode == "saas", essai=True)}
        except Exception as e:
            raise Refus(str(e)[:200] or type(e).__name__)

    def essayer_sortie(s, d):
        v = s.veilles.get(d["veille"]) if isinstance(d.get("veille"), str) else None
        d = {"sortie": branchements.demasquer({"entrees": {}, "sorties": [d.get("sortie")]}, v and v.c)["sorties"][0]}
        branchements.verifier_sorties([d["sortie"]], s.mode == "saas")
        if d["sortie"]["type"] == "claude":
            raise Refus("cette sortie fait un appel payant : elle n'est pas essayée d'ici")
        try:
            branchements.envoyer(d["sortie"], {"tache": "essai", "besoin": "ceci est un essai, tout fonctionne.", "reveil": -1, "score": None, "indices": {}, "derniers": {}}, s.mode == "saas", b"essai")
        except Exception as e:
            raise Refus(str(e)[:200] or type(e).__name__)
        return {"ok": True}

    def passe(s, nom, d):
        """Rejoue un fichier du passé : combien de réveils, et lesquels ? Personne n'est prévenu.
        Avec « garder », une veille neuve démarre avec ce passé : ses habitudes sont connues et ses réveils peuvent être jugés tout de suite."""
        with s.verrou:
            v = s.veilles.get(nom)
            if not v:
                raise Refus("veille inconnue")
            c, garder = copy.deepcopy(v.c), d.get("garder") is True
            if garder and not v.vierge():
                raise Refus("cette veille a déjà reçu des données : son passé ne peut plus être remplacé, seulement essayé")
            poids, mots = v.reseau and {k: x.copy() for k, x in v.reseau.p.items()}, copy.deepcopy(v.lexiques)
        L, ignorees = lire_passe(d.get("texte"), c)
        if L[-1][0] > MAINTENANT() + dt.timedelta(minutes=5):
            raise Refus("ce fichier contient des dates futures")
        with s.verrou:
            s.compter("evenements", len(L))
        for x in c["entrees"].values():
            x.pop("source", None)
        c.pop("sorties", None)
        c["pause"] = False
        w = Veille(c, essai=True)
        if poids:
            if [x.shape for x in poids.values()] != [x.shape for x in w.reseau.p.values()]:
                w.reseau.tailler([poids[f"U{i}"].shape[1] for i in range(sum(k[0] == "U" for k in poids))])
            w.reseau.p, w.lexiques = poids, mots
        n = 0
        for t, valeurs in L:
            r = w.donner(valeurs, t)[1]
            if r:
                n += 1
                r["envoi"] = "passé"
        if garder:
            with s.verrou:
                if s.veilles.get(nom) is not v or not v.vierge():
                    raise Refus("cette veille vient de changer : recommencer")
                v.flux, v.journal, v.reveils, v.dernier, v.quand = w.flux, w.journal, w.reveils, w.dernier, w.quand
                v.recu.extend(L)
                v.purger(MAINTENANT())
                v._refaire_archive()
                for r in v.reveils:
                    v._ecrire("reveil", v.journal[r["reveil"]], dossier=r)
                v.modifiee = True
                v.garder_donnees()
                s._bouge()
        jours = max((L[-1][0] - L[0][0]).total_seconds() / 86400, 1 / 24)
        return {"lignes": len(L), "ignorees": ignorees, "depuis": epoque(L[0][0]), "jusque": epoque(L[-1][0]), "reveils": n, "par_semaine": round(7 * n / max(jours, 7), 1), "exemples": [{k: r[k] for k in ("t", "score", "raisons")} for r in w.reveils[-5:][::-1]], "garde": garder}

    def poser(s, cfg, au_reveil=None, creation=None):
        """Crée la veille, ou met à jour celle du même nom. Le pré-entraînement (une à deux secondes) se fait hors du verrou."""
        ancienne = s.veilles.get(cfg.get("tache")) if isinstance(cfg, dict) and isinstance(cfg.get("tache"), str) else None
        cfg = verifier(branchements.demasquer(cfg, ancienne and ancienne.c), s.mode == "saas")
        nom = cfg["tache"]
        with s.verrou:
            if nom in s.veilles:
                s.veilles[nom].remplacer(cfg)
                s.veilles[nom].au_reveil = au_reveil or s.veilles[nom].au_reveil
                s._bouge()
                return s.veilles[nom], False
            if len(s.veilles) >= VEILLES_MAX:
                raise Refus(f"{VEILLES_MAX} veilles au plus")
        preparer(cfg)
        with s.verrou:
            if nom in s.veilles:
                raise Refus("cette veille vient d'être créée")
            v = s.veilles[nom] = Veille(cfg, s.dossier and os.path.join(s.dossier, "veilles", nom), saas=s.mode == "saas")
            v.au_reveil = au_reveil
            v.garder_creation(creation)
            s._lancer_horloge()
            s._bouge()
        s.rafraichir_socle([nom])
        return v, True

    def _suite(s, v, r):
        """Prévient qui il faut, sans bloquer le service."""
        if not r or v.essai:
            return
        s.compter("reveils")
        L = sorted(sorties_de(v.c), key=lambda x: x["type"] != "claude")       # Claude d'abord : sa réponse accompagne les autres messages
        if v.au_reveil or L:
            s.envois.submit(s._prevenir, v, r, L)

    def _prevenir(s, v, r, L):
        envois, lien = [], s.lien_avis(v, r["reveil"])
        for x in ([{"type": "code"}] if v.au_reveil else []) + L:
            etat = None
            for attente in (0,) if x["type"] in ("code", "claude") else (0, 3, 15):
                time.sleep(attente)
                try:
                    if x["type"] == "code":
                        v.au_reveil(r)
                    elif x["type"] == "claude":
                        jour = time.strftime("%Y-%m-%d", time.gmtime())
                        with s.verrou:                      # compté et écrit avant l'appel : un redémarrage ne remet pas la limite à zéro
                            if v.appels.get(jour, 0) >= x.get("max_par_jour", 20):
                                raise ValueError("limite du jour atteinte, Claude n'a pas été appelé")
                            v.appels, v.modifiee = {jour: v.appels.get(jour, 0) + 1}, True
                            v.garder_donnees()
                        r["reponse"], utile = branchements.lire_avis(branchements.demander_a_claude(x, r))
                        if utile is not None:
                            with s.verrou:
                                if s.veilles.get(v.nom) is v and r["reveil"] in v.journal.lignes:
                                    v.juger(r["reveil"], utile, "llm")      # compte moitié moins que toi, et s'efface devant ta réponse
                    else:
                        branchements.envoyer(x, r, s.mode == "saas", s.signer("webhook", v.nom).encode(), lien)
                    etat = "transmis"
                    break
                except Exception as e:
                    etat = f"échec : {str(e)[:150] or type(e).__name__}"
            envois.append({"type": x["type"], "etat": etat})
        rates = [e for e in envois if e["etat"] != "transmis"]
        with s.verrou:
            suite = {"envois": envois, "envoi": f"{rates[0]['type']}, {rates[0]['etat']}" if rates else "transmis", **({"reponse": r["reponse"]} if r.get("reponse") else {})}
            r.update(suite)
            if v.dossier and s.veilles.get(v.nom) is v:
                with open(v._f("journal.jsonl"), "a", encoding="utf8") as g:
                    g.write(json.dumps({"genre": "suite", "id": r["reveil"], "suite": suite}, ensure_ascii=False) + "\n")
            s._bouge()

    def _traiter_veilles(s, methode, chemin, d, q, entier):
        if (methode, chemin) == ("GET", "/veilles"):
            return 200, {"veilles": [v.resume() for v in s.veilles.values()]}
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)(?:/(donnees|reveils|retours|reglages|consignes|apprendre|version|reseau|rejouer|oubli|mesures|question))?", chemin)
        if not m:
            return 404, {"erreur": "adresse inconnue, voir docs/API.md"}
        v, quoi = s.veilles.get(m[1]), (methode, m[2])
        if not v:
            return 404, {"erreur": "veille inconnue"}
        if quoi == ("GET", None):
            return 200, s.vue(v)
        if quoi == ("GET", "reseau"):
            return 200, v.poids()
        if quoi == ("GET", "reveils"):
            n = entier(q, "apres") if "apres" in q else -1
            return 200, {"reveils": [r for r in v.reveils if r["reveil"] > n]}
        if quoi == ("DELETE", None):
            s.retenir(v, "supprimée")
            del s.veilles[v.nom]
            if v.dossier:                                   # les données sont mises de côté, pas effacées
                cible = os.path.join(s.dossier, "veilles_supprimees")
                os.makedirs(cible, exist_ok=True)
                shutil.move(v.dossier, os.path.join(cible, f"{v.nom}-{time.time_ns()}"))
            return 200, {"ok": True}
        if quoi == ("POST", "donnees"):
            if v.essai:
                raise Refus("la démonstration fournit ses propres données")
            s.compter("evenements")
            e, r = v.donner(d.get("valeurs"))
            s._suite(v, r)
            return 200, {"evaluation": e, "reveil": r and {k: x for k, x in r.items() if k != "envoi"}}
        if quoi == ("POST", "retours"):
            return 200, {"ok": True, "appris": v.juger(d.get("id"), d.get("utile"), d.get("auteur", "responsable"))}
        if quoi == ("POST", "question"):
            v.passer(d.get("passer"))
            return 200, {"ok": True}
        if quoi == ("POST", "oubli"):
            q = d.get("quand")
            if q is not None and (isinstance(q, bool) or not isinstance(q, (int, float)) or not 0 <= q < 1e11):
                raise Refus("« quand » doit être un instant en secondes (epoch)")
            e, appris = v.oubli(MAINTENANT() if q is None else EPOQUE + dt.timedelta(seconds=q))
            return 200, {"evaluation": e, "appris": appris}
        if quoi == ("POST", "reglages"):
            v.ajuster(d)
            return 200, {"ok": True}
        if quoi == ("POST", "mesures"):
            return 200, {"ok": True, "niveau": round(v.corriger_mesure(d), 3)}
        if quoi == ("POST", "rejouer"):
            return 200, v.rejouer(d)
        if quoi == ("POST", "consignes"):
            v.conseiller(d)
            return 200, {"ok": True, "version": v.version}
        if quoi == ("POST", "apprendre"):
            return 200, {"appris": bool(v.apprendre()), "version": v.version}
        if quoi == ("POST", "version"):
            v.version_en_service(d.get("version"))
            return 200, {"version": v.version}
        return 404, {"erreur": "adresse inconnue, voir docs/API.md"}

    # ----- démonstration -----
    def demonstration(s, pas=0.025, semaines=3):
        """Trois semaines fictives en une minute : serveur, latence et tickets ; les réponses « utile / inutile » sont simulées."""
        with s.verrou:
            if s.essai_en_cours:
                raise Refus("une démonstration est déjà en cours")
            if "demonstration" in s.veilles and not s.veilles["demonstration"].essai:
                raise Refus("une veille s'appelle déjà « demonstration »")
            s.essai_en_cours = True
        threading.Thread(target=s._demonstration, args=(pas, semaines), daemon=True).start()

    def _demonstration(s, pas, semaines):
        try:
            v = Veille(DEMO, essai=True)
            v.reseau = veille.Melange(v.c, DEMO_COUCHES)
            with s.verrou:
                s.veilles["demonstration"] = v
                s._bouge()
            T, ping, lat, tk, y, vrais = simulation.flux(np.random.default_rng(), semaines)
            duel = Duel(v, y, vrais)
            for i, t in enumerate(T):
                time.sleep(pas)
                with s.verrou:
                    if s.veilles.get("demonstration") is not v or s.ferme:
                        return
                    for x in tk[i][:-1]:
                        v.recevoir(t, "tickets", x)
                    l, r = v.donner({"ping": float(ping[i]), "latence": round(float(lat[i])), **({"tickets": tk[i][-1]} if tk[i] else {})}, t)
                    duel.suivre(i, t, r)
                    if r:
                        r["envoi"] = "simulé"
                        v.juger(l["id"], bool(y[i]))
                    elif i % 144 == 143:                    # une relecture par jour
                        for x in v.a_relire_un_peu()[:1]:
                            if x["id"] < len(y):
                                v.juger(x["id"], bool(y[x["id"]]))
                    s._bouge()
        finally:
            s.essai_en_cours = False


class Duel:
    """Démonstration : les mêmes données et les mêmes réponses pour tous ; que ferait chaque réseau seul, et que fait leur mélange ?"""

    def __init__(s, v, y, vrais):
        s.v, s.y, s.vrais, s.dernier = v, y, vrais, [None] * len(DEMO_COUCHES)
        s.lignes = [{"couches": c, "avis": None, "vus": set(), "inutiles": 0} for c in [*DEMO_COUCHES, None]]      # None : le mélange, seul à réveiller

    def suivre(s, i, t, reveil):
        l, repos = s.v.journal.derniers(1)[0], dt.timedelta(minutes=s.v.c["repos_minutes"])
        avis = s.v.reseau.avis(l["X"], l["M"], s.v.importances, s.v.sensibilite) if l["score"] is not None else [None] * len(s.dernier)
        for k, a in enumerate(avis):
            s.lignes[k]["avis"] = a
            if a is not None and a > 0.5 and (s.dernier[k] is None or t - s.dernier[k] >= repos):
                s.dernier[k] = t
                s._compter(s.lignes[k], i)
        s.lignes[-1]["avis"] = l["score"]
        if reveil:
            s._compter(s.lignes[-1], i)
        s.v.duel = {"incidents": sum(a <= i for a, _ in s.vrais), "reseaux": [{**x, "vus": len(x["vus"]), "avis": x["avis"] if x["avis"] is None else round(float(x["avis"]), 3)} for x in s.lignes]}

    def _compter(s, ligne, i):
        if s.y[i]:
            ligne["vus"].update(k for k, (a, b) in enumerate(s.vrais) if a <= i < b)
        else:
            ligne["inutiles"] += 1


DEMO_COUCHES = [[16], [8, 8], [16, 16, 16]]                     # neurones par couche de chaque réseau du mélange ; mesuré dans docs/RECHERCHE.md
DEMO = {"tache": "demonstration", "fuseau": "UTC", "besoin": "Préviens-moi si un incident technique se prépare.", "minimum_informations": 2, "decision": "reseau", "sensibilite": 0.6, "reveil": "application", "repos_minutes": 180, "entrees": {
    "ping": {"type": "metrique", "normal": 1, "alerte": 0, "importance": 0.8, "fraicheur_minutes": 30}, "latence": {"type": "metrique", "normal": 100, "alerte": 700, "importance": 0.7, "fraicheur_minutes": 30},
    "tickets": {"type": "mots", "mots": ["lent", "impossible", "ne répond", "erreur", "fige", "rame", "plus moyen", "n'arrive plus", "minute à charger"], "importance": 0.8, "memoire_minutes": 90},
    "nuit": {"type": "heure", "plage": "20:00-07:00", "importance": 0.2}, "maintenance": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}}
