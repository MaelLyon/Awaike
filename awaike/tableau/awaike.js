// Tableau de bord des veilles. moteur.js fournit score(), trajet(), liaisons() et tailles() ; le service pousse chaque changement (GET /flux-veilles).
const $ = i => document.getElementById(i), $$ = s => document.querySelectorAll(s), esc = x => String(x).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), pc = x => `${Math.round(x * 100)}\u00a0%`;
const virgule = x => x.toFixed(2).replace('.', ','), pl = (n, m, p = m + 's') => `${n.toLocaleString('fr-FR')} ${n > 1 ? p : m}`, clair = n => { const t = n.replace(/[_-]+/g, ' '); return t[0].toUpperCase() + t.slice(1); };
const duree = s => s < 90 ? `${Math.max(0, Math.round(s))} s` : s < 5400 ? `${Math.round(s / 60)} min` : s < 172800 ? `${Math.round(s / 3600)} h` : `${Math.round(s / 86400)} jours`;
const date = t => new Date(t * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', ...(E.v?.essai ? { timeZone: 'UTC' } : {}) });
const E = { voulue: '', service: null, veilles: [], v: null, H: [], poids: null, essai: null, onglet: 'suivi', edition: null };

// ----- échanges avec le service -----
const entetes = () => { const j = sessionStorage.getItem('jeton'); return j ? { Authorization: `Bearer ${j}` } : {}; };
async function appel(chemin, corps, methode) {
  const r = await fetch(chemin, { method: methode ?? (corps ? 'POST' : 'GET'), body: corps && JSON.stringify(corps), headers: entetes() });
  const d = await r.json(); if (!r.ok) throw Object.assign(Error(d.erreur), { code: r.status }); return d;
}
let ligne = null, essais = 0, prochain = 0;
function lien(ok, t) { $('lien').className = ok ? 'ok' : ''; $('lien').lastElementChild.textContent = t; }
async function ecouter() {
  ligne?.abort(); clearTimeout(prochain); const moi = ligne = new AbortController(); let veille = 0;
  const vivant = () => { clearTimeout(veille); veille = setTimeout(() => moi.abort(), 40000); };
  try {
    vivant(); const r = await fetch(`flux-veilles?veille=${encodeURIComponent(E.voulue)}`, { headers: entetes(), signal: moi.signal });
    if (!r.ok) throw Object.assign(Error((await r.json()).erreur), { code: r.status });
    const lecteur = r.body.pipeThrough(new TextDecoderStream()).getReader(); let reste = '';
    for (;;) {
      const { value, done } = await lecteur.read(); if (done) throw Error('fin'); vivant();
      const L = (reste + value).split('\n\n'); reste = L.pop();
      for (const l of L) if (l.startsWith('data: ') && moi === ligne) { essais = 0; lien(true, 'En direct'); recevoir(JSON.parse(l.slice(6))); }
    }
  } catch (e) {
    clearTimeout(veille); if (moi !== ligne) return;
    if (e.code === 401) { $('porte').hidden = false; document.querySelector('main').hidden = $('outils').hidden = true; return lien(false, sessionStorage.getItem('jeton') ? 'Clé incorrecte.' : 'Ce service demande une clé.'); }
    lien(false, e.code ? e.message : 'Connexion perdue, nouvel essai…'); prochain = setTimeout(ecouter, Math.min(10000, 500 * 2 ** essais++));
  }
}
function recevoir(d) {
  const v = d.veille, autre = v?.nom !== E.v?.nom; E.service = d.service; E.veilles = d.veilles; E.demo = d.demo; E.v = v;
  if (autre) { E.essai = E.poids = null; $('msg').textContent = ''; }
  if (d.complet || autre) { E.H = []; E.poids = null; }
  if (v) { const n = E.H.at(-1)?.id ?? -1; E.H.push(...v.historique.filter(h => h.id > n)); E.H.splice(0, E.H.length - 300); }
  if (v?.apprentissage && E.poids?.version !== v.apprentissage.version) chargerPoids();
  $('porte').hidden = true; document.querySelector('main').hidden = $('outils').hidden = false; dessiner();
}
let demande = null;
const chargerPoids = () => { const nom = E.v.nom; if (demande === nom) return; demande = nom; appel(`veilles/${nom}/reseau`).then(r => { if (E.v?.nom === nom) { E.poids = r; dessiner(); } }, () => 0).finally(() => { demande = null; }); };

// ----- dessin -----
let prevu = false; const dessiner = () => { if (!prevu) { prevu = true; requestAnimationFrame(() => { prevu = false; if (E.service) tout(); }); } };
const poser = (e, h) => { if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } };
const noms = () => Object.keys(E.v.config.entrees), ent = n => E.v.config.entrees[n], frein = n => ent(n).effet === 'baisse';
const reglage = () => ({ A: noms().map(n => ent(n).importance ?? 0), S: E.v.config.sensibilite ?? .5 });
const jauge = (x, f, plein = true, repere) => `<span class="jauge ${repere ? 'mi' : ''}"><i class="${f ? 'f' : plein ? 'oui' : ''}" style="width:${(x * 100).toFixed(1)}%"></i></span>`;
const ETAT = { dort: 'dort', 'réveil': 'réveil', 'déjà signalé': 'déjà signalé, au repos', "pas assez d'informations": "manque d'informations", 'rejeté à la vérification': 'écarté après vérification' };
function tout() {
  const v = E.v, edite = !!E.edition; $('edition').hidden = !edite; $('accueil').hidden = edite || !!v; $('corps').hidden = edite || !v; $('demo').disabled = E.demo; if (!v || edite) return;
  poser($('liste'), E.veilles.map(x => `<button data-v="${esc(x.nom)}" aria-current="${x.nom === v.nom}"><b>${x.essai ? 'Démonstration' : esc(clair(x.nom))}</b>${jauge(x.dernier?.score ?? (x.dernier?.etat === 'réveil' ? 1 : 0), false, x.dernier?.score > .5, true)}<small class="${x.a_juger ? 'a' : ''}">${x.a_juger ? pl(x.a_juger, 'réveil à juger', 'réveils à juger') : esc(ETAT[x.dernier?.etat] ?? 'attend des données')}</small></button>`).join(''));
  $('besoin').textContent = v.besoin; $('nom').textContent = v.essai ? 'Données fictives : trois semaines en une minute, avec des réponses simulées. Rien n’est enregistré.' : v.nom; $('modifier').hidden = v.essai;
  for (const b of $$('[data-o]')) b.setAttribute('aria-selected', b.dataset.o === E.onglet); for (const s of $$('#veille>[role=tabpanel]')) s.hidden = s.id !== `v-${E.onglet}`;
  ({ suivi, reveils, reseau, brancher, service })[E.onglet]();
}
function suivi() {
  const v = E.v, d = v.dernier, c = v.config, a = v.apprentissage, L = v.liste, juges = L.filter(r => r.utile != null), R = noms();
  const pourquoi = d && R.map((n, i) => [n, d.X[i] * d.M[i], i]).filter(([n, x]) => x > .3 && !frein(n)).sort((p, q) => q[1] - p[1]).slice(0, 3).map(([n]) => clair(n).toLowerCase());
  $('avis').innerHTML = !d ? 'Attend ses premières données. L’onglet Brancher explique comment en envoyer.' : d.etat === "pas assez d'informations" ? '<b>Manque d’informations.</b> Trop peu de sources ont donné des nouvelles récentes.' : `<b>${{ 'réveil': 'Réveil', 'déjà signalé': 'Besoin déjà signalé', 'rejeté à la vérification': 'Alerte écartée après vérification' }[d.etat] ?? 'Tout est calme'}.</b> ${d.score == null ? '' : `Besoin estimé à ${pc(d.score)}, seuil à 50\u00a0%.`} ${pourquoi.length ? `Indices : ${esc(pourquoi.join(', '))}.` : ''}`;
  poser($('compte'), [[v.reveils, v.reveils >= 50 ? 'derniers réveils' : v.reveils > 1 ? 'réveils' : 'réveil'], [juges.length ? pc(juges.filter(r => r.utile).length / juges.length) : '–', juges.length ? `utiles, sur ${juges.length} jugés` : 'aucun réveil jugé'], [d ? (d.id + 1).toLocaleString('fr-FR') : 0, 'évaluations, sans appel à un LLM'], ...(a ? [[a.accord == null ? '–' : pc(a.accord), 'd’accord avec tes réponses']] : [])].map(([n, t]) => `<div><b>${n}</b>${t}</div>`).join(''));
  courbe();
  poser($('entrees'), `<thead><tr><th>Indice</th><th>Alerte</th><th class="nb">Niveau</th><th>Dernière valeur</th></tr></thead><tbody>${R.map((n, i) => { const x = ent(n), l = v.derniers[n]?.at(-1), m = d?.M[i]; const val = x.type === 'heure' ? x.plage : x.type === 'manuel' ? 'réglé à la main' : l ? `${typeof l.v === 'number' ? l.v.toLocaleString('fr-FR') : l.v} · ${date(l.t)}` : 'rien reçu'; return `<tr><td>${esc(clair(n))}${frein(n) ? ' <span class="doux">(retient)</span>' : ''}</td><td>${jauge(m ? d.X[i] : 0, frein(n))}</td><td class="nb">${m ? pc(d.X[i]) : 'inconnu'}</td><td title="${esc(val)}">${esc(val)}</td></tr>`; }).join('')}</tbody>`);
  const bloc = $('reglages'), cur = (t, k, n, x) => `<label class="cur"><span>${esc(t)}</span><input type="range" min="${k === 'importances' ? .05 : 0}" max="1" step="0.05" data-k="${k}" data-e="${esc(n)}"><b></b></label>`;
  poser(bloc, (a ? cur('Sensibilité : déranger moins ↔ rater moins', 'sensibilite', '') + R.map(n => cur(`Importance de « ${clair(n)} »`, 'importances', n)).join('') : '') + R.filter(n => ent(n).type === 'manuel').map(n => cur(`Valeur de « ${clair(n)} »`, 'valeurs', n)).join('') || '<p>Cette veille suit une règle, sans réglage continu.</p>');
  for (const e of bloc.querySelectorAll('input')) { const { k, e: n } = e.dataset; if (e !== glisse) e.value = k === 'sensibilite' ? c.sensibilite : k === 'importances' ? ent(n).importance : ent(n).valeur; e.nextElementSibling.textContent = virgule(+e.value); e.disabled = v.essai; }
}
function courbe() {
  const s = $('courbe'), W = s.clientWidth || 700, H = 200, L = E.H, x = i => 52 + i * (W - 70) / Math.max(1, L.length - 1), y = p => 10 + (1 - p) * (H - 44), val = h => h.score ?? (h.etat === 'réveil' || h.etat === 'déjà signalé' ? 1 : 0);
  s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`); if (L.length < 2) return poser(s, `<text x="0" y="24" style="font-weight:400;fill:var(--doux)">La courbe apparaît après deux évaluations.</text>`);
  const pt = L.map((h, i) => `${x(i).toFixed(1)} ${y(val(h)).toFixed(1)}`), txt = (X, Y, t, a) => `<text x="${X}" y="${Y}" text-anchor="${a}" style="font-weight:400;fill:var(--doux)">${t}</text>`;
  poser(s, [0, .5, 1].map(p => `<line x1="52" x2="${W - 18}" y1="${y(p)}" y2="${y(p)}" stroke="${p === .5 ? 'var(--ink)' : 'var(--trait)'}" ${p === .5 ? 'stroke-dasharray="4 4"' : ''}/>${txt(44, y(p) + 5, pc(p), 'end')}`).join('') + `<path d="M${pt.join('L')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round"/>`
    + L.map((h, i) => val(h) > .5 ? `<circle cx="${x(i).toFixed(1)}" cy="${y(val(h)).toFixed(1)}" r="${h.etat === 'réveil' ? 6 : 3.5}" fill="${h.etat === 'réveil' ? 'var(--rose)' : 'var(--bg)'}" stroke="var(--rose)" stroke-width="2"><title>${date(h.t)} : ${pc(val(h))}, ${ETAT[h.etat]}</title></circle>` : '').join('') + txt(52, H - 6, date(L[0].t), 'start') + txt(W - 18, H - 6, date(L.at(-1).t), 'end'));
}
const indices = (X, M) => noms().map((n, i) => `${clair(n)} ${M[i] ? pc(X[i]) : 'inconnu'}`).join(' · ');
const boutons = (id, u) => E.v.essai ? `<div>${u == null ? '' : u ? 'Vrai besoin (réponse simulée)' : 'Fausse alerte (réponse simulée)'}</div>` : `<div class="cmd"><button data-id="${id}" data-u="1" aria-pressed="${u === true}">Utile</button><button data-id="${id}" data-u="0" aria-pressed="${u === false}">Inutile</button></div>`;
function reveils() {
  const v = E.v, a = v.apprentissage; $('relire').hidden = !a || !v.a_relire.length || v.essai; for (const i of ['entrainer', 'version']) $(i).hidden = !a || v.essai; $('oubli').hidden = v.essai || !v.dernier;
  if (a) {
    const n = a.oui + a.non; $('appris').textContent = `${pl(n, 'réponse')} : ${pl(a.oui, 'vrai besoin', 'vrais besoins')}, ${pl(a.non, 'réveil inutile ou cas calme', 'réveils inutiles ou cas calmes')}. ` + (a.version ? `Le réseau en est à sa version ${a.version}.` : `Le réseau réapprend tout seul à partir de ${a.minimum} réponses, dont 2 de chaque sorte, puis toutes les 5.`);
    $('entrainer').disabled = n < a.minimum && !v.consignes.length; poser($('version'), a.versions.map(x => `<option value="${x}">${x ? `Version ${x}` : 'Réseau de départ'}</option>`).join('')); $('version').value = a.version;
  } else $('appris').textContent = 'Cette veille suit une règle : tes réponses sont gardées, mais elle n’apprend pas.';
  poser($('reveils'), v.liste.map(r => { const d = Object.entries(r.derniers).filter(([, x]) => typeof x.at(-1) === 'string').map(([, x]) => `« ${x.at(-1)} »`).join(' '); return `<li><div><b>${date(r.t)}</b>${r.score == null ? '' : `, ${pc(r.score)}`}${r.envoi ? ` <span class="${r.envoi.startsWith('échec') ? 'ko' : ''}">(${esc(r.envoi)})</span>` : ''}<small>${esc(Object.entries(r.indices).map(([n, x]) => `${clair(n)} ${typeof x === 'number' ? pc(x) : x}`).join(' · '))}</small>${d ? `<small>${esc(d.slice(0, 300))}</small>` : ''}</div>${boutons(r.reveil, r.utile)}</li>`; }).join('') || '<li>Aucun réveil pour l’instant.</li>');
  poser($('douteux'), v.a_relire.map(h => `<li><div><b>${date(h.t)}</b>, ${pc(h.score)}<small>${esc(indices(h.X, h.M))}</small></div><div class="cmd"><button data-id="${h.id}" data-u="1">Oui</button><button data-id="${h.id}" data-u="0">Non</button></div></li>`).join(''));
}
function situation() { const n = noms().length, d = E.v.dernier; return { ...reglage(), X: Array(n).fill(0), M: Array(n).fill(1), ...(d ? { X: d.X, M: d.M } : {}), ...(E.essai ?? {}) }; }
function reseau() {
  const a = E.v.apprentissage, ok = a && E.poids?.p; for (const e of $$('.reseau')) e.style.display = ok ? '' : 'none'; $('cle').hidden = !ok || $('vue').value !== 'signal';
  if (!ok) { $('legende').textContent = a ? 'Chargement…' : 'Cette veille suit une règle simple, sans réseau de neurones : ' + JSON.stringify(E.v.config.regle); return; }
  const opt = $('vue').querySelector('[value=appris]'); opt.disabled = !E.poids.p0; if (opt.disabled && $('vue').value === 'appris') $('vue').value = 'signal';
  const vue = $('vue').value, c = situation(), p = E.poids.p, P = score(p, c.X, c.M, c.A, c.S), C = tailles(p);
  $('legende').textContent = `${pl(c.X.length, 'indice')}, ${C.length ? C.map(n => pl(n, 'neurone')).join(' puis ') : 'aucune couche cachée'}, ${pl(nbPoids(p), 'poids', 'poids')}. ` + { poids: 'Plus un trait est épais, plus la liaison est forte.', signal: 'Les traits montrent ce qui s’écarte d’une situation calme.', appris: 'Plus un trait est épais, plus tes réponses ont modifié la liaison.' }[vue];
  $('direct').hidden = !E.essai; $('essai').innerHTML = `<b>Besoin de réveil : ${pc(P)}</b>, ${P > .5 ? 'la veille réveillerait' : 'elle resterait endormie'}. <span class="doux">${E.essai ? 'Essai aux curseurs.' : 'Situation actuelle.'}</span>`;
  poser($('curseurs'), noms().map((n, i) => `<label class="cur${frein(n) ? ' f' : ''}"><span>${esc(clair(n))}</span><input type="range" min="0" max="1" step="0.01" data-i="${i}"><b></b></label>`).join('') + '<label class="cur"><span>Sensibilité</span><input type="range" min="0" max="1" step="0.01" data-i="S"><b></b></label>');
  for (const e of $('curseurs').querySelectorAll('input')) { const v = e.dataset.i === 'S' ? c.S : c.X[e.dataset.i]; if (e !== document.activeElement || Math.abs(e.value - v) > .006) e.value = v; e.nextElementSibling.textContent = virgule(v); }
  schema(c, vue, P);
}
function schema({ X, M, A, S }, vue, P) {
  const p = E.poids.p, signal = vue === 'signal', T = signal ? trajet(null, p, X, M, A, S).T : liaisons(p, A, vue === 'appris' ? E.poids.p0 : null).T, C = tailles(p), s = $('n'), W = s.clientWidth || 600, R = [...noms().map(clair), 'Sensibilité'], V = [...X, S];
  const xe = Math.min(W * .4, Math.max(...R.map(n => n.length)) * 8.2 + 26), lettres = Math.floor((xe - 24) / 7.6), nc = C.length, Ht = Math.max(360, R.length * 32), xs = W - 34, x = l => l < 0 ? xe : l === nc ? xs : xe + (xs - xe) * (l + 1) / (nc + 1), pas = l => Math.min(23, (Ht - 20) / C[l]);
  const y = (l, k) => l < 0 ? 16 + k * (Ht - 32) / (R.length - 1) : l === nc ? Ht / 2 : Ht / 2 + (k - (C[l] - 1) / 2) * pas(l), col = v => !signal ? 'var(--ink)' : v > 0 ? 'var(--rose)' : 'var(--brun)', mini = signal ? .6 : .05; let g = '';
  T.forEach((Z, l) => { const m = Math.max(mini, ...Z.flat().map(Math.abs)), t = []; Z.forEach((a, j) => a.forEach((v, k) => { const f = Math.abs(v) / m; if (f >= .07) t.push([f, j, k, v]); })); t.sort((a, b) => b[0] - a[0]);
    for (const [f, j, k, v] of t.slice(0, 260).reverse()) { const x1 = x(l - 1), x2 = x(l), y1 = y(l - 1, j), y2 = y(l, k), q = (x2 - x1) * .45; g += `<path d="M${x1} ${y1}C${x1 + q} ${y1} ${x2 - q} ${y2} ${x2} ${y2}" fill="none" stroke="${col(v)}" stroke-width="${(f * (signal ? 6 : 4)).toFixed(1)}" opacity="${((signal ? .25 : .08) + .6 * f).toFixed(2)}"/>`; } });
  R.forEach((n, j) => { const k = E.poids.signe[j] < 0 ? 'var(--brun)' : 'var(--ink)'; g += `<g><title>${esc(n)} : ${virgule(V[j])}</title><text x="${xe - 14}" y="${y(-1, j) + 5}" text-anchor="end">${esc(n.length > lettres ? n.slice(0, lettres - 1) + '…' : n)}</text><circle cx="${xe}" cy="${y(-1, j)}" r="8" fill="var(--bg)" stroke="${k}" stroke-width="2" ${j < M.length && !M[j] ? 'stroke-dasharray="3 3"' : ''}/><circle cx="${xe}" cy="${y(-1, j)}" r="${8 * Math.sqrt(V[j])}" fill="${k}"/></g>`; });
  C.forEach((H, l) => { const z = T[l + 1].map(a => a.reduce((u, v) => u + v, 0)), m = Math.max(mini, ...z.map(Math.abs)), r = Math.min(8, pas(l) / 2 - 1); z.forEach((v, k) => { g += `<circle cx="${x(l)}" cy="${y(l, k)}" r="${r}" fill="var(--bg)" stroke="var(--ink)" stroke-width="1.5"/><circle cx="${x(l)}" cy="${y(l, k)}" r="${r * Math.sqrt(Math.abs(v) / m)}" fill="${col(v)}"/>`; }); });
  const oui = P > .5; g += `<circle cx="${xs}" cy="${Ht / 2}" r="30" fill="${oui ? 'var(--rose)' : 'var(--bg)'}" stroke="${oui ? 'var(--rose)' : 'var(--ink)'}" stroke-width="2"/><text x="${xs}" y="${Ht / 2 + 5}" text-anchor="middle" style="fill:${oui ? 'var(--surrose)' : 'var(--ink)'}">${pc(P)}</text>`;
  s.setAttribute('height', Ht); s.setAttribute('viewBox', `0 0 ${W} ${Ht}`); s.innerHTML = g;
}
const lisible = o => '{\n' + Object.entries(o).filter(([, x]) => x !== undefined).map(([k, x]) => ` ${JSON.stringify(k)}: ` + (x && typeof x === 'object' && !Array.isArray(x) && Object.keys(x).length ? '{\n' + Object.entries(x).map(([a, b]) => `  ${JSON.stringify(a)}: ${JSON.stringify(b)}`).join(',\n') + '\n }' : JSON.stringify(x))).join(',\n') + '\n}';
function brancher() {
  const v = E.v, u = `${location.origin}/veilles/${v.nom}`, cle = sessionStorage.getItem('jeton') ? ` \\\n  -H "Authorization: Bearer $AWAIKE_CLE"` : '', ex = Object.fromEntries(noms().filter(n => !['heure', 'manuel'].includes(ent(n).type)).map(n => [n, ent(n).type === 'metrique' ? ent(n).normal : 'un message reçu']));
  const code = E.service.mode === 'code', curl = (q, d) => `curl ${u}/${q}${cle} \\\n  -d '${JSON.stringify(d).replaceAll("'", "'\\''")}'`;
  $('ex1').textContent = code ? `veille.donner(${JSON.stringify(ex)})` : curl('donnees', { valeurs: ex });
  $('recevoir').textContent = ['webhook', 'workflow_n8n'].includes(v.config.reveil) && v.config.webhook ? `Chaque réveil est envoyé à ${v.config.webhook}, avec les indices et les dernières données. Trois essais en cas d’échec.` : code ? 'La fonction « au_reveil » de ton programme est appelée.' : 'La réponse à l’envoi contient « reveil » lorsqu’il faut agir. Une veille peut aussi se réveiller seule (silence d’une source, heure) : demande alors les réveils après le dernier numéro connu.';
  $('ex2').textContent = lisible(v.liste[0] ? { ...v.liste[0], utile: undefined, envoi: undefined } : { tache: v.nom, besoin: v.besoin, reveil: 42, score: .93, indices: Object.fromEntries(noms().map(n => [n, 1])) }) + (code ? '' : `\n\ncurl "${u}/reveils?apres=41"${cle}`);
  $('ex3').textContent = code ? 'veille.retour(42, utile=True)' : curl('retours', { id: 42, utile: true }); $('config').textContent = lisible(v.config);
}
function service() {
  const s = E.service, u = Object.values(s.usage).at(-1) ?? {}, L = s.limites, n = x => (x ?? 0).toLocaleString('fr-FR');
  poser($('etatService'), [[{ local: 'Local', saas: 'SaaS', code: 'Dans le code' }[s.mode] ?? s.mode, s.nom ? `mode, client « ${s.nom} »` : 'mode'], [duree(s.depuis), 'depuis le démarrage'], [s.conserve ? 'Oui' : 'Non', 'l’apprentissage est conservé sur disque'], [n(u.evenements) + (L.evenements_mois ? ` sur ${n(L.evenements_mois)}` : ''), 'envois de données ce mois-ci'], [n(u.reveils), 'réveils ce mois-ci'], [n(s.veilles), 'veilles']].map(([v, t]) => `<div><b>${esc(v)}</b>${esc(t)}</div>`).join(''));
}

// ----- création et modification -----
const M = (n, d) => ({ type: 'metrique', normal: n, alerte: d, importance: .7, fraicheur_minutes: 30 }), W = (...m) => ({ type: 'mots', mots: m, importance: .7, memoire_minutes: 120 });
const MODELES = {
  'Partir d’un modèle': { besoin: '', tache: '', entrees: { indice_1: M(0, 1) } },
  'Incident technique': { tache: 'incident_technique', besoin: 'Préviens-moi si un incident technique se prépare.', entrees: { ping: { ...M(1, 0), importance: .9 }, latence: M(100, 800), tickets: W('lent', 'impossible', 'ne répond', 'erreur', 'panne'), maintenance: { type: 'manuel', valeur: 0, effet: 'baisse', importance: .9 } }, minimum_informations: 2 },
  'Client à risque': { tache: 'client_a_risque', besoin: 'Préviens-moi si un client risque de partir.', entrees: { messages: { ...W('déçu', 'inacceptable', 'résilier', 'ailleurs', 'retard'), memoire_minutes: 10080 }, commandes_du_mois: { ...M(10, 4), fraicheur_minutes: 2880 }, factures_en_retard: { ...M(0, 3), importance: .5, fraicheur_minutes: 2880 } }, minimum_informations: 2, repos_minutes: 10080 },
  'Stock et ventes': { tache: 'rupture_de_stock', besoin: 'Préviens-moi avant une rupture de stock.', entrees: { jours_de_stock: { ...M(30, 5), importance: .9, fraicheur_minutes: 2880 }, hausse_des_ventes: { ...M(0, 50), fraicheur_minutes: 2880 }, commande_en_route: { type: 'manuel', valeur: 0, effet: 'baisse', importance: .8 } }, repos_minutes: 1440 },
};
function editer(cfg, existe) {
  const c = structuredClone(cfg); E.edition = { base: { minimum_informations: 1, decision: 'reseau', sensibilite: .5, reveil: 'application', repos_minutes: 60, ...c }, existe }; const b = E.edition.base;
  $('titreEdition').textContent = existe ? 'Modifier la veille' : 'Nouvelle veille'; $('modele').hidden = existe; $('f-besoin').value = b.besoin; $('f-nom').value = b.tache; $('f-nom').disabled = existe; $('f-sens').value = b.sensibilite; $('f-min').value = b.minimum_informations; $('f-repos').value = b.repos_minutes; $('f-reveil').value = ['webhook', 'workflow_n8n'].includes(b.reveil) ? 'webhook' : 'application'; $('f-webhook').value = b.webhook ?? ''; $('f-msg').textContent = '';
  $('f-entrees').innerHTML = ''; $('f-ajout').hidden = existe; for (const [n, x] of Object.entries(b.entrees)) rang(n, x, existe); champs(); dessiner(); $('f-besoin').focus();
}
function rang(n, x, existe) {
  const d = document.createElement('div'), fixe = existe ? 'disabled' : ''; d.dataset.base = JSON.stringify(x);
  d.innerHTML = `<label>Nom<input data-c="nom" value="${esc(n)}" maxlength="60" required ${fixe}></label><label>Type<select data-c="type" ${fixe}>${[['metrique', 'Nombre'], ['mots', 'Texte : mots'], ['heure', 'Horaire'], ['manuel', 'Manuel'], ...(x.type === 'texte' ? [['texte', 'Texte : sens']] : [])].map(([v, t]) => `<option value="${v}" ${v === x.type ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
  <label data-t="metrique">Valeur normale<input type="number" step="any" data-c="normal" value="${x.normal ?? 0}"></label><label data-t="metrique">Valeur d’alerte<input type="number" step="any" data-c="alerte" value="${x.alerte ?? 1}"></label><label data-t="metrique">Périmée après (min)<input type="number" min="0" data-c="fraicheur_minutes" value="${x.fraicheur_minutes ?? 60}"></label>
  <label data-t="mots" class="grand">Mots, séparés par des virgules<input data-c="mots" value="${esc((x.mots ?? []).join(', '))}"></label><label data-t="mots">Retenus pendant (min)<input type="number" min="0" data-c="memoire_minutes" value="${x.memoire_minutes ?? 60}"></label>
  <label data-t="heure">Plage<input data-c="plage" value="${esc(x.plage ?? '20:00-07:00')}" placeholder="20:00-07:00"></label><label data-t="manuel">Valeur, de 0 à 1<input type="number" min="0" max="1" step="any" data-c="valeur" value="${x.valeur ?? 0}"></label>
  <label>Effet<select data-c="effet" ${fixe}><option value="hausse">Réveille</option><option value="baisse" ${x.effet === 'baisse' ? 'selected' : ''}>Retient</option></select></label><label>Importance<input type="range" min="0.05" max="1" step="0.05" data-c="importance" value="${x.importance ?? .7}"></label>${existe ? '' : '<button type="button" data-retirer>Retirer</button>'}`;
  $('f-entrees').append(d);
}
function champs() { for (const d of $('f-entrees').children) { const t = d.querySelector('[data-c=type]').value; for (const l of d.querySelectorAll('[data-t]')) l.hidden = l.dataset.t !== t; } $('f-lw').hidden = $('f-reveil').value !== 'webhook'; $('f-sv').textContent = virgule(+$('f-sens').value); $('f-ajout').disabled = $('f-entrees').children.length >= 12; }
function composer() {
  const b = E.edition.base, entrees = {}, CH = { metrique: ['normal', 'alerte', 'fraicheur_minutes'], mots: ['memoire_minutes'], heure: [], manuel: ['valeur'], texte: [] };
  for (const d of $('f-entrees').children) {
    const f = k => d.querySelector(`[data-c=${k}]`).value, n = f('nom').trim(), type = f('type'), avant = JSON.parse(d.dataset.base); if (n in entrees) throw Error(`Deux indices s’appellent « ${n} ».`);
    const x = entrees[n] = { ...(type === avant.type ? avant : {}), type, importance: +f('importance'), effet: f('effet') }; for (const k of CH[type]) x[k] = +f(k); if (type === 'mots') x.mots = f('mots').split(',').map(z => z.trim()).filter(Boolean); if (type === 'heure') x.plage = f('plage').trim(); if (b.decision === 'regle') delete x.importance;
  }
  const c = { ...b, tache: $('f-nom').value.trim(), besoin: $('f-besoin').value.trim(), entrees, minimum_informations: +$('f-min').value, repos_minutes: +$('f-repos').value, reveil: $('f-reveil').value }; if (b.decision === 'reseau') c.sensibilite = +$('f-sens').value; delete c.webhook; if (c.reveil === 'webhook') c.webhook = $('f-webhook').value.trim(); return c;
}

// ----- actions -----
let glisse = null;
const agir = async (f, ok) => { try { const r = await f(); $('msg').textContent = ok ? ok(r) : ''; } catch (x) { $('msg').textContent = x.message; } };
const montrer = nom => { E.voulue = nom; E.edition = null; ecouter(); dessiner(); }, ouvrir = o => { E.onglet = $(`v-${o}`) ? o : 'suivi'; history.replaceState(null, '', '#' + E.onglet); dessiner(); };
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-v],[data-o],[data-u],[data-retirer]'); if (!b) return; const d = b.dataset;
  if (d.v) montrer(d.v); else if (d.o) ouvrir(d.o); else if (d.u) agir(() => appel(`veilles/${E.v.nom}/retours`, { id: +d.id, utile: d.u === '1' }), r => r.appris ? 'Réponse enregistrée. Le réseau vient de réapprendre.' : 'Réponse enregistrée.'); else { b.parentElement.remove(); champs(); }
});
$('onglets').onkeydown = e => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key], L = [...$$('[data-o]')]; if (k) { const b = L[(L.indexOf(e.target) + k + L.length) % L.length]; b.focus(); ouvrir(b.dataset.o); } };
$('nouvelle').onclick = () => { $('modele').value = 'Partir d’un modèle'; editer(MODELES['Partir d’un modèle'], false); }; $('modele').innerHTML = Object.keys(MODELES).map(m => `<option>${m}</option>`).join(''); $('modele').onchange = e => editer(MODELES[e.target.value], false);
$('modifier').onclick = () => editer(E.v.config, true); $('f-annuler').onclick = () => { E.edition = null; dessiner(); }; $('f-ajout').onclick = () => { rang(`indice_${$('f-entrees').children.length + 1}`, M(0, 1), false); champs(); }; $('edition').oninput = champs;
$('edition').onsubmit = async e => { e.preventDefault(); $('f-ok').disabled = true; $('f-msg').textContent = E.edition.existe ? 'Enregistrement…' : 'Préparation du réseau…'; try { const r = await appel('veilles', composer()); montrer(r.nom); $('msg').textContent = ''; } catch (x) { $('f-msg').textContent = x.message; } $('f-ok').disabled = false; };
let sur = 0; $('supprimer').onclick = () => { const b = $('supprimer'); if (b.dataset.nom !== E.v.nom) { b.dataset.nom = E.v.nom; b.textContent = 'Confirmer la suppression'; clearTimeout(sur); sur = setTimeout(() => { b.textContent = 'Supprimer'; b.dataset.nom = ''; }, 4000); return; } b.textContent = 'Supprimer'; b.dataset.nom = ''; agir(() => appel(`veilles/${E.v.nom}`, null, 'DELETE')); };
$('demo').onclick = async () => { $('demo').disabled = true; try { await appel('demonstration', {}); E.edition = null; montrer('demonstration'); ouvrir('suivi'); } catch (x) { lien(true, x.message); } };
$('reglages').oninput = e => { glisse = e.target; e.target.nextElementSibling.textContent = virgule(+e.target.value); };
$('reglages').onchange = async e => { const { k, e: n } = e.target.dataset, x = +e.target.value; await agir(() => appel(`veilles/${E.v.nom}/reglages`, { [k]: k === 'sensibilite' ? x : { [n]: x } })); glisse = null; };
$('curseurs').oninput = e => { const c = situation(), i = e.target.dataset.i, x = +e.target.value; E.essai = { X: [...c.X], M: [...c.M], S: c.S }; if (i === 'S') E.essai.S = x; else { E.essai.X[i] = x; E.essai.M[i] = 1; } $('vue').value = 'signal'; dessiner(); };
$('vue').onchange = dessiner; $('calme').onclick = () => { const n = noms().length; E.essai = { X: Array(n).fill(0), M: Array(n).fill(1) }; dessiner(); }; $('direct').onclick = () => { E.essai = null; dessiner(); };
$('entrainer').onclick = () => agir(() => appel(`veilles/${E.v.nom}/apprendre`, {}), r => `Version ${r.version} en service.`); $('version').onchange = e => agir(() => appel(`veilles/${E.v.nom}/version`, { version: +e.target.value }), r => r.version ? `Version ${r.version} en service.` : 'Réseau de départ en service.');
$('oubli').onclick = () => agir(() => appel(`veilles/${E.v.nom}/retours`, { id: E.v.dernier.id, utile: true }), () => 'Noté : la situation actuelle aurait mérité un réveil.');
$('porte').onsubmit = e => { e.preventDefault(); sessionStorage.setItem('jeton', $('jeton').value.trim()); $('jeton').value = ''; ecouter(); };
let largeur = 0; new ResizeObserver(() => { if (innerWidth !== largeur) { largeur = innerWidth; dessiner(); } }).observe(document.body);
addEventListener('hashchange', () => ouvrir(location.hash.slice(1))); addEventListener('online', () => { essais = 0; ecouter(); });
ouvrir(location.hash.slice(1) || 'suivi'); ecouter();
