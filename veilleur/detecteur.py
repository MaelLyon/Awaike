"""Détecteur configurable. Une cellule récurrente (GRU) par signal attendu, les mêmes poids pour tous
les signaux et toutes les situations ; la configuration arrive en entrée, jamais dans les poids.
Le réseau ne voit pas le contenu des vecteurs, seulement leur proximité avec les signaux configurés :
une version qui le voyait apprenait par cœur les thèmes d'entraînement et généralisait moins bien."""
import numpy as np
H=16; S=4; F=6
def _sig(xp,x): return 1/(1+xp.exp(-x))
def initialiser(g):
    n=lambda a,b,s=1.: (g.normal(size=(a,b))*s/np.sqrt(a)).astype(np.float32); z=lambda b: np.zeros(b,np.float32)
    return dict(Wz=n(F+H,H),bz=z(H)-1,Wr=n(F+H,H),br=z(H),Wh=n(F+H,H),bh=z(H),
                Wa=n(H,1),ba=z(1),Wg=n(H,H),bg=z(H),W1=n(H+4,24),b1=z(24),W2=n(24,1),b2=z(1))
def pas(xp,p,h,e,c):
    """h [...,S,H] ; e: vec, est_metrique, corr (sens*z si la métrique correspond, 0 sinon), dt (jours)
       c: sig [...,S,3,DIM], est_m [...,S], masque [...,S], k [...], W [...]"""
    cos=xp.einsum('...d,...sjd->...sj',e['vec'],c['sig'])
    txt=(1-e['est_m'])[...,None]*(1-c['est_m'])
    f=xp.concatenate([(cos.max(-1)*txt)[...,None],(cos.mean(-1)*txt)[...,None],txt[...,None],
        (e['corr']/3)[...,None],xp.broadcast_to(xp.minimum(e['dt']/c['W'],3.)[...,None,None],h.shape[:-1]+(1,)),
        xp.broadcast_to(xp.log(c['W'])[...,None,None]/3,h.shape[:-1]+(1,))],-1)
    x=xp.concatenate([f,h],-1)
    z=_sig(xp,x@p['Wz']+p['bz']); r=_sig(xp,x@p['Wr']+p['br'])
    n=xp.tanh(xp.concatenate([f,h*r],-1)@p['Wh']+p['bh'])
    h=(1-z)*h+z*n
    a=(h@p['Wa']+p['ba'])[...,0]
    pa=_sig(xp,a)*c['masque']
    g=(xp.tanh(h@p['Wg']+p['bg'])*c['masque'][...,None]).sum(-2)
    m=xp.concatenate([g,(pa.sum(-1)-c['k'])[...,None],c['k'][...,None]/4,c['masque'].sum(-1)[...,None]/4,xp.log(c['W'])[...,None]/3],-1)
    s=(xp.tanh(m@p['W1']+p['b1'])@p['W2']+p['b2'])[...,0]
    return h,s,a
def nb_parametres(p): return sum(int(np.asarray(v).size) for v in p.values())
