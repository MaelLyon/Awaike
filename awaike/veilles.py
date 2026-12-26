"""Le cœur d'Awaike : des veilles vivantes. Une veille décrit un besoin et des sources ; elle reçoit des données, décide seule
s'il faut réveiller un LLM, une application ou un workflow, puis apprend des réponses « utile » ou « inutile ».
Le réseau, les règles et la validation viennent de poc_taches/veille.py."""
import copy, datetime as dt, http.client, importlib.util, ipaddress, json, math, os, re, shutil, socket, ssl, threading, time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import numpy as np
import simulation, veille
from moteur import Refus

ENTREES_MAX, VEILLES_MAX, HISTORIQUE, REVEILS = 12, 50, 300, 50
A_PARTIR_DE, TOUS_LES = 10, 5          # apprentissage automatique : dès 10 réponses, puis toutes les 5
GARDE = {"metrique": 5000, "texte": 200, "mots": 1000}
MAINTENANT = lambda: dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)      # heures internes en UTC


def epoque(t):
    return round(t.replace(tzinfo=dt.timezone.utc).timestamp(), 2)


def verifier(cfg):
    """Configuration venue d'un client ou d'un LLM : tout ce qui est douteux est refusé avec une explication."""
    try:
        cfg = json.loads(json.dumps(cfg, allow_nan=False))
        veille.valider(cfg)
        E = cfg["entrees"]
        ZoneInfo(cfg.get("fuseau", "Europe/Paris"))
        durees = [cfg.get("repos_minutes", 60)] + [x.get(k, 60) for x in E.values() for k in ("memoire_minutes", "fraicheur_minutes")]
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
    return cfg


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
    def __init__(s, cfg, dossier=None, essai=False):
        s.essai, s.reveils, s.nouveau, s.au_reveil = essai, [], None, None
        super().__init__(verifier(cfg), dossier, dict.fromkeys(("agent_llm", "workflow_n8n", "application", "webhook"), s._noter))
        s.journal = Journal()
        if dossier:
            s._relire()
            s._garder_config()

    nom = property(lambda s: s.c["tache"])

    # ----- disque -----
    def _f(s, nom):
        return os.path.join(s.dossier, nom)

    def _garder_config(s):
        if s.dossier:
            with open(s._f("config.json.tmp"), "w", encoding="utf8") as f:
                json.dump(s.c, f, ensure_ascii=False, indent=1)
            os.replace(s._f("config.json.tmp"), s._f("config.json"))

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
            del s.flux[n][:-GARDE[s.c["entrees"][n]["type"]]]
        return s.battre(t)

    def battre(s, t=None):
        """Réévalue maintenant : une absence de nouvelles, une durée ou une heure peuvent suffire à changer l'avis."""
        s.nouveau = None
        l = s.evaluer(t or MAINTENANT())
        if s.nouveau:
            r = {**s.nouveau, "quand": l["t"].replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo(s.c.get("fuseau", "Europe/Paris"))).isoformat(timespec="seconds"), "t": epoque(l["t"]), "score": l["score"] and round(l["score"], 3), "envoi": None}
            s.reveils.append(r)
            del s.reveils[:-REVEILS]
            s.journal.precieuses.add(l["id"])
            s._ecrire("reveil", l, dossier=r)
            return s._ligne(l), r
        return s._ligne(l), None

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
        s._ecrire("retour", s.journal[id], utile=utile, auteur=auteur)
        oui, non = s._comptes()
        return s.apprendre() if s.reseau and min(oui, non) >= 2 and oui + non >= A_PARTIR_DE and (oui + non) % TOUS_LES == 0 else False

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
        inconnus = set(d) - {"sensibilite", "importances", "valeurs"}
        if inconnus or not all(isinstance(d.get(k) or {}, dict) and set(d.get(k) or {}) <= set(s.noms) for k in ("importances", "valeurs")):
            raise Refus("réglages acceptés : sensibilite, importances et valeurs, avec les entrées de cette veille")
        c = copy.deepcopy(s.c)
        if d.get("sensibilite") is not None:
            c["sensibilite"] = d["sensibilite"]
        for cle, k in (("importance", "importances"), ("valeur", "valeurs")):
            for n, x in (d.get(k) or {}).items():
                c["entrees"][n][cle] = x
        s.remplacer(c)

    def remplacer(s, cfg):
        """Nouvelle configuration. L'apprentissage n'est gardé que si les entrées restent les mêmes."""
        cfg = verifier(cfg)
        forme = lambda c: ([(n, x["type"], x.get("effet", "hausse")) for n, x in c["entrees"].items()], c["decision"], c.get("couches", "auto"))
        if forme(cfg) != forme(s.c):
            raise Refus("les entrées, leur effet ou le type de décision ont changé : supprimer cette veille, ou créer la nouvelle sous un autre nom")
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
        return {"nom": s.nom, "besoin": s.c["besoin"], "decision": s.c["decision"], "essai": s.essai, "dernier": s._ligne(l[0]) if l else None, "reveils": len(s.reveils), "a_juger": sum(r["reveil"] not in s.retours for r in s.reveils)}

    def detail(s, depuis=-1):
        oui, non = s._comptes()
        J = [(s.journal[i], v) for i, (v, _) in s.retours.items() if i in s.journal.lignes and s.journal[i]["score"] is not None]
        accord = sum((s._avis(l["X"], l["M"]) > 0.5) == v for l, v in J) / len(J) if s.reseau and J else None
        return {**s.resume(), "config": s.c, "historique": [s._ligne(l) for l in s.journal.derniers(HISTORIQUE, depuis)], "derniers": {n: [{"t": epoque(t), "v": v if isinstance(v, float) else v[:300]} for t, v in f[-5:]] for n, f in s.flux.items() if f},
                "liste": [{**r, "utile": s.retours.get(r["reveil"], (None,))[0]} for r in reversed(s.reveils)], "a_relire": s.a_relire_un_peu() if s.reseau else [], "consignes": s.consignes[-20:],
                "apprentissage": {"oui": oui, "non": non, "minimum": A_PARTIR_DE, "accord": accord, "version": s.version, "versions": s.toutes_versions()} if s.reseau else None}

    def poids(s):
        if not s.reseau:
            return {"version": 0, "p": None}
        js = lambda p: {"U": [p[f"U{i}"].tolist() for i in range(len(s.reseau.couches))], "u": [p[f"u{i}"].tolist() for i in range(len(s.reseau.couches))], "V": p["V"].tolist(), "v": float(p["v"])}
        return {"version": s.version, "p": js(s.reseau.p), "p0": js(s.reseau.p0) if s.version else None, "signe": s.reseau.signe.tolist()}


# ---------- webhook ----------
def appeler(url, corps, public_seulement):
    """POST sans suivre de redirection. En SaaS, l'adresse vient d'un client : https et adresses publiques seulement,
    et la connexion va à l'adresse vérifiée, pour qu'un nom de domaine ne puisse pas viser le réseau interne."""
    u = urlsplit(url)
    if u.scheme not in (("https",) if public_seulement else ("https", "http")) or not u.hostname:
        raise ValueError("adresse https attendue" if public_seulement else "adresse http ou https attendue")
    port = u.port or (443 if u.scheme == "https" else 80)
    ip = socket.getaddrinfo(u.hostname, port, type=socket.SOCK_STREAM)[0][4][0]
    a = ipaddress.ip_address(ip.split("%")[0])
    a = getattr(a, "ipv4_mapped", None) or a
    if public_seulement and (not a.is_global or a.is_multicast):
        raise ValueError("adresse interne refusée")
    c = http.client.HTTPConnection(u.hostname, port, timeout=10)
    c.sock = socket.create_connection((ip, port), 10)
    if u.scheme == "https":
        c.sock = ssl.create_default_context().wrap_socket(c.sock, server_hostname=u.hostname)
        c.default_port = 443
    try:
        c.request("POST", (u.path or "/") + ("?" + u.query if u.query else ""), corps, {"Content-Type": "application/json", "User-Agent": "Awaike"})
        code = c.getresponse().status
    finally:
        c.close()
    if not 200 <= code < 300:
        raise ValueError(f"réponse {code}")


class Veilles:
    """Partie « veilles » d'un service : à mélanger avec Service, qui fournit verrou, compteurs et réveil des tableaux de bord."""

    def _init_veilles(s):
        s.veilles, s.ferme, s.horloge, s.essai_en_cours = {}, False, None, False
        base = s.dossier and os.path.join(s.dossier, "veilles")
        for nom in sorted(os.listdir(base)) if base and os.path.isdir(base) else []:
            f = os.path.join(base, nom, "config.json")
            if os.path.exists(f):
                try:
                    with open(f, encoding="utf8") as g:
                        s.veilles[nom] = Veille(json.load(g), os.path.join(base, nom))
                except Exception as e:                      # une veille abîmée n'empêche pas les autres
                    print(f"veille « {nom} » non chargée : {e}", flush=True)
        if s.veilles:
            s._lancer_horloge()

    def _lancer_horloge(s):
        if not s.horloge:
            s.horloge = threading.Thread(target=s._battre, daemon=True)
            s.horloge.start()

    def _battre(s):
        while not s.ferme:
            time.sleep(5)
            with s.verrou:
                for v in list(s.veilles.values()):
                    l = v.journal.derniers(1)
                    if not v.essai and (not l or (MAINTENANT() - l[0]["t"]).total_seconds() >= 60):
                        s._suite(v, v.battre()[1])
                        s._bouge()

    def poser(s, cfg, au_reveil=None):
        """Crée la veille, ou met à jour celle du même nom. Le pré-entraînement (une à deux secondes) se fait hors du verrou."""
        cfg = verifier(cfg)
        nom = cfg["tache"]
        if cfg["reveil"] in ("webhook", "workflow_n8n") and s.mode == "saas" and not cfg.get("webhook", "").startswith("https://"):
            raise Refus("« webhook » doit être une adresse https")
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
            v = s.veilles[nom] = Veille(cfg, s.dossier and os.path.join(s.dossier, "veilles", nom))
            v.au_reveil = au_reveil
            s._lancer_horloge()
            s._bouge()
            return v, True

    def _suite(s, v, r):
        """Prévient qui il faut, sans bloquer le service."""
        if not r or v.essai:
            return
        s.compter("reveils")
        if v.au_reveil:
            threading.Thread(target=s._prevenir, args=(v, r, lambda: v.au_reveil(r)), daemon=True).start()
        elif v.c["reveil"] in ("webhook", "workflow_n8n") and v.c.get("webhook"):
            corps = json.dumps({k: x for k, x in r.items() if k != "envoi"}, ensure_ascii=False).encode()
            threading.Thread(target=s._prevenir, args=(v, r, lambda: appeler(v.c["webhook"], corps, s.mode == "saas"), (0, 3, 15)), daemon=True).start()

    def _prevenir(s, v, r, f, essais=(0,)):
        for attente in essais:
            time.sleep(attente)
            try:
                f()
                envoi = "transmis"
                break
            except Exception as e:
                envoi = f"échec : {str(e)[:150] or type(e).__name__}"
        with s.verrou:
            r["envoi"] = envoi
            if v.dossier and s.veilles.get(v.nom) is v:
                with open(v._f("envois.log"), "a", encoding="utf8") as g:
                    g.write(f"{time.strftime('%F %T')} réveil {r['reveil']} : {envoi}\n")
            s._bouge()

    def _traiter_veilles(s, methode, chemin, d, q, entier):
        if (methode, chemin) == ("GET", "/veilles"):
            return 200, {"veilles": [v.resume() for v in s.veilles.values()]}
        m = re.fullmatch(r"/veilles/([a-z0-9_-]+)(?:/(donnees|reveils|retours|reglages|consignes|apprendre|version|reseau))?", chemin)
        if not m:
            return 404, {"erreur": "adresse inconnue, voir docs/API.md"}
        v, quoi = s.veilles.get(m[1]), (methode, m[2])
        if not v:
            return 404, {"erreur": "veille inconnue"}
        if quoi == ("GET", None):
            return 200, v.detail()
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
        if quoi == ("POST", "reglages"):
            v.ajuster(d)
            return 200, {"ok": True}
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
