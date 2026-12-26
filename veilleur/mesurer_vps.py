"""Temps par texte et mémoire de l'encodeur sur processeur. À lancer sous « taskset -c 0,1 » pour simuler 2 vCPU.
  python mesurer_vps.py torch|onnx|onnx_int8 <nb de fils>
onnx* : fichiers du dépôt du modèle, déjà dans le cache Hugging Face ; ni torch ni sentence-transformers chargés."""
import sys, os, time, glob, resource
mode=sys.argv[1]; fils=int(sys.argv[2]); os.environ["OMP_NUM_THREADS"]=str(fils); os.environ["TOKENIZERS_PARALLELISM"]="false"
import numpy as np, corpus
rss=lambda:int(next(l for l in open("/proc/self/status") if l.startswith("VmRSS")).split()[1])/1024
base=rss(); t0=time.perf_counter(); M=os.environ.get("VEILLEUR_ENCODEUR","intfloat/multilingual-e5-small")
if mode=="torch":
    import torch; torch.set_num_threads(fils)
    from sentence_transformers import SentenceTransformer
    m=SentenceTransformer(M,device="cpu"); enc=lambda x:m.encode("query: "+x,normalize_embeddings=True)
else:
    import onnxruntime as ort; from tokenizers import Tokenizer
    d=glob.glob(os.path.expanduser(f"~/.cache/huggingface/hub/models--{M.replace('/','--')}/snapshots/*/onnx"))[0]
    tk=Tokenizer.from_file(d+"/tokenizer.json"); tk.no_padding(); tk.enable_truncation(512); o=ort.SessionOptions(); o.intra_op_num_threads=fils
    s=ort.InferenceSession(d+("/model.onnx" if mode=="onnx" else "/model_qint8_avx512_vnni.onnx"),o,providers=["CPUExecutionProvider"]); ent={i.name for i in s.get_inputs()}
    def enc(x):
        i=np.array([tk.encode("query: "+x).ids],np.int64); f=dict(input_ids=i,attention_mask=np.ones_like(i),token_type_ids=np.zeros_like(i))
        v=s.run(None,{k:a for k,a in f.items() if k in ent})[0][0].mean(0); return v/np.linalg.norm(v)
enc("chauffe"); charge=time.perf_counter()-t0
S={**corpus.ENTRAINEMENT,**corpus.INEDITS}; tx=[p for x in S.values() for p in x["phrases"]]+corpus.NEUTRES
def chrono(l):
    d=[]
    for x in l: t=time.perf_counter(); enc(x); d.append((time.perf_counter()-t)*1e3)
    return np.quantile(d,[.5,.95])
a=chrono(tx); long=" ".join(tx[:25]); b=chrono([long]*15)      # ~ un courriel de 170 mots
moy=np.mean([enc(p) for x in corpus.ENTRAINEMENT.values() for p in x["phrases"]]+[enc(p) for p in corpus.NEUTRES],0)
def c(x): v=enc(x)-moy; return v/np.linalg.norm(v)
I=corpus.INEDITS; D={n:np.array([c(x) for x in [s_["description"]]+s_["exemples"]]) for n,s_ in I.items()}
ok=[max(I,key=lambda q:(D[q]@c(p)).max())==n for n in I for p in I[n]["phrases"]]
print(f"{mode:9s} {fils} fil(s) : phrase courte {a[0]:.1f} ms (p95 {a[1]:.1f}), texte de {len(long.split())} mots {b[0]:.0f} ms ; mémoire {rss():.0f} Mo (pic {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f}, avant chargement {base:.0f}) ; chargement {charge:.1f} s ; bon signal {np.mean(ok):.0%}")
