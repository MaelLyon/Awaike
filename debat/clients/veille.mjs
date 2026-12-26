// Client JavaScript / TypeScript (Node 18+), sans dépendance. À copier dans l'application.
export class Veille {
  constructor({ url = 'http://127.0.0.1:8787', jeton, delai = 3000 } = {}) { Object.assign(this, { url, jeton, delai }); }
  async appel(methode, chemin, corps) {
    const r = await fetch(this.url + chemin, {
      method: methode, signal: AbortSignal.timeout(this.delai), body: corps && JSON.stringify(corps),
      headers: { 'Content-Type': 'application/json', ...(this.jeton && { Authorization: `Bearer ${this.jeton}` }) },
    });
    const d = await r.json();
    if (!r.ok) throw Object.assign(new Error(d.erreur), { code: r.status });
    return d;
  }
  async creerPartie(joueurs, reglages) { return (await this.appel('POST', '/parties', { joueurs, reglages })).partie; }
  evenement(partie, e) { return this.appel('POST', `/parties/${partie}/evenements`, { id: crypto.randomUUID(), ...e }); }
  retour(partie, id, voulait_parler) { return this.appel('POST', `/parties/${partie}/retours`, { id, voulait_parler }); }
  finir(partie) { return this.appel('DELETE', `/parties/${partie}`); }
  apprendre() { return this.appel('POST', '/apprendre', {}); }

  // Mène un débat complet. faireParler(decision) appelle le LLM et renvoie { texte, vise? } ou null si le joueur passe.
  async debattre(partie, { duree, faireParler, surMessage = () => {}, attendre = s => new Promise(f => setTimeout(f, s * 1000)) }) {
    let d = await this.evenement(partie, { type: 'phase', phase: 'debat', duree });
    while (d.decision === 'parler' || d.decision === 'attendre') {
      if (d.decision === 'attendre') { await attendre(d.relancer_dans); d = await this.evenement(partie, { type: 'tic' }); continue; }
      const m = await faireParler(d);
      if (m) await surMessage(d.joueur, m);
      d = await this.evenement(partie, m ? { type: 'message', auteur: d.joueur, texte: m.texte, vise: m.vise } : { type: 'passe', joueur: d.joueur });
    }
    await this.evenement(partie, { type: 'phase', phase: 'autre' });
    return d;
  }
}
