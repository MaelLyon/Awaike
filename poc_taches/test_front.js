// node test_front.js : la page décide et apprend-elle comme veille.py ?
const m=require('./front/moteur.js'),fs=require('fs'),lis=f=>JSON.parse(fs.readFileSync(__dirname+'/front/'+f));
const D=lis('donnees.json'),C=lis('controle.json'),N=D[0].pas;let ko=0;const pres=(a,b,e)=>a.every((x,j)=>Math.abs(x-b[j])<e);
for(const t of D.filter(x=>x.genre==='tache').map(m.preparer)){
  const p=t.reseau?m.neuf(t):null,r=[],n={},S=[],b=t.base;let der=null;
  for(let i=0;i<N;i++){const e=m.evaluer(t,b,p,i,der);S.push(e.s);n[m.ETATS[e.e]]=(n[m.ETATS[e.e]]||0)+1;if(e.e===4){r.push(i);der=i}}
  const c=C[t.nom],ok=JSON.stringify(r)===JSON.stringify(c.reveils)&&Object.entries(c.etats).every(([k,v])=>n[k]===v);let q=true,ms=0;
  if(p){const con=[{quand:{[t.noms[0]]:[.3,1]},reveil:false}],L=c.ids.map(i=>m.lire(t,b.val,i)),t0=Date.now(),a=m.apprendre(t,t.p0,b,L,c.y,con);ms=Date.now()-t0;
    const g=x=>Math.log(x/(1-x)),exact=p=>{for(const[X,M]of L){const j=m.trajet(t,p,X,M,b.A,.7);for(const e of j.T)if(Math.abs(e.flat().reduce((x,y)=>x+y,0)-j.ecart)>1e-6)return false}return true};
    if(!exact(a)){ko=1;console.log('trajet inexact')}
    for(const x of c.tailles){const a=m.apprendre(t,x.p0,b,L,c.y,con),e=Math.max(...L.map(([X,M],i)=>Math.abs(m.score(a,X,M,b.A,b.S)-x.scores[i]))),bon=e<.02&&exact(a);if(!bon)ko=1;
      const q=m.preentrainer(t,x.couches),[Xr,Mr,Ar,Sr,Yr]=t.rejeu,ac=Yr.filter((y,i)=>(m.score(q,Xr[i],Mr[i],Ar[i],Sr[i])>.5)===(y>.5)).length/Yr.length;
      console.log('  taille',JSON.stringify(x.couches),bon?'entraînement identique':'DIFFÉRENT (écart '+e+')','| pré-entraînement de la page : sens des réglages',Math.round(ac*100)+' %');if(ac<.9)ko=1}
    const llm=m.llmSimule(t,b,p,c.ids.map((i,k)=>({X:L[k][0],M:L[k][1],y:c.y[k],s:S[i]})),[]);
    q=pres(a.V,c.V,.02)&&pres(m.influence(t,a,b.A,b.S),c.influence,.01)&&pres(L.map(([X,M])=>m.score(a,X,M,b.A,b.S)),c.scores,.02)&&JSON.stringify(llm)===JSON.stringify(c.llm)}
  console.log(t.nom,r.length,'réveils, décisions',ok?'identiques':'DIFFÉRENTES','| entraînement et consignes',p?(q?'identiques':'DIFFÉRENTS')+` (${c.ids.length} retours, ${c.llm.length} consigne(s), ${ms} ms)`:'sans objet');if(!ok||!q)ko=1}
process.exit(ko);
