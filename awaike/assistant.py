"""Une phrase -> une veille à relire. De simples règles : rien n'est envoyé à un LLM, donc c'est gratuit, immédiat, et limité à ce qui suit."""
import re

import sens
from veille import simple

HAUSSE = r"(?:plus d[e']|depass\w*|au[- ]dessus d[eu']|superieure?s? a|monte\w* a|atteint|atteign\w*|>)"
BAISSE = r"(?:moins d[e']|sous(?: les?)?|en dessous d[eu']|inferieure?s? a|descend\w* a|tombe\w* a|<)"
NOMBRE = r"\s*(?:a |les? |l')?(\d+(?:[ .]\d{3})*(?:,\d+)?)(?!\d|\s*(?:h|heures?|jours?|j|min|minutes?|semaines?|messages?|mails?|e-mails?|tickets?|avis|plaintes?|commentaires?)\b)"
DUREE = r"(\d+)\s*(minutes?|min|heures?|h|jours?|j|semaines?)\b"
MINUTES = {"m": 1, "h": 60, "j": 1440, "s": 10080}
MECONTENT = ["déçu", "inacceptable", "résilier", "remboursement", "retard", "jamais reçu", "arnaque", "plainte", "problème"]
PANNE = ["lent", "impossible", "ne répond", "ne marche", "ne fonctionne", "erreur", "panne", "bloqué"]
VIDE = r"disque|espace|stockage|memoire|quota|remplissage|cuve pleine|poubelle"

# (ce qu'on reconnaît, nom de l'indice, ce qu'on en fait, explication)
METRIQUES = [
    (rf"\b({VIDE})", None, {"mesure": "prevision", "normal": 70, "alerte": 100, "dans_minutes": 1440}, "plein trop tôt au rythme actuel, en % rempli"),
    (r"\b(stocks?|batterie|budget|tresorerie|reserves?|cuve|niveau|carburant|credits?|places?)\b", None, {"mesure": "prevision", "normal": 30, "alerte": 0, "dans_minutes": 1440}, "vide trop tôt au rythme actuel, en % restant"),
    (r"\b(ventes?|visites?|visiteurs?|trafic|commandes?|inscriptions?|frequentation|consommation|temperature|chiffre d'affaires|depenses?|appels|reservations?|cpu|prix|cours|humidite|debit|taux)\b", None, {"mesure": "inhabituel"}, "s'écarte de ses habitudes, selon l'heure et le jour"),
    (r"\b(lente?s?|lenteurs?|latence|temps de reponse|rame|ralenti\w*)\b", "temps_de_reponse", {"mesure": "inhabituel"}, "plus lent que d'habitude"),
]
TEXTES = r"\b(e-?mails?|mails?|messages?|tickets?|avis|commentaires?|plaintes?|reclamations?|clients?|demandes?)\b"
SENS = {"colere": r"\b(colere|furieu\w+|enerve\w*|agressi\w+)\b", "urgence": r"\b(?:messages?|mails?|tickets?|demandes?|clients?)\b.{0,25}\burgen\w+|\burgences?\b", "depart": r"\b(resili\w+|veulent partir|veut partir|nous quitte\w*)\b"}
ACTUS = r"\b(actualites?|articles?|blogs?|presse|concurrents?|flux|rss|annonces?|offres?|nouvelles? versions?|appels? d'offres?|communiques?)\b"
SAUF = r"\b(?:sauf|hors|mais pas|excepte|en dehors)\s+(?:pendant |en |si |s'il y a |quand |de |des |d')?(?:l[ea]s? |l'|une? |des )?([a-z' ]{3,40})"
ARTICLES = {"les", "des", "une", "mon", "mes", "que", "qui", "previens", "quand", "moi", "veux", "etre", "prevenu", "alerte", "avertis", "dis", "est", "sont", "pour", "dans", "avec", "sur", "trop", "bientot", "avant", "plus", "moins", "fait", "nos", "notre", "aux", "par", "pas", "risque", "votre", "mais", "son", "ses", "leur", "leurs", "cette", "vers", "sous", "depuis", "jamais", "aussi", "ils", "elle", "elles", "nous", "vous", "ait", "soit", "avoir", "faut", "sauf", "pendant", "passe", "descend", "tombe", "monte", "atteint"}


def _nom(t):
    return re.sub(r"[^a-z0-9]+", "_", simple(t)).strip("_")[:40].strip("_") or "indice"


def proposer(phrase, prises=(), sens_disponible=False):
    """-> {config, compris: [{entree, texte}], reconnu}. « prises » : noms de veilles déjà utilisés. « sens_disponible » : le modèle de langue local est là."""
    phrase = " ".join(str(phrase).split())
    liens = re.findall(r"https?://[^\s,;»\"]+", phrase)
    sans = re.sub(r"https?://\S+", " ", phrase)
    t, E, compris = simple(sans), {}, []

    def ajouter(nom, texte, **x):
        if nom not in E and len(E) < 8:
            E[nom] = {"importance": 0.7, **x}
            compris.append({"entree": nom, "texte": texte})

    exceptions = [(m.start(), m.end(), m[1]) for m in re.finditer(SAUF, t)]
    dehors = "".join(" " if any(a <= i < b for a, b, _ in exceptions) else c for i, c in enumerate(t))       # ce qui suit « sauf » ne réveille pas
    d = re.search(r"(?:dans|sous|d'ici|avant)\s+(?:les |moins de )?" + DUREE, dehors)
    horizon = d and int(d[1]) * MINUTES[d[2][0]]
    seuil = re.search(HAUSSE + NOMBRE, dehors)
    seuil = (seuil, 1) if seuil else (re.search(BAISSE + NOMBRE, dehors), -1)
    site = re.search(r"\b(sites?|serveurs?|api|application|appli|page|boutique en ligne|service)\b", dehors)
    if liens or site and re.search(r"\b(panne|tombe|hors ligne|indisponible|inaccessible|repond|marche|fonctionne|down|en ligne|incident)\b", dehors):
        source = {"source": {"type": "site", "adresse": liens[0], "mesure": "disponible", "toutes_les_minutes": 5}} if liens else {}
        ajouter("en_ligne", "Le site ne répond plus.", type="metrique", normal=1, alerte=0, fraicheur_minutes=30, **{**source, "importance": 0.9})
        if liens:
            ajouter("temps_de_reponse", "Le site répond plus lentement que d'habitude.", type="metrique", mesure="inhabituel", fraicheur_minutes=30, source={**source["source"], "mesure": "temps_ms"})
        if re.search(r"certificat", dehors) and liens:
            ajouter("jours_de_certificat", "Le certificat du site expire bientôt.", type="metrique", normal=30, alerte=5, fraicheur_minutes=2880, source={**source["source"], "mesure": "certificat_jours", "toutes_les_minutes": 720})
    trouvees, vus = [], set()
    for motif, nom, x, texte in METRIQUES:
        for m in re.finditer(motif, dehors):
            n = nom or _nom(m[1])
            if n.rstrip("s") not in vus and not (n == "commandes" and "stock" in t):
                vus.add(n.rstrip("s"))
                trouvees.append((m.start(), n, dict(x), texte))
    trouvees.sort(key=lambda z: z[0])
    if seuil[0]:                                    # un nombre écrit dans la phrase l'emporte, pour l'indice qui le précède
        avant = [z for z in trouvees if z[0] < seuil[0].start()] or trouvees
        v = float(re.sub(r"[ .](?=\d{3})", "", seuil[0][1]).replace(",", "."))
        texte = f"{'dépasse' if seuil[1] > 0 else 'passe sous'} {seuil[0][1].strip()}"
        if v:
            x = {"normal": round(v * (0.5 if seuil[1] > 0 else 1.5), 4), "alerte": v}
            if avant:
                trouvees[trouvees.index(avant[-1])] = (avant[-1][0], avant[-1][1], x, texte)
            elif not re.search(TEXTES + "|" + ACTUS, dehors):
                mots = [w for w in re.findall(r"[a-z]{3,}", dehors[:seuil[0].start()]) if w not in ARTICLES]
                trouvees.append((0, mots[-1] if mots else "valeur", x, texte))
    for _, n, x, texte in trouvees:
        if "dans_minutes" in x and horizon:
            x["dans_minutes"] = min(max(horizon, 10), 43200)
        if "dans_minutes" in x:
            h = x["dans_minutes"]
            texte += f" (dans les {h // 1440} jours)" if h >= 2880 else f" (dans les {h // 60} h)" if h >= 60 else ""
        ajouter(n, f"{n.replace('_', ' ').capitalize()} : {texte}.", type="metrique", fraicheur_minutes=180, **{**x, "importance": 0.9 if not E else 0.7})
    cites = [m.strip() for z in re.findall(r"«([^»]+)»|\"([^\"]+)\"|“([^”]+)”", sans) for m in z if 0 < len(m.strip()) <= 100][:20]
    m, a = re.search(TEXTES, dehors), re.search(ACTUS, dehors)
    n = re.search(r"\b(\d+|deux|trois|plusieurs|vague|nombreu\w+|serie)\s+(?:de |d')?(?:" + TEXTES[3:-3] + ")", dehors)
    nombre = {"nombre": min(20, max(1, int(n[1]))) if n[1].isdigit() else 3 if n[1] == "trois" else 2} if n else {}
    if a and not (m and re.search(r"mail|ticket|client|plainte", m[1])):
        propres = [w for w in re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][\w-]{2,40}\b", sans) if simple(w) not in ARTICLES][:5]
        mots = cites or propres or [w for w in re.findall(r"\b[a-z]{4,40}\b", dehors[a.end():]) if w not in ARTICLES][:3]
        if mots:
            ajouter("articles", f"Un article parle de : {', '.join(mots)}.", type="mots", mots=mots, memoire_minutes=720, **{"importance": 0.9})
    elif sens_disponible and not cites and re.search("|".join(SENS.values()), dehors):
        for k in (k for k, motif in SENS.items() if re.search(motif, dehors)):
            ajouter(sens.TOUTES_PRETES[k]["nom"].lower(), f"{sens.TOUTES_PRETES[k]['nom']} dans un message, d'après son sens.", type="texte", message="messages", cherche=sens.TOUTES_PRETES[k]["cherche"], contraire=sens.TOUTES_PRETES[k]["contraire"], memoire_minutes=180)
    elif m or cites:
        panne = re.search(r"\b(panne|incident|bug|technique|lent\w*|erreur)\b", dehors)
        mots = cites or (PANNE if panne else MECONTENT)
        qui = "tickets" if m and m[1].startswith("ticket") else "avis" if m and m[1] == "avis" else "messages"
        ajouter(qui, (f"{nombre['nombre']} messages contiennent" if nombre.get("nombre", 1) > 1 else "Un message contient") + f" un de ces mots : {', '.join(mots)}.", type="mots", mots=list(mots), memoire_minutes=1440 if qui == "avis" else 180, **nombre)
    for _, _, x in exceptions:
        if re.search(r"nuit", x):
            ajouter("nuit", "La nuit, il en faut plus pour te réveiller.", type="heure", plage="22:00-07:00", effet="baisse", **{"importance": 0.8})
        elif not re.search(r"week|samedi|dimanche", x):
            nom = _nom(" ".join([w for w in x.split() if w not in ARTICLES][:2]))
            ajouter(nom, f"Un interrupteur « {nom.replace('_', ' ')} », à activer pour ne pas être dérangé.", type="manuel", valeur=0, effet="baisse", **{"importance": 0.9})
    reconnu = any(x.get("effet") != "baisse" for x in E.values())
    if not reconnu:
        mots = [w for w in dict.fromkeys(re.findall(r"\b[a-zà-ÿ0-9]{4,40}\b", sans.lower())) if simple(w) not in ARTICLES][:5]
        ajouter("messages", f"Un message contient un de ces mots : {', '.join(mots) or 'urgent'}.", type="mots", mots=mots or ["urgent"], memoire_minutes=180)
    s = 0.75 if re.search(r"\b(urgen\w+|critiques?|vital\w*|surtout pas rater|ne rien rater|absolument|moindre)\b", t) else 0.3 if re.search(r"\b(seulement|uniquement|vraiment|graves?)\b", t) else 0.5
    sujets = [liens[0].split("/")[2]] if liens else [z[1] for z in trouvees] + [m[0] for m in re.finditer(TEXTES + "|" + ACTUS, dehors)] or ([site[1]] if site else [])
    base = _nom(" ".join(dict.fromkeys(sujets[:2]))) if sujets else _nom(" ".join([w for w in re.findall(r"[a-z0-9]{3,}", dehors) if w not in ARTICLES][:3]))
    nom, k = base, 2
    while nom in prises:
        nom, k = f"{base}_{k}", k + 1
    return {"config": {"tache": nom, "besoin": phrase[:500] or "À préciser", "entrees": E, "minimum_informations": 1, "decision": "reseau", "sensibilite": s, "reveil": "application", "repos_minutes": 720 if horizon and horizon > 1440 or a and not m else 120}, "compris": compris, "reconnu": reconnu}
