"""Huit semaines FICTIVES : vrais incidents, et fausses pistes (sauvegarde chaque nuit, ticket isolé, ping perdu)."""
import datetime as dt, numpy as np
PANNE=["Le site est très lent depuis ce matin","Impossible de se connecter à l'application","La messagerie ne répond plus","Les pages mettent une minute à charger","Le logiciel se fige sans arrêt",
 "Je n'arrive plus à ouvrir les fichiers partagés","Tout rame au bureau","Le portail client affiche une erreur","La base de données ne répond pas","Plus moyen d'enregistrer une commande"]
AUTRE=["Comment changer mon mot de passe","Je voudrais un deuxième écran","Merci, tout fonctionne bien maintenant","Pouvez-vous créer un compte pour Paul","Le problème de lenteur est réglé, merci",
 "Où trouver la notice","Mon clavier est sale","Demande d'accès au dossier comptable","L'application est enfin rapide, bravo","Quand aura lieu la formation"]
def flux(g,semaines=8,debut=dt.datetime(2026,1,5)):
    n=semaines*7*144; ping=np.ones(n); lat=g.normal(110,25,n).clip(40); tk=[[] for _ in range(n)]; vrai=[]; moitie=lambda l,i:l[:5] if i<n//2 else l[5:]    # phrases nouvelles en 2e moitié
    for j in range(semaines*7):                             # sauvegarde de 2 h à 3 h : latence haute, ping parfois perdu, rien de grave
        a=j*144+12; lat[a:a+6]=g.uniform(450,900,6); ping[a+g.integers(6)]=float(g.random()>.4)
    for i in np.flatnonzero(g.random(n)<.02): tk[i].append(str(g.choice(moitie(AUTRE,i))))
    for i in np.flatnonzero(g.random(n)<.002): tk[i].append(str(g.choice(moitie(PANNE,i))))
    for i in np.flatnonzero(g.random(n)<.002): ping[i]=0
    for s in range(semaines):
        for _ in range(3):                                  # 3 vrais incidents par semaine, de jour comme de nuit, d'environ 2 h
            a=int(s*1008+g.integers(20,980)); d=int(g.integers(9,16)); b=min(a+d,n); vrai.append((a,b)); lat[a:b]=np.maximum(lat[a:b],g.uniform(300,700,b-a))
            for i in g.integers(a,b,g.integers(1,4)): tk[i].append(str(g.choice(moitie(PANNE,i))))
            if g.random()<.5: ping[g.integers(a,b)]=0
    T=[debut+dt.timedelta(minutes=10*i) for i in range(n)]; y=np.zeros(n,bool)
    for a,b in vrai: y[a:b]=True
    return T,ping,lat,tk,y,vrai
