"""Entraînement unique, à grande échelle : des situations tirées au hasard, une par séquence."""
import numpy as np, jax, jax.numpy as jnp, optax, time, sys
import simulateur as sim, detecteur as det
T=80;B=64
def lot(g,noms,B=B):
    L=[]
    for _ in range(B):
        c=sim.config_hasard(g,noms); ev=sim.sequence(g,c,noms,T); e=sim.encoder(ev,c); y,a=sim.verite(ev,c)
        L.append((e,{k:c[k] for k in("sig","est_m","masque","k","W")},y,a))
    pile=lambda ds:{k:np.stack([d[k] for d in ds]) for k in ds[0]}
    return pile([l[0] for l in L]),pile([l[1] for l in L]),np.stack([l[2] for l in L]),np.stack([l[3] for l in L])
def derouler(p,e,c):
    es={k:jnp.swapaxes(v,0,1) for k,v in e.items()}
    def f(h,x):
        h,s,a=det.pas(jnp,p,h,x,c); return h,(s,a)
    _,(s,a)=jax.lax.scan(f,jnp.zeros((c['k'].shape[0],det.S,det.H)),es)
    return s.T,jnp.swapaxes(a,0,1)
def perte(p,e,c,y,act):
    s,a=derouler(p,e,c); m=c['masque'][:,None]
    return optax.sigmoid_binary_cross_entropy(s,y).mean()+(optax.sigmoid_binary_cross_entropy(a,act)*m).sum()/(m.sum()*T)
if __name__=="__main__":
    N=int(sys.argv[1]) if len(sys.argv)>1 else 3000; GRAINE=int(sys.argv[3]) if len(sys.argv)>3 else 0   # python entrainer.py N [fichier.npz] [graine]
    from sklearn.metrics import average_precision_score as AP
    g=np.random.default_rng(GRAINE); p=det.initialiser(g)
    opt=optax.chain(optax.clip_by_global_norm(1.),optax.adamw(optax.cosine_decay_schedule(4e-3,N),weight_decay=1e-3)); o=opt.init(p)
    @jax.jit
    def maj(p,o,b):
        l,gr=jax.value_and_grad(perte)(p,*b); u,o=opt.update(gr,o,p); return optax.apply_updates(p,u),o,l
    ev=jax.jit(derouler); val=lot(np.random.default_rng(1),sim.VALIDATION,256); app=lot(np.random.default_rng(2),sim.APPRIS,256)
    t0=time.time(); best=(0,None)
    for i in range(N):
        p,o,l=maj(p,o,lot(g,sim.APPRIS))
        if i%250==249:
            r=[AP(b[2].ravel(),np.asarray(ev(p,b[0],b[1])[0]).ravel()) for b in(app,val)]
            if r[1]>best[0]: best=(r[1],{k:np.asarray(v) for k,v in p.items()})
            print(i+1,f"perte {l:.3f}  AP signaux connus {r[0]:.3f}  AP signaux de validation {r[1]:.3f}  {time.time()-t0:.0f}s",flush=True)
    np.savez(sys.argv[2] if len(sys.argv)>2 else __import__("veille").CHEMIN,**best[1]); print("paramètres",det.nb_parametres(best[1]),"configurations vues",N*B)
