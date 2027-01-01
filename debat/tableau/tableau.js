// Tableau de bord d'Awaike. moteur.js fournit score(), trajet(), liaisons() et tailles() pour le réseau.
// Un service qui annonce « formule » note avec la formule, corrigée ou non par un réseau ; un autre fournit un réseau « p », comme avant.
// Le service pousse chaque changement (GET /flux) ; les signaux viennent de GET /reseau : ni leur nombre ni leurs noms ne sont supposés ici.
const $ = i => document.getElementById(i), $$ = s => document.querySelectorAll(s), esc = x => String(x).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), pc = x => `${Math.round(x * 100)}\u00a0%`;
const pl = (n, m, p = m + 's') => `${n.toLocaleString('fr-FR')} ${n > 1 ? p : m}`, virgule = x => x.toFixed(2).replace('.', ','), moyenne = L => L.reduce((a, b) => a + b, 0) / L.length;
const duree = s => s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : s < 172800 ? `${Math.round(s / 3600)} h` : `${Math.round(s / 86400)} jours`;
const E = { voulue: '', id: null, H: [], etat: null, service: null, parties: [], reseau: null, sel: null, joueur: null, evt: {}, essai: null, onglet: 'direct', filtre: 'tout', ecart: 0 };
// voulue : partie choisie ('' = suivre celle en cours) ; sel : numéro d'événement figé (null = direct) ; essai : { X, A, S } réglés aux curseurs

// ----- échanges avec le service -----
const entetes = () => { const j = sessionStorage.getItem('jeton'); return j ? { Authorization: `Bearer ${j}` } : {}; };
async function appel(chemin, corps) {
  const r = await fetch(chemin, { method: corps ? 'POST' : 'GET', body: corps && JSON.stringify(corps), headers: entetes() });
  const d = await r.json(); if (!r.ok) throw Object.assign(Error(d.erreur), { code: r.status }); return d;
}
let ligne = null, essais = 0, prochain = 0;
function lien(ok, t) { $('lien').className = ok ? 'ok' : ''; $('lien').lastElementChild.textContent = t; }
async function ecouter() {                         // une seule connexion ouverte à la fois ; elle se rétablit toute seule
  ligne?.abort(); clearTimeout(prochain); const moi = ligne = new AbortController(); let veille = 0;
  const vivant = () => { clearTimeout(veille); veille = setTimeout(() => moi.abort(), 40000); };       // plus aucun signe de vie : on relance
  try {
    vivant();
    const connue = !E.voulue || E.voulue === E.id ? E.id ?? '' : '', r = await fetch(`flux?partie=${E.voulue}&connue=${connue}&depuis=${connue ? E.H.at(-1)?.n ?? 0 : 0}`, { headers: entetes(), signal: moi.signal });
    if (!r.ok) throw Object.assign(Error((await r.json()).erreur), { code: r.status });
    const lecteur = r.body.pipeThrough(new TextDecoderStream()).getReader(); let reste = '';
    for (;;) {
      const { value, done } = await lecteur.read(); if (done) throw Error('fin'); vivant();
      const L = (reste + value).split('\n\n'); reste = L.pop();
      for (const l of L) if (l.startsWith('data: ') && moi === ligne) { essais = 0; lien(true, 'En direct'); recevoir(JSON.parse(l.slice(6))); }
    }
  } catch (e) {
    clearTimeout(veille); if (moi !== ligne) return;
    if (e.code === 401) { $('porte').hidden = false; document.querySelector('main').hidden = $('onglets').hidden = $('choixPartie').hidden = true; return lien(false, sessionStorage.getItem('jeton') ? 'Clé incorrecte.' : 'Ce service demande une clé.'); }
    lien(false, e.code ? e.message : 'Connexion perdue, nouvel essai…'); prochain = setTimeout(ecouter, Math.min(10000, 500 * 2 ** essais++));
  }
}
async function recevoir({ service, parties, suivi }) {
  const r = E.reseau, modele = suivi?.modele, version = modele ? suivi.version : service.version, appris = modele ? suivi.apprentissage : service.retours;
  const change = !r || version !== r.version || (modele ?? r.modele) !== r.modele || (E.onglet === 'appris' && appris !== r.oui + r.non + (modele ? r.choix : 0)); E.modele = modele ?? E.modele;
  E.service = service; E.parties = parties; E.ecart = service.maintenant - Date.now() / 1000;
  if ((suivi?.partie ?? null) !== E.id) changer(suivi?.partie ?? null);
  if (suivi) {
    const deja = new Set(E.H.map(h => h.n));        // jamais deux fois le même événement
    for (const h of suivi.historique) if (!deja.has(h.n)) { E.H.push(h); if (h.reponse_a) E.evt[h.reponse_a] = h.type; }
    if (E.H.length > 600) E.H.splice(0, E.H.length - 600);
  }
  E.etat = suivi; if (change) await chargerReseau().catch(() => 0); if (!E.reseau) return;
  $('porte').hidden = true; document.querySelector('main').hidden = $('onglets').hidden = $('choixPartie').hidden = false; dessiner();
}
let demande = null;
const chargerReseau = () => demande ??= appel('reseau' + (E.modele ? `?modele=${E.modele}` : '')).then(r => { if (E.essai && E.essai.X.length !== Object.keys(r.signaux).length) E.essai = null; E.reseau = r; }).finally(() => { demande = null; });
const changer = id => Object.assign(E, { id, H: [], etat: null, sel: null, joueur: null, evt: {} });

// ----- calculs -----
const colonnes = () => E.H.filter(h => h.lignes), figee = () => { const C = colonnes(); return C.find(h => h.n === E.sel) || C.at(-1); };
const heure = t => { const s = Math.max(0, Math.round(t - (E.H[0]?.t ?? t))); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
const maintenant = () => Date.now() / 1000 + E.ecart;
const depuisDernier = () => { const t = E.H.at(-1)?.t, d = maintenant() - t; return d >= -5 && d < 86400 ? Math.max(0, d) : null; };      // null : l'application fournit sa propre horloge
function bilan() {                                // tout ce qui se déduit des événements affichés
  const J = Object.fromEntries(E.etat.joueurs.map(j => [j.nom, { paroles: 0, messages: 0, passes: 0, delais: [], accuse: 0 }])), donne = {}, M = {}; let consultes = 0, attente = null;
  for (const h of E.H) {
    if (h.reponse_a && donne[h.reponse_a]) { const q = donne[h.reponse_a]; J[q.j].delais.push(h.t - q.t); J[q.j][h.type === 'message' ? 'paroles' : 'passes']++; attente = null; }
    if (h.type === 'message' && !h.prive) {
      J[h.auteur].messages++; if (h.lignes) consultes += Object.keys(h.lignes).length;
      for (const [c, ton] of Object.entries(h.vise ?? {})) { ((M[h.auteur] ??= {})[c] ??= {})[ton] = (M[h.auteur][c][ton] ?? 0) + 1; if (ton === 'accuse' && J[c]) J[c].accuse++; }
    }
    if (h.decision.decision === 'parler' && h.lignes) { donne[h.decision.id] = { t: h.t, j: h.decision.joueur }; attente = h; }
  }
  return { J, M, consultes, attente: E.etat.attendu ? attente : null, delais: Object.values(J).flatMap(j => j.delais) };
}
const calme = () => { const n = Object.keys(E.reseau.signaux).length; return { X: Array(n).fill(0), A: E.reseau.importances ?? Array(n).fill(.5), S: .5 }; };
// même calcul que moteur.Cerveau.notes : la formule, puis la correction apprise, qui compare le joueur aux autres candidats
const plusFort = L => Math.max(...L), leves = X => { const Y = [...X]; for (const [f, L] of E.reseau.leve) if (L.length) Y[f] *= 1 - plusFort(L.map(i => X[i])); return Y; };
const formule = c => { const s = E.reseau.signe; return 12 * ((1 - c.X.reduce((r, x, i) => s[i] > 0 ? r * (1 - x * c.A[i]) : r, 1)) * c.X.reduce((r, x, i) => s[i] < 0 ? r * (1 - x * Math.min(1, 1.1 * c.A[i])) : r, 1) - (.8 - .6 * c.S)); };
function note(c, autres) {
  const L = [c, ...autres].map(x => ({ ...x, X: leves(x.X) })), N = L.map(formule), k = E.reseau.correction, [moi, ...eux] = L; if (!k) return N[0];
  const z = [...moi.X, ...moi.X.map((x, i) => eux.length ? x - moyenne(eux.map(a => a.X[i])) : 0), eux.length ? Math.max(-1, Math.min(1, (N[0] - plusFort(N.slice(1))) / 6)) : 0];
  return N[0] + k.v[0] + z.reduce((a, x, i) => a + x * k.W[i], 0) + k.V.reduce((a, v, j) => a + v * Math.tanh(k.u[j] + z.reduce((b, x, i) => b + x * k.U[i][j], 0)), 0);
}
const autour = () => E.reseau.correction && mesure() ? Object.entries(figee().lignes).filter(([j]) => j !== E.joueur).map(([, q]) => q) : [];
const envie = (c, autres = []) => E.reseau.formule ? 1 / (1 + Math.exp(-note(c, autres))) : score(E.reseau.p, c.X, c.X.map(() => 1), c.A, c.S), appelsDe = c => c.paroles + c.passes + c.sondages;
function alertes(b) {
  const L = [], d = E.etat, c = d?.compte, repos = envie(calme());
  if (repos > .4) L.push(['Réseau anormal', `même quand rien ne se passe, l'envie de parler est de ${pc(repos)}. Elle devrait être proche de 0 %. Reviens au réseau de départ ou relance un entraînement.`]);
  if (d && !d.finie) {
    const t = depuisDernier(), n = appelsDe(c), ia = d.joueurs.filter(j => !j.humain && j.vivant), dits = Object.values(b.J).reduce((a, j) => a + j.paroles, 0);
    if (d.attendu && t > 30) L.push([`${d.attendu} ne répond pas`, `la parole lui est donnée depuis ${duree(t)}. Le LLM est lent, ou l'application n'a pas envoyé sa réponse.`]);
    if (d.debat && !d.attendu && t > 60) L.push(['Débat figé', `aucun événement depuis ${duree(t)}. L'application doit envoyer « tic » après le délai indiqué.`]);
    if (n >= 8 && c.passes / n > .5) L.push(['Beaucoup de réveils pour rien', `${pc(c.passes / n)} des joueurs réveillés passent. Baisse leur sensibilité, ou entraîne le réseau.`]);
    if (c.paroles >= 25 && !c.passes) L.push(['Personne ne passe jamais', "vérifie que le prompt autorise le LLM à passer. Sans cela, le réseau n'apprend rien."]);
    if (dits >= 10 && ia.length > 3) for (const j of ia) if (b.J[j.nom].paroles / dits > .4) L.push([`${j.nom} monopolise la parole`, `${pc(b.J[j.nom].paroles / dits)} des prises de parole. Baisse sa sensibilité dans l'onglet Joueurs.`]);
    if (dits >= 3 * ia.length) for (const j of ia) if (!b.J[j.nom].paroles) L.push([`${j.nom} n'a jamais parlé`, `sa sensibilité est de ${pc(j.sensibilite)}.`]);
  }
  return L;
}

// ----- dessin : au plus une fois par image, et seulement l'onglet visible -----
let prevu = false; const dessiner = () => { if (!prevu) { prevu = true; requestAnimationFrame(() => { prevu = false; if (E.reseau) tout(); }); } };
const poser = (e, h) => { if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } };                 // ne touche à la page que si le contenu change
function tout() {
  const d = E.etat; for (const e of $$('.avec')) e.hidden = !d; for (const e of $$('.sans')) e.hidden = !!d;
  for (const b of $$('[data-o]')) b.setAttribute('aria-selected', b.dataset.o === E.onglet); for (const s of $$('main>section')) s.hidden = s.id !== `v-${E.onglet}`;
  poser($('partie'), '<option value="">Suivre la partie en cours</option>' + E.parties.map(p => `<option value="${esc(p.partie)}">${p.essai ? 'Démonstration' : 'Partie'} ${esc(p.partie.slice(0, 6))}${p.finie ? ' (finie)' : ''}</option>`).join('')); $('partie').value = E.voulue;
  $('demo').disabled = E.parties.some(p => p.essai && !p.finie);
  if (d) {
    if (E.sel != null && !E.H.some(h => h.n === E.sel)) E.sel = null;
    // en direct, on ne reste pas sur un joueur éliminé : il n'a plus de mesures
    if (!d.joueurs.some(j => j.nom === E.joueur && !j.humain && (j.vivant || E.sel != null || d.finie))) { const L = d.joueurs.filter(j => !j.humain); E.joueur = (L.find(j => j.nom === d.attendu) || L.find(j => j.vivant) || L[0] || d.joueurs[0]).nom; }
  }
  const b = d && bilan(); poser($('alertes'), alertes(b).map(([t, x]) => `<li><b>${esc(t)} :</b> ${esc(x)}</li>`).join(''));
  if (E.onglet === 'direct' && d) direct(b); else if (E.onglet === 'joueurs' && d) joueurs(b); else if (E.onglet === 'reseau') reseau(); else if (E.onglet === 'appris') apprentissage(); else if (E.onglet === 'service') service();
}

function direct(b) {
  const d = E.etat, c = d.compte, n = appelsDe(c), h = figee();
  poser($('compte'), [[n, n > 1 ? 'appels au LLM' : 'appel au LLM'], [c.paroles, c.paroles > 1 ? 'prises de parole' : 'prise de parole'], [c.passes, `« je passe », soit ${n ? pc(c.passes / n) : '0 %'} des appels`], ...(c.sondages ? [[c.sondages, 'sondages']] : []),
    [Math.max(0, b.consultes - n), 'appels évités, par rapport à interroger chaque joueur après chaque message'], [b.delais.length ? duree(moyenne(b.delais)) : '–', 'pour répondre, en moyenne'], [Object.keys(d.votes).length, Object.keys(d.votes).length > 1 ? 'votes en cours' : 'vote en cours']].map(([v, t]) => `<div><b>${v}</b>${t}</div>`).join(''));
  $('avance').firstElementChild.style.width = `${100 * Math.min(1, d.paroles / d.max_paroles)}%`; $('avancet').textContent = `${pl(d.paroles, 'message')} dans ce débat, ${d.max_paroles} au plus.`;
  horloge();
  const L = h ? Object.entries(h.lignes).sort((x, y) => y[1].P - x[1].P) : [];
  poser($('rang'), L.map(([j, q]) => `<button class="rg" data-j="${esc(j)}" title="Voir ${esc(j)}"><span>${esc(j)}</span><span class="jauge"><i class="${q.P > .5 ? 'oui' : ''}" style="width:${(q.P * 100).toFixed(1)}%"></i></span><b>${pc(q.P)}</b></button>`).join('') || '<p class="doux">Les mesures commencent à l’ouverture du débat.</p>');
  grille(); fil(); $('direct').hidden = E.sel == null; $('instant').textContent = E.sel != null && h ? `Instant figé : ${heure(h.t)}` : ''; $('apres').disabled = E.sel == null; $('avant').disabled = colonnes().length < 2;
}
function horloge() {
  const d = E.etat; if (!d || E.onglet !== 'direct') return; const t = depuisDernier(), s = t == null ? '' : ` depuis ${duree(t)}`;
  $('parole').textContent = d.finie ? 'Partie finie' : !d.debat ? 'Hors débat : nuit, vote ou attente' : d.attendu ? `${d.attendu} a la parole${s}` : `Silence${s}`;
}
setInterval(() => { if (E.reseau && !document.hidden) { horloge(); if (E.etat) poser($('alertes'), alertes(bilan()).map(([t, x]) => `<li><b>${esc(t)} :</b> ${esc(x)}</li>`).join('')); } }, 1000);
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
  s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`); s.innerHTML = g;
}
const DIT = {
  phase: h => h.phase === 'debat' ? 'Le débat est ouvert.' : 'Le débat est fermé.', vote: h => h.cible ? `${h.auteur} vote contre ${h.cible}.` : `${h.auteur} retire son vote.`, elimination: h => `${h.joueur} est éliminé·e.`,
  interet: h => `${h.joueur} s’intéresse à ${h.pour} (${pc(h.force ?? 1)}).`, information: h => `${h.joueur} a quelque chose à révéler.`, passe: h => `${h.joueur} passe.`, tic: () => 'Après un silence',
};
function fil() {
  const f = $('fil'), haut = f.scrollTop, hauteur = f.scrollHeight, q = $('cherche').value.trim().toLowerCase(), garde = h => (E.filtre === 'tout' || (E.filtre === 'prive' ? h.prive : h.type === E.filtre)) && (!q || `${h.auteur ?? ''} ${h.joueur ?? ''} ${h.texte ?? ''}`.toLowerCase().includes(q));
  for (const b of $$('[data-f]')) b.setAttribute('aria-pressed', b.dataset.f === E.filtre);
  const avant = f.dataset.h; poser(f, E.H.filter(garde).slice(-200).reverse().map(h => {
    const d = h.decision, qui = d.decision === 'parler' && h.lignes ? `→ parole à ${d.joueur} (${pc(d.envie)}) : ${d.raisons.join(' ; ')}` : d.decision === 'clore' ? `→ à clore : ${d.raison}` : '';
    const c = h.type === 'message' ? `${h.prive ? `<span class="prive">Privé, vu par ${esc(h.prive.join(', '))}</span><br>` : ''}<b>${esc(h.auteur)}</b> ${esc(h.texte)}` : `<span class="evt">${esc(DIT[h.type]?.(h) ?? h.type)}</span>`;
    return `<li class="${h.n === E.sel ? 'choisi' : ''}">${h.lignes ? `<button data-n="${h.n}" data-j="${esc(d.joueur ?? E.joueur)}">` : ''}${c}<small>${heure(h.t)}${qui ? ' ' + esc(qui) : ''}</small>${h.lignes ? '</button>' : ''}</li>`;
  }).join('') || '<li class="evt">Rien à afficher avec ce filtre.</li>');
  if (avant !== f.dataset.h) f.scrollTop = haut > 4 ? haut + f.scrollHeight - hauteur : 0;       // qui relit le passé n'est pas dérangé par les nouveautés
}

// ----- joueurs -----
const phrase = k => { const t = String(E.reseau.signaux[k] || k); return t[0].toUpperCase() + t.slice(1); };
const mesure = () => E.etat && E.joueur ? figee()?.lignes[E.joueur] : null;       // mesure du joueur affiché, à l'instant affiché
function courbe(L, W = 90, H = 24, c = 'var(--rose)') { const x = i => 2 + i * (W - 4) / Math.max(1, L.length - 1), y = v => H - 3 - v * (H - 6); return `<svg width="${W}" height="${H}" aria-hidden="true">${L.length > 1 ? `<path d="M${L.map((v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join('L')}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>` : ''}</svg>`; }
function joueurs(b) {
  const d = E.etat, C = colonnes(), f = figee(), jusque = C.filter(h => h.n <= (f?.n ?? 0)).slice(-40), total = Object.values(b.J).reduce((a, j) => a + j.messages, 0), corps = $('table').tBodies[0];
  poser($('table').tHead, `<tr><th>Joueur</th><th class="nb">Envie</th><th>Évolution</th><th>Sensibilité</th><th class="nb">Messages</th><th class="nb">Part</th><th class="nb">Passes</th><th class="nb">Accusé</th><th class="nb">Votes contre</th><th class="nb">Réponse</th></tr>`);
  const noms = JSON.stringify([E.id, d.joueurs.map(j => j.nom)]);
  if (corps.dataset.h !== noms) { corps.dataset.h = noms; corps.innerHTML = d.joueurs.map(j => `<tr><td><button data-j="${esc(j.nom)}">${esc(j.nom)}${j.humain ? ' (humain)' : ''}</button></td><td class="nb"></td><td></td><td>${j.humain ? '' : `<input type="range" min="0" max="1" step="0.05" data-s="${esc(j.nom)}" aria-label="Sensibilité de ${esc(j.nom)}">`}</td>${'<td class="nb"></td>'.repeat(6)}</tr>`).join(''); }
  d.joueurs.forEach((j, i) => {
    const r = corps.rows[i], x = b.J[j.nom], q = f?.lignes[j.nom], t = (k, v) => { if (r.cells[k].textContent !== String(v)) r.cells[k].textContent = v; }, s = r.querySelector('input');
    r.className = `${j.vivant ? '' : 'mort'} ${j.nom === E.joueur ? 'choisi' : ''}`; t(1, q ? pc(q.P) : '–'); poser(r.cells[2], courbe(jusque.map(h => h.lignes[j.nom]?.P).filter(v => v != null)));
    if (s) { s.disabled = d.finie || !j.vivant; if (s !== glisse) s.value = j.sensibilite; }
    t(4, x.messages); t(5, total ? pc(x.messages / total) : '–'); t(6, x.passes); t(7, x.accuse); t(8, Object.entries(d.votes).filter(([, c]) => c === j.nom).length); t(9, x.delais.length ? duree(moyenne(x.delais)) : '–');
  });
  const j = d.joueurs.find(x => x.nom === E.joueur), q = mesure(), cles = Object.keys(E.reseau.signaux);
  $('qui').textContent = j.nom; poser($('choix'), d.joueurs.filter(x => !x.humain).map(x => `<option>${esc(x.nom)}</option>`).join('')); $('choix').value = j.nom;
  $('avis').textContent = q ? `${pc(q.P)} d’envie de parler ${E.sel == null ? 'au dernier événement' : `à ${heure(f.t)}`}. Il faut dépasser 50 % pour prendre la parole.` : j.humain ? 'Joueur humain : jamais désigné.' : j.vivant ? 'Pas encore de mesure pour ce joueur.' : 'Ce joueur est éliminé.';
  const actifs = q ? q.X.map((x, i) => [x, i]).filter(([x]) => x >= .005) : [], n = cles.length - actifs.length;
  poser($('signaux'), actifs.map(([x, i]) => { const f = E.reseau.signe[i] < 0; return `<div class="lig"><span>${esc(phrase(cles[i]))}</span>${courbe(jusque.map(h => h.lignes[j.nom]?.X[i]).filter(v => v != null), 90, 24, f ? 'var(--brun)' : undefined)}<span class="jauge"><i class="${f ? 'f' : 'oui'}" style="width:${x * 100}%"></i></span><b>${virgule(x)}</b></div>`; }).join('') + (q ? `<p class="doux">${actifs.length ? pl(n, 'autre signal', 'autres signaux') : 'Tous les signaux sont'} à zéro.</p>` : ''));
  const ton = $('ton').value, N = d.joueurs.map(x => x.nom), val = (a, c) => { const v = b.M[a]?.[c] ?? {}; return ton ? v[ton] ?? 0 : Object.values(v).reduce((p, q) => p + q, 0); }, mx = Math.max(1, ...N.flatMap(a => N.map(c => val(a, c))));
  poser($('matrice'), `<thead><tr><th></th>${N.map(c => `<th title="${esc(c)}">${esc(c.slice(0, 5))}</th>`).join('')}</tr></thead><tbody>${N.map(a => `<tr><th>${esc(a)}</th>${N.map(c => { const v = val(a, c), f = v / mx; return `<td title="${esc(a)} → ${esc(c)}"${v ? ` style="background:color-mix(in srgb,var(--rose) ${Math.round(15 + 85 * f)}%,var(--vide));${f > .6 ? 'color:var(--surrose)' : ''}"` : ''}>${v || ''}</td>`; }).join('')}</tr>`).join('')}</tbody>`);
}

// ----- le réseau, avec ou sans partie -----
function reseau() {
  const F = E.reseau.formule, a = F ? E.reseau.correction : E.reseau.p0, q = mesure(), c = E.essai ?? q ?? calme(), P = envie(c, autour()); $('vue').querySelector('[value=appris]').disabled = !a; if ($('vue').value === 'appris' && !a) $('vue').value = 'poids'; const vue = $('vue').value, p = E.reseau.p, C = F ? [] : tailles(p);
  $('legende').textContent = F ? `${pl(c.X.length, 'signal', 'signaux')}. ` + (a ? `La formule est corrigée par un réseau de ${pl(a.V.length, 'neurone')}, qui compare les candidats entre eux. ` : 'La formule décide seule : aucun réseau n’a encore prouvé qu’il fait mieux. ') + { poids: 'Plus un trait est épais, plus le signal compte.', signal: 'Les traits montrent ce qui pèse en ce moment.', appris: 'Plus un trait est épais, plus l’entraînement a changé l’effet du signal.' }[vue] : `${pl(c.X.length, 'signal', 'signaux')}, ${C.length ? C.map(n => pl(n, 'neurone')).join(' puis ') : 'aucune couche cachée'}, ${nbPoids(p).toLocaleString('fr-FR')} poids. ` + { poids: 'Plus un trait est épais, plus la liaison est forte. Cette vue ne dépend pas de la partie.', signal: 'Les traits montrent ce qui s’écarte d’une situation calme.', appris: 'Plus un trait est épais, plus l’entraînement a modifié la liaison.' }[vue];
  $('cle').hidden = vue !== 'signal'; $('suivre').hidden = !(E.essai && q); $('suivre').textContent = `Revenir à ${E.joueur}`;
  $('essai').innerHTML = `<b>${pc(P)} d’envie de parler</b>, ${P > .5 ? 'il prendrait la parole' : 'il resterait silencieux'}. <span class="doux">${E.essai ? 'Essai aux curseurs.' : q ? `Valeurs de ${esc(E.joueur)}.` : 'Situation calme.'}</span>`;
  curseurs(c); (F ? schemaFormule : schema)(c, vue); effets();
}
function curseurs(c) {
  const cles = Object.keys(E.reseau.signaux), u = $('curseurs');
  poser(u, [...cles.map((k, i) => [phrase(k), i, E.reseau.signe[i] < 0]), ['Sensibilité du joueur', 'S', false]].map(([t, i, f]) => `<label class="cur${f ? ' f' : ''}"><span>${esc(t)}</span><input type="range" min="0" max="1" step="0.01" data-i="${i}"><b></b></label>`).join(''));
  for (const e of u.querySelectorAll('input')) { const v = e.dataset.i === 'S' ? c.S : c.X[e.dataset.i]; if (e !== document.activeElement || Math.abs(e.value - v) > .006) e.value = v; e.nextElementSibling.textContent = virgule(v); }
}
function effets() {                                // un signal qui pousse : seul et au maximum ; un signal qui retient : face au plus fort des premiers
  const cles = Object.keys(E.reseau.signaux), avec = L => { const c = calme(); for (const i of L) c.X[i] = 1; return envie(c); }, seul = cles.map((_, i) => avec([i])), fort = seul.reduce((m, v, i) => E.reseau.signe[i] > 0 && v > (seul[m] ?? -1) ? i : m, -1);
  $('effett').textContent = `Envie de parler avec un seul signal au maximum, pour un joueur moyen. En situation calme : ${pc(envie(calme()))}. Pour ceux qui retiennent (en brun) : ce qui reste de « ${phrase(cles[fort])} » (${pc(seul[fort])}).`;
  poser($('effets'), cles.map((k, i) => [k, i, E.reseau.signe[i] < 0 ? avec([fort, i]) : seul[i]]).sort((a, b) => E.reseau.signe[b[1]] - E.reseau.signe[a[1]] || b[2] - a[2]).map(([k, i, v]) => `<div class="cur"><span>${esc(phrase(k))}</span><span class="jauge mi"><i class="${E.reseau.signe[i] < 0 ? 'f' : v > .5 ? 'oui' : ''}" style="width:${(v * 100).toFixed(1)}%"></i></span><b>${pc(v)}</b></div>`).join(''));
}
const COURT = { interpelle: 'Interpellé', accuse: 'Accusé', votes: 'Votes', sujet: 'Sujet suivi', information: 'À révéler', silence: 'Silence', attente: 'Attente', fin_proche: 'Fin proche', vient_de_parler: 'Vient de parler', domine: 'Prend la place' };
function schemaFormule(c, vue) {                    // un trait par signal, jusqu'à l'envie de parler
  const s = $('n'), W = s.clientWidth || 600, cles = Object.keys(E.reseau.signaux), n = cles.length, signe = E.reseau.signe, k = E.reseau.correction, X = leves(c.X), P = envie(c, autour());
  const pente = i => k.W[i] + k.V.reduce((a, v, j) => a + v * (1 - Math.tanh(k.u[j]) ** 2) * k.U[i][j], 0);
  const V = cles.map((_, i) => vue === 'appris' ? pente(i) + pente(n + i) : signe[i] * c.A[i] * (vue === 'signal' ? X[i] : 1)), m = Math.max(.05, ...V.map(Math.abs));
  const court = t => COURT[t] ?? (t[0].toUpperCase() + t.slice(1)).replaceAll('_', ' '), place = Math.min(230, W * .4), xe = Math.min(place, Math.max(...cles.map(t => court(t).length)) * 8.2 + 26), lettres = Math.floor((xe - 24) / 7.6), H = Math.max(260, n * 22), xs = W - 34, y = i => 16 + i * (H - 32) / Math.max(1, n - 1); let g = '';
  cles.forEach((t, i) => {
    const f = Math.abs(V[i]) / m, q = (xs - xe) * .45, co = V[i] > 0 ? 'var(--rose)' : 'var(--brun)', x = court(t);
    if (f >= .03) g += `<path d="M${xe} ${y(i)}C${xe + q} ${y(i)} ${xs - q} ${H / 2} ${xs} ${H / 2}" fill="none" stroke="${co}" stroke-width="${(1 + f * 6).toFixed(1)}" opacity="${(.25 + .6 * f).toFixed(2)}"/>`;
    const e = signe[i] < 0 ? 'var(--brun)' : 'var(--ink)'; g += `<g><title>${esc(phrase(t))} : ${virgule(c.X[i])}</title><text x="${xe - 14}" y="${y(i) + 5}" text-anchor="end">${esc(x.length > lettres ? x.slice(0, lettres - 1) + '…' : x)}</text><circle cx="${xe}" cy="${y(i)}" r="8" fill="var(--bg)" stroke="${e}" stroke-width="2"/><circle cx="${xe}" cy="${y(i)}" r="${8 * Math.sqrt(c.X[i])}" fill="${e}"/></g>`;
  });
  const oui = P > .5; g += `<circle cx="${xs}" cy="${H / 2}" r="30" fill="${oui ? 'var(--rose)' : 'var(--bg)'}" stroke="${oui ? 'var(--rose)' : 'var(--ink)'}" stroke-width="2"/><text x="${xs}" y="${H / 2 + 5}" text-anchor="middle" style="fill:${oui ? 'var(--surrose)' : 'var(--ink)'}">${pc(P)}</text>`;
  $('cle').hidden = false; s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`); s.innerHTML = g;
}
function schema({ X, A, S }, vue) {
  const p = E.reseau.p, M1 = X.map(() => 1), J = trajet(null, p, X, M1, A, S), signal = vue === 'signal', T = signal ? J.T : liaisons(p, A, vue === 'appris' ? E.reseau.p0 : null).T, C = tailles(p), s = $('n'), W = s.clientWidth || 600, cles = Object.keys(E.reseau.signaux), V = [...X, S];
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

// ----- apprentissage et service -----
function apprentissage() {
  const r = E.reseau, n = r.oui + r.non, pret = (n >= r.minimum && Math.min(r.oui, r.non) >= 4) || r.choix >= r.minimum_choix, zero = r.formule ? 'La formule seule' : 'Réseau de départ', S = r.suite ?? [], k = 20;
  $('appris').textContent = `${pl(n, 'retour')} : ${r.oui} fois le joueur voulait parler, ${r.non} fois il a passé.` + (r.formule ? ` ${pl(r.choix, 'choix', 'choix')} du type « c’était plutôt à elle ou lui ». Le réseau entraîné ne remplace la formule que s’il la bat sur des débats qu’il n’a pas vus.` : '') + (pret ? '' : ` Il faut au moins ${r.minimum} retours, dont 4 de chaque sorte${r.formule ? `, ou ${r.minimum_choix} choix` : ''}, pour entraîner.`);
  $('entrainer').disabled = !pret || enCours; poser($('version'), [...new Set([...r.versions, r.version])].map(v => `<option value="${v}">${v ? `Version ${v}` : zero}</option>`).join('')); $('version').value = r.version; $('version').disabled = enCours;
  const L = S.slice(k - 1).map((_, i) => 1 - moyenne(S.slice(i, i + k))), s = $('tendance'), W = s.clientWidth || 500, H = 190, x = i => 54 + i * (W - 110) / Math.max(1, L.length - 1), y = v => 12 + (1 - v) * (H - 40);
  $('tendancet').textContent = L.length > 1 ? `Part de « je passe » sur ${k} retours glissants, pour les ${S.length} derniers retours. Plus bas, c'est mieux.` : `La courbe apparaîtra après ${k + 1} retours.`; s.style.display = L.length > 1 ? '' : 'none'; s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`);
  poser(s, [0, .5, 1].map(v => `<line x1="54" x2="${W - 56}" y1="${y(v)}" y2="${y(v)}" stroke="var(--trait)"/><text x="46" y="${y(v) + 5}" text-anchor="end" style="font-weight:400;fill:var(--doux)">${pc(v)}</text>`).join('') + (L.length > 1 ? `<path d="M${L.map((v, i) => `${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join('L')}" fill="none" stroke="var(--rose)" stroke-width="2.5" stroke-linejoin="round"/><circle cx="${x(L.length - 1)}" cy="${y(L.at(-1))}" r="5" fill="var(--rose)"/><text x="${x(L.length - 1) + 10}" y="${y(L.at(-1)) + 5}">${pc(L.at(-1))}</text>` : ''));
  const K = Object.entries(r.controles ?? {}).reverse();
  poser($('versions'), K.length ? `<thead><tr><th>Version</th><th class="nb">Retours</th><th class="nb">${r.formule ? 'Formule' : 'Départ'}</th><th class="nb">Entraîné</th><th class="nb">Cas cachés</th></tr></thead><tbody>${K.map(([v, c]) => `<tr><td>${v}${+v === r.version ? ' (en service)' : ''}</td><td class="nb">${c.retours}${c.choix ? ` et ${c.choix} choix` : ''}</td><td class="nb">${pc(c.depart)}</td><td class="nb"><b>${pc(c.entraine)}</b></td><td class="nb">${c.exemples}</td></tr>`).join('')}</tbody>` : '<tbody><tr><td class="doux">Aucun entraînement pour l’instant.</td></tr></tbody>');
}
function service() {
  const s = E.service, u = Object.values(s.usage).at(-1), L = s.limites;
  poser($('etatService'), [[{ local: 'Une application', saas: 'SaaS', code: 'Dans le code' }[s.mode] ?? s.mode, s.nom ? `mode, client « ${s.nom} »` : 'mode'], [duree(s.depuis), 'depuis le démarrage'], [s.calcul_ms ? `${virgule(s.calcul_ms.moyen)} ms` : '–', s.calcul_ms ? `par décision, 95 % sous ${virgule(s.calcul_ms.p95)} ms` : 'par décision'], [s.version ? `Version ${s.version}` : E.reseau.formule ? 'Formule seule' : 'Réseau de départ', 'en service'], [s.conserve ? 'Oui' : 'Non', "l'apprentissage est conservé sur disque"],
    [`${(u?.evenements ?? 0).toLocaleString('fr-FR')}${L.evenements_mois ? ' sur ' + L.evenements_mois.toLocaleString('fr-FR') : ''}`, 'événements ce mois-ci'], [(u?.paroles ?? 0).toLocaleString('fr-FR'), 'prises de parole ce mois-ci'], [`${s.parties} sur ${L.parties}`, 'parties ouvertes']].map(([v, t]) => `<div><b>${esc(v)}</b>${esc(t)}</div>`).join(''));
  poser($('parties'), E.parties.length ? `<thead><tr><th>Partie</th><th>Début</th><th class="nb">Joueurs</th><th class="nb">Événements</th><th class="nb">Paroles</th><th class="nb">Passes</th><th></th></tr></thead><tbody>${E.parties.map(p => `<tr><td>${p.essai ? 'Démonstration' : esc(p.partie.slice(0, 6))}${p.finie ? '' : ' <b>en cours</b>'}</td><td>${new Date(p.cree * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</td><td class="nb">${p.joueurs}</td><td class="nb">${p.evenements}</td><td class="nb">${p.paroles}</td><td class="nb">${p.passes}</td><td><button data-p="${esc(p.partie)}">Voir</button></td></tr>`).join('')}</tbody>` : '<tbody><tr><td class="doux">Aucune partie depuis le démarrage.</td></tr></tbody>');
  $('brancher').textContent = s.mode === 'code' ? 'Ce tableau de bord est ouvert par ton programme : ses parties apparaissent ici sans rien configurer.' : 'Copie le client debat/clients/veille.mjs (ou veille_client.py) dans ton application, puis :';
  $('exemple').textContent = s.mode === 'code' ? 'partie = veille.creer_partie(joueurs)\npartie.debattre(faire_parler)' : `const veille = new Veille({ url: '${location.origin}'${sessionStorage.getItem('jeton') ? ', jeton: process.env.VEILLE_JETON' : ''} });\nconst partie = await veille.creerPartie(joueurs);\nawait veille.debattre(partie, { faireParler });`;
}

// ----- actions -----
let glisse = null, enCours = false;
const ouvrir = o => { E.onglet = $(`v-${o}`) ? o : 'direct'; if (location.hash.slice(1) !== E.onglet) history.replaceState(null, '', '#' + E.onglet); if (E.onglet === 'appris' && E.service) chargerReseau().then(dessiner, () => 0); dessiner(); };
const choisir = (n, j) => { E.sel = n; if (j) E.joueur = j; dessiner(); };
const pas = k => { const C = colonnes(), i = C.findIndex(h => h.n === E.sel), j = (i < 0 ? C.length - 1 : i) + k; if (j >= C.length - 1) choisir(null); else if (j >= 0) choisir(C[j].n); };
const suivre = id => { E.voulue = id; if (id && id !== E.id) changer(id); ecouter(); };
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-o],[data-p],[data-f],[data-n],[data-j]'); if (!b) return; const d = b.dataset;
  if (d.o) ouvrir(d.o); else if (d.p) { suivre(d.p); ouvrir('direct'); } else if (d.f) { E.filtre = d.f; dessiner(); }
  else { choisir(d.n ? +d.n : E.sel, d.j); if (b.classList.contains('rg')) ouvrir('joueurs'); }
});
$('onglets').onkeydown = e => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key], L = [...$$('[data-o]')]; if (k) { const b = L[(L.indexOf(e.target) + k + L.length) % L.length]; b.focus(); ouvrir(b.dataset.o); } };
$('direct').onclick = () => choisir(null); $('avant').onclick = () => pas(-1); $('apres').onclick = () => pas(1); $('cherche').oninput = dessiner; $('ton').onchange = dessiner;
$('partie').onchange = e => suivre(e.target.value); $('choix').onchange = e => choisir(E.sel, e.target.value);
$('demo').onclick = async () => { $('demo').disabled = true; try { await appel('demo', {}); suivre(''); ouvrir('direct'); } catch (x) { lien(true, x.message); } };
$('table').oninput = e => { glisse = e.target; };
$('table').onchange = async e => { const nom = e.target.dataset.s; if (!nom) return; try { await appel(`parties/${E.id}/joueurs`, { nom, sensibilite: +e.target.value }); } catch (x) { lien(true, x.message); } glisse = null; dessiner(); };
$('curseurs').oninput = e => {
  const i = e.target.dataset.i, c = E.essai ?? mesure() ?? calme(); E.essai = { X: [...c.X], A: c.A, S: c.S };      // on part des valeurs affichées
  if (i === 'S') E.essai.S = +e.target.value; else E.essai.X[i] = +e.target.value;
  $('vue').value = 'signal'; dessiner();
};
$('vue').onchange = dessiner; $('calme').onclick = () => { E.essai = calme(); dessiner(); }; $('suivre').onclick = () => { E.essai = null; $('vue').value = 'signal'; dessiner(); };
const agir = async (f, ok) => { enCours = true; $('msg').textContent = 'En cours…'; dessiner(); try { $('msg').textContent = ok(await f()); } catch (x) { $('msg').textContent = x.message; } await chargerReseau().catch(() => 0); enCours = false; dessiner(); };
$('entrainer').onclick = () => agir(() => appel('apprendre', { modele: E.modele }), r => r.appris ? `Version ${r.version} entraînée sur ${pl(r.retours, 'retour')}.${r.controle ? ` Sur ${pl(r.controle.exemples, 'cas caché', 'cas cachés')} : ${pc(r.controle.depart)} de bonnes décisions au départ, ${pc(r.controle.entraine)} après.` : ''}` : `Pas d’entraînement : ${r.raison}.`);
$('version').onchange = e => agir(() => appel('version', { version: +e.target.value, modele: E.modele }), r => r.version ? `Version ${r.version} en service.` : E.reseau.formule ? 'La formule seule est en service.' : 'Réseau de départ en service.');
$('telecharger').onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify({ ...E.etat, historique: E.H }, null, 1)], { type: 'application/json' })); a.download = `awaike-${E.id}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
$('porte').onsubmit = e => { e.preventDefault(); sessionStorage.setItem('jeton', $('jeton').value.trim()); $('jeton').value = ''; ecouter(); };
$('grille').addEventListener('pointermove', e => {
  const b = e.target.closest('rect[data-n]'), u = $('bulle'), h = b && E.H.find(h => h.n === +b.dataset.n), q = h?.lignes?.[b.dataset.j]; u.hidden = !q; if (!q) return;
  u.textContent = `${b.dataset.j}, ${heure(h.t)} : ${pc(q.P)}`; u.style.left = Math.min(e.clientX + 14, innerWidth - u.offsetWidth - 8) + 'px'; u.style.top = e.clientY + 16 + 'px';
});
$('grille').addEventListener('pointerleave', () => { $('bulle').hidden = true; });
let largeur = 0; new ResizeObserver(() => { if (innerWidth !== largeur) { largeur = innerWidth; dessiner(); } }).observe(document.body);
addEventListener('hashchange', () => ouvrir(location.hash.slice(1))); addEventListener('online', () => { essais = 0; ecouter(); });
ouvrir(location.hash.slice(1) || 'direct'); ecouter();
