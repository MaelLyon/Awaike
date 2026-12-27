"""Des phrases -> les bons indices. Le second groupe a été écrit après les règles, sans les retoucher ensuite."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import _M
A, V = _M["assistant"], _M["veilles"]
CAS = {
    "Préviens-moi si https://exemple.fr tombe en panne": {"en_ligne": "valeur", "temps_de_reponse": "inhabituel"},
    "Préviens-moi avant une rupture de stock dans les 3 jours": {"stock": "prevision"},
    "Dis-moi quand le disque sera bientôt plein": {"disque": "prevision"},
    "Si les ventes chutent anormalement": {"ventes": "inhabituel"},
    "Quand plusieurs clients se plaignent, sauf pendant une promotion": {"messages": "mots", "promotion": "manuel"},
    "Alerte si la température dépasse 28": {"temperature": "valeur"},
    "Quand un article parle de mon concurrent « Acme »": {"articles": "mots"},
    "Préviens-moi si le solde passe sous 500 euros": {"solde": "valeur"},
    "Si un mail contient « facture impayée », mais pas la nuit": {"messages": "mots", "nuit": "heure"},
}
NEUFS = {
    "Je veux savoir si mon site devient lent": {"temps_de_reponse": "inhabituel"},
    "Avertis-moi quand la batterie sera vide dans moins de 2 h": {"batterie": "prevision"},
    "Préviens-moi si on reçoit plus de 200 commandes": {"commandes": "valeur"},
    "Dis-moi si un client menace de résilier": {"messages": "mots"},
    "Alerte-moi si l'humidité de la cave dépasse 70 %": {"humidite": "valeur"},
    "Quand une nouvelle version de Python est annoncée": {"articles": "mots"},
    "Préviens-moi quand trois tickets signalent un bug": {"tickets": "mots"},
    "Si la consommation d'eau est bizarre, sauf en vacances": {"consommation": "inhabituel", "vacances": "manuel"},
    "Dis-moi quand le serveur ne répond plus": {"en_ligne": "valeur"},
    "Préviens-moi si le prix du billet descend à 80 euros": {"prix": "valeur"},
    "Quand mon bébé pleure": None,
    "Réveille-moi si le taux d'erreur monte à 5 %": {"taux": "valeur"},
}


def lire(p):
    r = A.proposer(p)
    V.verifier(r["config"])                         # toujours une configuration valable
    assert len(r["compris"]) == len(r["config"]["entrees"]), r
    return r, {n: x.get("mesure", "valeur") if x["type"] == "metrique" else x["type"] for n, x in r["config"]["entrees"].items()}


for groupe, L in (("connues", CAS), ("neuves", NEUFS)):
    bons = 0
    for p, voulu in L.items():
        r, vu = lire(p)
        ok = (vu == voulu) if voulu else not r["reconnu"]
        bons += ok
        if not ok:
            print("  à côté :", p, "->", vu, "reconnu" if r["reconnu"] else "non reconnu")
    print(f"phrases {groupe} : {bons} sur {len(L)}")
    assert groupe == "neuves" or bons == len(L)
E = lambda p: lire(p)[0]["config"]["entrees"]
assert E("Préviens-moi avant une rupture de stock dans les 3 jours")["stock"]["dans_minutes"] == 4320
assert E("Préviens-moi si le solde passe sous 500 euros")["solde"]["alerte"] == 500
assert E("Quand plusieurs clients se plaignent, sauf pendant une promotion")["messages"]["nombre"] == 2
assert E("Alerte si le chiffre dépasse 1 500")["chiffre"]["alerte"] == 1500
assert A.proposer("ventes", ["ventes"])["config"]["tache"] == "ventes_2"
for p in ("", "a", "🙂" * 50, "«»", "x" * 5000, "sauf sauf sauf", "https://", "dans 99999999 jours stock"):
    lire(p)
print("assistant : OK")
