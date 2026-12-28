"""Mode SaaS : plusieurs clients sur un même service. Chacun a sa clé, ses parties, ses retours et son réseau.
Rien n'est partagé, sauf les réponses anonymes de ceux qui l'ont accepté : voir awaike/socle.py.
Les clés ne sont jamais conservées : seule leur empreinte l'est, dans <dossier>/clients.json."""
import hashlib, hmac, json, os, re, secrets, threading, time

import serveur

LIMITES = {"parties": 100, "evenements_mois": 1_000_000}
DEBIT, RESERVE = 50, 200            # demandes par seconde et par client, rafale admise


def empreinte(cle):
    return hashlib.sha256(cle.encode()).hexdigest()


class Comptes:
    ouvert = False

    def __init__(s, dossier):
        s.dossier, s.fichier = dossier, os.path.join(dossier, "clients.json")
        s.verrou, s.services, s.seaux, s.clients, s.lu = threading.Lock(), {}, {}, {}, None
        os.makedirs(dossier, exist_ok=True)
        s._relire()

    # ----- fichier des clients -----
    def _relire(s):
        """Relu dès qu'il change : créer ou révoquer une clé ne demande pas de redémarrage."""
        try:
            i = os.stat(s.fichier)
        except FileNotFoundError:
            s.clients, s.lu = {}, None
            return
        if (i.st_mtime_ns, i.st_size, i.st_ino) != s.lu:
            with open(s.fichier, encoding="utf8") as f:
                s.clients = json.load(f)
            s.lu = (i.st_mtime_ns, i.st_size, i.st_ino)
            for id in [k for k in s.services if k not in s.clients or not s.clients[k]["actif"]]:
                s.services.pop(id).fermer()

    def _ecrire(s):
        with open(os.open(s.fichier + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f:
            json.dump(s.clients, f, ensure_ascii=False, indent=1)
        os.replace(s.fichier + ".tmp", s.fichier)

    def creer(s, nom, limites=None):
        """-> la clé, montrée une seule fois"""
        with s.verrou:
            s._relire()
            id = secrets.token_hex(6)
            cle = f"awk_{id}_{secrets.token_urlsafe(32)}"
            s.clients[id] = {"nom": nom, "empreinte": empreinte(cle), "cree": time.strftime("%Y-%m-%d"), "actif": True, "limites": {**LIMITES, **(limites or {})}}
            s._ecrire()
            return cle

    def revoquer(s, id):
        """Coupe l'accès ; les données restent sur le disque."""
        with s.verrou:
            s._relire()
            if id not in s.clients:
                raise KeyError(id)
            s.clients[id]["actif"] = False
            s._ecrire()

    def lister(s):
        with s.verrou:
            s._relire()
            return [{"id": k, **{x: v[x] for x in ("nom", "cree", "actif", "limites")}} for k, v in s.clients.items() if v["actif"]]

    # ----- accès -----
    def trouver(s, cle):
        m = re.fullmatch(r"awk_([0-9a-f]{12})_[\w-]{20,100}", cle, re.ASCII)
        with s.verrou:
            s._relire()
            c = m and s.clients.get(m[1])
            if not c or not c["actif"] or not hmac.compare_digest(empreinte(cle), c["empreinte"]):
                return None
            s._puiser(m[1])
            return s._service(m[1])

    def _puiser(s, id):
        t, (reste, vu) = time.monotonic(), s.seaux.get(id, (RESERVE, 0))
        reste = min(RESERVE, reste + (t - vu) * DEBIT)
        if reste < 1:
            raise serveur.Trop("trop de demandes par seconde")
        s.seaux[id] = (reste - 1, t)

    def par_client(s, id):
        """Pour les adresses signées, qui n'ont pas de clé."""
        with s.verrou:
            s._relire()
            return s._service(id) if s.clients.get(id, {}).get("actif") else None

    def admettre(s, id):
        with s.verrou:
            s._puiser(id)

    def _service(s, id):
        if id not in s.services:
            c = s.clients[id]
            s.services[id] = serveur.Service(os.path.join(s.dossier, "clients", id), "saas", c["nom"], c["limites"])
            s.services[id].client = id
            s.services[id].voisins = lambda: [x for k, x in list(s.services.items()) if k != id]      # pour le socle commun, avec l'accord de chacun (socle.py)
        return s.services[id]

    def charger(s):
        """Au démarrage : les veilles de chaque client reprennent sans attendre sa première demande."""
        for c in s.lister():
            if os.path.isdir(os.path.join(s.dossier, "clients", c["id"], "veilles")):
                with s.verrou:
                    if s.clients.get(c["id"], {}).get("actif"):
                        s._service(c["id"])

    def valable(s, cle, service):
        with s.verrou:
            s._relire()
            return s.services.get(cle.split("_")[1]) is service

    def sauver(s):
        for x in list(s.services.values()):
            x.sauver()
