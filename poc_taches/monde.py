"""Entreprise FICTIVE. Un scénario commun (incidents, client qui se fâche, API en panne) que toutes les fausses sources
reflètent, chacune dans un format imitant celui de l'API réelle (de mémoire : à vérifier au moment du branchement)."""
import datetime as dt, numpy as np
from simulation import PANNE, AUTRE
FACHE=["Franchement, on attendait mieux de votre part","Encore une livraison en retard, c'est inacceptable","Si rien ne change, nous irons voir ailleurs","Je suis très déçu de votre service"]
CALME=["Merci pour votre envoi rapide","Pouvez-vous me renvoyer la facture de mars","Nous sommes très contents de la dernière commande","Votre adresse de livraison a-t-elle changé","Bonne journée à toute l'équipe"]
class Monde:
    def __init__(s,graine=0,jours=14,debut=dt.datetime(2026,3,2)):
        g=s.g=np.random.default_rng(graine); s.debut,s.jours=debut,jours; s.fin=debut+dt.timedelta(days=jours); h=lambda j,x:debut+dt.timedelta(days=int(j),hours=float(x)); mn=lambda m:dt.timedelta(minutes=float(m))
        sem=range(jours//7)
        s.incidents=[(a:=h(7*w+j,g.uniform(4,21)),a+mn(g.uniform(80,150))) for w in sem for j in g.choice(7,2,replace=False)]
        s.pannes_azure=[(a:=h(g.integers(jours),g.uniform(8,16)),a+mn(180))]             # l'API de supervision ne répond plus
        f=h(g.integers(jours//2,jours-4),9); s.client_fache=[(f,s.fin)]
        s.coupures=[]; s.tickets=[]; s.mails=[]; s.commandes=[]
        for a,b in s.incidents:
            for _ in range(g.integers(1,4)): s.tickets.append((a+(b-a)*g.random(),str(g.choice(PANNE))))
            if g.random()<.6: c=a+(b-a)*.4; s.coupures.append((c,c+mn(40)))
        for j in range(jours):
            for _ in range(g.poisson(2.5)): s.tickets.append((h(j,g.uniform(8,18)),str(g.choice(AUTRE))))
            if g.random()<.15: s.tickets.append((h(j,g.uniform(8,18)),str(g.choice(PANNE))))   # plainte isolée, sans incident
            if g.random()<.5: s.mails.append((h(j,g.uniform(8,18)),"achats@dupont.example",str(g.choice(CALME))))
            s.mails.append((h(j,g.uniform(8,18)),"contact@martin.example",str(g.choice(CALME+FACHE))))   # autre client : ne doit pas compter
            if g.random()<.4: c=h(j,2+g.random()*.7); s.coupures.append((c,c+mn(9)))
        for i,x in enumerate(g.permutation(FACHE)[:3]): s.mails.append((f+dt.timedelta(days=i*.8,hours=1),"achats@dupont.example",str(x)))
        t=debut-dt.timedelta(days=8)
        while t<s.fin: s.commandes.append((t,"DUPONT",round(float(g.uniform(200,2000)),2))); t+=dt.timedelta(days=float(g.uniform(.4,.9))*(5 if t>=f-dt.timedelta(days=3) else 1))
    @staticmethod
    def dans(t,l): return any(a<=t<b for a,b in l)
    # ----- fausses API -----
    def ping(s,t): return dict(host="srv-prod",reachable=not s.dans(t,s.coupures))
    def azure_monitor(s,t):
        if s.dans(t,s.pannes_azure): raise ConnectionError("503 Service Unavailable")
        r=np.random.default_rng(int(t.timestamp())); ms=r.uniform(350,750) if s.dans(t,s.incidents) else r.uniform(450,900) if t.hour==2 else max(40,r.normal(110,25))
        return {"value":[{"name":{"value":"HttpResponseTime"},"unit":"Seconds","timeseries":[{"data":[{"timeStamp":t.isoformat()+"Z","average":round(ms/1000,3)}]}]}]}
    def tickets_api(s,depuis,t): return {"tickets":[dict(created_at=a.isoformat(),subject=x) for a,x in sorted(s.tickets) if depuis<a<=t]}
    def messagerie(s,depuis,t): return {"value":[{"receivedDateTime":a.isoformat()+"Z","from":{"emailAddress":{"address":d}},"bodyPreview":x} for a,d,x in sorted(s.mails) if depuis<a<=t]}
    def sap(s,depuis,t): return {"d":{"results":[{"SalesOrder":str(4500000+i),"SoldToParty":c,"TotalNetAmount":str(m),"CreationDate":f"/Date({int(a.replace(tzinfo=dt.timezone.utc).timestamp()*1000)})/"} for i,(a,c,m) in enumerate(s.commandes) if depuis<a<=t]}}
