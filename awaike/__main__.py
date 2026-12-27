"""awaike local [--demo] [--ouvrir] [--port 8787] [--dossier D]      tableau de bord et service sur cette machine
awaike saas [--hote H] [--port 8787] [--dossier D]     plusieurs clients, une clé chacun
awaike cle creer NOM [--dossier D]                     affiche la clé une seule fois
awaike cle lister | cle revoquer ID [--dossier D]"""
import argparse, os, sys

from . import _BASE, _ICI, _M


def principal():
    dossier = os.environ.get("AWAIKE_DOSSIER") or ("awaike_donnees" if _BASE == _ICI else os.path.join(_BASE, "debat", "donnees"))
    a = sys.argv[1:]
    if a[:1] == ["local"]:
        return _M["serveur"].principal(a[1:], dossier)
    if a[:1] == ["saas"]:
        sys.modules["comptes"] = _M["comptes"]
        return _M["serveur"].principal(["--saas", *a[1:]], os.environ.get("AWAIKE_DOSSIER") or "awaike_saas")
    if a[:1] == ["cle"]:
        p = argparse.ArgumentParser(prog="awaike cle")
        p.add_argument("action", choices=["creer", "lister", "revoquer"])
        p.add_argument("nom", nargs="?")
        p.add_argument("--dossier", default=os.environ.get("AWAIKE_DOSSIER") or "awaike_saas")
        p.add_argument("--parties", type=int, help="parties ouvertes en même temps")
        p.add_argument("--evenements", type=int, help="événements par mois")
        o = p.parse_args(a[1:])
        c = _M["comptes"].Comptes(o.dossier)
        if o.action != "lister" and not o.nom:
            p.error("indiquer le nom du client (creer) ou son identifiant (revoquer)")
        if o.action == "creer":
            print(c.creer(o.nom, {k: v for k, v in (("parties", o.parties), ("evenements_mois", o.evenements)) if v}))
            print("Clé affichée une seule fois : la transmettre au client par un moyen sûr.", file=sys.stderr)
        elif o.action == "revoquer":
            try:
                c.revoquer(o.nom)
            except KeyError:
                raise SystemExit("client inconnu : voir « awaike cle lister »")
            print("Accès coupé.")
        else:
            for x in c.lister():
                print(x["id"], x["cree"], x["nom"])
        return None
    print(__doc__)
    return None if a in ([], ["-h"], ["--help"]) else sys.exit(2)


if __name__ == "__main__":
    principal()
