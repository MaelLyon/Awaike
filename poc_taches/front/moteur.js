// Même moteur que veille.py (réseau, décision, entraînement), pour que la page réagisse sans serveur.
// test_front.js vérifie que les deux donnent les mêmes résultats.
const ETATS = ['dort', "pas assez d'informations", 'déjà signalé', 'rejeté à la vérification', 'réveil'];
const PREMIERS = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37], GRILLE = [[.15, .8], [.5, 1], [.85, 1.2]];
const halton = (i, b) => { let f = 1, x = 0; while (i) { f /= b; x += f * (i % b); i = Math.floor(i / b); } return x; };
const borne = (x, a, b) => Math.min(Math.max(x, a), b);

// poids : { U: [une matrice par couche], u: [un décalage par couche], V, v } ; aucune couche = simple somme
const DEPART = [16], CANDIDATS = [[], [4], [8], [16], [32], [8, 8], [16, 16], [16, 16, 16]], tailles = p => p.V.length && p.U.length ? p.u.map(l => l.length) : [];
const nbPoids = p => p.U.reduce((a, U, l) => a + U.length * U[0].length + p.u[l].length, p.V.length + 1);
// entrées du réseau : indices, présence, et réglages manuels (importances A, sensibilité S). Les réglages ne sont pas des poids.
const entree = (X, M, A, S) => [...X.map((x, j) => x * M[j]), ...M, ...A, ...X.map((x, j) => x * M[j] * A[j]), S].map(z => z * 2 - 1);
function couches(p, Z) {                      // sorties de chaque couche, h[0] = entrées
  const h = [Z];
  p.U.forEach((U, l) => h.push(p.u[l].map((q, k) => { for (let j = 0; j < h[l].length; j++) q += h[l][j] * U[j][k]; return Math.tanh(q); })));
  const s = h.at(-1).reduce((a, x, k) => a + x * p.V[k], p.v); return { h, s, P: 1 / (1 + Math.exp(-borne(s, -30, 30))) };
}
const avant = couches;
const score = (p, X, M, A, S) => avant(p, entree(X, M, A, S)).P;
function lire(t, val, i, fin) {
  const X = t.X.map((l, j) => t.manuel[j] ? val[j] : Math.max(0, fin && t.fin[j] ? t.fin[j][i] : l[i]) / 1000);
  return [X, t.X.map((l, j) => t.manuel[j] || l[i] >= 0 ? 1 : 0)];
}
function evaluer(t, cfg, p, i, dernier) {      // -> { e: indice dans ETATS, s: score, v: score vérifié }
  const [X, M] = lire(t, cfg.val, i), infos = M.reduce((a, b, j) => a + (t.recue[j] ? b : 0), 0);
  if (infos < cfg.minimum) return { e: 1, s: null };
  let s = null, ok;
  if (p) { s = score(p, X, M, cfg.A, cfg.S); ok = s > .5; } else ok = t.regles.has(i);
  if (!ok) return { e: 0, s };
  if (dernier != null && (i - dernier) * 10 < cfg.repos) return { e: 2, s };
  if (p && cfg.verification) { const v = score(p, lire(t, cfg.val, i, true)[0], M, cfg.A, cfg.S); return { e: v > .5 ? 4 : 3, s, v }; }
  return { e: 4, s };
}
// Descente (Adam) pour un nombre quelconque de couches. lots(i) : exemples du pas i, { F, T, Q }.
function descente(p, lots, PAS, taux) {
  const D = [p.U.length ? p.U[0].length : p.V.length, ...tailles(p)], L = D.length - 1, ou = []; let NP = 0;
  for (let l = 0; l < L; l++) { ou.push([NP, NP + D[l] * D[l + 1]]); NP += (D[l] + 1) * D[l + 1]; }
  const oV = NP, dV = D[L], ov = oV + dV; NP = ov + 1;
  const w = new Float64Array(NP), m = new Float64Array(NP), v2 = new Float64Array(NP), G = new Float64Array(NP), h = D.map(d => new Float64Array(d)), g = D.map(d => new Float64Array(d));
  p.U.forEach((U, l) => { U.forEach((x, j) => w.set(x, ou[l][0] + j * D[l + 1])); w.set(p.u[l], ou[l][1]); }); w.set(p.V, oV); w[ov] = p.v;
  for (let it = 1; it <= PAS; it++) {
    const { F, T, Q } = lots(it); G.fill(0);
    for (let e = 0; e < F.length; e++) {
      h[0] = F[e];
      for (let l = 0; l < L; l++) {
        const a = h[l], b = h[l + 1], H = D[l + 1], [o, c] = ou[l]; for (let k = 0; k < H; k++) b[k] = w[c + k];
        for (let j = 0; j < D[l]; j++) { const z = a[j], q = o + j * H; if (z) for (let k = 0; k < H; k++) b[k] += z * w[q + k]; }
        for (let k = 0; k < H; k++) b[k] = Math.tanh(b[k]);
      }
      let s = w[ov]; const f = h[L]; for (let k = 0; k < dV; k++) s += f[k] * w[oV + k];
      const d = (1 / (1 + Math.exp(-borne(s, -30, 30))) - T[e]) * Q[e]; G[ov] += d;
      for (let k = 0; k < dV; k++) { G[oV + k] += f[k] * d; g[L][k] = d * w[oV + k]; }
      for (let l = L - 1; l >= 0; l--) {
        const a = h[l], b = h[l + 1], q = g[l + 1], H = D[l + 1], [o, c] = ou[l];
        for (let k = 0; k < H; k++) { q[k] *= 1 - b[k] * b[k]; G[c + k] += q[k]; }
        for (let j = 0; j < D[l]; j++) { const z = a[j], n = o + j * H; let r = 0; for (let k = 0; k < H; k++) { G[n + k] += z * q[k]; r += q[k] * w[n + k]; } if (l) g[l][j] = r; }
      }
    }
    const lr = taux * (1 - (it - 1) / PAS), a = 1 - .9 ** it, b = 1 - .999 ** it;
    for (let k = 0; k < NP; k++) { m[k] = .9 * m[k] + .1 * G[k]; v2[k] = .999 * v2[k] + .001 * G[k] * G[k]; w[k] -= lr * (m[k] / a) / (Math.sqrt(v2[k] / b) + 1e-8); }
  }
  const c = (a, b) => Array.from(w.subarray(a, b), x => Math.round(x * 1e6) / 1e6);
  return { U: p.U.map((U, l) => U.map((_, j) => c(ou[l][0] + j * D[l + 1], ou[l][0] + (j + 1) * D[l + 1]))), u: p.U.map((_, l) => c(ou[l][1], ou[l][1] + D[l + 1])), V: c(oV, ov), v: w[ov] };
}
// Pré-entraînement d'une taille quelconque : situations et réglages tirés au hasard (même principe que veille.py, tirages différents).
function preentrainer(t, taille) {
  let g = 12345; const al = () => (g = g * 48271 % 2147483647) / 2147483647, no = () => Math.sqrt(-2 * Math.log(al())) * Math.cos(6.283185307 * al()), n = t.signe.length, F = [], T = [];
  for (let i = 0; i < 12000; i++) {
    const X = [], M = [], A = [], S = al(); let W = 1e-9, N = 0, f = 1;
    for (let j = 0; j < n; j++) { M[j] = al() > .08 ? 1 : 0; X[j] = al() < .15 ? 1 : al() < .45 ? 0 : al(); X[j] *= M[j]; A[j] = .05 + .95 * al(); if (t.signe[j] > 0) { W += M[j] * A[j]; N += M[j] * A[j] * X[j]; } else f *= 1 - X[j] * Math.min(1, 1.2 * A[j]); }
    F.push(Float64Array.from(entree(X, M, A, S))); T.push(1 / (1 + Math.exp(-12 * (N / W * f - (.6 - .4 * S)))));
  }
  const D = [4 * n + 1, ...taille], q = Array(192).fill(1 / 192);
  const p = { U: taille.map((H, l) => Array.from({ length: D[l] }, () => Array.from({ length: H }, () => no() / Math.sqrt(D[l])))), u: taille.map(H => Array(H).fill(0)), V: Array.from({ length: D.at(-1) }, () => no() / Math.sqrt(D.at(-1))), v: 0 };
  return descente(p, () => { const z = Array.from(q, () => Math.floor(al() * F.length)); return { F: z.map(i => F[i]), T: z.map(i => T[i]), Q: q }; }, 4000, .02);
}
function apprendre(t, p0, cfg, L, Y, consignes) {  // L : [[X, M]] des cas jugés ; consignes du LLM. Repart du pré-entraînement p0.
  const F = [], T = [], Q = [], [Xr, Mr, Ar, Sr, Yr] = t.rejeu, n = t.noms.length;
  Yr.forEach((y, i) => { F.push(Float64Array.from(entree(Xr[i], Mr[i], Ar[i], Sr[i]))); T.push(y); Q.push(1 / Yr.length); });
  const ajoute = (L, Y, masse) => GRILLE.forEach(([S, f]) => { const A = cfg.A.map(a => borne(a * f, .05, 1)); L.forEach(([X, M], i) => { F.push(Float64Array.from(entree(X, M, A, S))); T.push(+Y[i]); Q.push((Y[i] ? S : 1 - S) * 2 * masse / (3 * L.length)); }); });
  if (L.length) ajoute(L, Y, 4 * L.length / (L.length + 30));
  for (const c of consignes) {
    const b = t.noms.map(m => c.quand[m] || [0, 1]);
    ajoute(Array.from({ length: 24 }, (_, i) => [b.map(([a, z], j) => a + halton(i + 1, PREMIERS[j]) * (z - a)), Array(n).fill(1)]), Array(24).fill(c.reveil), 1);
  }
  const lot = { F, T, Q }; return descente(p0, () => lot, 400, .01);
}
// L'outil de mesure du LLM : chaque taille s'entraîne sur 3/4 des réponses et se juge sur le quart restant, à tour de rôle.
function comparerTailles(t, pre, cfg, L, Y, consignes, candidats, dire = () => {}) {
  const c = [0, 0], pli = Y.map(y => c[+y]++ % 4), q0 = Y.map(y => y ? cfg.S : 1 - cfg.S), s = Math.max(q0.reduce((a, b) => a + b, 0), 1e-9), q = q0.map(x => x / s);
  const E = candidats.map((taille, i) => {
    dire(i, candidats.length, taille); const p0 = pre(taille), e = [];
    for (let k = 0; k < 4; k++) { const g = Y.map((_, i) => i).filter(i => pli[i] !== k), p = apprendre(t, p0, cfg, g.map(i => L[i]), g.map(i => Y[i]), consignes); Y.forEach((y, i) => { if (pli[i] === k) { const P = score(p, L[i][0], L[i][1], cfg.A, cfg.S); e[i] = -Math.log(borne(y ? P : 1 - P, 1e-3, 1)); } }); }
    return { couches: taille, poids: nbPoids(p0), erreur: e.reduce((a, x, i) => a + q[i] * x, 0), e };
  }), b = E.reduce((a, x) => x.erreur < a.erreur ? x : a).e;      // écart au meilleur, réponse par réponse
  return E.map(({ e, ...x }) => { const d = e.map((v, i) => v - b[i]), ecart = d.reduce((a, v, i) => a + q[i] * v, 0); return { ...x, ecart, marge: Math.sqrt(d.reduce((a, v, i) => a + (q[i] * (v - ecart)) ** 2, 0)) }; });
}
function llmChoisitTaille(E, n) {              // le plus petit réseau qui fait aussi bien que le meilleur, à la marge d'erreur près
  const b = E.reduce((a, e) => e.erreur < a.erreur ? e : a), c = E.filter(e => e.ecart <= e.marge).reduce((a, e) => e.poids < a.poids ? e : a);
  return { couches: c.couches, meilleur: b.couches, n, essais: E };
}
function influence(t, p, A, S) {               // part de chaque entrée : de combien l'avis bouge quand on l'enlève
  const [Xr, Mr] = t.rejeu, d = t.noms.map((_, j) => Xr.reduce((a, X, i) => a + Math.abs(score(p, X, Mr[i], A, S) - score(p, X.map((x, k) => k === j ? 0 : x), Mr[i], A, S)), 0)), s = d.reduce((a, b) => a + b, 0);
  return d.map(x => x / s);
}
// Ce qui circule dans le réseau, par rapport à une situation calme (indices à 0, sensibilité 0,5).
// colonnes : une colonne par couche ; T[c][i][k] : part de l'avis final qui passe de l'élément i au suivant k. Chaque étage totalise exactement l'écart d'avis (avant la courbe finale).
function trajet(t, p, X, M, A, S) {
  const n = X.length, a = couches(p, entree(X, M, A, S)), b = couches(p, entree(X.map(() => 0), M, A, .5)), L = p.U.length;
  const g = []; g[L] = p.V.slice(); const dif = l => a.h[l].map((x, k) => x - b.h[l][k]);
  for (let l = L - 1; l >= 0; l--) {          // pente moyenne entre les deux situations, de la sortie vers l'entrée
    const di = dif(l), dh = dif(l + 1), pente = dh.map((x, k) => { let q = 0; for (let j = 0; j < di.length; j++) q += di[j] * p.U[l][j][k]; return Math.abs(q) > 1e-9 ? x / q : 1 - a.h[l + 1][k] ** 2; });
    g[l + 1] = g[l + 1].map((x, k) => x * pente[k]); g[l] = di.map((_, j) => g[l + 1].reduce((s, x, k) => s + x * p.U[l][j][k], 0));
  }
  const T = p.U.map((U, l) => { const d = dif(l); return U.map((x, j) => x.map((w, k) => d[j] * w * g[l + 1][k])); }), f = dif(L); T.push(p.V.map((v, k) => [f[k] * v]));
  return { T: [regrouper(T[0], n), ...T.slice(1)], calme: b.P, P: a.P, ecart: a.s - b.s };
}
// les 4n+1 entrées techniques regroupées en n sources et la sensibilité
const regrouper = (E, n) => [...Array.from({ length: n }, (_, j) => E[0].map((_, k) => E[j][k] + E[n + j][k] + E[2 * n + j][k] + E[3 * n + j][k])), E[4 * n]];
function liaisons(p, A, q) {                   // force des liaisons, sans signe ; avec q : écart entre deux jeux de poids
  const n = A.length, d = (a, b) => q ? a - b : a, U = p.U.map((U, l) => U.map((x, j) => x.map((w, k) => d(w, q && q.U[l][j][k])))); U.push(p.V.map((v, k) => [d(v, q && q.V[k])]));
  const E = U[0], G = [...A.map((a, j) => E[0].map((_, k) => Math.abs(2 * E[j][k] + 2 * a * E[3 * n + j][k]))), E[4 * n].map(x => Math.abs(2 * x))];
  return { T: [G, ...U.slice(1).map(x => x.map(l => l.map(Math.abs)))] };
}
function reaction(t, p, A, S, l, k) {          // de combien chaque source fait bouger un neurone, les autres restant calmes
  const f = (X, S) => couches(p, entree(X, A.map(() => 1), A, S)).h[l + 1][k], z = A.map(() => 0), b = f(z, S);
  return [...A.map((_, j) => Math.abs(f(z.map((_, i) => i === j ? 1 : 0), S) - b)), Math.abs(f(z, 1) - f(z, 0))];
}
function llmSimule(t, cfg, p, cas, consignes, maxi = 2) {   // cas : [{ X, M, y, s }] jugés ; regroupe les erreurs par motif
  const G = new Map();
  for (const c of cas) { const k = c.X.map(x => x > .3 ? 1 : 0).join(''), g = G.get(k) || [0, 0, 0]; g[+c.y]++; if (c.s != null && (score(p, c.X, c.M, cfg.A, cfg.S) > .5) !== !!c.y) g[2]++; G.set(k, g); }
  const out = [], vus = consignes.map(c => JSON.stringify(c.quand));
  for (const [k, [non, oui, faux]] of [...G].sort((a, b) => b[1][2] - a[1][2] || (a[0] < b[0] ? -1 : 1))) {
    if (faux < 2 || Math.min(non, oui) || out.length === maxi) continue;
    const quand = Object.fromEntries(t.noms.map((n, j) => [n, k[j] === '1' ? [.3, 1] : [0, .3]]));
    if (!vus.includes(JSON.stringify(quand))) out.push({ quand, reveil: oui > 0, raison: `${faux} erreurs sur ce motif, et aucun contre-exemple parmi ${non + oui} réponses` });
  }
  return out;
}
function preparer(t) {                         // configuration YAML -> réglages du moteur
  const c = t.config, E = Object.entries(c.entrees); t.regles = new Set(t.regle); t.noms = E.map(e => e[0]); t.nom = c.tache;
  t.signe = E.map(e => e[1].effet === 'baisse' ? -1 : 1); t.auto = (c.couches ?? 'auto') === 'auto'; t.manuel = E.map(e => e[1].type === 'manuel'); t.recue = E.map(e => e[1].type === 'metrique' || e[1].type === 'texte');
  t.base = { A: E.map(e => e[1].importance ?? 0), val: E.map(e => e[1].valeur ?? null), S: c.sensibilite ?? .5, minimum: c.minimum_informations ?? 1, repos: c.repos_minutes ?? 60, verification: c.verification === true || c.verification === 'oui' };
  t.reseau = c.decision === 'reseau'; return t;
}
if (typeof module !== 'undefined') module.exports = { neuf: t => structuredClone(t.p0), score, lire, evaluer, apprendre, preentrainer, comparerTailles, llmChoisitTaille, influence, trajet, liaisons, reaction, llmSimule, preparer, tailles, nbPoids, ETATS };
// Dans un « worker » : les calculs longs se font à côté, sans figer la page.
if (typeof importScripts === 'function') {
  const memoire = {}; self.onmessage = ({ data: { id, t, p0, action, cfg, L, Y, consignes, taille, candidats } }) => {
    const pre = c => (c.join() === p0.c ? p0.p : memoire[t.signe.join() + '|' + c.join()] ??= preentrainer(t, c));
    try {
      let r; if (action === 'choisir') { const E = comparerTailles(t, pre, cfg, L, Y, consignes, candidats, (i, n, c) => self.postMessage({ id, etape: [i, n, c] })); r = llmChoisitTaille(E, Y.length); taille = r.couches; }
      const p = pre(taille); self.postMessage({ id, fini: { ...r, p0: p, p: L.length || consignes.length ? apprendre(t, p, cfg, L, Y, consignes) : p } });
    } catch (e) { self.postMessage({ id, erreur: String(e) }); }
  };
}
