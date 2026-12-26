// Tableau de bord des débats. moteur.js fournit trajet(), liaisons() et tailles() pour dessiner le réseau.
// Les signaux viennent toujours de GET /reseau : ni leur nombre ni leurs noms ne sont supposés ici.
const $ = i => document.getElementById(i), esc = x => String(x).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), pc = x => `${Math.round(x * 100)} %`;
const pl = (n, m) => `${n} ${m}${n > 1 ? 's' : ''}`;
const E = { id: null, suivre: true, H: [], etat: null, reseau: null, sel: null, joueur: null, evt: {}, essai: null };
// sel : numéro d'événement figé, null = direct ; essai : { X, A, S } réglés aux curseurs, null = suivre le joueur affiché
let glisse = false, cadence = 0;

async function appel(chemin, corps) {
  const j = sessionStorage.getItem('jeton');
  const r = await fetch(chemin, { method: corps ? 'POST' : 'GET', body: corps && JSON.stringify(corps), headers: j ? { Authorization: `Bearer ${j}` } : {} });
  const d = await r.json(); if (!r.ok) throw Object.assign(Error(d.erreur), { code: r.status }); return d;
}
const chargerReseau = async () => { E.reseau = await appel('reseau'); };

async function tour() {
  try {
    const { parties } = await appel('parties'), sante = await appel('sante');
    $('porte').hidden = true;
    if (!E.reseau || sante.version !== E.reseau.version || sante.retours !== E.reseau.oui + E.reseau.non) { await chargerReseau(); $('tout').hidden = false; apprentissage(); reseau(); }
    $('tout').hidden = false; avecPartie(parties.length > 0);
    if (!parties.length) { if (E.id) { changer(null); reseau(); } $('etat').textContent = 'Service prêt. La prochaine partie s’affichera ici toute seule.'; return; }
    if (E.suivre || !parties.some(p => p.partie === E.id)) { const p = parties.find(p => !p.finie) || parties[0]; if (p.partie !== E.id) changer(p.partie); }
    listeParties(parties);
    const H = E.H, d = await appel(`parties/${E.id}/suivi?depuis=${H.at(-1)?.n ?? 0}`);
    if (H !== E.H) return;                       // la partie affichée a changé pendant la lecture
    const neuf = d.historique.length || !E.etat || JSON.stringify({ ...d, historique: 0 }) !== JSON.stringify({ ...E.etat, historique: 0 });
    // deux lectures peuvent se croiser : ignorer les événements déjà reçus
    for (const h of d.historique) { if (h.n <= (E.H.at(-1)?.n ?? 0)) continue; E.H.push(h); if (h.reponse_a) E.evt[h.reponse_a] = h.type; }
    if (E.H.length > 600) E.H.splice(0, E.H.length - 600);
    E.etat = d; if (neuf) dessiner();
  } catch (e) {
    if (e.code === 401) { $('porte').hidden = false; $('tout').hidden = true; $('etat').textContent = sessionStorage.getItem('jeton') ? 'Jeton incorrect.' : 'Ce service demande un jeton (la valeur de VEILLE_JETON).'; }
    else { $('etat').textContent = e.code ? `Erreur du service : ${e.message}` : 'Le service ne répond pas. Nouvel essai dans un instant…'; }
  }
}
async function boucle() { const moi = ++cadence; await tour(); if (moi === cadence) setTimeout(() => moi === cadence && boucle(), document.hidden ? 5000 : 1000); }

function changer(id) { Object.assign(E, { id, H: [], etat: null, sel: null, joueur: null, evt: {} }); }
const avecPartie = oui => { for (const i of ['jeu', 'jeu2', 'compte', 'partie']) $(i).hidden = !oui; };
function listeParties(L) {
  const s = $('partie'), v = E.suivre ? '' : E.id, h = `<option value="">Suivre la partie en cours</option>` + L.map(p => `<option value="${esc(p.partie)}">Partie ${esc(p.partie.slice(0, 6))}${p.finie ? ' (finie)' : ''}</option>`).join('');
  if (s.dataset.h !== h) { s.innerHTML = h; s.dataset.h = h; } s.value = v;
}

// ----- vues -----
const colonnes = () => E.H.filter(h => h.lignes), figee = () => { const C = colonnes(); return C.find(h => h.n === E.sel) || C.at(-1); };
const heure = t => { const s = Math.max(0, Math.round(t - (E.H[0]?.t ?? t))); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
function dessiner() {
  const d = E.etat, c = d.compte, ia = d.joueurs.filter(j => !j.humain && j.vivant), appels = c.paroles + c.passes + c.sondages;
  const parti = E.sel != null && !E.H.some(h => h.n === E.sel); if (parti) E.sel = null;
  $('etat').textContent = d.finie ? 'Partie finie.' : !d.debat ? 'Hors débat : nuit, vote ou attente.' : d.attendu ? `${d.attendu} a la parole.` : `Débat en cours, ${pl(d.paroles, 'message')} sur ${d.max_paroles} au plus.`;
  $('compte').innerHTML = [[appels, 'appels au LLM'], [c.paroles, 'prises de parole'], [c.passes, `« je passe », soit ${appels ? pc(c.passes / appels) : '0 %'} des appels`], ...(c.sondages ? [[c.sondages, 'sondages']] : [])].map(([n, t]) => `<div><b>${n}</b>${t}</div>`).join('');
  // en direct, on ne reste pas sur un joueur éliminé : il n'a plus de mesures
  if (!d.joueurs.some(j => j.nom === E.joueur && !j.humain && (j.vivant || E.sel != null || d.finie))) E.joueur = (d.joueurs.find(j => j.nom === d.attendu) || ia[0] || d.joueurs[0]).nom;
  grille(); fil(); fiche(); reseau();
}
function grille() {
  const s = $('grille'), W = s.clientWidth || 700, L = E.etat.joueurs.filter(j => !j.humain), g0 = W < 560 ? 74 : 110, hl = 28, C = colonnes().slice(-Math.floor((W - g0) / 18)), l = Math.min(26, (W - g0) / Math.max(C.length, 1)), H = L.length * hl; let g = '';
  L.forEach((j, r) => {
    const y = r * hl; g += `<text x="0" y="${y + 19}" data-j="${esc(j.nom)}" style="cursor:pointer;${j.vivant ? '' : 'opacity:.45;text-decoration:line-through;'}${j.nom === E.joueur ? 'fill:var(--rose)' : ''}">${esc(j.nom.length > (W < 560 ? 8 : 13) ? j.nom.slice(0, W < 560 ? 7 : 12) + '…' : j.nom)}</text>`;
    C.forEach((h, i) => {
      const x = g0 + i * l, q = h.lignes[j.nom], cx = x + l / 2, cy = y + hl / 2; if (!q) return;
      g += `<rect x="${x + 1}" y="${y + 1}" width="${l - 2}" height="${hl - 2}" rx="3" fill="color-mix(in srgb,var(--rose) ${Math.round(q.P * 100)}%,var(--vide))" data-n="${h.n}" data-j="${esc(j.nom)}"/>`;
      if (h.decision.decision === 'parler' && h.decision.joueur === j.nom) {
        const e = E.evt[h.decision.id], co = q.P > .55 ? 'var(--surrose)' : 'var(--ink)';
        g += `<g pointer-events="none">` + (e === 'message' ? `<circle cx="${cx}" cy="${cy}" r="4.5" fill="${co}"/>` : e === 'passe' ? `<path d="M${cx - 4} ${cy - 4}l8 8M${cx + 4} ${cy - 4}l-8 8" stroke="${co}" stroke-width="2.5"/>` : `<circle cx="${cx}" cy="${cy}" r="4.5" fill="none" stroke="${co}" stroke-width="2"/>`) + '</g>';
      }
    });
  });
  const k = C.findIndex(h => h.n === E.sel); if (k >= 0) g += `<rect x="${g0 + k * l}" y="0" width="${l}" height="${H}" fill="none" stroke="var(--ink)" stroke-width="2" rx="4" pointer-events="none"/>`;
  if (!C.length) g += `<text x="${g0}" y="19" style="font-weight:400">Le débat n’a pas encore commencé.</text>`;
  s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`); s.innerHTML = g; $('direct').hidden = E.sel == null;
}
const DIT = {
  phase: h => h.phase === 'debat' ? 'Le débat est ouvert.' : 'Le débat est fermé.', vote: h => h.cible ? `${h.auteur} vote contre ${h.cible}.` : `${h.auteur} retire son vote.`, elimination: h => `${h.joueur} est éliminé·e.`,
  interet: h => `${h.joueur} s’intéresse à ${h.pour} (${pc(h.force ?? 1)}).`, information: h => `${h.joueur} a quelque chose à révéler.`, passe: h => `${h.joueur} passe.`, tic: () => 'Après un silence',
};
function fil() {
  const f = $('fil'), haut = f.scrollTop; f.innerHTML = E.H.slice(-200).reverse().map(h => {
    const d = h.decision, qui = d.decision === 'parler' && h.lignes ? `→ parole à ${d.joueur} (${pc(d.envie)}) : ${d.raisons.join(' ; ')}` : d.decision === 'clore' ? `→ à clore : ${d.raison}` : '';
    const c = h.type === 'message' ? `${h.prive ? `<span class="prive">Privé, vu par ${esc(h.prive.join(', '))}</span><br>` : ''}<b>${esc(h.auteur)}</b> ${esc(h.texte)}` : `<span class="evt">${esc(DIT[h.type]?.(h) ?? h.type)}</span>`;
    return `<li class="${h.n === E.sel ? 'choisi' : ''}">${h.lignes ? `<button data-n="${h.n}" data-j="${esc(d.joueur ?? E.joueur)}">` : ''}${c}<small>${heure(h.t)}${qui ? ' ' + esc(qui) : ''}</small>${h.lignes ? '</button>' : ''}</li>`;
  }).join(''); f.scrollTop = haut;
}
const phrase = k => { const t = String(E.reseau.signaux[k] || k); return t[0].toUpperCase() + t.slice(1); }, virgule = x => x.toFixed(2).replace('.', ',');
const mesure = () => E.etat && E.joueur ? figee()?.lignes[E.joueur] : null;       // dernière mesure du joueur affiché
function fiche() {
  const d = E.etat, j = d.joueurs.find(x => x.nom === E.joueur), h = figee(), q = mesure(), cles = Object.keys(E.reseau.signaux);
  $('qui').textContent = j.nom; const o = d.joueurs.filter(x => !x.humain).map(x => `<option>${esc(x.nom)}</option>`).join(''); if ($('choix').dataset.h !== o) { $('choix').innerHTML = o; $('choix').dataset.h = o; } $('choix').value = j.nom;
  $('avis').textContent = q ? `${pc(q.P)} d’envie de parler ${E.sel == null ? 'au dernier événement' : `à ${heure(h.t)}`}. Il faut dépasser 50 % pour prendre la parole.` : j.vivant ? 'Pas encore de mesure pour ce joueur.' : 'Ce joueur est éliminé.';
  if (!glisse) { $('sens').value = j.sensibilite; $('sensv').textContent = pc(j.sensibilite); } $('sens').disabled = d.finie;
  const actifs = q ? q.X.map((x, i) => [x, i]).filter(([x]) => x >= .005) : [], n = cles.length - actifs.length;
  $('signaux').innerHTML = actifs.map(([x, i]) => `<div class="lig"><span>${esc(phrase(cles[i]))}</span><span class="b"><i class="${E.reseau.signe[i] < 0 ? 'f' : ''}" style="width:${x * 100}%"></i></span><b>${virgule(x)}</b></div>`).join('') + (q ? `<p class="doux">${actifs.length ? (n > 1 ? `${n} autres signaux` : `${n} autre signal`) : 'Tous les signaux sont'} à zéro.</p>` : '');
}

// ----- le réseau, avec ou sans partie -----
const calme = () => { const n = Object.keys(E.reseau.signaux).length; return { X: Array(n).fill(0), A: E.reseau.importances ?? Array(n).fill(.5), S: .5 }; };
function reseau() {
  if (!E.reseau) return;
  const q = mesure(), c = E.essai ?? q ?? calme(), vue = $('vue').value, P = score(E.reseau.p, c.X, c.X.map(() => 1), c.A, c.S), poids = E.reseau.p, C = tailles(poids);
  $('legende').textContent = `${pl(c.X.length, 'signal').replace('signals', 'signaux')}, ${C.length ? C.map(n => pl(n, 'neurone')).join(' puis ') : 'aucune couche cachée'}, ${nbPoids(poids).toLocaleString('fr-FR')} poids. ` + (vue === 'poids' ? 'Plus un trait est épais, plus la liaison est forte. Cette vue ne dépend pas de la partie.' : 'Les traits montrent ce qui s’écarte d’une situation calme.');
  $('cle').hidden = vue === 'poids'; $('suivre').hidden = !(E.essai && q); $('suivre').textContent = `Revenir à ${E.joueur}`;
  $('essai').innerHTML = `<b>${pc(P)} d’envie de parler</b>, ${P > .5 ? 'il prendrait la parole' : 'il resterait silencieux'}. <span class="doux">${E.essai ? 'Essai aux curseurs.' : q ? `Valeurs de ${esc(E.joueur)}.` : 'Situation calme.'}</span>`;
  curseurs(c); schema(c, vue);
}
function curseurs(c) {
  const cles = Object.keys(E.reseau.signaux), u = $('curseurs'), h = JSON.stringify([E.reseau.signaux, E.reseau.signe]);
  if (u.dataset.h !== h) {                          // on ne recrée les curseurs que si la liste des signaux change
    u.dataset.h = h; if (E.essai && E.essai.X.length !== cles.length) { E.essai = null; c = calme(); }
    u.innerHTML = [...cles.map((k, i) => [phrase(k), i, E.reseau.signe[i] < 0]), ['Sensibilité du joueur', 'S', false]].map(([t, i, f]) => `<label class="cur${f ? ' f' : ''}"><span>${esc(t)}</span><input type="range" min="0" max="1" step="0.01" data-i="${i}"><b></b></label>`).join('');
  }
  for (const e of u.querySelectorAll('input')) { const v = e.dataset.i === 'S' ? c.S : c.X[e.dataset.i]; if (e !== document.activeElement || Math.abs(e.value - v) > .006) e.value = v; e.nextElementSibling.textContent = virgule(v); }
}
const COURT = { interpelle: 'Interpellé', accuse: 'Accusé', votes: 'Votes', sujet: 'Sujet suivi', information: 'À révéler', silence: 'Silence', attente: 'Attente', fin_proche: 'Fin proche', vient_de_parler: 'Vient de parler' };
function schema({ X, A, S }, vue) {
  const p = E.reseau.p, M1 = X.map(() => 1), J = trajet(null, p, X, M1, A, S), signal = vue === 'signal', T = signal ? J.T : liaisons(p, A).T, C = tailles(p), s = $('n'), W = s.clientWidth || 600, cles = Object.keys(E.reseau.signaux), V = [...X, S];
  const court = k => COURT[k] ?? (k[0].toUpperCase() + k.slice(1)).replaceAll('_', ' '), place = Math.min(230, W * .4), noms = [...cles.map(court), 'Sensibilité'], xe = Math.min(place, Math.max(...noms.map(n => n.length)) * 8.2 + 26), lettres = Math.floor((xe - 24) / 7.6);
  const nc = C.length, Ht = Math.max(360, noms.length * 20, Math.min(1400, Math.max(...C, 1) * 16)), xs = W - 34, x = l => l < 0 ? xe : l === nc ? xs : xe + (xs - xe) * (l + 1) / (nc + 1), pas = l => Math.min(Math.max(23, Ht / 26), (Ht - 20) / C[l]), re = Math.min(8, (Ht - 32) / noms.length / 2 - 1.5);
  const y = (l, k) => l < 0 ? 16 + k * (Ht - 32) / (noms.length - 1) : l === nc ? Ht / 2 : Ht / 2 + (k - (C[l] - 1) / 2) * pas(l), col = v => !signal ? 'var(--ink)' : v > 0 ? 'var(--rose)' : 'var(--brun)', mini = signal ? .6 : .05; let g = '';
  T.forEach((M, l) => {
    const m = Math.max(mini, ...M.flat().map(Math.abs)), t = []; M.forEach((a, j) => a.forEach((v, k) => { const f = Math.abs(v) / m; if (f >= .07) t.push([f, j, k, v]); })); t.sort((a, b) => b[0] - a[0]);
    for (const [f, j, k, v] of t.slice(0, 260).reverse()) { const x1 = x(l - 1), x2 = x(l), y1 = y(l - 1, j), y2 = y(l, k), q = (x2 - x1) * .45; g += `<path d="M${x1} ${y1}C${x1 + q} ${y1} ${x2 - q} ${y2} ${x2} ${y2}" fill="none" stroke="${col(v)}" stroke-width="${(f * (signal ? 6 : 4)).toFixed(1)}" opacity="${((signal ? .25 : .08) + .6 * f).toFixed(2)}"/>`; }
  });
  noms.forEach((n, j) => { g += `<g><title>${esc(j < cles.length ? phrase(cles[j]) : n)} : ${virgule(V[j])}</title><text x="${xe - 14}" y="${y(-1, j) + 5}" text-anchor="end">${esc(n.length > lettres ? n.slice(0, lettres - 1) + '…' : n)}</text><circle cx="${xe}" cy="${y(-1, j)}" r="${re}" fill="var(--bg)" stroke="${E.reseau.signe[j] < 0 ? 'var(--brun)' : 'var(--ink)'}" stroke-width="2"/><circle cx="${xe}" cy="${y(-1, j)}" r="${re * Math.sqrt(V[j])}" fill="${E.reseau.signe[j] < 0 ? 'var(--brun)' : 'var(--ink)'}"/></g>`; });
  C.forEach((H, l) => { const z = T[l + 1].map(a => a.reduce((u, v) => u + v, 0)), m = Math.max(mini, ...z.map(Math.abs)), r = Math.min(8, pas(l) / 2 - 1); z.forEach((v, k) => { g += `<circle cx="${x(l)}" cy="${y(l, k)}" r="${r}" fill="var(--bg)" stroke="var(--ink)" stroke-width="1.5"/><circle cx="${x(l)}" cy="${y(l, k)}" r="${r * Math.sqrt(Math.abs(v) / m)}" fill="${col(v)}"/>`; }); });
  const oui = J.P > .5; g += `<circle cx="${xs}" cy="${Ht / 2}" r="30" fill="${oui ? 'var(--rose)' : 'var(--bg)'}" stroke="${oui ? 'var(--rose)' : 'var(--ink)'}" stroke-width="2"/><text x="${xs}" y="${Ht / 2 + 5}" text-anchor="middle" style="fill:${oui ? 'var(--surrose)' : 'var(--ink)'}">${pc(J.P)}</text>`;
  s.setAttribute('height', Ht); s.setAttribute('viewBox', `0 0 ${W} ${Ht}`); s.innerHTML = g;
}
function apprentissage() {
  const r = E.reseau, n = r.oui + r.non, pret = n >= r.minimum && Math.min(r.oui, r.non) >= 4;
  $('appris').textContent = `${pl(n, 'retour')} : ${r.oui} fois le joueur voulait parler, ${r.non} fois il a passé.` + (pret ? '' : ` Il faut au moins ${r.minimum} retours, dont 4 de chaque sorte, pour entraîner.`);
  $('entrainer').disabled = !pret; $('version').innerHTML = [...new Set([...r.versions, r.version])].map(v => `<option value="${v}">${v ? `Version ${v}` : 'Réseau de départ'}</option>`).join(''); $('version').value = r.version;
}

// ----- actions -----
const choisir = (n, j) => { E.sel = n; if (j) E.joueur = j; dessiner(); };
document.addEventListener('click', e => { const b = e.target.closest?.('[data-n],[data-j]'); if (!b || !E.etat) return; choisir(b.dataset.n ? +b.dataset.n : E.sel, b.dataset.j); });
$('direct').onclick = () => choisir(null);
$('partie').onchange = e => { E.suivre = !e.target.value; if (e.target.value) changer(e.target.value); boucle(); };
$('choix').onchange = e => choisir(E.sel, e.target.value);
$('sens').oninput = e => { glisse = true; $('sensv').textContent = pc(e.target.value); };
$('sens').onchange = async e => { try { await appel(`parties/${E.id}/joueurs`, { nom: E.joueur, sensibilite: +e.target.value }); } catch (x) { $('etat').textContent = x.message; } glisse = false; boucle(); };
const agir = async (f, ok) => { $('entrainer').disabled = true; $('msg').textContent = 'En cours…'; try { $('msg').textContent = ok(await f()); } catch (x) { $('msg').textContent = x.message; } await chargerReseau().catch(() => 0); apprentissage(); if (E.etat) fiche(); reseau(); };
$('entrainer').onclick = () => agir(() => appel('apprendre', {}), r => r.appris ? `Réseau entraîné sur ${pl(r.retours, 'retour')} : version ${r.version}.` : `Pas d’entraînement : ${r.raison}.`);
$('version').onchange = e => agir(() => appel('version', { version: +e.target.value }), r => r.version ? `Version ${r.version} en service.` : 'Réseau de départ en service.');
$('curseurs').oninput = e => {
  const i = e.target.dataset.i, c = E.essai ?? mesure() ?? calme(); E.essai = { X: [...c.X], A: c.A, S: c.S };      // on part des valeurs affichées
  if (i === 'S') E.essai.S = +e.target.value; else E.essai.X[i] = +e.target.value;
  $('vue').value = 'signal'; reseau();
};
$('vue').onchange = reseau;
$('calme').onclick = () => { E.essai = calme(); reseau(); };
$('suivre').onclick = () => { E.essai = null; $('vue').value = 'signal'; reseau(); };
$('porte').onsubmit = e => { e.preventDefault(); sessionStorage.setItem('jeton', $('jeton').value); $('jeton').value = ''; boucle(); };
$('grille').addEventListener('pointermove', e => {
  const b = e.target.closest('rect[data-n]'), u = $('bulle'); if (!b) { u.hidden = true; return; }
  const h = E.H.find(h => h.n === +b.dataset.n), q = h?.lignes?.[b.dataset.j]; if (!q) return;
  u.textContent = `${b.dataset.j}, ${heure(h.t)} : ${pc(q.P)}`; u.hidden = false; u.style.left = Math.min(e.clientX + 14, innerWidth - u.offsetWidth - 8) + 'px'; u.style.top = e.clientY + 16 + 'px';
});
$('grille').addEventListener('pointerleave', () => { $('bulle').hidden = true; });
let largeur = 0; new ResizeObserver(() => { if (innerWidth !== largeur && E.reseau) { largeur = innerWidth; if (E.etat) dessiner(); else reseau(); } }).observe(document.body);
document.addEventListener('visibilitychange', () => { if (!document.hidden) boucle(); });
boucle();
