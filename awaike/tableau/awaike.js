// Tableau de bord des veilles. moteur.js fournit score(), trajet(), liaisons() et tailles() ; le service pousse chaque changement (GET /flux-veilles).
const $ = i => document.getElementById(i), $$ = s => document.querySelectorAll(s), esc = x => String(x ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), pc = x => `${Math.round(x * 100)}\u00a0%`;
const virgule = x => x.toFixed(2).replace('.', ','), pl = (n, m, p = m + 's') => `${n.toLocaleString('fr-FR')} ${n > 1 ? p : m}`, clair = n => { const t = n.replace(/[_-]+/g, ' '); return t[0].toUpperCase() + t.slice(1); };
const duree = s => s < 90 ? `${Math.max(0, Math.round(s))} s` : s < 5400 ? `${Math.round(s / 60)} min` : s < 172800 ? `${Math.round(s / 3600)} h` : `${Math.round(s / 86400)} jours`;
const date = t => new Date(t * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', ...(E.v?.essai ? { timeZone: 'UTC' } : {}) });
const E = { voulue: '-', brouillon: null, branche: null, vus: null, service: null, veilles: [], v: null, H: [], poids: null, essai: null, onglet: 'suivi', edition: null, creer: false, passe: null, sens: null };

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
  if (autre) { E.essai = E.poids = E.brouillon = E.branche = E.passe = null; $('f-sortie').hidden = $('f-oubli').hidden = true; $('p-bilan').textContent = ''; $('p-garder').hidden = true; $('point').textContent = AIDE_COURBE; }
  if (d.complet || autre) { E.H = []; E.poids = null; }
  if (v) { const n = E.H.at(-1)?.id ?? -1; E.H.push(...v.historique.filter(h => h.id > n)); E.H.splice(0, E.H.length - 300); }
  if (v?.apprentissage && E.poids?.version !== v.apprentissage.version) chargerPoids();
  if (!E.sens) { E.sens = { disponible: false, mesures: {} }; appel('sens').then(r => { E.sens = r; }, () => { E.sens = null; }); }
  signaler(); $('porte').hidden = true; document.querySelector('main').hidden = $('outils').hidden = false; dessiner();
}
let demande = null;
const chargerPoids = () => { const nom = E.v.nom; if (demande === nom) return; demande = nom; appel(`veilles/${nom}/reseau`).then(r => { if (E.v?.nom === nom) { E.poids = r; dessiner(); } }, () => 0).finally(() => { demande = null; }); };

// ----- dessin -----
const AIDE_COURBE = 'Au-dessus du trait pointillé, la veille réveille. Passe sur la courbe pour lire un moment.';
const mesure = (x, T) => T[x < .3 ? 0 : x < .7 ? 1 : 2], SENS = ['Me déranger rarement, quitte à en rater', 'Équilibré', 'Rater le moins possible, quitte à me déranger'], POIDS = ['faible', 'moyenne', 'forte'];
let prevu = false; const dessiner = () => { if (!prevu) { prevu = true; requestAnimationFrame(() => { prevu = false; if (E.service) tout(); }); } };
const poser = (e, h) => { if (e.dataset.h !== h) { e.innerHTML = h; e.dataset.h = h; } };
const noms = () => Object.keys(E.v.config.entrees), ent = n => E.v.config.entrees[n], frein = n => ent(n).effet === 'baisse';
// Un message lu par plusieurs mesures n'a qu'une source : une ligne par message, tenue par celle qui porte la source.
const racine = n => ent(n).message ?? n, mesurees = r => noms().filter(n => !['heure', 'manuel'].includes(ent(n).type) && racine(n) === r), porteuse = r => mesurees(r).find(n => ent(n).source) ?? mesurees(r)[0], recus = () => [...new Set(noms().filter(n => !['heure', 'manuel'].includes(ent(n).type)).map(racine))];
const reglage = () => ({ A: noms().map(n => ent(n).importance ?? 0), S: E.v.config.sensibilite ?? .5 });
const jauge = (x, f, plein = true, repere) => `<span class="jauge ${repere ? 'mi' : ''}"><i class="${f ? 'f' : plein ? 'oui' : ''}" style="width:${(x * 100).toFixed(1)}%"></i></span>`;
const ETAT = { dort: 'tout est calme', 'en pause': 'en pause', 'réveil': 'réveil', 'déjà signalé': 'toujours en alerte, déjà signalé', "pas assez d'informations": "manque d'informations", 'rejeté à la vérification': 'écarté après vérification' };
// L'œil d'une veille : fermé quand tout dort, ouvert à la mesure du besoin de réveil, corail quand elle réveille.
const ouvert = d => !d || d.etat === 'en pause' || d.etat === "pas assez d'informations" ? 0 : d.score ?? (['réveil', 'déjà signalé'].includes(d.etat) ? 1 : 0), eveil = d => ['réveil', 'déjà signalé'].includes(d?.etat);
const oeil = (o, id, reveil) => { const ferme = o < .08, f = ferme ? 'M6 27Q50 65 94 27' : 'M6 27Q50 -13 94 27Q50 67 6 27Z', p = o > .85 ? '' : `<path class="paupiere bord" d="M6 27Q50 -13 94 27Q50 ${(45 - 62 * Math.max(.15, o)).toFixed(1)} 6 27Z"/>`;
  return `<svg class="oeil${reveil ? ' eveil' : ''}" viewBox="0 -4 100 66" aria-hidden="true">` + (ferme ? `<path class="bord" d="${f}M24 39.5l-4.5 7M50 46v8M76 39.5l4.5 7"/>` : `<clipPath id="c-${id}"><path d="${f}"/></clipPath><path class="blanc" d="${f}"/><g clip-path="url(#c-${id})"><circle class="iris" cx="50" cy="27" r="16"/><circle class="pupille" cx="50" cy="27" r="7"/><circle class="reflet" cx="55" cy="21.5" r="3"/></g>${p}<path class="bord" d="${f}"/>`) + '</svg>'; };
const ilya = t => `il y a ${duree(Date.now() / 1000 - t)}`;
const etatDe = x => x.pause ? 'En pause' : x.dernier ? (t => t[0].toUpperCase() + t.slice(1))(ETAT[x.dernier.etat] ?? '') : 'Attend des données';
function tout() {
  const v = E.v, edite = !!E.edition, vide = !E.veilles.length, neuf = !edite && (vide || E.creer); $('edition').hidden = !edite; $('accueil').hidden = !neuf; $('d-annuler').hidden = vide; $('nouvelle').hidden = neuf || edite; $('ensemble').hidden = edite || neuf || !!v; $('corps').hidden = edite || neuf || !v; $('demo').disabled = E.demo; $('demo').textContent = E.demo && !E.veilles.some(x => x.essai) ? 'Préparation…' : 'Démonstration';
  const reste = E.veilles.reduce((n, x) => n + (x.essai ? 0 : x.a_juger + !!x.question), 0); document.title = `${reste ? `(${reste}) ` : ''}Awaike`;
  poser($('liste'), vide ? '' : `<button data-v="-" aria-current="${!v && !neuf && !edite}"><b>Vue d’ensemble</b></button>` + E.veilles.map((x, i) => `<button data-v="${esc(x.nom)}" aria-current="${x.nom === v?.nom}">${oeil(x.pause ? 0 : ouvert(x.dernier), `l${i}`, !x.pause && eveil(x.dernier))}<b>${x.essai ? 'Démonstration' : esc(clair(x.nom))}</b><small class="${x.a_juger ? 'a' : ''}">${x.a_juger && !x.essai ? pl(x.a_juger, 'réveil à juger', 'réveils à juger') : esc(etatDe(x))}</small></button>`).join(''));
  if (edite) return; if (neuf) return accueil(); if (!v) return ensemble();
  $('besoin').textContent = v.besoin; $('nom').textContent = v.essai ? 'Données fictives : trois semaines en une minute, avec des réponses simulées. Rien n’est enregistré.' : clair(v.nom); $('modifier').hidden = $('pause').hidden = v.essai; $('supprimer').hidden = false; $('pause').textContent = v.pause ? 'Reprendre' : 'Mettre en pause'; guide();
  for (const b of $$('#onglets [data-o]')) { const oui = b.dataset.o === E.onglet; b.setAttribute('aria-selected', oui); b.tabIndex = oui ? 0 : -1; if (oui && E.vuOnglet !== E.onglet) { E.vuOnglet = E.onglet; const p = b.parentElement; p.scrollLeft = b.offsetLeft - p.offsetLeft - (p.clientWidth - b.offsetWidth) / 2; } } for (const s of $$('#veille>[role=tabpanel]')) s.hidden = s.id !== `v-${E.onglet}`;
  $$('#onglets [data-o=variantes]')[0].hidden = $$('#onglets [data-o=cas]')[0].hidden = v.essai; ({ cas: lesCas, suivi, reveils, reseau, connexions, reglages, variantes })[E.onglet]();
}
function etincelle(L) {
  if (L.filter(x => x != null).length < 2) return ''; const x = i => (i * 236 / (L.length - 1) + 2).toFixed(1), y = p => (4 + (1 - p) * 40).toFixed(1);
  return `<svg viewBox="0 0 240 48" height="48" preserveAspectRatio="none" role="img" aria-label="Dernières évaluations"><line x1="0" x2="240" y1="24" y2="24" stroke="var(--trait)" stroke-dasharray="4 4"/><path d="M${L.map((p, i) => p == null ? null : `${x(i)} ${y(p)}`).filter(Boolean).join('L')}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}
function accueil() {
  poser($('grandoeil'), oeil(0, 'accueil')); const c = !!E.service?.claude; $('d-ok').textContent = c ? 'Préparer avec Claude' : 'Préparer la veille'; $('d-regles').hidden = $('d-prive').hidden = !c;
  $('d-prive').textContent = `Claude reçoit ta phrase, les réglages de tes veilles passées et leurs résultats. Il ne reçoit ni les messages, ni les données, ni les mots de passe.${E.service?.mode === 'saas' ? '' : ' Un ou deux appels sont facturés sur ton compte Claude.'}`;

  poser($('exemples'), EXEMPLES.map(t => `<button type="button" data-phrase="${esc(t)}">${esc(t)}</button>`).join(''));
  poser($('departs'), Object.entries(MODELES).sort(([, p], [, q]) => !p.besoin - !q.besoin).map(([n, m]) => `<button data-m="${esc(n)}"><b>${esc(m.besoin ? n : 'Composer moi-même')}</b><small>${esc(m.besoin || 'Une veille vide, indice par indice.')}</small></button>`).join(''));
}
function guide() {
  const v = E.v, a = v.apprentissage, R = recus().map(porteuse), n_recus = R.filter(n => v.derniers[n]).length, rep = a ? a.oui + a.non : 0; let masque = false; try { masque = localStorage.getItem(`guide-${v.nom}`); } catch { }
  $('guide').hidden = v.essai || masque || n_recus === R.length && (!a || rep >= a.minimum); if ($('guide').hidden) return;
  const pas = [[n_recus === R.length, 'Brancher tes sources', `${n_recus} sur ${R.length} ${n_recus > 1 ? 'donnent' : 'donne'} des nouvelles`, 'connexions'], [!!sortiesDe(v.config).length, 'Choisir comment être prévenu', 'facultatif : Slack, e-mail, webhook…', 'connexions'], ...(v.vierge ? [[false, 'L’essayer sur ton passé', 'facultatif : un fichier CSV suffit', 'passe']] : []), ...(a ? [[rep >= a.minimum, `Répondre à ${a.minimum} réveils`, `${rep} pour l’instant ; ensuite elle apprend toute seule`, 'reveils']] : [])];
  poser($('etapes'), pas.map(([ok, t, s, o]) => `<li class="${ok ? 'fait' : ''}"><button class="lien" data-${o === 'passe' ? 'passe' : 'o'}="${o}">${t}</button> <small>${ok ? 'fait' : s}</small></li>`).join(''));
}
function ensemble() {
  service();
  const L = E.veilles.filter(x => !x.essai).flatMap(x => x.en_attente.map(r => ({ ...r, nom: x.nom }))).sort((p, q) => q.t - p.t).slice(0, 8);
  const V = E.veilles.filter(x => !x.pause && eveil(x.dernier)).length; $('bonjour').textContent = V ? `${pl(V, 'veille')} ${V > 1 ? 'ont' : 'a'} quelque chose à te dire` : 'Tout est calme';
  const Q = E.veilles.filter(x => x.question && !x.essai); $('b-questions').hidden = !Q.length; poser($('questions'), Q.map(x => carteQuestion(x.question, x.nom)).join(''));
  const m = E.service.impact; $('b-ensemble-impact').hidden = !m; tableImpact(m, 'e-impact'); if (m) $('e-impact-dit').textContent = `${m.veilles} veilles et ${m.jugees} réponses réunies, rejouées avec et sans chaque aide.`;
  const p = E.service.partage; $('b-partage').hidden = !p; if (p && document.activeElement !== $('partage')) $('partage').checked = p.accord === true;
  $('boite').hidden = !L.length; poser($('attente'), L.map(r => carteReveil(r, null, r.nom)).join(''));
  poser($('tuiles'), E.veilles.map((x, i) => `<button data-v="${esc(x.nom)}" class="${eveil(x.dernier) && !x.pause ? 'eveil' : ''}"><i class="ciel">${oeil(x.pause ? 0 : ouvert(x.dernier), `t${i}`, !x.pause && eveil(x.dernier))}</i><b>${x.essai ? 'Démonstration' : esc(clair(x.nom))}</b><small>${esc(x.besoin)}</small>${etincelle(x.scores)}<span class="dit">${esc(etatDe(x))}</span>${x.en_panne.length ? `<span class="ko">Source en panne : ${esc(x.en_panne.map(clair).join(', '))}</span>` : ''}</button>`).join(''));
}
function suivi() {
  const v = E.v, d = v.dernier, a = v.apprentissage, L = v.liste, juges = L.filter(r => r.utile != null), R = noms(), branchees = R.some(n => ent(n).source);
  $('avis').innerHTML = !d || d.etat !== 'en pause' && !Object.keys(v.derniers).length ? `Attend ses premières données.${branchees ? ' Les sources vont être lues.' : ''}` : d.etat === "pas assez d'informations" ? '<b>Manque d’informations.</b> Trop peu de sources ont donné des nouvelles récentes.' : `<b>${{ 'en pause': 'En pause', 'réveil': 'Réveil', 'déjà signalé': 'Toujours en alerte', 'rejeté à la vérification': 'Alerte écartée après vérification' }[d.etat] ?? (d.score > .3 ? 'À surveiller' : 'Tout est calme')}.</b> ${d.etat === 'déjà signalé' ? 'Tu as déjà été prévenu.' : ''}`;
  const o = ouvert(d); poser($('oeil'), oeil(o, 'grand', eveil(d))); $('etat').className = eveil(d) ? 'eveil' : ''; poser($('jaugeEtat'), d?.score == null || d.etat === 'en pause' ? '' : `<b>${pc(d.score)}</b> besoin de réveil`);
  poser($('pourquoi'), d?.score > .3 || d?.etat === 'réveil' ? (v.raisons ?? []).map(t => `<li>${esc(t)}</li>`).join('') : ''); const g = v.progres, u = L.find(r => r.utile == null);
  poser($('dernier'), u && !v.essai ? eveil(d) && String(u.raisons) === String(v.raisons) ? `<li><div><b>Ce réveil t’a-t-il servi ?</b><small>${date(u.t)}</small></div>${boutons(u.reveil, null)}</li>` : carteReveil(u, null, null, 'Dernier réveil sans réponse, ') : '');
  poser($('compte'), [[v.reveils, v.reveils >= 50 ? 'derniers réveils' : v.reveils > 1 ? 'réveils' : 'réveil'], g ? [`${pc(g.debut)} → ${pc(g.recent)}`, 'de réveils utiles : les 8 premiers, puis les 8 derniers jugés'] : [juges.length ? pc(juges.filter(r => r.utile).length / juges.length) : '–', juges.length ? `utiles, sur ${pl(juges.length, 'réveil jugé', 'réveils jugés')}` : 'aucun réveil jugé'], [d ? (d.id + 1).toLocaleString('fr-FR') : 0, 'vérifications, sans appel à un LLM']].map(([n, t]) => `<div><b>${n}</b>${t}</div>`).join(''));
  courbe(); duel();
  poser($('entrees'), `<tbody>${R.map((n, i) => { const x = ent(n), l = v.derniers[n]?.at(-1), m = d?.M[i], r = v.releves[n]; const val = r?.erreur ? `Source en panne : ${r.erreur}` : x.type === 'heure' ? x.plage : x.type === 'manuel' ? 'réglé à la main' : l ? `${typeof l.v === 'number' ? l.v.toLocaleString('fr-FR') : l.v} · ${date(l.t)}` : 'rien reçu', dit = v.niveaux[n] ? v.niveaux[n].texte : val; return `<tr><td><b>${esc(clair(n))}</b>${frein(n) ? ' <span class="doux">(retient)</span>' : ''}</td><td class="${r?.erreur ? 'ko' : 'val'}" title="${esc(r?.erreur ? val : dit)}">${esc(r?.erreur ? val : dit)}</td><td class="jj" title="${m ? pc(d.X[i]) : ''}">${jauge(m ? d.X[i] : 0, frein(n), d?.X[i] >= .7)}</td><td>${m ? mesure(d.X[i], frein(n) ? ['inactif', 'actif en partie', 'actif'] : x.type === 'texte' ? ['non', 'un peu', 'oui'] : ['normal', 'à surveiller', 'alerte']) : 'inconnu'}${v.niveaux[n] && !v.essai ? ` <button class="lien" data-corriger="${esc(n)}" title="${esc(v.niveaux[n].texte)}">${v.niveaux[n].niveau > .5 ? 'Ce n’en est pas' : 'C’en est'}</button>` : ''}</td></tr>`; }).join('')}</tbody>`);
  const mains = R.filter(n => ent(n).type === 'manuel'); $('b-manuels').hidden = !mains.length;
  poser($('manuels'), mains.map(n => `<label class="cur"><span>${esc(clair(n))}</span><input type="range" min="0" max="1" step="0.05" data-e="${esc(n)}"><b></b></label>`).join('')); for (const e of $$('#manuels input')) { if (e !== glisse) e.value = ent(e.dataset.e).valeur; e.nextElementSibling.textContent = dosage(e.value); e.disabled = v.essai; }
}
const dosage = x => +x === 0 ? 'non' : +x === 1 ? 'oui' : pc(+x);
const mot = e => mesure(e.dataset.k === 'sensibilite' ? e.value * .8 + .1 : +e.value, e.dataset.k === 'sensibilite' ? SENS : POIDS);
function reglages() {
  const v = E.v; $('b-reglages').hidden = !v.apprentissage;
  poser($('reglages'), `<label class="cur sens"><b></b><input type="range" min="0" max="1" step="0.05" data-k="sensibilite" aria-label="Sensibilité"><small class="bouts"><span>déranger moins</span><span>rater moins</span></small></label><h3>Importance de chaque indice</h3><div class="grille">` + noms().map(n => `<label class="cur"><span>${esc(clair(n))}</span><input type="range" min="0.05" max="1" step="0.05" data-k="importances" data-e="${esc(n)}"><b></b></label>`).join('') + '</div>');
  for (const e of $$('#reglages input')) { const { k, e: n } = e.dataset; if (e !== glisse) e.value = k === 'sensibilite' ? E.brouillon?.sensibilite ?? v.config.sensibilite : E.brouillon?.importances?.[n] ?? ent(n).importance; e.parentElement.querySelector('b').textContent = mot(e); e.disabled = v.essai; }
  $('essaiReglages').hidden = !E.brouillon;
}
const raisons = (P, score) => (P ?? []).slice(0, 2).map(p => `<li>${p.sans < score ? `Sans « ${esc(clair(p.entree))} », le besoin tomberait à ${pc(p.sans)}` : `« ${esc(clair(p.entree))} » retient : sans lui, le besoin serait à ${pc(p.sans)}`}.</li>`).join('');
function courbe() {
  const s = $('courbe'), W = s.clientWidth || 700, H = 200, L = E.H, x = i => 52 + i * (W - 70) / Math.max(1, L.length - 1), y = p => 10 + (1 - p) * (H - 44), val = h => h.score ?? (h.etat === 'réveil' || h.etat === 'déjà signalé' ? 1 : 0);
  s.setAttribute('height', H); s.setAttribute('viewBox', `0 0 ${W} ${H}`); if (L.length < 2) return poser(s, `<text x="0" y="24" style="font-weight:400;fill:var(--doux)">La courbe apparaît après deux évaluations.</text>`);
  const pt = L.map((h, i) => `${x(i).toFixed(1)} ${y(val(h)).toFixed(1)}`), txt = (X, Y, t, a) => `<text x="${X}" y="${Y}" text-anchor="${a}" style="font-weight:400;fill:var(--doux)">${t}</text>`;
  poser(s, `<rect x="52" y="${y(1)}" width="${W - 70}" height="${y(.5) - y(1)}" fill="var(--aube)" opacity=".55"/>` + [0, .5, 1].map(p => `<line x1="52" x2="${W - 18}" y1="${y(p)}" y2="${y(p)}" stroke="${p === .5 ? 'var(--ink)' : 'var(--trait)'}" ${p === .5 ? 'stroke-dasharray="4 4"' : ''}/>${txt(44, y(p) + 5, pc(p), 'end')}`).join('') + `<path d="M${x(0)} ${y(0)}L${pt.join('L')}L${x(L.length - 1)} ${y(0)}Z" fill="var(--nuit)" opacity=".6"/><path d="M${pt.join('L')}" fill="none" stroke="var(--brun)" stroke-width="2" stroke-linejoin="round"/>`
    + L.map((h, i) => val(h) > .5 ? `<circle cx="${x(i).toFixed(1)}" cy="${y(val(h)).toFixed(1)}" r="${h.etat === 'réveil' ? 6 : 3.5}" fill="${h.etat === 'réveil' ? 'var(--rose)' : 'var(--bg)'}" stroke="var(--rose)" stroke-width="2"><title>${date(h.t)} : ${pc(val(h))}, ${ETAT[h.etat]}</title></circle>` : '').join('') + `<line id="repere" y1="10" y2="${H - 34}" stroke="var(--doux)" visibility="hidden"/>` + txt(52, H - 6, date(L[0].t), 'start') + txt(W - 18, H - 6, date(L.at(-1).t), 'end'));
}
const indices = (X, M) => noms().map((n, i) => `${clair(n)} : ${M[i] ? mesure(X[i], frein(n) ? ['inactif', 'actif en partie', 'actif'] : ['normal', 'à surveiller', 'alerte']) : 'inconnu'}`).join(' · ');
const boutons = (id, u, nom) => E.v?.essai ? `<div>${u == null ? '' : u ? 'Vrai besoin (réponse simulée)' : 'Fausse alerte (réponse simulée)'}</div>` : `<div class="cmd"><button data-id="${id}" data-n="${esc(nom)}" data-u="1" aria-pressed="${u === true}">Utile</button><button data-id="${id}" data-n="${esc(nom)}" data-u="0" aria-pressed="${u === false}">Inutile</button></div>`;
const NOM_SORTIE = { code: 'ton code', webhook: 'webhook', slack: 'Slack', discord: 'Discord', telegram: 'Telegram', ntfy: 'ntfy', email: 'e-mail', claude: 'Claude' };
const carteQuestion = (q, nom, titre = clair(nom)) => `<li><div><b>${esc(titre)}, ${date(q.t)}</b>${q.raisons.length ? `<ul>${q.raisons.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}</div><div class="cmd"><button data-id="${q.id}" data-n="${esc(nom)}" data-u="1">Oui</button><button data-id="${q.id}" data-n="${esc(nom)}" data-u="0">Non</button><button class="lien" data-passer="${q.id}" data-n="${esc(nom)}">Je ne sais pas</button></div></li>`;
const LEVIER = { reponses: 'Apprendre de tes réponses', question: 'La question du jour', llm: 'L’avis de ton LLM', taille: 'La taille de réseau choisie', socle: 'Les réponses des autres' };
const VERDICT = { aide: 'Oui, ça l’aide', gene: 'Non, ça la gêne', incertain: 'Trop tôt pour le dire' };
function tableImpact(m, ou) {
  const n = x => `${pl(x.inutiles, 'réveil inutile', 'réveils inutiles')}, ${pl(x.rates, 'besoin raté', 'besoins ratés')}`;
  poser($(ou), m ? `<thead><tr><th>Aide</th><th>Avec</th><th>Sans</th><th>Est-ce utile ?</th></tr></thead><tbody>${m.leviers.map(l => `<tr><td>${LEVIER[l.nom]}</td><td>${n(l.avec)}</td><td>${n(l.sans)}</td><td>${VERDICT[l.verdict]}</td></tr>`).join('')}</tbody>` : '');
  $(`${ou}-llm`).textContent = m?.llm.compares ? `Quand vous avez tous les deux répondu, ton LLM était d’accord avec toi ${m.llm.d_accord} fois sur ${m.llm.compares}.` : '';
}
function impact(a) {
  const m = a?.impact; $('b-impact').hidden = !a || E.v.essai; if (!a) return; tableImpact(m, 'impact');
  $('impact-dit').textContent = m ? `Tes ${m.jugees} réponses ont été rejouées dans l’ordre, avec et sans chaque aide. Prochaine mesure à ${a.impact_des} réponses.` : `Dès ${a.impact_des} réponses de ta part, la veille les rejouera avec et sans chaque aide, pour voir laquelle sert.`;
}
function carteReveil(r, utile, nom, avant = '') {
  const textes = Object.values(r.derniers).filter(x => typeof x.at(-1) === 'string').map(x => `« ${x.at(-1)} »`).join(' '), envois = (r.envois ?? []).map(e => `<span class="${e.etat === 'transmis' ? '' : 'ko'}">${esc(NOM_SORTIE[e.type] ?? e.type)} : ${esc(e.etat)}</span>`).join(' · ');
  return `<li><div><b>${avant}${nom ? `${esc(clair(nom))}, ${date(r.t)}` : date(r.t)}</b>${r.envoi === 'passé' ? ' <span class="doux">(ton passé, rejoué)</span>' : ''}${r.raisons?.length ? `<ul>${r.raisons.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : r.pourquoi?.length ? `<ul>${raisons(r.pourquoi, r.score)}</ul>` : `<small>${esc(Object.entries(r.indices).map(([n, x]) => `${clair(n)} ${typeof x === 'number' ? pc(x) : x}`).join(' · '))}</small>`}${textes && !r.raisons?.length ? `<small>${esc(textes.slice(0, 300))}</small>` : ''}${r.reponse ? `<p class="reponse"><b>Claude</b> ${esc(r.reponse)}</p>` : ''}${r.avis_llm == null ? '' : `<small>Ton LLM pense que ce réveil était ${r.avis_llm ? 'utile' : 'inutile'}. Ta réponse l’emporte.</small>`}${envois ? `<small>${envois}</small>` : ''}</div>${boutons(r.reveil, utile, nom)}</li>`;
}
function reveils() {
  const v = E.v, a = v.apprentissage; impact(a); $('relire').hidden = !a || !v.a_relire.length || v.essai; for (const i of ['entrainer', 'version']) $(i).hidden = !a || v.essai; $('b-oubli').hidden = v.essai || !v.dernier; $('b-question').hidden = !v.question || v.essai; poser($('question'), v.question ? carteQuestion(v.question, v.nom, 'Le réseau a hésité') : '');
  poser($('mots'), Object.entries(v.mots_appris ?? {}).map(([n, m]) => `<p><b>${esc(clair(n))}</b>${m.annoncent.length ? ` : inquiètent ${m.annoncent.map(z => `<mark>${esc(z)}</mark>`).join(' ')}` : ''}${m.rassurent.length ? `${m.annoncent.length ? ' ;' : ' :'} rassurent ${m.rassurent.map(z => `<mark class="r">${esc(z)}</mark>`).join(' ')}` : ''}</p>`).join(''));
  if (a) {
    const n = a.oui + a.non; $('appris').textContent = `${pl(n, 'réponse')} : ${pl(a.oui, 'vrai besoin', 'vrais besoins')}, ${pl(a.non, 'réveil inutile ou cas calme', 'réveils inutiles ou cas calmes')}. ` + (a.version ? `Le réseau en est à sa version ${a.version}.` : `Le réseau réapprend tout seul à partir de ${a.minimum} réponses, dont 2 de chaque sorte, puis toutes les 5.`) + (a.socle ? ' Il s’appuie aussi sur les réponses anonymes de veilles qui ressemblent à la tienne ; les tiennes prennent le dessus.' : '');
    $('entrainer').disabled = n < a.minimum && !v.consignes.length; poser($('version'), a.versions.map(x => `<option value="${x}">${x ? `Version ${x}` : 'Réseau de départ'}</option>`).join('')); $('version').value = a.version;
  } else $('appris').textContent = 'Cette veille suit une règle : tes réponses sont gardées, mais elle n’apprend pas.';
  poser($('reveils'), v.liste.map(r => carteReveil(r, r.utile)).join('') || '<li>Aucun réveil pour l’instant.</li>');
  poser($('douteux'), v.a_relire.map(h => `<li><div><b>${date(h.t)}</b><small>${esc(indices(h.X, h.M))}</small></div><div class="cmd"><button data-id="${h.id}" data-u="1">Oui</button><button data-id="${h.id}" data-u="0">Non</button></div></li>`).join(''));
}
const profondeur = c => `${pl(c.length, 'couche')} : ${c.join(' puis ')}${c.length > 1 ? '' : ' neurones'}`;
function duel() {
  const D = E.v.duel; $('b-duel').hidden = !D; if (!D) return;
  poser($('duel'), `<thead><tr><th>Réseau</th><th>Avis du moment</th><th>Incidents vus</th><th>Réveils inutiles</th></tr></thead><tbody>${D.reseaux.map(r => `<tr class="${r.couches ? '' : 'mieux'}"><td>${r.couches ? profondeur(r.couches) : 'Le mélange des trois'}</td><td>${r.avis == null ? '–' : jauge(r.avis, false, r.avis > .5) + pc(r.avis)}</td><td>${r.vus} sur ${D.incidents}</td><td>${r.inutiles}</td></tr>`).join('')}</tbody>`);
}
const reseaux = () => E.poids.melange ?? [E.poids];
function situation() { const n = noms().length, d = E.v.dernier; return { ...reglage(), X: Array(n).fill(0), M: Array(n).fill(1), ...(d ? { X: d.X, M: d.M } : {}), ...(E.essai ?? {}) }; }
function reseau() {
  const a = E.v.apprentissage, ok = a && E.poids?.p; for (const e of $$('.reseau')) e.style.display = ok ? '' : 'none'; $('cle').hidden = !ok || $('vue').value !== 'signal';
  if (!ok) { $('legende').textContent = a ? 'Chargement…' : `Cette veille suit une règle fixe, sans réseau de neurones : ${phrase(E.v.config.regle)}.`; return; }
  const opt = $('vue').querySelector('[value=appris]'); opt.disabled = !E.poids.p0; if (opt.disabled && $('vue').value === 'appris') $('vue').value = 'signal';
  const vue = $('vue').value, c = situation(), R = reseaux(), P = R.reduce((a, r) => a + score(r.p, c.X, c.M, c.A, c.S), 0) / R.length, C = tailles(R[0].p);
  $('legende').textContent = `${pl(c.X.length, 'indice')}, ${R.length > 1 ? `${R.length} réseaux de ${R.map(r => tailles(r.p).length).join(', ').replace(/, (\d+)$/, ' et $1')} couches, dont la veille fait la moyenne` : C.length ? C.map(n => pl(n, 'neurone')).join(' puis ') : 'aucune couche cachée'}, ${pl(R.reduce((a, r) => a + nbPoids(r.p), 0), 'poids', 'poids')}. ` + { poids: 'Plus un trait est épais, plus la liaison est forte.', signal: 'Les traits montrent ce qui s’écarte d’une situation calme.', appris: 'Plus un trait est épais, plus tes réponses ont modifié la liaison.' }[vue] + (a.taille ? ` Après ${a.taille.reponses} réponses, ${a.taille.compares.length} tailles de réseau ont été comparées : ${String(a.taille.garde) === String(a.taille.avant) ? 'aucune ne fait nettement mieux, la taille n’a pas changé' : `${profondeur(a.taille.garde)} fait nettement mieux et remplace ${profondeur(a.taille.avant)}`}.` : '');
  $('direct').hidden = !E.essai; $('essai').innerHTML = `<b>Besoin de réveil : ${pc(P)}</b>, ${P > .5 ? 'la veille réveillerait' : 'elle resterait endormie'}. <span class="doux">${E.essai ? 'Essai aux curseurs.' : 'Situation actuelle.'}</span>`;
  poser($('curseurs'), noms().map((n, i) => `<label class="cur${frein(n) ? ' f' : ''}"><span>${esc(clair(n))}</span><input type="range" min="0" max="1" step="0.01" data-i="${i}"><b></b></label>`).join('') + '<label class="cur"><span>Sensibilité</span><input type="range" min="0" max="1" step="0.01" data-i="S"><b></b></label>');
  for (const e of $('curseurs').querySelectorAll('input')) { const v = e.dataset.i === 'S' ? c.S : c.X[e.dataset.i]; if (e !== document.activeElement || Math.abs(e.value - v) > .006) e.value = v; e.nextElementSibling.textContent = virgule(v); }
  schema(c, vue, P);
}
function schema({ X, M, A, S }, vue, P) {        // un réseau par bande ; un mélange en a plusieurs, qui se rejoignent dans l'avis final
  const signal = vue === 'signal', L = reseaux().map(r => ({ T: signal ? trajet(null, r.p, X, M, A, S).T : liaisons(r.p, A, vue === 'appris' ? r.p0 : null).T, C: tailles(r.p), P: score(r.p, X, M, A, S) })), plusieurs = L.length > 1;
  const s = $('n'), W = s.clientWidth || 600, R = [...noms().map(clair), 'Sensibilité'], V = [...X, S], xe = Math.min(W * .4, Math.max(...R.map(n => n.length)) * 8.2 + 26), lettres = Math.floor((xe - 24) / 7.6), xs = W - 34, xa = plusieurs ? xs - Math.max(64, W * .12) : xs;
  const bande = plusieurs ? 230 : Math.max(360, R.length * 32), Ht = bande * L.length, he = Math.min(Ht, Math.max(360, R.length * 32)), ye = j => (Ht - he) / 2 + 16 + j * (he - 32) / (R.length - 1);
  const col = v => !signal ? 'var(--ink)' : v > 0 ? 'var(--rose)' : 'var(--brun)', mini = signal ? .6 : .05, trait = (x1, y1, x2, y2, v, f) => { const q = (x2 - x1) * .45; return `<path d="M${x1} ${y1}C${x1 + q} ${y1} ${x2 - q} ${y2} ${x2} ${y2}" fill="none" stroke="${col(v)}" stroke-width="${(f * (signal ? 6 : 4)).toFixed(1)}" opacity="${((signal ? .25 : .08) + .6 * f).toFixed(2)}"/>`; };
  const avis = (x, y, r, p) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${p > .5 ? 'var(--rose)' : 'var(--bg)'}" stroke="${p > .5 ? 'var(--rose)' : 'var(--ink)'}" stroke-width="2"/><text x="${x}" y="${y + 5}" text-anchor="middle" style="fill:${p > .5 ? 'var(--surrose)' : 'var(--ink)'}">${pc(p)}</text>`; let g = '', noeuds = '';
  L.forEach(({ T, C, P: Pr }, b) => {
    const nc = C.length, milieu = bande * (b + .5), x = l => l < 0 ? xe : l === nc ? xa : xe + (xa - xe) * (l + 1) / (nc + 1), pas = l => Math.min(23, (bande - 20) / C[l]), y = (l, k) => l < 0 ? ye(k) : l === nc ? milieu : milieu + (k - (C[l] - 1) / 2) * pas(l);
    T.forEach((Z, l) => { const m = Math.max(mini, ...Z.flat().map(Math.abs)), t = []; Z.forEach((a, j) => a.forEach((v, k) => { const f = Math.abs(v) / m; if (f >= .07) t.push([f, j, k, v]); })); t.sort((a, b) => b[0] - a[0]);
      for (const [f, j, k, v] of t.slice(0, 260).reverse()) g += trait(x(l - 1), y(l - 1, j), x(l), y(l, k), v, f); });
    C.forEach((H, l) => { const z = T[l + 1].map(a => a.reduce((u, v) => u + v, 0)), m = Math.max(mini, ...z.map(Math.abs)), r = Math.min(8, pas(l) / 2 - 1); z.forEach((v, k) => { noeuds += `<circle cx="${x(l)}" cy="${y(l, k)}" r="${r}" fill="var(--bg)" stroke="var(--ink)" stroke-width="1.5"/><circle cx="${x(l)}" cy="${y(l, k)}" r="${r * Math.sqrt(Math.abs(v) / m)}" fill="${col(v)}"/>`; }); });
    if (plusieurs) { g += `<path d="M${xa} ${milieu}L${xs} ${Ht / 2}" stroke="var(--ink)" stroke-width="2" opacity=".5"/>`; noeuds += avis(xa, milieu, 24, Pr); }
  });
  R.forEach((n, j) => { const k = E.poids.signe[j] < 0 ? 'var(--brun)' : 'var(--ink)'; g += `<g><title>${esc(n)} : ${virgule(V[j])}</title><text x="${xe - 14}" y="${ye(j) + 5}" text-anchor="end">${esc(n.length > lettres ? n.slice(0, lettres - 1) + '…' : n)}</text><circle cx="${xe}" cy="${ye(j)}" r="8" fill="var(--bg)" stroke="${k}" stroke-width="2" ${j < M.length && !M[j] ? 'stroke-dasharray="3 3"' : ''}/><circle cx="${xe}" cy="${ye(j)}" r="${8 * Math.sqrt(V[j])}" fill="${k}"/></g>`; });
  s.setAttribute('height', Ht); s.setAttribute('viewBox', `0 0 ${W} ${Ht}`); s.innerHTML = g + noeuds + avis(xs, Ht / 2, 30, P);
}
const lisible = o => '{\n' + Object.entries(o).filter(([, x]) => x !== undefined).map(([k, x]) => ` ${JSON.stringify(k)}: ` + (x && typeof x === 'object' && !Array.isArray(x) && Object.keys(x).length ? '{\n' + Object.entries(x).map(([a, b]) => `  ${JSON.stringify(a)}: ${JSON.stringify(b)}`).join(',\n') + '\n }' : JSON.stringify(x))).join(',\n') + '\n}';
// ----- connexions -----
const MESURE = { disponible: 'Répond ou non', temps_ms: 'Temps de réponse, en ms', certificat_jours: 'Jours avant la fin du certificat' }, SEUILS = { disponible: [1, 0], temps_ms: [500, 3000], certificat_jours: [30, 7] };
const SOURCES = {
  code: { nom: 'Envoyée par un autre outil', types: ['metrique', 'mots', 'texte'], champs: [] },
  site: { nom: 'Surveiller un site', types: ['metrique'], champs: [['adresse', 'Adresse du site', 'url', 'https://'], ['mesure', 'À mesurer', MESURE]] },
  json: { nom: 'Lire une API (JSON)', types: ['metrique', 'mots', 'texte'], champs: [['adresse', 'Adresse', 'url', 'https://'], ['chemin', 'Où lire la valeur', 'text', 'donnees.0.prix', 1], ['entetes', 'En-têtes, un par ligne', 'long', 'Authorization: Bearer …', 1]] },
  rss: { nom: 'Suivre un flux RSS', types: ['mots', 'texte'], champs: [['adresse', 'Adresse du flux', 'url', 'https://']] },
  mail: { nom: 'Lire une boîte mail', types: ['mots', 'texte'], local: 1, champs: [['serveur', 'Serveur IMAP', 'text', 'imap.exemple.fr'], ['utilisateur', 'Utilisateur', 'text', ''], ['mot_de_passe', 'Mot de passe d’application', 'password', ''], ['dossier', 'Dossier', 'text', 'INBOX', 1], ['expediteur', 'Seulement de', 'text', '@client.fr', 1]] },
  fichier: { nom: 'Suivre un fichier', types: ['metrique', 'mots', 'texte'], local: 1, champs: [['chemin', 'Chemin sur la machine du service', 'text', '/var/log/app.log']] },
};
const SORTIES = {
  webhook: { nom: 'Webhook (n8n, Make, ton agent…)', champs: [['adresse', 'Adresse', 'url', 'https://']] },
  slack: { nom: 'Slack', champs: [['adresse', 'Adresse du webhook entrant Slack', 'url', 'https://hooks.slack.com/…']] }, discord: { nom: 'Discord', champs: [['adresse', 'Adresse du webhook Discord', 'url', 'https://discord.com/api/webhooks/…']] },
  telegram: { nom: 'Telegram', champs: [['jeton', 'Jeton du bot', 'password', '123456:ABC…'], ['conversation', 'Numéro de conversation', 'text', '']] },
  ntfy: { nom: 'Téléphone, avec ntfy', champs: [['adresse', 'Adresse du sujet ntfy', 'url', 'https://ntfy.sh/un-nom-difficile-a-deviner']] },
  email: { nom: 'E-mail', local: 1, champs: [['a', 'Adresse', 'email', '']], note: 'Le service a besoin de la variable AWAIKE_SMTP.' },
  claude: { nom: 'Demander à Claude (payant)', local: 1, champs: [['consigne', 'Que doit-il faire du réveil ?', 'long', 'Analyse la situation et propose les trois premières actions.'], ['max_par_jour', 'Appels par jour, au plus', 'number', '20']], note: 'Chaque réveil fait un appel facturé sur ton compte. Sa réponse accompagne les autres messages. Il dit aussi si le réveil était utile : son avis compte moitié moins que le tien, qui l’emporte. Le service a besoin de tes identifiants et de la variable AWAIKE_MODELE.' },
};
const sortiesDe = c => [...(['webhook', 'workflow_n8n'].includes(c.reveil) && c.webhook ? [{ type: 'webhook', adresse: c.webhook }] : []), ...(c.sorties ?? [])];
const permis = o => Object.entries(o).filter(([, x]) => !x.local || E.service.mode !== 'saas');
const champ = ([k, t, genre, ex, libre], o) => { const x = k === 'entetes' ? Object.entries(o.entetes ?? {}).map(z => z.join(': ')).join('\n') : o[k] ?? ''; return `<label class="${genre === 'long' ? 'large2' : ''}">${t}${libre ? ' <small>facultatif</small>' : ''}${typeof genre === 'object' ? `<select name="${k}">${Object.entries(genre).map(([v, n]) => `<option value="${v}" ${v === x ? 'selected' : ''}>${n}</option>`).join('')}</select>` : genre === 'long' ? `<textarea name="${k}" rows="2" placeholder="${esc(ex)}" ${libre ? '' : 'required'}>${esc(x)}</textarea>` : `<input name="${k}" type="${genre}" value="${esc(x)}" placeholder="${esc(ex)}" autocomplete="off" ${libre ? '' : 'required'}>`}</label>`; };
function lireChamps(f, D) {
  const o = { type: f.elements.type.value }; for (const [k, , genre] of D[o.type].champs) { const x = f.elements[k].value.trim(); if (!x) continue; o[k] = genre === 'number' ? +x : k === 'entetes' ? Object.fromEntries(x.split('\n').filter(Boolean).map(l => { const i = l.indexOf(':'); if (i < 1) throw Error('Un en-tête s’écrit « Nom: valeur ».'); return [l.slice(0, i).trim(), l.slice(i + 1).trim()]; })) : x; } return o;
}
const boutonsBranche = essai => `<p class="retour" role="status"></p><div class="cmd"><button class="fort">Enregistrer</button>${essai ? '<button type="button" data-essai>Essayer</button>' : ''}<button type="button" data-fermer>Annuler</button></div>`;
function formSource(n, type, o = {}) {
  const x = ent(n), S = SOURCES[type], m = o.mesure ?? 'disponible', [bas, haut] = type === 'site' && o.type !== 'site' ? SEUILS[m] : [x.normal, x.alerte], u = `${E.v.entree}?entree=${encodeURIComponent(racine(n))}`;
  return `<label>D’où vient « ${esc(clair(racine(n)))} » ?<select name="type">${permis(SOURCES).filter(([, z]) => z.types.includes(x.type)).map(([k, z]) => `<option value="${k}" ${k === type ? 'selected' : ''}>${z.nom}</option>`).join('')}</select></label>` + (type === 'code' ? (E.service.mode === 'code' ? '<p class="large2">Ton programme la donne avec « donner » ou « brancher ».</p>' : `<div class="large2"><p>Donne cette adresse à l’outil qui envoie (GitHub, Stripe, n8n…). Garde-la pour toi : elle suffit pour envoyer. Ajoute « &chemin=issue.title » pour ne garder qu’une partie du JSON reçu.</p><pre>${esc(u.startsWith('http') ? u : location.origin + u)}</pre><button type="button" data-copie>Copier l’adresse</button></div>`)
    : S.champs.map(c => champ(c, o)).join('') + `<label>À lire toutes les… minutes<input name="minutes" type="number" min="1" max="10080" value="${o.toutes_les_minutes ?? 5}" required></label>` + (x.type === 'metrique' && x.mesure !== 'inhabituel' ? `<label>Valeur normale<input name="normal" type="number" step="any" value="${bas}" required></label><label>Valeur d’alerte<input name="alerte" type="number" step="any" value="${haut}" required></label>` : '')) + boutonsBranche(type !== 'code');
}
const formSortie = (type, o = {}) => `<label>Prévenir par<select name="type">${permis(SORTIES).map(([k, z]) => `<option value="${k}" ${k === type ? 'selected' : ''}>${z.nom}</option>`).join('')}</select></label>${SORTIES[type].champs.map(c => champ(c, o)).join('')}${SORTIES[type].note ? `<p class="large2">${SORTIES[type].note}</p>` : ''}${boutonsBranche(type !== 'claude')}`;
// ----- les réponses de la personne, rejouées comme des tests -----
const cleCas = v => JSON.stringify([v.nom, v.apprentissage?.version, v.liste.map(r => [r.reveil, r.utile]), v.apprentissage?.oui, v.apprentissage?.non, v.config, v.variantes?.variantes.map(x => [x.id, x.creee])]);
function chargerCas() {
  const v = E.v, cle = cleCas(v); if (v.essai || E.casCle === cle) return; E.casCle = cle;
  appel(`veilles/${v.nom}/cas`).then(r => { if (E.casCle === cle && E.v?.nom === v.nom) { E.cas = { nom: v.nom, ...r }; dessiner(); } }, x => { if (E.casCle === cle) { E.casCle = null; E.cas = null; $('k-dit').textContent = x.message; } });
}
const agit = o => o == null ? 'impossible à rejouer' : o ? 'te réveillerait' : 'te laisserait dormir';
function carteCas(z, configs) {
  const autres = configs.slice(1).filter(c => z.obtenus[c.id] !== z.obtenus.service);
  const faits = z.raisons.length ? z.raisons : Object.entries(z.niveaux).filter(([, x]) => x > .05).map(([n, x]) => `${clair(n)} : niveau ${pc(x)}`);
  return `<li><div><b>${date(z.t)}</b>${faits.length ? `<ul>${faits.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}<small>Ta réponse : il fallait ${z.attendu ? 'te réveiller' : 'te laisser dormir'}. Aujourd’hui, la veille ${agit(z.obtenus.service)}${z.score == null ? '' : ` (besoin estimé à ${pc(z.score)})`}.</small>${autres.map(c => `<small>« ${esc(c.nom)} » ${agit(z.obtenus[c.id])}.</small>`).join('')}</div><div class="cmd"><button data-id="${z.id}" data-u="1" aria-pressed="${z.attendu}">Me réveiller</button><button data-id="${z.id}" data-u="0" aria-pressed="${!z.attendu}">Me laisser dormir</button></div></li>`;
}
function lesCas() {
  chargerCas(); const k = E.cas?.nom === E.v.nom ? E.cas : null, L = k?.cas ?? [], sait = z => z.obtenus.service != null, faux = z => sait(z) && z.obtenus.service !== z.attendu, rates = L.filter(faux), bons = L.filter(z => !faux(z));
  $('k-dit').textContent = !k ? 'Je rejoue tes cas…' : L.length ? 'Chacune de tes réponses devient un test : avec ce qu’elle avait reçu à ce moment-là, la veille ferait-elle ce que tu attends ? Elle a déjà appris de ces cas : tout réussir ne garantit pas la suite.' : 'Aucun cas pour l’instant. Réponds à un réveil, ou signale un raté dans l’onglet Réveils : chaque réponse deviendra un test.';
  poser($('k-bilan'), L.length ? `<thead><tr><th>Configuration</th><th>Cas réussis</th><th>Besoins ratés</th><th>Réveils inutiles</th></tr></thead><tbody>${k.configs.map(c => `<tr><td>${esc(c.nom)}</td><td>${c.reussis} sur ${c.total}</td><td>${c.rates}</td><td>${c.inutiles}</td></tr>`).join('')}</tbody>` : '');
  $('b-k-rates').hidden = !rates.length; poser($('k-rates'), rates.map(z => carteCas(z, k.configs)).join(''));
  $('b-k-bons').hidden = !bons.length; $('k-bons-titre').textContent = pl(bons.length, 'autre cas', 'autres cas'); poser($('k-bons'), bons.map(z => carteCas(z, k.configs)).join(''));
}
// ----- variantes -----
const LIBELLES = { besoin: 'besoin', sensibilite: 'sensibilité', repos_minutes: 'ne pas redéranger avant (min)', minimum_informations: 'indices reçus au minimum', decision: 'décision', regle: 'règle', couches: 'couches du réseau', normal: 'valeur rassurante', alerte: 'valeur d’alerte', importance: 'importance', effet: 'effet', mots: 'mots', nombre: 'nombre de messages', cherche: 'phrases types', contraire: 'phrases contraires', memoire_minutes: 'un message compte pendant (min)', fraicheur_minutes: 'une valeur reste valable (min)', mesure: 'façon de mesurer', dans_minutes: 'prévenir avant (min)', sur_minutes: 'durée du changement (min)', valeur: 'position', plage: 'plage', message: 'message lu' };
const GENRES = { metrique: 'un nombre', mots: 'des mots', texte: 'le sens d’un message', heure: 'un horaire', manuel: 'un interrupteur' };
const phrase = r => Object.entries(r).map(([k, L]) => `${k === 'toutes' ? 'tout à la fois' : 'au moins un'} parmi ${L.map(z => clair(z.entree)).join(', ')}`).join(), valeur = x => x == null ? 'par défaut' : typeof x === 'number' ? x.toLocaleString('fr-FR') : Array.isArray(x) ? x.length > 6 ? `${x.length} éléments` : x.join(', ') : typeof x === 'object' ? JSON.stringify(x) : String(x);
const changement = c => { if (c.cle === 'decision') return c.apres === 'regle' ? 'Décision par une règle fixe' : 'Décision par le réseau, qui apprend'; if (c.cle === 'regle') return c.apres ? `Règle : ${phrase(c.apres)}` : 'Sans règle'; const n = c.entree ? `« ${clair(c.entree)} »` : ''; if (c.cle === 'retiree') return `${n} retiré`; if (c.cle === 'ajoutee') return `${n} ajouté : ${GENRES[c.apres]}`; const t = `${LIBELLES[c.cle] ?? c.cle} : ${['cherche', 'contraire'].includes(c.cle) ? 'modifiées' : `${valeur(c.avant)} → ${valeur(c.apres)}`}`; return n ? `${n}, ${t}` : t[0].toUpperCase() + t.slice(1); };
function variantes() {
  const t = E.v.variantes; if (!t) return; chargerCas(); const K = E.cas?.nom === E.v.nom ? E.cas.configs : [], tests = x => { const k = K.find(z => z.id === x.id), s = K[0]; return k?.total ? `<span class="duel"><b>${k.reussis} sur ${k.total}</b> cas réussis<small>en service : ${s.reussis}</small></span>` : ''; }; const c = t.comparaison, plein = t.variantes.length >= t.maximum;
  $('neuveVariante').disabled = plein; $('neuveVariante').textContent = plein ? `${t.maximum} variantes au plus` : 'Nouvelle variante'; $('b-desaccords').hidden = !t.desaccords.length;
  poser($('desaccords'), t.desaccords.map(d => `<li><div><b>${date(d.t)}</b><ul>${d.raisons.map(r => `<li>${esc(r)}</li>`).join('')}</ul><small>${d.variantes.length > 1 ? 'Variantes' : 'Variante'} : ${esc(d.variantes.join(', '))}</small></div><div class="cmd"><button data-id="${d.id}" data-u="1">Oui</button><button data-id="${d.id}" data-u="0">Non</button></div></li>`).join(''));
  poser($('variantes'), t.variantes.map(x => { const d = x.direct, s = x.service; return `<li><div><b>${esc(x.nom)}</b>${x.auteur === 'llm' ? ' <span class="doux">(proposée par un LLM)</span>' : ''} <span class="doux">depuis le ${date(x.creee)}</span>${x.note ? `<small>${esc(x.note)}</small>` : ''}<ul>${x.changements.map(z => `<li>${esc(changement(z))}</li>`).join('') || '<li>Identique à la configuration en service</li>'}</ul><p class="bilan"><span class="duel"><b>${d.reveils}</b> ${d.reveils > 1 ? 'réveils' : 'réveil'}<small>en service : ${s.reveils}</small></span>${d.vrais ? `<span class="duel"><b>${d.vus} sur ${d.vrais}</b> vrais besoins vus<small>en service : ${s.vus}</small></span>` : ''}${d.vrais || d.inutiles || s.inutiles ? `<span class="duel"><b>${d.inutiles}</b> ${d.inutiles > 1 ? 'inutiles' : 'inutile'}<small>en service : ${s.inutiles}</small></span>` : ''}${tests(x)}</p></div><div class="cmd"><button data-adopter="${x.id}">Mettre en service</button><button data-changer="${x.id}">Modifier</button><button data-jeter="${x.id}">Retirer</button></div></li>`; }).join('') || '<li>Aucune variante. Crées-en une, ou bouge un curseur dans Réglages puis choisis « Tester en parallèle ».</li>');
  $('c-quoi').textContent = `Chaque configuration part d’un réseau neuf, revit le même passé et apprend de tes réponses au fur et à mesure. ${t.recu ? `La veille se souvient de ${pl(t.recu, 'réception')}, depuis le ${date(t.depuis)}.` : 'La veille n’a encore rien reçu : utilise un fichier.'}`;
  $('c-recu').disabled = $('c-choisir').disabled = !!c?.en_cours; $('c-recu').hidden = t.recu < 2; $('a-adresse').textContent = E.v.atelier.startsWith('http') ? E.v.atelier : location.origin + E.v.atelier; $('a-claude').hidden = E.service.mode === 'saas';
  poser($('comparaison'), !c ? '' : c.en_cours ? `<p>Je rejoue le passé : ${c.fait} configuration${c.fait > 1 ? 's' : ''} sur ${c.total}…</p>` : c.erreur ? `<p class="ko">${esc(c.erreur)}</p>` : resultat(c));
}
function resultat(c) {
  const [s, ...L] = c.configs, nom = id => c.configs.find(x => x.id === id)?.nom, b = s.bilan, mieux = L.filter(x => x.bilan.vus >= b.vus && x.bilan.inutiles <= b.inutiles && (x.bilan.vus > b.vus || x.bilan.inutiles < b.inutiles)).sort((x, y) => y.bilan.vus - x.bilan.vus || x.bilan.inutiles - y.bilan.inutiles)[0];
  const avis = !c.reponses ? 'Aucune réponse « utile / inutile » sur cette période : on peut compter les réveils, pas dire lesquels étaient justes.' : c.reponses < 10 ? `Seulement ${pl(c.reponses, 'réponse')} sur cette période : un écart peut être dû au hasard.` : mieux ? `« ${mieux.nom} » fait mieux que la configuration en service sur cette période.` : L.length ? 'Aucune variante ne fait nettement mieux que la configuration en service.' : 'Crée une variante pour avoir de quoi comparer.';
  return `<p><b>${esc(avis)}</b></p><div class="large"><table><thead><tr><th>Configuration</th>${b.vrais ? '<th>Vrais besoins vus</th>' : ''}${c.reponses ? '<th>Réveils inutiles</th><th>Sans réponse</th>' : ''}<th>Réveils</th></tr></thead><tbody>${c.configs.map(x => `<tr class="${x === mieux ? 'mieux' : ''}"><td>${esc(x.nom)}</td>${b.vrais ? `<td>${x.bilan.vus} sur ${x.bilan.vrais}</td>` : ''}${c.reponses ? `<td>${x.bilan.inutiles}</td><td>${x.bilan.sans_reponse}</td>` : ''}<td>${x.bilan.reveils}</td></tr>`).join('')}</tbody></table></div><p class="doux">${c.fichier ? 'Fichier' : 'Passé reçu'} du ${date(c.depuis)} au ${date(c.jusque)}, ${pl(c.lignes, 'réception')}${c.ignorees ? `, ${pl(c.ignorees, 'ligne ignorée', 'lignes ignorées')}` : ''}. Comparé le ${date(c.quand)}.</p>${c.ecarts.length ? `<details><summary>Où elles ne sont pas d’accord</summary><ul class="ecarts">${c.ecarts.map(e => `<li><b>${date(e.t)}</b> ${esc(e.raisons.join(' '))} <small>Réveil avec ${esc(e.qui.map(i => `« ${nom(i)} »`).join(', '))}, pas avec ${esc(c.configs.filter(x => !e.qui.includes(x.id)).map(x => `« ${x.nom} »`).join(', '))}.</small></li>`).join('')}</ul></details>` : ''}`;
}
async function comparer(corps) { try { await appel(`veilles/${E.v.nom}/variantes/comparer`, corps); $('msg').textContent = ''; } catch (x) { $('msg').textContent = x.message; scrollTo(0, 0); } }
function connexions() {
  const v = E.v, L = sortiesDe(v.config), dernier = v.liste.find(r => r.envois)?.envois ?? [], fixe = v.essai;
  for (const li of $('sources').children) if (E.branche === li.dataset.s) return exemples();      // un formulaire ouvert n'est pas redessiné
  poser($('sources'), noms().filter(n => ['heure', 'manuel'].includes(ent(n).type) || porteuse(racine(n)) === n).map(n => { const x = ent(n), g = mesurees(racine(n)), s = x.source, r = v.releves[n], auto = ['heure', 'manuel'].includes(x.type); return `<li data-s="${esc(n)}"><div><b>${esc(clair(racine(n)))}</b>${g.length > 1 ? `<small>Mesures sur chaque message : ${esc(g.map(clair).join(', '))}</small>` : ''}<small class="${r?.erreur ? 'ko' : ''}">${auto ? x.type === 'heure' ? `Horloge, ${esc(x.plage)}` : 'Réglé à la main, dans Suivi' : r?.erreur ? `En panne : ${esc(r.erreur)}` : s ? `${SOURCES[s.type].nom}, toutes les ${pl(s.toutes_les_minutes ?? 5, 'minute')}. ${esc(s.adresse ?? s.serveur ?? s.chemin)}` : v.derniers[n] ? 'Envoyée par un autre outil' : 'Rien reçu pour l’instant'}</small></div>${auto || fixe ? '' : `<div class="cmd"><button data-brancher="${esc(n)}">${s ? 'Changer' : 'Brancher'}</button></div>`}</li>`; }).join(''));
  poser($('sorties'), L.map((s, i) => { const e = dernier.find(z => z.type === s.type); return `<li><div><b>${SORTIES[s.type].nom}</b><small>${esc(s.adresse ?? s.a ?? s.consigne ?? s.conversation)}</small>${e ? `<small class="${e.etat === 'transmis' ? '' : 'ko'}">Dernier envoi : ${esc(e.etat)}</small>` : ''}</div>${fixe ? '' : `<div class="cmd"><button data-oter="${i}">Retirer</button></div>`}</li>`; }).join('') || '<li>Personne pour l’instant : les réveils s’affichent ici, et ton code peut les lire.</li>');
  $('b-passe').hidden = fixe; const Q = recus(); $('p-modele').textContent = `date;${Q.join(';')}\n31/01/2026 14:30;${Q.map(n => ent(porteuse(n)).type === 'metrique' ? 12.5 : 'un message').join(';')}`; if (E.passe && !v.vierge) $('p-garder').hidden = true;
  $('ajoutSortie').hidden = fixe || !$('f-sortie').hidden || L.length >= 5; exemples();
}
function exemples() {
  const v = E.v, u = `${location.origin}/veilles/${v.nom}`, cle = sessionStorage.getItem('jeton') ? ` \\\n  -H "Authorization: Bearer $AWAIKE_CLE"` : '', ex = Object.fromEntries(recus().map(r => [r, ent(porteuse(r)).type === 'metrique' ? ent(porteuse(r)).normal : 'un message reçu']));
  const code = E.service.mode === 'code', curl = (q, d) => `curl ${u}/${q}${cle} \\\n  -d '${JSON.stringify(d).replaceAll("'", "'\\''")}'`;
  $('ex1').textContent = code ? `veille.donner(${JSON.stringify(ex)})` : curl('donnees', { valeurs: ex }); $('ex2').textContent = code ? 'awaike.veille(config, au_reveil=ma_fonction)' : `curl "${u}/reveils?apres=41"${cle}`;
  $('ex3').textContent = code ? 'veille.retour(42, utile=True)' : curl('retours', { id: 42, utile: true }); $('signature').textContent = v.signature; $('b-signature').hidden = !sortiesDe(v.config).some(s => s.type === 'webhook'); $('config').textContent = lisible(v.config);
}
const enregistrer = c => appel('veilles', c), copie = () => structuredClone(E.v.config);
$('sources').addEventListener('change', e => { const f = e.target.form; if (!f) return; if (e.target.name === 'type') f.innerHTML = formSource(E.branche, e.target.value); if (e.target.name === 'mesure') [f.elements.normal.value, f.elements.alerte.value] = SEUILS[e.target.value]; });
$('f-sortie').addEventListener('change', e => { if (e.target.name === 'type') $('f-sortie').innerHTML = formSortie(e.target.value); });
async function envoyerSource(f, essai) {
  const n = E.branche, dire = t => { f.querySelector('.retour').textContent = t; };
  try {
    const c = copie(), x = c.entrees[n]; let plus = '';
    if (f.elements.type.value === 'code') delete x.source; else {
      x.source = { ...lireChamps(f, SOURCES), toutes_les_minutes: +f.elements.minutes.value };
      if (essai) { dire('Lecture…'); const r = await appel('essayer-source', { veille: E.v.nom, type: x.type, source: x.source }); return dire(r.valeurs.length ? `Ça marche. Lu : ${r.valeurs.map(z => typeof z === 'number' ? z.toLocaleString('fr-FR') : `« ${z.slice(0, 120)} »`).join(' ')}` : 'Ça marche, mais il n’y a rien à lire pour l’instant.'); }
      if (f.elements.normal) { x.normal = +f.elements.normal.value; x.alerte = +f.elements.alerte.value; }
      const m = 3 * x.source.toutes_les_minutes; if (x.type === 'metrique' && (x.fraicheur_minutes ?? 60) < m) { x.fraicheur_minutes = m; plus = ` Une valeur reste valable ${m} minutes.`; }
    }
    dire('Enregistrement…'); await enregistrer(c); E.branche = null; $('sources').dataset.h = ''; $('msg').textContent = `« ${clair(racine(n))} » est branché.${plus}`; dessiner();
  } catch (x) { dire(x.message); }
}
async function envoyerSortie(essai) {
  const f = $('f-sortie'), dire = t => { f.querySelector('.retour').textContent = t; };
  try {
    const s = lireChamps(f, SORTIES); if (essai) { dire('Envoi…'); await appel('essayer-sortie', { sortie: s }); return dire('Message d’essai envoyé.'); }
    await changerSorties(L => [...L, s]); f.hidden = true; $('msg').textContent = 'Sortie ajoutée.'; dessiner();
  } catch (x) { dire(x.message); }
}
function changerSorties(f) { const c = copie(); c.sorties = f(sortiesDe(c)); c.reveil = 'application'; delete c.webhook; return enregistrer(c); }
$('sources').addEventListener('submit', e => { e.preventDefault(); envoyerSource(e.target); }); $('f-sortie').onsubmit = e => { e.preventDefault(); envoyerSortie(); };
$('ajoutSortie').onclick = () => { const f = $('f-sortie'); f.innerHTML = formSortie('webhook'); f.hidden = false; dessiner(); f.querySelector('select').focus(); };
$('exporter').onclick = () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(E.v.config, null, 1)], { type: 'application/json' })); a.download = `${E.v.nom}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); };
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-brancher],[data-oter],[data-essai],[data-fermer],[data-copie],[data-m]'); if (!b) return; const d = b.dataset, f = b.closest('form');
  if ('brancher' in d) { const n = d.brancher, li = b.closest('li'), s = ent(n).source, avant = $('sources').querySelector('form'); if (avant) avant.remove(); E.branche = n; const g = document.createElement('form'); g.className = 'branche'; g.innerHTML = formSource(n, s?.type ?? 'code', s); li.append(g); g.querySelector('select').focus(); }
  else if ('oter' in d) agir(() => changerSorties(L => L.filter((_, i) => i !== +d.oter)), () => 'Sortie retirée.');
  else if ('essai' in d) { if (f.reportValidity()) f.id === 'f-sortie' ? envoyerSortie(true) : envoyerSource(f, true); }
  else if ('fermer' in d) { if (f.id === 'f-sortie') f.hidden = true; else { E.branche = null; f.remove(); } dessiner(); }
  else if ('copie' in d) navigator.clipboard.writeText(b.previousElementSibling.textContent).then(() => { b.textContent = 'Copiée'; }, () => { b.textContent = 'Copie impossible, sélectionne l’adresse'; });
  else editer(MODELES[d.m], false);
});

// ----- être prévenu dans le navigateur -----
const peut = 'Notification' in window && isSecureContext;
function signaler() {
  $('cloche').hidden = !peut || Notification.permission !== 'default'; const L = E.veilles.filter(x => !x.essai).flatMap(x => x.en_attente.map(r => ({ id: `${x.nom}/${r.reveil}`, r, x }))), avant = E.vus; E.vus = new Set([...(avant ?? []), ...L.map(z => z.id)]);
  if (avant && peut && Notification.permission === 'granted') for (const z of L) if (!avant.has(z.id)) { const n = new Notification(`Awaike : ${clair(z.x.nom)}`, { body: `${z.x.besoin}${z.r.score == null ? '' : ` ${z.r.raisons?.[0] ?? `Besoin à ${pc(z.r.score)}.`}`}`, tag: z.id }); n.onclick = () => { focus(); montrer(z.x.nom, 'reveils'); }; }
}
$('cloche').onclick = () => Notification.requestPermission().then(dessiner).then(signaler);
function service() {
  const s = E.service, u = Object.values(s.usage).at(-1) ?? {}, L = s.limites, n = x => (x ?? 0).toLocaleString('fr-FR');
  poser($('etatService'), [[{ local: 'Local', saas: 'SaaS', code: 'Dans le code' }[s.mode] ?? s.mode, s.nom ? `mode, client « ${s.nom} »` : 'mode'], [duree(s.depuis), 'depuis le démarrage'], [s.conserve ? 'Oui' : 'Non', 'l’apprentissage est conservé sur disque'], [n(u.evenements) + (L.evenements_mois ? ` sur ${n(L.evenements_mois)}` : ''), 'envois de données ce mois-ci'], [n(u.reveils), 'réveils ce mois-ci'], [n(s.veilles), 'veilles']].map(([v, t]) => `<div><b>${esc(v)}</b>${esc(t)}</div>`).join(''));
}

// ----- création et modification -----
const EXEMPLES = ['Préviens-moi si https://exemple.fr tombe en panne', 'Quand plusieurs clients se plaignent, sauf pendant une promotion', 'Si les ventes s’écartent de leur habitude', 'Avant une rupture de stock dans les 3 jours', 'Quand un article parle de « mon concurrent »'];
const M = (n, d) => ({ type: 'metrique', normal: n, alerte: d, importance: .7, fraicheur_minutes: 30 }), W = (...m) => ({ type: 'mots', mots: m, importance: .7, memoire_minutes: 120 });
const MODELES = {
  'Partir d’un modèle': { besoin: '', tache: '', entrees: { indice_1: M(0, 1) } },
  'Incident technique': { tache: 'incident_technique', besoin: 'Préviens-moi si un incident technique se prépare.', entrees: { ping: { ...M(1, 0), importance: .9 }, latence: M(100, 800), tickets: W('lent', 'impossible', 'ne répond', 'erreur', 'panne'), maintenance: { type: 'manuel', valeur: 0, effet: 'baisse', importance: .9 } }, minimum_informations: 2 },
  'Client à risque': { tache: 'client_a_risque', besoin: 'Préviens-moi si un client risque de partir.', entrees: { messages: { ...W('déçu', 'inacceptable', 'résilier', 'ailleurs', 'retard'), memoire_minutes: 10080 }, commandes_du_mois: { ...M(10, 4), fraicheur_minutes: 2880 }, factures_en_retard: { ...M(0, 3), importance: .5, fraicheur_minutes: 2880 } }, minimum_informations: 2, repos_minutes: 10080 },
  'Stock et ventes': { tache: 'rupture_de_stock', besoin: 'Préviens-moi avant une rupture de stock.', entrees: { jours_de_stock: { ...M(30, 5), importance: .9, fraicheur_minutes: 2880 }, hausse_des_ventes: { ...M(0, 50), fraicheur_minutes: 2880 }, commande_en_route: { type: 'manuel', valeur: 0, effet: 'baisse', importance: .8 } }, repos_minutes: 1440 },
};
function editer(cfg, existe, reconnu, variante, creation) {
  const c = structuredClone(cfg); E.edition = { variante, creation: creation && { phrase: creation.phrase, auteur: creation.auteur, proposee: cfg }, base: { minimum_informations: 1, decision: 'reseau', sensibilite: .5, reveil: 'application', repos_minutes: 60, ...c }, existe }; const b = E.edition.base; E.creer = false;
  $('titreEdition').textContent = variante ? variante.id ? 'Modifier la variante' : 'Nouvelle variante' : existe ? 'Modifier la veille' : reconnu == null ? 'Nouvelle veille' : reconnu ? 'Voici ce que j’ai compris' : 'Je n’ai pas tout compris'; $('f-variante').hidden = !variante; $('f-titre').required = !!variante; $('f-titre').value = variante?.nom ?? ''; $('f-note').value = variante?.note ?? ''; $('f-message').value = ''; $('f-niveaux').innerHTML = ''; $('sousTitre').textContent = variante ? 'Change ce que tu veux essayer : la veille en service ne bouge pas.' : existe ? '' : reconnu === false ? 'J’ai repris tes mots, faute de mieux. Change le type de l’indice, ou recommence avec une autre phrase.' : 'Corrige ce qu’il faut. Tu brancheras tes sources à l’étape suivante.';
  const perso = b.decision === 'regle' && JSON.stringify(b.regle) !== JSON.stringify(reunir(b.entrees)); $('f-decision').innerHTML = `<option value="reseau">Un indice fort peut suffire</option><option value="toutes">Tous à la fois</option>${perso ? '<option value="perso">La règle écrite dans la configuration</option>' : ''}`; $('f-decision').value = perso ? 'perso' : b.decision === 'regle' ? 'toutes' : 'reseau'; $('f-decision').disabled = existe; $('f-besoin').value = b.besoin; $('f-nom').value = b.tache; $('f-nom').disabled = existe || !!variante; $('f-sens').value = b.sensibilite; $('f-min').value = b.minimum_informations; $('f-repos').value = b.repos_minutes; $('f-msg').textContent = ''; $('f-ok').textContent = variante ? 'Lancer l’essai' : existe ? 'Enregistrer' : 'Créer la veille'; $('f-plus').open = !b.tache;
  const S = creation?.situations ?? []; $('f-cas').hidden = !S.some(z => z.obtenu != null); $('f-situations').innerHTML = S.filter(z => z.obtenu != null).map(z => `<li><div><b>${z.obtenu ? 'Elle te réveille' : 'Elle te laisse dormir'}</b> : ${esc(z.cas)}${z.obtenu !== z.reveil ? ` <small>Claude voulait l’inverse : ajuste les réglages, ou corrige-la par tes réponses.</small>` : ''}</div></li>`).join('');
  if (creation?.repli) $('sousTitre').textContent = `Claude n’a pas pu répondre (${creation.repli}). Voici une lecture plus simple de ta phrase, à relire.`; else if (creation?.auteur === 'claude') $('sousTitre').textContent = `${creation.explication} ${creation.exemples ? `Claude a tenu compte de ${pl(creation.exemples, 'veille passée', 'veilles passées')}. ` : ''}Corrige ce qu’il faut : tes corrections l’aideront la prochaine fois.`;
  $('f-entrees').innerHTML = ''; $('f-ajout').hidden = existe; for (const [n, x] of Object.entries(b.entrees)) rang(n, x, existe, !b.besoin || reconnu === false); champs(); dessiner(); scrollTo(0, 0); (b.besoin ? $('titreEdition') : $('f-besoin')).focus();
}
const reunir = E2 => ({ toutes: Object.entries(E2).map(([entree, x]) => { if (x.type !== 'metrique') return { entree, si: x.effet === 'baisse' ? '<=' : '>', valeur: .5 }; if ((x.mesure ?? 'valeur') !== 'valeur') return { entree, impossible: true }; const h = x.alerte > x.normal; return { entree, si: x.effet === 'baisse' ? h ? '<' : '>' : h ? '>=' : '<=', valeur: x.alerte }; }) });
const MESSAGES = ['mots', 'texte'], DIT = { colere: 'exprime de la colère', urgence: 'parle d’une urgence', satisfaction: 'exprime de la satisfaction', depart: 'annonce une envie de partir' }, lignes = t => t.split('\n').map(z => z.trim()).filter(Boolean);
const nomSens = k => E.sens.mesures[k].nom.toLowerCase(), liste = x => typeof x === 'string' ? [x] : x ?? [], pret = x => Object.entries(E.sens?.mesures ?? {}).find(([, m]) => m.cherche[0] === liste(x.cherche)[0])?.[0] ?? (x.cherche ? 'autre' : 'colere');
function rang(n, x, existe, ouvre = true) {
  const d = document.createElement('fieldset'), fixe = existe ? 'disabled' : '', opt = (L, v) => L.map(([k, t]) => `<option value="${k}" ${k === v ? 'selected' : ''}>${t}</option>`).join(''); d.dataset.base = JSON.stringify(x); const sens = pret(x), S = E.sens?.mesures ?? {}, phrases = x.cherche ? x : S[sens] ?? {};
  d.innerHTML = `<p class="resume"></p><p class="meme doux"></p><details class="detail" ${ouvre ? 'open' : ''}><summary>Régler</summary><div class="rang"><label>Nom<input data-c="nom" value="${esc(n)}" maxlength="60" required ${fixe}></label><label>Quoi<select data-c="type" ${fixe}>${opt([['metrique', 'Un nombre'], ['mots', 'Des mots dans un message'], ...(E.sens?.disponible || x.type === 'texte' ? [['texte', 'Le sens d’un message']] : []), ['heure', 'Un horaire'], ['manuel', 'Un interrupteur']], x.type)}</select></label>
  <label data-t="metrique">Réveiller si<select data-c="mesure">${opt([['valeur', 'il franchit une valeur'], ['inhabituel', 'il sort de ses habitudes'], ['prevision', 'il va atteindre une limite'], ['variation', 'il change trop vite']], x.mesure ?? 'valeur')}</select></label>
  <label data-t="metrique" data-m="valeur variation prevision"><span data-l="normal"></span><input type="number" step="any" data-c="normal" value="${x.normal ?? 0}"></label><label data-t="metrique" data-m="valeur variation prevision"><span data-l="alerte"></span><input type="number" step="any" data-c="alerte" value="${x.alerte ?? 1}"></label><label data-t="metrique" data-m="variation">En combien de minutes<input type="number" min="1" data-c="sur_minutes" value="${x.sur_minutes ?? 60}"></label><label data-t="metrique" data-m="prevision">Prévenir combien d’heures avant<input type="number" min="0.5" max="720" step="any" data-c="dans_heures" value="${(x.dans_minutes ?? 720) / 60}"></label>
  <label data-t="mots" class="grand">Mots qui inquiètent, séparés par des virgules<input data-c="mots" value="${esc((x.mots ?? []).join(', '))}"></label><label data-t="mots">Combien de messages<input type="number" min="1" max="20" data-c="nombre" value="${x.nombre ?? 1}"></label>
  <label data-t="texte">Ce qu’on y cherche<select data-c="sens">${opt([...Object.entries(S).map(([k, m]) => [k, m.nom]), ['autre', 'Un autre sens…']], sens)}</select></label><label data-t="texte" data-autre class="grand">Phrases qui ont ce sens, une par ligne<textarea rows="3" data-c="cherche">${esc(liste(phrases.cherche).join('\n'))}</textarea></label><label data-t="texte" data-autre class="grand">Phrases de sens contraire, une par ligne <small>fortement conseillé : la mesure est bien plus juste avec</small><textarea rows="3" data-c="contraire">${esc(liste(phrases.contraire).join('\n'))}</textarea></label>
  <label data-t="heure">Plage<input data-c="plage" value="${esc(x.plage ?? '20:00-07:00')}" placeholder="20:00-07:00"></label><label data-t="manuel">Au départ<select data-c="valeur">${opt([['0', 'éteint'], ['1', 'allumé'], ...([0, 1].includes(x.valeur ?? 0) ? [] : [[String(x.valeur), pc(x.valeur)]])], String(x.valeur ?? 0))}</select></label></div>
  <div class="rang"><label>Effet<select data-c="effet" ${fixe}>${opt([['hausse', 'Réveille'], ['baisse', 'Retient']], x.effet ?? 'hausse')}</select></label><label>Importance<input type="range" min="0.05" max="1" step="0.05" data-c="importance" value="${x.importance ?? .7}"></label><label data-t="metrique">Une valeur reste valable (min)<input type="number" min="0" data-c="fraicheur_minutes" value="${x.fraicheur_minutes ?? 60}"></label><label data-t="mots texte">Un message compte pendant (min)<input type="number" min="0" data-c="memoire_minutes" value="${x.memoire_minutes ?? 60}"></label></div></details><div class="cmd">${existe ? '' : '<button type="button" class="lien" data-t="mots texte" data-mesurer>Mesurer autre chose dans ces messages</button><button type="button" class="lien" data-retirer>Retirer cet indice</button>'}</div>`;
  $('f-entrees').append(d);
}
const LIB = { valeur: ['Valeur rassurante', 'Valeur d’alerte'], variation: ['Changement normal', 'Changement d’alerte'], prevision: ['Rassurant à partir de', 'Limite à ne pas atteindre'], inhabituel: ['', ''] };
function resumer(d) {
  const f = k => d.querySelector(`[data-c=${k}]`).value, n = esc(clair(f('nom') || 'indice')), t = f('type'), nb = k => (+f(k)).toLocaleString('fr-FR'), m = f('mots').split(',').map(z => z.trim()).filter(Boolean), qui = +f('nombre') > 1 ? `${+f('nombre')} messages contiennent` : 'un message contient';
  const s = t === 'metrique' ? { valeur: `<b>${n}</b> ${+f('alerte') > +f('normal') ? 'monte' : 'descend'} à ${nb('alerte')}`, inhabituel: `<b>${n}</b> sort de ses habitudes, selon l’heure et le jour`, prevision: `<b>${n}</b> va atteindre ${nb('alerte')} dans moins de ${nb('dans_heures')} h`, variation: `<b>${n}</b> change de ${nb('alerte')} en ${nb('sur_minutes')} min` }[f('mesure')] : t === 'mots' ? `<b>${n}</b> : ${qui} ${m.slice(0, 3).map(z => `«\u00a0${esc(z)}\u00a0»`).join(', ')}${m.length > 3 ? `, ou ${m.length - 3} autres mots` : ''}` : t === 'heure' ? `<b>${n}</b> : il est entre ${esc(f('plage').replace('-', ' et '))}` : t === 'manuel' ? `<b>${n}</b> : tu l’actives à la main` : `<b>${n}</b> : un message ${DIT[f('sens')] ?? `a le sens de «\u00a0${esc(lignes(f('cherche'))[0] ?? '…')}\u00a0»`}`;
  return s + (f('effet') === 'baisse' ? t === 'manuel' ? ', pour ne pas être dérangé' : ' : il en faut alors plus pour te réveiller' : '') + '.';
}
function champs() { for (const d of $('f-entrees').children) { const t = d.querySelector('[data-c=type]').value; const m = d.querySelector('[data-c=mesure]').value; for (const l of d.querySelectorAll('[data-t]')) l.hidden = !l.dataset.t.split(' ').includes(t) || (l.dataset.m && !l.dataset.m.split(' ').includes(m)) || ('autre' in l.dataset && d.querySelector('[data-c=sens]').value !== 'autre'); const g = JSON.parse(d.dataset.base).message, freres = MESSAGES.includes(t) && g ? [...$('f-entrees').children].filter(z => z !== d && JSON.parse(z.dataset.base).message === g && MESSAGES.includes(z.querySelector('[data-c=type]').value)).map(z => clair(z.querySelector('[data-c=nom]').value || 'indice')) : []; d.querySelector('.meme').textContent = freres.length ? `Mesuré sur les mêmes messages que ${freres.join(', ')}.` : ''; d.querySelector('[data-l=normal]').textContent = LIB[m][0]; d.querySelector('[data-l=alerte]').textContent = LIB[m][1]; d.querySelector('.resume').innerHTML = resumer(d); } $('f-sv').textContent = mesure($('f-sens').value * .8 + .1, SENS); $('f-ajout').disabled = $('f-entrees').children.length >= 12; const m = $('f-decision').value; $('f-ls').hidden = m !== 'reseau'; $('f-dit').textContent = { reseau: 'La veille pèse les indices et apprend de tes réponses, « utile » ou « inutile ».', toutes: 'Règle fixe : elle n’apprend pas de tes réponses. Les mesures d’un même message doivent être vraies pour un seul et même message.', perso: 'Règle fixe : elle n’apprend pas de tes réponses.' }[m]; $('f-essai').hidden = !E.sens?.disponible || ![...$('f-entrees').children].some(d => MESSAGES.includes(d.querySelector('[data-c=type]').value)); }
function composer() {
  const b = E.edition.base, entrees = {}, CH = { metrique: ['normal', 'alerte', 'fraicheur_minutes'], mots: ['memoire_minutes'], heure: [], manuel: ['valeur'], texte: ['memoire_minutes'] };
  for (const d of $('f-entrees').children) {
    const f = k => d.querySelector(`[data-c=${k}]`).value, n = f('nom').trim(), type = f('type'), avant = JSON.parse(d.dataset.base); if (n in entrees) throw Error(`Deux indices s’appellent « ${n} ».`);
    const x = entrees[n] = { ...(type === avant.type ? avant : avant.message && MESSAGES.includes(type) ? { message: avant.message } : {}), type, importance: +f('importance'), effet: f('effet') }; for (const k of CH[type]) x[k] = +f(k); if (type === 'metrique') { delete x.mesure; delete x.sur_minutes; delete x.dans_minutes; const m = f('mesure'); if (m !== 'valeur') x.mesure = m; if (m === 'variation') x.sur_minutes = +f('sur_minutes'); if (m === 'prevision') x.dans_minutes = Math.round(60 * f('dans_heures')); } if (type === 'mots') { delete x.nombre; if (+f('nombre') !== 1) x.nombre = +f('nombre'); } if (type === 'mots') x.mots = f('mots').split(',').map(z => z.trim()).filter(Boolean); if (type === 'texte') { const S = E.sens?.mesures[f('sens')]; x.cherche = lignes(f('cherche')); x.contraire = lignes(f('contraire')); if (S && x.cherche[0] !== S.cherche[0]) Object.assign(x, { cherche: S.cherche, contraire: S.contraire }); if (!x.contraire.length) delete x.contraire; } if (type === 'heure') x.plage = f('plage').trim(); if (b.decision === 'regle') delete x.importance;
  }
  const c = { ...b, tache: $('f-nom').value.trim(), besoin: $('f-besoin').value.trim(), entrees, minimum_informations: +$('f-min').value, repos_minutes: +$('f-repos').value }; const m = $('f-decision').value;
  if (m === 'reseau') { c.decision = 'reseau'; c.sensibilite = +$('f-sens').value; delete c.regle; }
  if (m === 'toutes') { c.decision = 'regle'; c.regle = reunir(entrees); const non = c.regle.toutes.find(z => z.impossible); if (non) throw Error(`« Tous à la fois » ne sait pas encore traiter « ${clair(non.entree)} » : il lui faut une valeur à franchir.`); } return c;
}

// ----- actions -----
let glisse = null;
const agir = async (f, ok) => { try { const r = await f(); $('msg').textContent = ok ? ok(r) : ''; } catch (x) { $('msg').textContent = x.message; } };
const adresse = () => { const h = E.voulue === '-' ? '#' : `#${E.voulue}/${E.onglet}`; if ((location.hash || '#') !== h) history.pushState(null, '', h); };
const montrer = (nom, o = 'suivi') => { const autre = nom !== E.voulue; E.voulue = nom; E.edition = null; E.creer = false; E.onglet = o; if (autre) { $('msg').textContent = ''; ecouter(); } adresse(); dessiner(); scrollTo(0, 0); }, ouvrir = o => { E.onglet = o; $('msg').textContent = ''; adresse(); dessiner(); };
function lireAdresse() { const [n, o] = location.hash.slice(1).split('/'), nom = /^[a-z0-9_-]+$/.test(n) && o ? n : '-', autre = nom !== E.voulue; E.voulue = nom; E.onglet = $(`v-${o}`) ? o : 'suivi'; E.edition = null; E.creer = false; if (autre || !ligne) ecouter(); dessiner(); }
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-v],[data-o],[data-u],[data-retirer]'); if (!b) return; const d = b.dataset;
  if (d.v) montrer(d.v); else if (d.o) ouvrir(d.o); else if (d.u) agir(() => appel(`veilles/${d.n || E.v.nom}/retours`, { id: +d.id, utile: d.u === '1' }), r => r.appris ? 'Réponse enregistrée. Le réseau vient de réapprendre.' : 'Réponse enregistrée.'); else { b.closest('fieldset').remove(); champs(); }
});
$('onglets').onkeydown = e => { const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key], L = [...$$('#onglets [data-o]')]; if (k) { const b = L[(L.indexOf(e.target) + k + L.length) % L.length]; b.focus(); ouvrir(b.dataset.o); } };
$('nouvelle').onclick = () => { E.creer = true; $('d-msg').textContent = ''; dessiner(); scrollTo(0, 0); requestAnimationFrame(() => requestAnimationFrame(() => $('phrase').focus())); }; $('d-annuler').onclick = () => { E.creer = false; dessiner(); };
$('dire').onsubmit = async e => {
  e.preventDefault(); const phrase = $('phrase').value, llm = !!E.service?.claude && e.submitter?.id !== 'd-regles', B = [$('d-ok'), $('d-regles')]; B.forEach(b => { b.disabled = true; }); $('d-msg').textContent = llm ? 'Claude prépare ta veille. Cela peut prendre une minute…' : '';
  try { const r = await appel('proposer', { phrase, llm }); $('d-msg').textContent = ''; if (E.creer || !$('accueil').hidden) editer(r.config, false, r.reconnu, undefined, { ...r, phrase }); } catch (x) { $('d-msg').textContent = x.message; } B.forEach(b => { b.disabled = false; });
};
$('phrase').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('dire').requestSubmit(); } };
$('exemples').onclick = e => { const t = e.target.dataset.phrase; if (t) { $('phrase').value = t; $('phrase').focus(); } };
$('g-masquer').onclick = () => { try { localStorage.setItem(`guide-${E.v.nom}`, 1); } catch { } dessiner(); };
$('etapes').addEventListener('click', e => { if (e.target.dataset.passe) { ouvrir('connexions'); $('b-passe').open = true; requestAnimationFrame(() => requestAnimationFrame(() => $('b-passe').scrollIntoView())); } });
$('modifier').onclick = () => editer(E.v.config, true); $('f-annuler').onclick = () => { E.creer = !E.edition.existe && !E.edition.variante; E.edition = null; dessiner(); }; $('f-ajout').onclick = () => { rang(`indice_${$('f-entrees').children.length + 1}`, M(0, 1), false); champs(); $('f-entrees').lastElementChild.querySelector('input').select(); }; $('edition').oninput = champs;
async function lancerVariante() {
  const { id } = E.edition.variante; $('f-msg').textContent = 'Préparation de l’essai…';
  await appel(`veilles/${E.v.nom}/variantes`, { nom: $('f-titre').value.trim(), note: $('f-note').value.trim(), config: composer(), ...(id ? { id } : {}) }); E.edition = null; ouvrir('variantes'); $('msg').textContent = 'L’essai tourne en parallèle. Personne n’est prévenu par lui.';
}
$('edition').onsubmit = async e => { e.preventDefault(); $('f-ok').disabled = true; if (E.edition.variante) { try { await lancerVariante(); } catch (x) { $('f-msg').textContent = x.message; } $('f-ok').disabled = false; return; } $('f-msg').textContent = E.edition.existe ? 'Enregistrement…' : 'Préparation du réseau…'; try { const r = await appel('veilles', { ...composer(), ...(E.edition.creation ? { creation: E.edition.creation } : {}) }); if (r.creee) { montrer(r.nom, 'connexions'); $('msg').textContent = 'Veille créée. Il reste à brancher tes sources.'; } else { E.edition = null; dessiner(); } } catch (x) { $('f-msg').textContent = x.message; } $('f-ok').disabled = false; };
let sur = 0; $('supprimer').onclick = () => { const b = $('supprimer'); if (b.dataset.nom !== E.v.nom) { b.dataset.nom = E.v.nom; b.textContent = 'Confirmer la suppression'; clearTimeout(sur); sur = setTimeout(() => { b.textContent = 'Supprimer'; b.dataset.nom = ''; }, 4000); return; } b.textContent = 'Supprimer'; b.dataset.nom = ''; agir(() => appel(`veilles/${E.v.nom}`, null, 'DELETE').then(() => montrer('-'))); };
const neuve = () => { const L = E.v.variantes.variantes.map(x => x.nom); let k = 1; while (L.includes(`Essai ${k}`)) k++; return `Essai ${k}`; };
$('neuveVariante').onclick = () => editer(E.v.config, false, undefined, { nom: neuve() });
$('tester').onclick = () => { const b = E.brouillon, entrees = Object.fromEntries(Object.entries(b.importances ?? {}).map(([n, importance]) => [n, { importance }])); agir(() => appel(`veilles/${E.v.nom}/variantes`, { nom: neuve(), changements: { ...(b.sensibilite != null ? { sensibilite: b.sensibilite } : {}), entrees } }).then(() => { E.brouillon = null; ouvrir('variantes'); }), () => 'L’essai tourne en parallèle. Personne n’est prévenu par lui.'); };
$('c-recu').onclick = () => comparer({}); $('c-choisir').onclick = () => $('c-fichier').click(); $('c-fichier').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (f) f.size > 9e5 ? $('msg').textContent = 'Ce fichier dépasse 900 Ko : garde une période plus courte.' : comparer({ texte: await f.text() }); };
$('a-claude').onsubmit = async e => { e.preventDefault(); const f = e.target, b = f.querySelector('button'), dire = t => { f.querySelector('.retour').textContent = t; }; b.disabled = true; dire('Claude réfléchit…'); try { const r = await appel(`veilles/${E.v.nom}/variantes/demander`, { demande: f.elements.demande.value }); dire(`${pl(r.variantes.length, 'variante proposée', 'variantes proposées')}, en cours d’essai ci-dessus.${r.cas?.service.total ? ` Sur tes ${r.cas.service.total} cas : ${r.variantes.map(id => `${r.cas[id].reussis} réussis`).join(', ')}, contre ${r.cas.service.reussis} en service.` : ''}`); } catch (x) { dire(x.message); } b.disabled = false; };
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-adopter],[data-changer],[data-jeter],[data-corriger],[data-mesurer]'); if (!b) return; const d = b.dataset, x = E.v?.variantes?.variantes.find(z => z.id === (d.adopter ?? d.changer ?? d.jeter));
  if (d.changer) editer(x.config, false, undefined, x);
  else if (d.jeter) agir(() => appel(`veilles/${E.v.nom}/variantes/${x.id}`, null, 'DELETE'), () => `« ${x.nom} » est retirée.`);
  else if (d.adopter) { if (!b.dataset.sur) { b.dataset.sur = 1; b.textContent = 'Confirmer'; setTimeout(() => { delete b.dataset.sur; b.textContent = 'Mettre en service'; }, 4000); return; } b.disabled = true; agir(() => appel(`veilles/${E.v.nom}/variantes/${x.id}/adopter`, {}), r => `« ${x.nom} » est en service. L’ancienne configuration reste ici, en variante.${r.appris_garde ? '' : ' Ses indices ou sa façon de décider ont changé : la liste des réveils repart de zéro.'}`); }
  else if (d.corriger) { const m = E.v.niveaux[d.corriger], oui = m.niveau <= .5; agir(() => appel(`veilles/${E.v.nom}/mesures`, { entree: d.corriger, texte: m.texte, oui }), () => `Noté : « ${m.texte.slice(0, 80)} » ${oui ? 'compte' : 'ne compte plus'} pour « ${clair(d.corriger)} ».`); }
  else { const f = b.closest('fieldset'), y = JSON.parse(f.dataset.base), pris = [...$$('#f-entrees [data-c=nom]')].map(z => z.value); y.message ??= f.querySelector('[data-c=nom]').value.trim() || 'messages'; f.dataset.base = JSON.stringify(y);
    const k = E.sens?.disponible ? Object.keys(E.sens.mesures).find(z => !pris.includes(nomSens(z))) : null; let n = k ? nomSens(k) : 'mesure', i = 2; while (pris.includes(n)) n = `mesure_${i++}`;
    rang(n, k ? { type: 'texte', message: y.message, importance: .7, memoire_minutes: +f.querySelector('[data-c=memoire_minutes]').value, cherche: E.sens.mesures[k].cherche, contraire: E.sens.mesures[k].contraire } : { ...W(), mots: [], message: y.message }, false); champs(); $('f-entrees').lastElementChild.scrollIntoView({ block: 'center' }); }
});
async function mesurer() {
  const t = $('f-message').value.trim(), r = $('f-niveaux'); if (!t) return $('f-message').focus(); r.textContent = 'Lecture…';
  try { const E2 = Object.fromEntries(Object.entries(composer().entrees).filter(([, x]) => MESSAGES.includes(x.type))), { niveaux } = await appel('essayer-mesures', { entrees: E2, texte: t }); r.innerHTML = Object.entries(niveaux).map(([n, x]) => `<p class="niveau"><span>${esc(clair(n))}</span>${jauge(x, false)}<b>${mesure(x, ['non', 'un peu', 'oui'])}</b></p>`).join(''); } catch (x) { r.textContent = x.message; }
}
$('f-decision').onchange = champs; $('edition').addEventListener('invalid', e => { for (let d = e.target.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }, true); $('f-mesurer').onclick = mesurer; $('f-message').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); mesurer(); } };
$('f-entrees').addEventListener('change', e => { if (e.target.dataset.c !== 'sens') return; const d = e.target.closest('fieldset'), S = E.sens?.mesures[e.target.value], f = k => d.querySelector(`[data-c=${k}]`); f('cherche').value = S ? S.cherche.join('\n') : ''; f('contraire').value = S ? S.contraire.join('\n') : ''; const autres = [...$$('#f-entrees [data-c=nom]')].filter(z => z !== f('nom')).map(z => z.value); if (S && (Object.keys(E.sens.mesures).map(nomSens).includes(f('nom').value) || /^(indice|mesure)_?\d*$/.test(f('nom').value)) && !autres.includes(nomSens(e.target.value)) && !f('nom').disabled) f('nom').value = nomSens(e.target.value); champs(); });
document.addEventListener('click', e => { const b = e.target.closest?.('[data-passer]'); if (b) agir(() => appel(`veilles/${b.dataset.n}/question`, { passer: +b.dataset.passer })); });
$('partage').onchange = async e => { const accord = e.target.checked; $('p-dit').textContent = ''; try { await appel('partage', { accord }); $('p-dit').textContent = accord ? 'Merci. Tu peux changer d’avis quand tu veux.' : 'C’est noté : tes réponses ne servent plus aux autres veilles. Elles sortent de leurs réseaux dans les six heures.'; } catch (x) { e.target.checked = !accord; $('p-dit').textContent = x.message; } };
$('voirReseaux').onclick = () => ouvrir('reseau');
$('demo').onclick = async () => { $('demo').disabled = true; try { await appel('demonstration', {}); montrer('demonstration'); } catch (x) { lien(true, x.message); } };
$('pause').onclick = () => { const p = !E.v.pause; agir(() => appel(`veilles/${E.v.nom}/reglages`, { pause: p }), () => p ? 'En pause : les sources ne sont plus lues et personne n’est prévenu.' : 'La veille a repris.'); };
$('manuels').oninput = e => { glisse = e.target; e.target.nextElementSibling.textContent = dosage(e.target.value); };
$('manuels').onchange = async e => { await agir(() => appel(`veilles/${E.v.nom}/reglages`, { valeurs: { [e.target.dataset.e]: +e.target.value } })); glisse = null; };
let rejeu = 0; $('reglages').oninput = e => {
  const { k, e: n } = e.target.dataset, x = +e.target.value, b = E.brouillon ??= {}; glisse = e.target; e.target.parentElement.querySelector('b').textContent = mot(e.target); if (k === 'sensibilite') b.sensibilite = x; else (b.importances ??= {})[n] = x;
  $('essaiReglages').hidden = false; clearTimeout(rejeu); rejeu = setTimeout(async () => { try { const r = await appel(`veilles/${E.v.nom}/rejouer`, b); if (E.brouillon !== b) return; $('rejeu').innerHTML = `${r.reveils_apres === r.reveils_avant ? `<b>Même nombre de réveils</b> (${r.reveils_avant})` : `<b>${pl(r.reveils_apres, 'réveil')} au lieu de ${r.reveils_avant}</b>`}${r.depuis ? ` depuis le ${date(r.depuis)}` : ''}.${r.vrais ? ` Vrais besoins vus : ${r.vrais_gardes} sur ${r.vrais}.` : ''}${r.inutiles ? ` Cas inutiles évités : ${r.inutiles_evites} sur ${r.inutiles}.` : ''}`; } catch (y) { $('rejeu').textContent = y.message; } }, 200);
};
$('reglages').onchange = () => { glisse = null; }; $('abandonner').onclick = () => { E.brouillon = null; dessiner(); }; $('appliquer').onclick = () => agir(() => appel(`veilles/${E.v.nom}/reglages`, E.brouillon).then(() => { E.brouillon = null; }), () => 'Réglages appliqués.');
$('courbe').onpointermove = e => { const L = E.H, W = $('courbe').clientWidth, r = $('repere'); if (L.length < 2 || !r) return; const i = Math.max(0, Math.min(L.length - 1, Math.round((e.offsetX - 52) * (L.length - 1) / (W - 70)))), h = L[i], x = 52 + i * (W - 70) / (L.length - 1); r.setAttribute('x1', x); r.setAttribute('x2', x); r.setAttribute('visibility', 'visible'); $('point').textContent = `${date(h.t)} : ${ETAT[h.etat]}. ${indices(h.X, h.M)}`; };
$('importer').onclick = () => $('fichier').click(); $('fichier').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (!f) return; try { const c = JSON.parse(await f.text()); if (!c?.entrees || !c.tache) throw 0; editer(c, false); } catch { $('d-msg').textContent = 'Ce fichier n’est pas une veille Awaike.'; } };
$('curseurs').oninput = e => { const c = situation(), i = e.target.dataset.i, x = +e.target.value; E.essai = { X: [...c.X], M: [...c.M], S: c.S }; if (i === 'S') E.essai.S = x; else { E.essai.X[i] = x; E.essai.M[i] = 1; } $('vue').value = 'signal'; dessiner(); };
$('vue').onchange = dessiner; $('calme').onclick = () => { const n = noms().length; E.essai = { X: Array(n).fill(0), M: Array(n).fill(1) }; dessiner(); }; $('direct').onclick = () => { E.essai = null; dessiner(); };
$('entrainer').onclick = () => agir(() => appel(`veilles/${E.v.nom}/apprendre`, {}), r => `Version ${r.version} en service.`); $('version').onchange = e => agir(() => appel(`veilles/${E.v.nom}/version`, { version: +e.target.value }), r => r.version ? `Version ${r.version} en service.` : 'Réseau de départ en service.');
$('oubli').onclick = () => { const d = new Date(Date.now() - new Date().getTimezoneOffset() * 6e4); $('o-quand').max = $('o-quand').value = d.toISOString().slice(0, 16); $('f-oubli').querySelector('.retour').textContent = ''; $('f-oubli').hidden = false; $('o-quand').focus(); }; $('o-annuler').onclick = () => { $('f-oubli').hidden = true; };
$('f-oubli').onsubmit = async e => { e.preventDefault(); try { const r = await appel(`veilles/${E.v.nom}/oubli`, { quand: new Date($('o-quand').value).getTime() / 1000 }); $('f-oubli').hidden = true; $('msg').textContent = `Noté : elle aurait dû te réveiller le ${date(r.evaluation.t)}.${r.appris ? ' Elle vient de réapprendre.' : ''}`; } catch (x) { $('f-oubli').querySelector('.retour').textContent = x.message; } };
$('p-choisir').onclick = () => $('p-fichier').click(); $('p-fichier').onchange = async e => { const f = e.target.files[0]; e.target.value = ''; if (f) { if (f.size > 9e5) { $('p-bilan').textContent = 'Ce fichier dépasse 900 Ko : garde une période plus courte.'; return; } E.passe = await f.text(); passer(false); } }; $('p-garder').onclick = () => passer(true);
async function passer(garder) {
  const b = $('p-bilan'), nom = E.v.nom; b.textContent = 'Lecture du passé…'; $('p-garder').hidden = true; $('p-choisir').disabled = true;
  try {
    const r = await appel(`veilles/${nom}/passe`, { texte: E.passe, garder }); if (E.v?.nom !== nom) return; if (garder) { montrer(nom, 'reveils'); $('msg').textContent = r.reveils ? 'La veille connaît ton passé. Dis-lui lesquels de ces réveils étaient utiles.' : 'La veille connaît ton passé.'; b.textContent = ''; return; }
    b.innerHTML = `<p><b>${pl(r.reveils, 'réveil')}</b> du ${date(r.depuis)} au ${date(r.jusque)}, soit ${r.par_semaine.toLocaleString('fr-FR')} par semaine. ${pl(r.lignes, 'ligne lue', 'lignes lues')}${r.ignorees ? `, ${pl(r.ignorees, 'ignorée')}` : ''}.</p>${r.exemples.length ? `<ul>${r.exemples.map(x => `<li><b>${date(x.t)}</b> ${esc(x.raisons.join(' '))}</li>`).join('')}</ul>` : ''}`; $('p-garder').hidden = !E.v.vierge;
  } catch (x) { b.textContent = x.message; } finally { $('p-choisir').disabled = false; }
}
$('porte').onsubmit = e => { e.preventDefault(); sessionStorage.setItem('jeton', $('jeton').value.trim()); $('jeton').value = ''; ecouter(); };
let largeur = 0; new ResizeObserver(() => { if (innerWidth !== largeur) { largeur = innerWidth; dessiner(); } }).observe(document.body);
addEventListener('hashchange', lireAdresse); addEventListener('popstate', lireAdresse); addEventListener('online', () => { essais = 0; ecouter(); });
lireAdresse();
