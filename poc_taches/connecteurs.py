"""Un connecteur = un appel (ici à l'entreprise fictive) + une traduction en valeurs simples. Pour passer au réel, remplacer `api`."""
import datetime as dt, re, yaml
heure=lambda x:dt.datetime.fromisoformat(x.rstrip("Z"))
def ping(api,c,depuis,t): return [(t,int(api.ping(t)["reachable"]))]
def azure_monitor(api,c,depuis,t):
    return [(heure(p["timeStamp"]),p["average"]*1000) for m in api.azure_monitor(t)["value"] for s in m["timeseries"] for p in s["data"] if p.get("average") is not None]
def tickets(api,c,depuis,t): return [(heure(x["created_at"]),x["subject"]) for x in api.tickets_api(depuis,t)["tickets"]]
def messagerie(api,c,depuis,t): return [(heure(x["receivedDateTime"]),x["bodyPreview"]) for x in api.messagerie(depuis,t)["value"] if x["from"]["emailAddress"]["address"]==c["expediteur"]]
def sap_commandes(api,c,depuis,t):
    """nombre de commandes du client sur la fenêtre"""
    return [(t,sum(x["SoldToParty"]==c["client"] for x in api.sap(t-dt.timedelta(days=c["fenetre_jours"]),t)["d"]["results"]))]
CONNECTEURS=dict(ping=ping,azure_monitor=azure_monitor,tickets=tickets,messagerie=messagerie,sap_commandes=sap_commandes)
class Sources:
    def __init__(s,api,debut,chemin="sources.yaml"):
        s.api=api; s.c=yaml.safe_load(open(chemin,encoding="utf8")); s.lu={n:debut-dt.timedelta(minutes=c["toutes_les_minutes"]) for n,c in s.c.items()}; s.essai=dict(s.lu); s.panne={}
    def lire(s,t):
        """-> [(entrée, date, valeur)] des sources à interroger maintenant. Une source en panne n'arrête pas les autres ; rien n'est perdu à la reprise."""
        out=[]
        for n,c in s.c.items():
            if t-s.essai[n]<dt.timedelta(minutes=c["toutes_les_minutes"]): continue
            s.essai[n]=t
            try: l=CONNECTEURS[c["connecteur"]](s.api,c,s.lu[n],t)
            except Exception as e: s.panne.setdefault(n,(t,f"{type(e).__name__} {e}")); continue
            s.panne.pop(n,None); s.lu[n]=t; out+=[(n,a,v) for a,v in l]
        return out
