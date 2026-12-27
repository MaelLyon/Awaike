"""Le cœur d'Awaike : des veilles vivantes. Une veille décrit un besoin et des sources ; elle reçoit des données, décide seule
s'il faut réveiller un LLM, une application ou un workflow, puis apprend des réponses « utile » ou « inutile ».
Le réseau, les règles et la validation viennent de poc_taches/veille.py."""
import copy, csv, datetime as dt, hashlib, hmac, importlib.util, json, math, os, re, secrets, shutil, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import assistant, branchements, lexique, simulation, veille
from moteur import Refus

ENTREES_MAX, VEILLES_MAX, HISTORIQUE, REVEILS = 12, 50, 300, 50
A_PARTIR_DE = 10                        # apprentissage automatique : dès 10 réponses, puis toutes les Veille.tous_les
PASSE_MAX = 10000                       # lignes d'un fichier du passé
OUBLI = 60                              # minutes autour du moment indiqué pour un réveil manqué
MESURES = ("valeur", "variation", "inhabituel", "prevision")
GARDE = {"metrique": 5000, "texte": 200, "mots": 1000}
MAINTENANT = lambda: dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)      # heures internes en UTC


EPOQUE = dt.datetime(1970, 1, 1)


def epoque(t):
    return round(t.replace(tzinfo=dt.timezone.utc).timestamp(), 2)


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
    for n, x in E.items():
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
    E = {n: x for n, x in cfg["entrees"].items() if x["type"] in ("metrique", "mots", "texte")}
    noms = {slug(n): n for n in E}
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


class Veille(veille.Tache):
    tous_les = 5
    apprend_mots = saisons = True                           # débrayables, pour mesurer ce que chacun apporte (recherche/banc.py)
    def __init__(s, cfg, dossier=None, essai=False, saas=False):
        s.essai, s.saas, s.reveils, s.nouveau, s.au_reveil = essai, saas, [], None, None
        s.vus = None
        s.lexiques, s.textes = {}, {}                       # mots appris ; messages présents lors des cas jugés
        s.releves, s.memoires, s.fonctions, s.appels, s.modifiee = {}, {}, {}, {}, False      # état des sources ; appels payants du jour
        super().__init__(verifier(cfg, saas), dossier, dict.fromkeys(("agent_llm", "workflow_n8n", "application", "webhook"), s._noter))
        s.journal = Journal()
        if dossier:
            s._relire()
            s._relire_donnees()
            s._garder_config()

    nom = property(lambda s: s.c["tache"])

    # ----- disque -----
    def _f(s, nom):
        return os.path.join(s.dossier, nom)

    def _garder_config(s):
        if s.dossier:
            with open(os.open(s._f("config.json.tmp"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f:      # elle peut contenir des mots de passe
                json.dump(s.c, f, ensure_ascii=False, indent=1)
            os.replace(s._f("config.json.tmp"), s._f("config.json"))

    def garder_donnees(s):
        """Les dernières données reçues et la mémoire des sources : une mise à jour du service ne remet pas la veille à zéro."""
        if s.dossier and s.modifiee:
            s.modifiee = False
            with open(s._f("donnees.json.tmp"), "w", encoding="utf8") as f:
                json.dump({"flux": {n: [[epoque(t), v] for t, v in L] for n, L in s.flux.items()}, "memoires": s.memoires, "appels": s.appels}, f, ensure_ascii=False)
            os.replace(s._f("donnees.json.tmp"), s._f("donnees.json"))

    def _relire_donnees(s):
        if os.path.exists(s._f("donnees.json")):
            with open(s._f("donnees.json"), encoding="utf8") as f:
                d = json.load(f)
            for n, L in d["flux"].items():
                if n in s.flux:
                    s.flux[n] = [(dt.datetime.fromtimestamp(t, dt.timezone.utc).replace(tzinfo=None), v) for t, v in L]
            s.memoires, s.appels = d["memoires"], d["appels"]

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
                if d["genre"] == "reveil":
                    s.dernier = e["t"]
                    s.reveils.append({**d["dossier"], "envoi": d.get("envoi")})
                else:
                    s.retours[d["id"]] = (d["utile"], d["auteur"])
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
        return lexique.niveau(texte, x["mots"], s.lexiques.get(n))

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
        for n, v in valeurs.items():
            genre = s.c["entrees"].get(n, {}).get("type")
            if genre is None:
                raise Refus(f"entrée inconnue « {n} » ; connues : {', '.join(s.noms)}")
            if genre in ("heure", "manuel"):
                raise Refus(f"« {n} » ne reçoit pas de données ({genre})" + (" : utiliser /reglages" if genre == "manuel" else ""))
            if genre == "metrique" and not (isinstance(v, (int, float)) and math.isfinite(v)):
                raise Refus(f"« {n} » attend un nombre")
            if genre != "metrique" and not (isinstance(v, str) and v.strip() and len(v) <= 5000):
                raise Refus(f"« {n} » attend un texte de 5000 caractères au plus")
        t = t or MAINTENANT()
        for n, v in valeurs.items():
            s.recevoir(t, n, float(v) if s.c["entrees"][n]["type"] == "metrique" else v)
            f = s.flux[n]
            if len(f) > 8000 and s.c["entrees"][n].get("mesure") == "inhabituel":      # quatre semaines d'habitudes : au-delà de deux jours, une valeur toutes les dix minutes suffit
                recent = t - dt.timedelta(days=2)
                anciens = {int((u - EPOQUE).total_seconds() // 600): (u, z) for u, z in f if u < recent}
                f[:] = [*anciens.values(), *(e for e in f if e[0] >= recent)]
            del f[:-(10000 if s.c["entrees"][n].get("mesure") == "inhabituel" else GARDE[s.c["entrees"][n]["type"]])]
        s.modifiee = True
        return s.battre(t)

    def battre(s, t=None):
        """Réévalue maintenant : une absence de nouvelles, une durée ou une heure peuvent suffire à changer l'avis."""
        s.nouveau, t = None, t or MAINTENANT()
        if s.c.get("pause"):
            X, M = s.lire(t)
            l = dict(id=len(s.journal), t=t, X=X, M=M, etat="en pause", score=s._avis(X, M) if s.reseau else None)
            s.journal.append(l)
            return s._ligne(l), None
        l = s.evaluer(t)
        if s.nouveau:
            r = {**s.nouveau, "quand": l["t"].replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo(s.c.get("fuseau", "Europe/Paris"))).isoformat(timespec="seconds"), "t": epoque(l["t"]), "score": l["score"] and round(l["score"], 3), "pourquoi": s.pourquoi(l), "raisons": s.raisons(l), "envoi": None}
            s.reveils.append(r)
            del s.reveils[:-REVEILS]
            s.journal.precieuses.add(l["id"])
            s._ecrire("reveil", l, dossier=r)
            return s._ligne(l), r
        return s._ligne(l), None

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
        return [s._raconter(n, l["t"]) for n in P[:3]]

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
            v = max(reversed(L), key=lambda z: s._mots(n, x, z)) if x["type"] == "mots" else L[-1]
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
        s.retour(id, utile, auteur)
        s.journal.precieuses.add(id)
        s.textes.setdefault(id, s._messages(s.journal[id]["t"]))
        s._ecrire("retour", s.journal[id], utile=utile, auteur=auteur, textes=s.textes[id])
        oui, non = s._comptes()
        return s.apprendre() if s.reseau and min(oui, non) >= 2 and oui + non >= A_PARTIR_DE and (oui + non) % s.tous_les == 0 else False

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
            if x["type"] == "mots":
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
        exemples = lambda n, sauf=None: [(z, s.retours[i][0], 1 / len(T[n]) if s.retours[i][0] else 1.0) for i, T in s.textes.items() if i in s.retours and n in T and plis[i] != sauf for z in T[n]]
        lexiques = {}
        for j, (n, x) in enumerate(s.c["entrees"].items()):
            if x["type"] != "mots":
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
            if s.dossier:
                with open(s._f(f"lexique_{s.version:03d}.json"), "w", encoding="utf8") as f:
                    json.dump(lexiques, f, ensure_ascii=False)
        return fait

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
        forme = lambda c: ([(n, x["type"], x.get("effet", "hausse")) for n, x in c["entrees"].items()], c["decision"], c.get("couches", "auto"))
        if forme(cfg) != forme(s.c):
            raise Refus("les entrées, leur effet ou le type de décision ont changé : supprimer cette veille, ou créer la nouvelle sous un autre nom")
        for n, x in cfg["entrees"].items():
            if x.get("source") != s.c["entrees"][n].get("source"):
                s.releves.pop(n, None)
                s.memoires.pop(n, None)
        s.c, s.sensibilite, s.verif = cfg, cfg.get("sensibilite", 0.5), cfg.get("verification") in (True, "oui")
        s.importances = [x.get("importance", 0) for x in cfg["entrees"].values()]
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

    def resume(s):
        l = s.journal.derniers(1)
        return {"nom": s.nom, "besoin": s.c["besoin"], "decision": s.c["decision"], "essai": s.essai, "dernier": s._ligne(l[0]) if l else None, "reveils": len(s.reveils), "a_juger": sum(r["reveil"] not in s.retours for r in s.reveils), "pause": s.c.get("pause", False),
                "scores": [None if l["score"] is None else round(l["score"], 2) for l in s.journal.derniers(60)], "en_attente": [r for r in reversed(s.reveils) if r["reveil"] not in s.retours][:5],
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
                "liste": [{**r, "utile": s.retours.get(r["reveil"], (None,))[0]} for r in reversed(s.reveils)], "a_relire": s.a_relire_un_peu() if s.reseau else [], "consignes": s.consignes[-20:], "pourquoi": s.pourquoi(s.journal.derniers(1)[0]) if s.journal.derniers(1) else [], "raisons": s.raisons(s.journal.derniers(1)[0]) if s.journal.derniers(1) else [], "mots_appris": s.mots_appris(), "vierge": s.vierge(),
                "releves": {n: {k: r.get(k) for k in ("dernier", "erreur")} for n, r in s.releves.items()},
                "apprentissage": {"oui": oui, "non": non, "minimum": A_PARTIR_DE, "accord": accord, "version": s.version, "versions": s.toutes_versions()} if s.reseau else None}

    def poids(s):
        if not s.reseau:
            return {"version": 0, "p": None}
        js = lambda p: {"U": [p[f"U{i}"].tolist() for i in range(len(s.reseau.couches))], "u": [p[f"u{i}"].tolist() for i in range(len(s.reseau.couches))], "V": p["V"].tolist(), "v": float(p["v"])}
        return {"version": s.version, "p": js(s.reseau.p), "p0": js(s.reseau.p0) if s.version else None, "signe": s.reseau.signe.tolist()}


class Veilles:
    """Partie « veilles » d'un service : à mélanger avec Service, qui fournit verrou, compteurs et réveil des tableaux de bord."""

    def _init_veilles(s):
        s.veilles, s.ferme, s.horloge, s.essai_en_cours, s.client, s.adresse = {}, False, None, False, "-", os.environ.get("AWAIKE_ADRESSE", "").rstrip("/")
        s.lectures, s.envois = ThreadPoolExecutor(4), ThreadPoolExecutor(4)
        s.secret = secrets.token_bytes(32)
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
                        s.veilles[nom] = Veille(json.load(g), os.path.join(base, nom), saas=s.mode == "saas")
                except Exception as e:                      # une veille abîmée n'empêche pas les autres
                    print(f"veille « {nom} » non chargée : {e}", flush=True)
        if s.veilles:
            s._lancer_horloge()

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
                for v in list(s.veilles.values()):
                    if s.ferme or v.essai:
                        continue
                    try:
                        s._battre_une(v)
                        if garder:
                            v.garder_donnees()
                    except Exception as e:                  # une veille en difficulté n'arrête pas les autres
                        print("veille", v.nom, ":", repr(e), file=sys.stderr)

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
        with s.verrou:
            v = s.veilles.get(nom)
            if not v:
                raise Refus("veille inconnue")
            E = v.c["entrees"]
            try:
                if entree:
                    if entree not in E:
                        raise Refus(f"entrée inconnue « {entree} »")
                    valeurs = {entree: branchements.convertir(branchements.extraire(d, chemin), E[entree]["type"])}
                else:
                    d = d.get("valeurs", d) if isinstance(d, dict) else {}
                    valeurs = {n: branchements.convertir(x, E[n]["type"]) for n, x in d.items() if n in E}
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
                v.flux, v.journal, v.reveils, v.dernier = w.flux, w.journal, w.reveils, w.dernier
                for r in v.reveils:
                    v._ecrire("reveil", v.journal[r["reveil"]], dossier=r)
                v.modifiee = True
                v.garder_donnees()
                s._bouge()
        jours = max((L[-1][0] - L[0][0]).total_seconds() / 86400, 1 / 24)
        return {"lignes": len(L), "ignorees": ignorees, "depuis": epoque(L[0][0]), "jusque": epoque(L[-1][0]), "reveils": n, "par_semaine": round(7 * n / max(jours, 7), 1), "exemples": [{k: r[k] for k in ("t", "score", "raisons")} for r in w.reveils[-5:][::-1]], "garde": garder}

    def poser(s, cfg, au_reveil=None):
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
        if cfg["decision"] == "reseau":
            veille.Reseau(cfg)                              # remplit le cache
        with s.verrou:
            if nom in s.veilles:
                raise Refus("cette veille vient d'être créée")
            v = s.veilles[nom] = Veille(cfg, s.dossier and os.path.join(s.dossier, "veilles", nom), saas=s.mode == "saas")
            v.au_reveil = au_reveil
            s._lancer_horloge()
            s._bouge()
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
                        r["reponse"] = branchements.demander_a_claude(x, r)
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
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)(?:/(donnees|reveils|retours|reglages|consignes|apprendre|version|reseau|rejouer|oubli))?", chemin)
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
        if quoi == ("POST", "oubli"):
            q = d.get("quand")
            if q is not None and (isinstance(q, bool) or not isinstance(q, (int, float)) or not 0 <= q < 1e11):
                raise Refus("« quand » doit être un instant en secondes (epoch)")
            e, appris = v.oubli(MAINTENANT() if q is None else EPOQUE + dt.timedelta(seconds=q))
            return 200, {"evaluation": e, "appris": appris}
        if quoi == ("POST", "reglages"):
            v.ajuster(d)
            return 200, {"ok": True}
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
            veille.Reseau(DEMO)
            v = Veille(DEMO, essai=True)
            with s.verrou:
                s.veilles["demonstration"] = v
                s._bouge()
            T, ping, lat, tk, y, _ = simulation.flux(np.random.default_rng(), semaines)
            for i, t in enumerate(T):
                time.sleep(pas)
                with s.verrou:
                    if s.veilles.get("demonstration") is not v or s.ferme:
                        return
                    for x in tk[i][:-1]:
                        v.recevoir(t, "tickets", x)
                    l, r = v.donner({"ping": float(ping[i]), "latence": round(float(lat[i])), **({"tickets": tk[i][-1]} if tk[i] else {})}, t)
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


DEMO = {"tache": "demonstration", "fuseau": "UTC", "besoin": "Préviens-moi si un incident technique se prépare.", "minimum_informations": 2, "decision": "reseau", "sensibilite": 0.6, "reveil": "application", "repos_minutes": 180, "entrees": {
    "ping": {"type": "metrique", "normal": 1, "alerte": 0, "importance": 0.8, "fraicheur_minutes": 30}, "latence": {"type": "metrique", "normal": 100, "alerte": 700, "importance": 0.7, "fraicheur_minutes": 30},
    "tickets": {"type": "mots", "mots": ["lent", "impossible", "ne répond", "erreur", "fige", "rame", "plus moyen", "n'arrive plus", "minute à charger"], "importance": 0.8, "memoire_minutes": 90},
    "nuit": {"type": "heure", "plage": "20:00-07:00", "importance": 0.2}, "maintenance": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}}
