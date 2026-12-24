/* Interfața Contului AI: cinci ecrane peste un singur punct de citire, GET /api/cont-ai. Numai citire, nicio comandă, nicio bibliotecă.
   La 15 s se schimbă pe ecran numai ce diferă; pagina nu sare, iar selecția și derularea rămân. Un câmp null se arată „—”, niciodată 0. */
(() => {
'use strict';
const PAS = 15000, VECHI = 15 * 60000, ZI = 864e5, RO = 'ro-RO', TZ = 'Europe/Bucharest', MIC = '\u00a0';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '—').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const lista = x => Array.isArray(x) ? x.filter(v => v && typeof v === 'object') : [];
const nr = v => typeof v === 'number' && Number.isFinite(v);
const suma = (L, f) => L.reduce((s, x) => s + (nr(f(x)) ? f(x) : 0), 0);
const tine = (k, v) => { try { localStorage.setItem(k, v); } catch { /* rămâne numai în pagina deschisă */ } };
const citit = k => { try { return localStorage.getItem(k); } catch { return null; } };

const S = {
  d: null, primit: 0, er: '', ecran: 'acasa', piata: '', per: citit('ai-interval') || 'tot',
  poz: { sens: '', sursa: '', ord: 'valoare', jos: true }, pt: { q: '', ce: '', clasa: '', ord: 'putere', jos: true },
  perechi: null, perechiEr: '', perechiLa: 0, grafPer: ''
};

// ---- cifre, timp și cuvinte, în română ---------------------------------------------------------------------------------------------------
const F = {};
const fmt = (v, z) => (F[z] ??= new Intl.NumberFormat(RO, { minimumFractionDigits: z, maximumFractionDigits: z })).format(v);
const rot = (v, z) => { const p = 10 ** z, r = Math.round(Math.abs(v) * p) / p; return v < 0 ? -r : r; };
const cifre = (v, z = 2, u = '') => nr(v) ? (rot(v, z) < 0 ? '−' : '') + fmt(Math.abs(rot(v, z)), z) + u : '—';
const semnat = (v, z = 2, u = '') => nr(v) ? (rot(v, z) > 0 ? '+' : rot(v, z) < 0 ? '−' : '') + fmt(Math.abs(rot(v, z)), z) + u : '—';
const ton = (v, z = 2) => nr(v) ? rot(v, z) > 0 ? 'plus' : rot(v, z) < 0 ? 'minus' : '' : 'gol';
const rez = (v, u = MIC + 'USD', z = 2) => '<span class="n ' + ton(v, z) + '">' + semnat(v, z, u) + '</span>';     // câștig sau pierdere: mereu cu semn
const usd = (v, z = 2) => cifre(v, z, MIC + 'USD');
const pret = v => nr(v) ? v.toLocaleString(RO, { maximumSignificantDigits: Math.abs(v) >= 1000 ? 7 : 5 }).replace('-', '−') : '—';
const numar = (n, unu, multe) => n === 1 ? unu : n === 0 ? unu.replace(/^o /, 'nicio ').replace(/^un /, 'niciun ') : (n < 1000 ? n : fmt(n, 0)) + (n % 100 >= 1 && n % 100 <= 19 ? ' ' : ' de ') + multe;
const Maj = s => s ? s[0].toUpperCase() + s.slice(1) : s;
const D = {};
const data = (t, k, o) => (D[k] ??= new Intl.DateTimeFormat(k === 'cheie' ? 'sv-SE' : RO, { timeZone: TZ, ...o })).format(t);
const cheie = t => data(t, 'cheie', { year: 'numeric', month: '2-digit', day: '2-digit' });
const ora = t => nr(t) ? data(t, 'ora', { hour: '2-digit', minute: '2-digit', hour12: false }) : '—';
const ziMic = t => data(t, 'ziMic', { day: 'numeric', month: 'short' });
const ziMare = t => nr(t) ? data(t, 'ziMare', { day: 'numeric', month: 'long', year: 'numeric' }) : '—';
function cand(t) {
  if (!nr(t)) return '—';
  const z = Math.round((Date.parse(cheie(t)) - Date.parse(cheie(Date.now()))) / ZI);
  return (z === 0 ? 'azi' : z === 1 ? 'mâine' : z === -1 ? 'ieri' : ziMic(t)) + ' la ' + ora(t);
}
const zile = n => n === 1 ? 'o zi' : n === 0 ? '0 zile' : numar(n, 'o zi', 'zile');
function durata(ms, scurt) {
  if (!nr(ms)) return '—';
  const s = Math.max(0, Math.round(ms / 1000)), m = Math.floor(s / 60), h = Math.floor(m / 60);
  if (h >= 48) return zile(Math.floor(h / 24));
  if (h >= 1) return h + ' h' + (m % 60 && !(scurt && h >= 10) ? ' ' + m % 60 + ' min' : '');
  return m >= 1 ? m + ' min' : scurt ? 'sub 1 min' : s + ' s';
}
const linistit = matchMedia('(prefers-reduced-motion: reduce)');
function panaLa(t) {
  const ms = t - Date.now();
  if (ms <= 0) return ms > -1800000 ? 'se calculează acum' : 'întârzie de ' + durata(-ms, true);
  if (ms < 600000 && !linistit.matches) { const s = Math.ceil(ms / 1000); return 'peste ' + (s >= 60 ? Math.floor(s / 60) + ' min ' + String(s % 60).padStart(2, '0') + ' s' : s + ' s'); }
  return 'peste ' + durata(Math.ceil(ms / 60000) * 60000);
}
const varsta = t => Date.now() - t < 60000 ? '' : ', de acum ' + durata(Date.now() - t, true);
const deLa = t => nr(t) ? durata(Date.now() - t, true) : '—';
const laData = s => { const t = Date.parse(String(s || '').slice(0, 10) + 'T12:00:00Z'); return nr(t) ? t : null; };

// ---- desenul: schimbă pe loc numai nodurile care diferă (data-k = cheia unui rând, data-fix = îl umple altcineva) --------------------------
function potriveste(a, b) {
  const chei = new Map(); for (const c of a.children) { const k = c.getAttribute('data-k'); if (k) chei.set(k, c); }
  let cur = a.firstChild;
  for (const nou of [...b.childNodes]) {
    const k = nou.nodeType === 1 ? nou.getAttribute('data-k') : null;
    let v = k ? chei.get(k) : cur;
    if (!k && v && v.nodeType === 1 && v.getAttribute('data-k')) v = null;
    if (k) chei.delete(k);
    if (!v || v.nodeType !== nou.nodeType || v.nodeName !== nou.nodeName) { a.insertBefore(nou, cur); continue; }
    if (v === cur) cur = cur.nextSibling; else a.insertBefore(v, cur);
    if (v.nodeType !== 1) { if (v.nodeValue !== nou.nodeValue) v.nodeValue = nou.nodeValue; continue; }
    if (v.hasAttribute('data-fix') || v.isEqualNode(nou)) continue;
    for (const x of [...v.attributes]) if (!nou.hasAttribute(x.name) && x.name !== 'open') v.removeAttribute(x.name);      // o listă deschisă de om rămâne deschisă
    for (const x of [...nou.attributes]) if (v.getAttribute(x.name) !== x.value) v.setAttribute(x.name, x.value);
    potriveste(v, nou);
  }
  while (cur) { const x = cur.nextSibling; cur.remove(); cur = x; }
}
const T = document.createElement('template');
function pune(el, html) { if (el.__html === html) return; el.__html = html; T.innerHTML = html; potriveste(el, T.content); }

// ---- semne și piese comune ---------------------------------------------------------------------------------------------------------------
const sensul = s => { const x = String(s ?? '').toUpperCase(); return x === 'LONG' || x === 'SHORT' ? x : ''; };
const semn = s => '<svg class="semn ' + (s === 'LONG' ? 'long' : 'short') + '" viewBox="0 0 12 14" aria-hidden="true"><path d="' + (s === 'LONG' ? 'M1 13 6 1h5L6 13Z' : 'M1 1h5l5 12H6Z') + '"/></svg>';   // liniile din siglă: urcă sau coboară
const sens = s => sensul(s) ? '<span class="sens">' + semn(sensul(s)) + sensul(s) + '</span>' : '<span class="sens fara">fără părere</span>';
const sensPoz = s => sensul(s) ? sens(s) : '<span class="gol">—</span>';
const IC = {
  acasa: 'M3 11 12 4l9 7M6 9v11h12V9M10 20v-6h4v6', portofoliu: 'M3 7h18v13H3zM9 7V4h6v3M3 13h18', piete: 'M6 3v4m0 8v6M3.5 7h5v8h-5zM17 3v7m0 7v4m-2.5-11h5v7h-5z',
  creier: 'M12 5a3 3 0 0 0-5.6-1.4A3.4 3.4 0 0 0 4 9.6 3.6 3.6 0 0 0 5 16a3.4 3.4 0 0 0 7 1.5zm0 0a3 3 0 0 1 5.6-1.4A3.4 3.4 0 0 1 20 9.6a3.6 3.6 0 0 1-1 6.4 3.4 3.4 0 0 1-7 1.5M12 5v12.5',
  companie: 'M9 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0M1.500 19v-1.500a4.500 4.500 0 0 1 9 0V19M21 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0M13.500 19v-1.500a4.500 4.500 0 0 1 9 0V19',
  arhiva: 'M3 4h18v5H3zM5 9v11h14V9M10 13h4', soare: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2m0 16v2M4.900 4.900l1.400 1.400m11.400 11.400 1.400 1.400M2 12h2m16 0h2M4.900 19.100l1.400-1.400M17.700 6.300l1.400-1.400',
  luna: 'M20 14.500A8.500 8.500 0 0 1 9.500 4 8.500 8.500 0 1 0 20 14.500', urca: 'M4 18 11 11l3 3 6-8m-5 0h5v5', coboara: 'M4 6l7 7 3-3 6 8m-5 0h5v-5', sta: 'M3 12h18m-4-4 4 4-4 4', atentie: 'M12 4 2.500 20h19zM12 10v4.500m0 2.500v.1', cauta: 'M17 10.500a6.500 6.500 0 1 1-13 0 6.500 6.500 0 0 1 13 0M15.500 15.500 21 21'
};
const icon = k => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="' + IC[k] + '"/></svg>';
const ECRANE = [['acasa', 'Acasă'], ['portofoliu', 'Portofoliu'], ['piete', 'Piețe'], ['creier', 'Creier'], ['companie', 'Companie']];
const buton = (act, v, txt, ales, extra = '') => '<button type="button" data-act="' + act + '" data-v="' + esc(v) + '" aria-pressed="' + !!ales + '"' + extra + '>' + txt + '</button>';
const alege = (act, v, et, opt) => '<label class="alege">' + (et ? '<span>' + et + '</span>' : '') + '<select data-act="' + act + '" data-val="' + esc(v) + '"' + (et ? '' : ' aria-label="' + esc(opt[0][1]) + '"') + '>' + opt.map(([k, n]) => '<option value="' + esc(k) + '">' + esc(n) + '</option>').join('') + '</select></label>';
const numeSursa = (d, id) => { const s = lista(d.surse).find(x => x.id === id); return s && s.nume || Maj(String(id ?? '').replace(/_/g, ' ')); };
const surseText = (d, L) => (Array.isArray(L) ? L : []).filter(Array.isArray).map(([id, p], i, a) => numeSursa(d, id) + (a.length > 1 && nr(p) ? ' ' + cifre(100 * p, 0) + '%' : '')).join(', ');
const altNume = p => p.nume && scoate(p.nume) !== scoate(p.piata);
const numePiata = p => altNume(p) ? '<b>' + esc(p.nume) + '</b> <span class="cod">' + esc(p.piata) + '</span>' : '<b>' + esc(p.piata) + '</b>';
const marime = p => Math.abs(p.valoare_usd || 0), idSurse = p => (Array.isArray(p.surse) ? p.surse : []).filter(Array.isArray).map(x => x[0]);
const motiv = x => x ? esc(x) : '<span class="gol">motivul nu a fost scris</span>';
const STARI = { nepornit: ['Nepornit', 'gri'], incalzire: ['Se pregătește', 'gri'], ruleaza: ['Lucrează', 'bun'], pauza: ['În pauză', 'atent'], oprit: ['Oprit', 'atent'] };
const lucreaza = d => ['ruleaza', 'incalzire', 'pauza'].includes(d.stare);
const surseIn = (d, st) => lista(d.surse).filter(s => s.stare === st);
const scoate = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function praguri(d) {          // verificările fixate dinainte, în ordine; verdictul surselor intră numai dacă nu e deja pe listă
  const L = lista(d.judecator).map(x => ({ t: laData(x.data), ce: x.ce || 'Verificare', rezultat: x.rezultat })).filter(x => x.t);
  const v = lista(d.surse).filter(s => s.verdict == null && s.stare !== 'oprita').map(s => laData(s.verdict_la)).filter(Boolean).sort((a, b) => a - b)[0];
  if (v && !L.some(x => Math.abs(x.t - v) < 4 * ZI)) L.push({ t: v, ce: 'Verdictul surselor', rezultat: null });
  return L.sort((a, b) => a.t - b.t);
}

// ---- Acasă -------------------------------------------------------------------------------------------------------------------------------
const PERIOADE = [['h24', '24 h', ZI, 'în ultimele 24 de ore'], ['z7', '7 zile', 7 * ZI, 'în ultimele 7 zile'], ['z30', '30 de zile', 30 * ZI, 'în ultimele 30 de zile'], ['tot', 'Tot', 0, 'de la început']];
const serie = x => (Array.isArray(x) ? x : []).filter(p => Array.isArray(p) && nr(p[0]) && nr(p[1]));
function laTimp(L, t) {
  if (t <= L[0][0]) return L[0][1]; const u = L[L.length - 1]; if (t >= u[0]) return u[1];
  let a = 0, b = L.length - 1; while (b - a > 1) { const m = (a + b) >> 1; if (L[m][0] <= t) a = m; else b = m; }
  return L[a][1] + (L[b][1] - L[a][1]) * (t - L[a][0]) / (L[b][0] - L[a][0] || 1);
}
function perioada(d) {         // perioada aleasă, dacă are istoric; altfel cea mai lungă care are
  const C = serie(d.curba), are = C.length > 1 ? C[C.length - 1][0] - C[0][0] : 0;
  const libere = PERIOADE.filter((p, i) => i === 0 || p[0] === 'tot' || are > PERIOADE[i - 1][2]).map(p => p[0]);
  return { libere, ales: libere.includes(S.per) ? S.per : 'tot' };
}
function puncte(L, st, sf, maxim) {   // toate punctele din perioadă; dacă sunt prea multe, din fiecare felie rămân cel mai mic și cel mai mare, ca vârfurile să nu dispară
  const P = [[st, laTimp(L, st)], ...L.filter(p => p[0] > st && p[0] < sf), [sf, laTimp(L, sf)]], felii = maxim / 2, m = (P.length - 2) / felii, R = [P[0]]; if (P.length <= maxim) return P;
  for (let i = 0; i < felii; i++) { const a = P.slice(1 + Math.floor(i * m), 1 + Math.floor((i + 1) * m)); if (!a.length) continue; let j = a[0], s = a[0]; for (const p of a) { if (p[1] < j[1]) j = p; if (p[1] > s[1]) s = p; } R.push(...(j === s ? [j] : j[0] < s[0] ? [j, s] : [s, j])); }
  return [...R, P[P.length - 1]];
}
function fereastra(d, n) {
  const C = serie(d.curba), K = serie(d.btc); if (C.length < 2) return null;
  const { ales } = perioada(d), P = PERIOADE.find(p => p[0] === ales), sf = C[C.length - 1][0], st = P[2] ? Math.max(C[0][0], sf - P[2]) : C[0][0];
  if (sf <= st) return null;
  const btc = K.length > 1, t = [], c = [], b = [];
  for (let i = 0; i <= n; i++) { const x = st + (sf - st) * i / n; t.push(x); c.push(laTimp(C, x)); if (btc) b.push(laTimp(K, x)); }
  const pc = (L, z) => L.map(v => 100 * (v / z - 1)), linie = (L, z) => n < 2 ? [] : puncte(L, st, sf, n).map(p => [p[0], 100 * (p[1] / z - 1)]);
  return { st, sf, t, c, b, cp: pc(c, c[0]), bp: pc(b, b[0]), lc: linie(C, c[0]), lb: btc ? linie(K, b[0]) : [], text: P[3], btc };
}
const scadere = c => nr(c.scadere_max_pct) ? -Math.abs(c.scadere_max_pct) : null;
function erou(d) {
  const c = d.cont || {}, W = fereastra(d, 1), pr = perioada(d), rand = (n, u, p) => '<div><dt>' + n + '</dt>' + (u === undefined ? '' : '<dd>' + rez(u) + '</dd>') + '<dd>' + rez(p, '%') + '</dd></div>';
  return '<section class="erou" aria-label="Valoarea contului"><div class="erou-bani"><h1>Valoarea contului' + (nr(d.la) ? ' <span>' + cand(d.la).replace(/^azi /, '') + '</span>' : '') + '</h1><p class="suma"><b>' + cifre(c.valoare_usd) + '</b> <span>USD virtuali</span></p>' +
    '<dl class="erou-rez">' + rand('Azi', c.azi_usd ?? null, c.azi_pct) + rand('De la început', c.total_usd ?? null, c.total_pct) + rand('Cea mai mare scădere', undefined, scadere(c)) + '</dl></div>' +
    '<div class="erou-grafic"><div class="erou-sus"><p class="legenda"><span><i class="l-cont"></i>Contul ' + rez(W ? W.cp[1] : null, '%') + '</span><span><i class="l-btc"></i>Bitcoin ' + rez(W && W.btc ? W.bp[1] : null, '%') + '</span><span class="cand">' + (W ? W.text : '') + '</span></p>' +
    '<div class="comut" role="group" aria-label="Perioada graficului">' + PERIOADE.map(p => buton('per', p[0], p[1], pr.ales === p[0], pr.libere.includes(p[0]) ? '' : ' disabled title="Contul nu are încă atâta istoric"')).join('') + '</div></div>' +
    '<div id="curba" data-fix tabindex="0" role="img" aria-label="Graficul contului față de Bitcoin"></div></div></section>';
}
function acum(d) {
  const P = lista(d.pozitii), O = lista(d.ordine), n = s => P.filter(p => sensul(p.sens) === s).length, L = n('LONG'), H = n('SHORT'), u = d.urmatoarea || {};
  const cu = L && H ? ': ' + L + ' LONG, care câștigă dacă prețul urcă, și ' + H + ' SHORT, care câștigă dacă prețul scade' : L && L === P.length ? (L > 1 ? ', toate' : ',') + ' LONG: câștigă dacă prețul urcă' : H && H === P.length ? (H > 1 ? ', toate' : ',') + ' SHORT: câștigă dacă prețul scade' : '';
  const ce = P.length ? 'Ține <b>' + numar(P.length, 'o poziție', 'poziții') + '</b>' + cu + '.' : d.stare === 'incalzire' ? 'Încă nu ține nicio poziție.' : 'Nu ține nicio poziție.';
  const t = { incalzire: '<b>Se pregătește.</b> ' + esc(d.mesaj || 'Strânge prețuri și calculează.') + ' ', pauza: '<b>E în pauză:</b> nu deschide poziții noi. ', oprit: '<b>Este oprit.</b> ' }[d.stare] || '';
  return '<section class="acum"><div><h2>Ce face AI-ul acum</h2><p>' + t + ce + (O.length ? ' ' + Maj(numar(O.length, 'un ordin', 'ordine')) + ' așteaptă un preț mai bun.' : '') + '</p>' + (d.stare === 'ruleaza' && d.mesaj && !/^Contul rulează cu bani virtuali\.?$/.test(d.mesaj) ? '<p class="sters">' + esc(d.mesaj) + '</p>' : '') + '</div><div class="acum-urm"><h2>Următoarea decizie</h2>' +
    (d.stare === 'oprit' ? '<p>Nicio decizie cât timp contul e oprit.</p>' : '<p>' + (nr(u.la) ? '<b class="pana" data-pana="' + u.la + '">' + panaLa(u.la) + '</b> <span class="sters">' + cand(u.la) + '</span>' : '<b>—</b>') + '</p>' + (u.ce ? '<p>' + esc(u.ce) + '</p>' : '')) + '</div></section>';
}
function pozitiiMari(d) {
  const P = lista(d.pozitii).slice().sort((a, b) => marime(b) - marime(a)), n = 10;      // pe ecran scund se văd primele 6 (ai.css)
  if (!P.length) return '<section class="a-poz"><h2>Cele mai mari poziții</h2><p class="liber">' + (d.stare === 'incalzire' ? 'Primele poziții apar după prima decizie' + (d.urmatoarea && nr(d.urmatoarea.la) ? ', ' + cand(d.urmatoarea.la) : '') + '.' : 'Contul nu ține nicio poziție.') + '</p></section>';
  return '<section class="a-poz"><h2>Cele mai mari poziții</h2><ul class="randuri">' + P.slice(0, n).map(p => '<li data-k="' + esc(p.piata) + '"><a href="#piete/' + encodeURIComponent(p.piata) + '"><span class="r-nume">' + numePiata(p) + '</span><span class="r-sens">' + sensPoz(p.sens) + '<b>' + usd(p.valoare_usd, 0) + '</b></span>' + rez(p.castig_usd) + '<span class="r-motiv">' + motiv(p.motiv) + '</span></a></li>').join('') + '</ul>' +
    '<p class="mai"><a href="#portofoliu">' + (P.length > 6 ? 'Vezi toate cele ' + numar(P.length, 'o poziție', 'poziții') : 'Vezi portofoliul') + '</a></p></section>';
}
function bareSurse(d) {
  const L = surseIn(d, 'in_cont').sort((a, b) => (nr(b.castig_usd) ? b.castig_usd : -1e18) - (nr(a.castig_usd) ? a.castig_usd : -1e18)), ex = surseIn(d, 'in_exercitiu').length;
  const sus = Math.max(0, ...L.map(s => s.castig_usd || 0)), jos = Math.max(0, ...L.map(s => -(s.castig_usd || 0))), tot = sus + jos || 1, z = 100 * jos / tot;
  const bara = v => { if (!nr(v) || !rot(v, 2)) return ''; const w = 100 * Math.abs(v) / tot; return '<i class="' + ton(v) + '" style="left:' + (v < 0 ? z - w : z).toFixed(1) + '%;width:' + w.toFixed(1) + '%"></i>'; };
  return '<section class="a-surse"><h2>De unde vine ' + (suma(L, s => s.castig_usd) < 0 ? 'pierderea' : 'câștigul') + ' <span class="sters">în USD</span></h2>' + (L.length ? '<ul class="bare">' + L.map(s => '<li data-k="' + esc(s.id) + '"><span>' + esc(numeSursa(d, s.id)) + '</span><span class="bara" aria-hidden="true">' + bara(s.castig_usd) + (jos ? '<b style="left:' + z.toFixed(1) + '%"></b>' : '') + '</span>' + rez(s.castig_usd, '') + '</li>').join('') + '</ul>' : '<p class="liber">Nicio sursă nu are încă bani din cont.</p>') +
    '<p class="mai sters">' + (ex ? (ex === 1 ? 'Încă o sursă e în exercițiu. ' : 'Încă ' + numar(ex, 'o sursă', 'surse') + ' sunt în exercițiu. ') : '') + '<a href="#creier">Vezi dovezile</a></p></section>';
}
function siguranta(d) {
  const L = praguri(d), t0 = (d.cont || {}).start_la, az = Date.now(), urm = L.find(x => x.rezultat == null && x.t >= az - ZI) || L.find(x => x.rezultat == null), sf = L.length ? L[L.length - 1].t : null;
  let h = '<section class="a-sigur"><h2>Cât de sigur e</h2>';
  if (!urm && L.length) return h + '<p><b>Verificările s-au încheiat.</b> Ultimul verdict: ' + esc(rezultat(L[L.length - 1].rezultat)) + '.</p></section>';
  if (!urm || !nr(t0)) return h + '<p>Data verificării nu e fixată încă. Până la un verdict, și câștigul, și pierderea pot fi întâmplare.</p></section>';
  const tr = Math.max(0, Math.floor((az - t0) / ZI)), lipsa = Math.ceil((urm.t - az) / ZI), poz = t => Math.min(100, Math.max(0, 100 * (t - t0) / (sf - t0 || 1)));
  h += '<p><b>Încă nedovedit.</b> Contul lucrează de ' + (tr ? zile(tr) : 'mai puțin de o zi') + '. ' + (lipsa > 0 ? 'Verificarea următoare vine peste ' + zile(lipsa) + '. Până atunci, și câștigul, și pierderea pot fi întâmplare.' : 'Verificarea era pe ' + ziMare(urm.t) + ' și rezultatul nu a fost scris încă.') + '</p>';
  h += '<div class="drum" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + Math.round(poz(az)) + '" aria-label="Drumul până la ultimul verdict"><i style="width:' + poz(az).toFixed(1) + '%"></i>' + L.map(x => '<b class="' + (x.rezultat != null ? 'gata' : x === urm ? 'urm' : '') + '" style="left:' + poz(x.t).toFixed(1) + '%"></b>').join('') + '</div>';
  return h + '<ul class="verdicte">' + L.map(x => '<li' + (x === urm ? ' class="urm"' : '') + '><span>' + ziMare(x.t) + '</span><span>' + esc(x.ce) + (x.rezultat != null ? ': <b>' + esc(rezultat(x.rezultat)) + '</b>' : '') + '</span></li>').join('') + '</ul></section>';
}
const rezultat = r => String(r === true ? 'trecut' : r === false ? 'nu a trecut' : typeof r === 'object' ? r.text || r.verdict || 'scris' : r).replace(/\.$/, '');
function piataAcum(d) {
  const r = d.regim || {}, x = { urcare: ['urca', 'Piața urcă'], coborare: ['coboara', 'Piața coboară'], lateral: ['sta', 'Piața stă pe loc'] }[scoate(r.acum)];
  return '<section class="a-piata"><h2>Starea pieței</h2><p class="regim">' + (x ? icon(x[0]) + '<b>' + x[1] + '</b>' + (nr(r.de_la) ? ' <span>de ' + deLa(r.de_la) + '</span>' : '') : '<b>—</b> <span>încă nu se știe</span>') + '</p>' + balanta(d) + '</section>';
}
function balanta(d) {
  const P = lista(d.pozitii), v = (d.cont || {}).valoare_usd, f = s => P.filter(p => sensul(p.sens) === s), pc = s => nr(v) && v > 0 ? 100 * suma(f(s), p => Math.abs(p.valoare_usd)) / v : null;
  const a = pc('SHORT'), b = pc('LONG'), n = (d.cont || {}).expunere_neta_pct; if (!P.length || a == null) return '';
  const m = Math.max(a, b, 1);
  return '<div class="balanta"><div class="b-cap"><span>' + semn('SHORT') + 'SHORT ' + cifre(a, 0) + '%</span><span>LONG ' + cifre(b, 0) + '%' + semn('LONG') + '</span></div><div class="b-bara" aria-hidden="true"><span><i class="short" style="width:' + (100 * a / m).toFixed(1) + '%"></i></span><span><i class="long" style="width:' + (100 * b / m).toFixed(1) + '%"></i></span></div>' +
    '<p>' + (!nr(n) ? 'Procente din valoarea contului.' : Math.abs(n) < 15 ? 'Procente din cont. Cele două părți sunt aproape egale, deci contează puțin încotro merge piața.' : n > 0 ? 'Înclinat spre urcare cu ' + cifre(n, 0) + '% din cont.' : 'Înclinat spre coborâre cu ' + cifre(-n, 0) + '% din cont.') + '</p></div>';
}
function acasa(d) {
  if (d.stare === 'nepornit') return '<section class="erou gol"><div><h1>Contul AI nu a pornit încă</h1><p class="mare">Contul AI pornește după ce sursele trec verificarea. Va lucra numai cu bani virtuali, pe prețurile reale de pe Kraken.</p></div></section>' +
    '<div class="gol-doua"><section><h2>Ce vei vedea aici</h2><ul class="puncte"><li>câți bani are contul și cât a câștigat sau a pierdut azi;</li><li>curba lui față de Bitcoin;</li><li>cele mai mari poziții, fiecare cu motivul în cuvinte;</li><li>de unde vine câștigul și când vine verdictul.</li></ul></section>' +
    '<section><h2>Ce poți vedea până atunci</h2><ul class="legaturi"><li><a href="/arhiva#vizual/trend">Trend săptămânal</a><span>portofoliu virtual, o alegere pe săptămână</span></li><li><a href="/arhiva#vizual/model">Model antrenat</a><span>portofoliu virtual, o alegere pe zi</span></li><li><a href="#piete">Graficele piețelor</a><span>figuri și niveluri calculate pentru 60 de monede</span></li></ul></section></div><section class="gol-graf"><h2>Piața acum</h2>' + graficul() + '</section>';
  return erou(d) + acum(d) + '<div class="registru r-acasa">' + pozitiiMari(d) + bareSurse(d) + siguranta(d) + piataAcum(d) + '</div>';
}

// ---- curba contului față de Bitcoin ------------------------------------------------------------------------------------------------------
let C = null;
function pasFrumos(x) { const p = 10 ** Math.floor(Math.log10(x)), r = x / p; return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * p; }
function curba() {
  const el = $('curba'); if (!el || !S.d) return; const W = el.clientWidth, H = el.clientHeight; if (W < 40) return;
  const w = fereastra(S.d, Math.max(60, Math.min(480, Math.round(W / 2.5)))), ch = !w ? 'gol' : [W, H, w.st, w.sf, w.lc.length, w.c[w.c.length - 1], w.bp[w.bp.length - 1], S.per].join();
  if (el.__ch === ch) return; el.__ch = ch; C = null;
  if (!w) { el.innerHTML = '<p class="curba-gol">' + (S.d.stare === 'ruleaza' && !serie(S.d.curba).length ? 'Curba contului nu a fost scrisă încă.' : 'Curba apare după primele ore de lucru.') + '</p>'; el.setAttribute('aria-label', 'Graficul contului: încă fără date'); return; }
  const R = 58, B = 26, SUS = 8, toate = [0, ...w.lc.map(p => p[1]), ...w.lb.map(p => p[1])]; let jos = Math.min(...toate), sus = Math.max(...toate); const pas = pasFrumos(Math.max(sus - jos, .05) / 3.2);
  jos -= pas * .25; sus += pas * .25;
  const X = t => (t - w.st) / (w.sf - w.st) * (W - R), Y = p => SUS + (sus - p) / (sus - jos) * (H - B - SUS), z = pas < .1 ? 2 : pas < 1 ? 1 : 0, cale = L => L.map(p => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L');
  let h = '';
  for (let p = Math.ceil(jos / pas) * pas; p <= sus + 1e-9; p += pas) { const y = Y(p).toFixed(1), zero = Math.abs(p) < pas / 1e3; h += '<line class="' + (zero ? 'zero' : 'grila') + '" x1="0" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '"/><text x="' + (W - R + 8) + '" y="' + (+y + 5) + '">' + semnat(zero ? 0 : p, z, '%') + '</text>'; }
  const n = Math.max(2, Math.min(7, Math.floor((W - R) / 130))), lung = w.sf - w.st, et = t => lung <= 2 * ZI ? ora(t) : ziMic(t); let ultim = '';
  for (let i = 0; i < n; i++) { const t = w.st + lung * (i + .5) / n, e = et(t); if (e !== ultim) h += '<text class="ax" text-anchor="middle" x="' + X(t).toFixed(1) + '" y="' + (H - 6) + '">' + e + '</text>'; ultim = e; }
  if (w.btc) h += '<clipPath id="peste"><path d="M0 0L' + cale(w.lb) + 'L' + (W - R) + ' 0Z"/></clipPath><path class="avans" clip-path="url(#peste)" d="M0 ' + H + 'L' + cale(w.lc) + 'L' + (W - R) + ' ' + H + 'Z"/><path class="linie btc" d="M' + cale(w.lb) + '"/>';
  h += '<path class="linie cont" d="M' + cale(w.lc) + '"/>';
  const u = w.t.length - 1, punct = (cl, p) => '<circle class="' + cl + '" r="5" cx="' + (W - R) + '" cy="' + Y(p).toFixed(1) + '"/>';
  h += (w.btc ? punct('btc', w.bp[u]) : '') + punct('cont', w.cp[u]) + '<g class="cr" visibility="hidden"><line y1="' + SUS + '" y2="' + (H - B) + '"/>' + (w.btc ? '<circle class="btc" r="5"/>' : '') + '<circle class="cont" r="5"/></g>';
  const rt = [0, .25, .5, .75, 1].map(q => Math.round(q * u));
  el.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" aria-hidden="true">' + h + '</svg><div class="nota" hidden></div>';
  el.setAttribute('aria-label', 'Contul față de Bitcoin, ' + w.text + '. ' + rt.map(i => cand(w.t[i]) + ': contul ' + semnat(w.cp[i], 2, '%') + (w.btc ? ', Bitcoin ' + semnat(w.bp[i], 2, '%') : '')).join('; ') + '.');
  C = { w, X, Y, W, i: u, g: el.querySelector('.cr'), nota: el.querySelector('.nota') };
}
function arata(i) {
  if (!C) return; const w = C.w; i = Math.max(0, Math.min(w.t.length - 1, i)); C.i = i; const x = C.X(w.t[i]);
  C.g.setAttribute('visibility', 'visible'); const l = C.g.querySelector('line'); l.setAttribute('x1', x); l.setAttribute('x2', x);
  for (const [cl, L] of [['btc', w.bp], ['cont', w.cp]]) { const p = C.g.querySelector('.' + cl); if (p) { p.setAttribute('cx', x); p.setAttribute('cy', C.Y(L[i])); } }
  C.nota.innerHTML = '<small>' + cand(w.t[i]) + '</small><span><i class="l-cont"></i><b>' + usd(w.c[i]) + '</b> ' + semnat(w.cp[i], 2, '%') + '</span>' + (w.btc ? '<span><i class="l-btc"></i>Bitcoin ' + semnat(w.bp[i], 2, '%') + '</span>' : '');
  C.nota.hidden = false; const lat = C.nota.offsetWidth; C.nota.style.left = Math.max(0, Math.min(C.W - lat, x > C.W / 2 ? x - lat - 14 : x + 14)) + 'px';
}
const ascunde = () => { if (C) { C.g.setAttribute('visibility', 'hidden'); C.nota.hidden = true; } };

// ---- Portofoliu --------------------------------------------------------------------------------------------------------------------------
const ORD_P = { nume: ['Piața', p => String(p.nume || p.piata), 1], sens: ['Sens', p => sensul(p.sens), 1], valoare: ['Valoare', p => p.valoare_usd], castig: ['Câștig, USD', p => p.castig_usd], procent: ['Câștig, %', p => p.castig_pct], vechime: ['Deschisă de', p => nr(p.de_la) ? -p.de_la : null] };
function ordoneaza(L, O, f) {
  const k = (O[f.ord] || Object.values(O)[0])[1], s = f.jos ? -1 : 1;
  return L.slice().sort((a, b) => { const x = k(a), y = k(b), gx = x == null || x !== x, gy = y == null || y !== y; if (gx || gy) return gx - gy; return s * (typeof x === 'string' ? x.localeCompare(y, 'ro') : x - y); });
}
const cap = (act, f, O, k, cl = '') => '<th scope="col"' + (cl ? ' class="' + cl + '"' : '') + (f.ord === k ? ' aria-sort="' + (f.jos ? 'descending' : 'ascending') + '"' : '') + '><button type="button" data-act="' + act + '" data-v="' + k + '">' + O[k][0].split(',')[0] + '<span class="sag" aria-hidden="true">' + (f.ord === k ? f.jos ? '▼' : '▲' : '') + '</span></button></th>';
function fasie(d) {
  const c = d.cont || {}, x = (n, v, s) => '<div><dt>' + n + '</dt><dd>' + v + '</dd>' + (s ? '<dd class="sub">' + s + '</dd>' : '') + '</div>';
  return '<dl class="fasie">' + x('Valoarea contului', usd(c.valoare_usd), 'bani virtuali') + x('Azi', rez(c.azi_usd), rez(c.azi_pct, '%')) + x('De la început', rez(c.total_usd), rez(c.total_pct, '%')) + x('Scădere maximă', rez(scadere(c), '%'), 'față de vârf') +
    x('Bani în poziții', cifre(c.expunere_bruta_pct, 0, '%'), 'din cont, levier ' + cifre(c.levier, 2, '×')) + x('LONG minus SHORT', semnat(c.expunere_neta_pct, 0, '%'), 'din cont') + x('Risc țintit', cifre(c.risc_tinta_pct, 0, '%'), 'variație pe an') + '</dl>';
}
function randPozitie(d, p) {
  return '<tr data-k="' + esc(p.piata + p.sens) + '"><td class="c-nume"><a href="#piete/' + encodeURIComponent(p.piata) + '">' + numePiata(p) + '</a></td><td class="c-sens">' + sensPoz(p.sens) + '<small>de ' + deLa(p.de_la) + '</small></td><td class="c-val n">' + usd(p.valoare_usd, 0) + '<small>' + cifre(p.pondere_pct, 1, '%') + ' din cont</small></td><td class="c-pret n">' + pret(p.pret) + '<small>intrare ' + pret(p.pret_intrare) + '</small></td>' +
    '<td class="c-cas n">' + rez(p.castig_usd) + '<small>' + rez(p.castig_pct, '%') + '</small></td><td class="c-timp n">' + deLa(p.de_la) + '</td><td class="c-motiv">' + motiv(p.motiv) + '<small>' + esc(surseText(d, p.surse) || 'sursa nu a fost scrisă') + '</small></td></tr>';
}
function portofoliu(d) {
  if (d.stare === 'nepornit') return gol('Portofoliu', 'Contul AI pornește după ce sursele trec verificarea. Aici vor sta pozițiile deschise, ordinele care așteaptă, tranzacțiile închise și costurile.', '<li><a href="/arhiva#portofoliu">Portofoliul vechi</a><span>contul de simulare de până acum, în Arhivă</span></li>', 'Cum se citește',
    '<dl class="roluri"><div><dt>' + sens('LONG') + '</dt><dd>câștigă dacă prețul urcă</dd></div><div><dt>' + sens('SHORT') + '</dt><dd>câștigă dacă prețul scade</dd></div><div><dt>Levier</dt><dd>de câte ori mai mulți bani stau în poziții decât are contul</dd></div><div><dt>Finanțare</dt><dd>suma pe care o plătesc sau o primesc pozițiile, la fiecare oră, pe Kraken</dd></div></dl>');
  const f = S.poz, P = lista(d.pozitii), ids = [...new Set(P.flatMap(idSurse))], nL = P.filter(p => sensul(p.sens) === 'LONG').length, nH = P.filter(p => sensul(p.sens) === 'SHORT').length;
  if (f.sursa && !ids.includes(f.sursa)) f.sursa = '';
  const V = ordoneaza(P.filter(p => (!f.sens || sensul(p.sens) === f.sens) && (!f.sursa || idSurse(p).includes(f.sursa))), ORD_P, f), O = lista(d.ordine), I = lista(d.inchise).slice().sort((a, b) => (b.inchis || 0) - (a.inchis || 0));
  const salt = [['s-poz', numar(P.length, 'o poziție', 'poziții')], ['s-ord', numar(O.length, 'un ordin', 'ordine')], ['s-inc', numar(I.length, 'o tranzacție închisă', 'tranzacții închise')], ['s-cost', 'costuri']];
  let h = '<div class="capat"><h1>Portofoliu</h1><p class="salt">' + salt.map(([k, n]) => '<button type="button" data-act="salt" data-v="' + k + '">' + n + '</button>').join('') + '</p></div>' + fasie(d) + '<div class="r-port"><section id="s-poz" class="s-poz"><div class="cap-tab"><h2>Poziții deschise</h2>';
  if (P.length) h += '<div class="comut" role="group" aria-label="Sensul">' + buton('p-sens', '', 'Toate ' + P.length, !f.sens) + buton('p-sens', 'LONG', 'LONG ' + nL, f.sens === 'LONG') + buton('p-sens', 'SHORT', 'SHORT ' + nH, f.sens === 'SHORT') + '</div>' + alege('p-sursa', f.sursa, '', [['', 'Toate sursele'], ...ids.map(i => [i, numeSursa(d, i)])]) + alege('p-ord', f.ord, 'Ordinea', Object.entries(ORD_P).map(([k, v]) => [k, v[0]])).replace('class="alege"', 'class="alege numai-mic"');
  h += '</div>' + (V.length ? '<table class="tab t-poz"><caption class="ascuns">Pozițiile deschise</caption><thead><tr>' + cap('p-ord', f, ORD_P, 'nume') + cap('p-ord', f, ORD_P, 'sens') + cap('p-ord', f, ORD_P, 'valoare', 'n') + '<th scope="col" class="n">Preț acum</th>' + cap('p-ord', f, ORD_P, 'castig', 'n') + cap('p-ord', f, ORD_P, 'vechime', 'n') + '<th scope="col">De ce</th></tr></thead><tbody>' + V.map(p => randPozitie(d, p)).join('') + '</tbody></table>'
    : '<p class="liber">' + (P.length ? 'Nicio poziție nu se potrivește filtrului.' : d.stare === 'incalzire' ? 'Primele poziții apar după prima decizie' + (d.urmatoarea && nr(d.urmatoarea.la) ? ', ' + cand(d.urmatoarea.la) : '') + '.' : 'Contul nu ține nicio poziție.') + '</p>') + '</section>';
  h += '<section id="s-ord" class="s-ord"><h2>Ordine care așteaptă</h2>' + (O.length ? '<ul class="randuri">' + O.map(o => '<li data-k="' + esc(o.piata + o.sens + o.de_la) + '"><div><span class="r-nume"><b>' + esc(o.piata) + '</b></span><span class="r-sens">' + sensPoz(o.sens) + '</span><span class="n">' + usd(o.valoare_usd, 0) + '</span><span class="r-motiv">' + (o.fel && o.fel !== 'asteapta' ? esc(Maj(String(o.fel).replace(/_/g, ' '))) : 'Așteaptă prețul') + ' ' + pret(o.pret) + ', de ' + deLa(o.de_la) + '</span></div></li>').join('') + '</ul>' : '<p class="liber">Niciun ordin nu așteaptă.</p>') + '</section>';
  h += costuri(d) + '<section id="s-inc" class="s-inc"><h2>Tranzacții închise</h2>' + (I.length ? '<ul class="randuri">' + I.slice(0, 60).map(x => '<li data-k="' + esc(x.piata + x.sens + x.inchis) + '"><div><span class="r-nume"><b>' + esc(x.piata) + '</b></span><span class="r-sens">' + sensPoz(x.sens) + '</span>' + rez(x.castig_usd) + '<span class="r-motiv">Închisă ' + cand(x.inchis) + (nr(x.deschis) && nr(x.inchis) ? ', ținută ' + durata(x.inchis - x.deschis, true) : '') + '. ' + motiv(x.motiv) + ' <span class="r-cost">Cost' + MIC + usd(x.cost_usd) + ', finanțare' + MIC + semnat(x.finantare_usd, 2, MIC + 'USD') + '.</span></span></div></li>').join('') + '</ul>' + (I.length > 60 ? '<p class="liber">Cele mai noi 60 din ' + I.length + '.</p>' : '') : '<p class="liber">Nicio tranzacție închisă încă.</p>') + '</section></div>';
  return h;
}
function costuri(d) {
  const e = d.executie || {}, tot = nr(e.comisioane_usd) && nr(e.spread_usd) ? e.comisioane_usd + e.spread_usd : null, r = (n, v, s, cl = '') => '<div' + (cl ? ' class="' + cl + '"' : '') + '><dt>' + n + (s ? '<small>' + s + '</small>' : '') + '</dt><dd>' + v + '</dd></div>';
  return '<section id="s-cost" class="s-cost"><h2>Costuri</h2><dl class="cont-cost">' + r('Comisioane', usd(e.comisioane_usd)) + r('Diferența dintre cumpărare și vânzare', usd(e.spread_usd)) + r('Plătit în total', usd(tot), '', 'total') +
    r('Economisit prin așteptare', usd(e.economisit_usd), nr(e.asteptare_pct) ? cifre(e.asteptare_pct, 0) + '% din ' + (nr(e.tranzactii) ? numar(e.tranzactii, 'o tranzacție', 'tranzacții') : 'tranzacții') + ' au așteptat un preț mai bun' : '') +
    r('Finanțare', rez(e.finantare_usd), 'minus = plătită, plus = încasată') + r('Cost mediu pe tranzacție', cifre(nr(e.cost_mediu_pb) ? e.cost_mediu_pb / 100 : null, 3, '%'), 'din suma mutată') + '</dl></section>';
}

// ---- Piețe -------------------------------------------------------------------------------------------------------------------------------
const ORD_M = { nume: ['Piața', p => String(p.piata), 1], sens: ['Părerea AI', p => sensul(p.sens) || null, 1], putere: ['Putere', p => p.putere], zi: ['Azi', p => p.zi_pct] };
const cuGrafic = p => !S.perechi || S.perechi.has(p.piata);
function filtrate(d) {
  const f = S.pt, q = scoate(f.q).trim();
  return ordoneaza(lista(d.piete).filter(p => (!q || scoate(p.piata + ' ' + (p.nume || '')).includes(q)) && (!f.clasa || p.clasa === f.clasa) && (!f.ce || (f.ce === 'cont' ? p.in_cont : f.ce === 'fara' ? !sensul(p.sens) : sensul(p.sens) === f.ce))), ORD_M, f);
}
const putere = p => nr(p.putere) && sensul(p.sens) ? '<span class="put" title="Cât de puternic e semnalul, de la 0 la 100"><i class="' + sensul(p.sens).toLowerCase() + '" style="width:' + Math.round(100 * Math.min(1, Math.abs(p.putere))) + '%"></i></span>' + Math.round(100 * Math.abs(p.putere)) : '<span class="gol">—</span>';
function piete(d) {
  const T0 = lista(d.piete), f = S.pt, nu = d.stare === 'nepornit' || !T0.length, n = s => T0.filter(p => sensul(p.sens) === s).length, L = n('LONG'), H = n('SHORT'), cl = [...new Set(T0.map(p => p.clasa).filter(Boolean))].sort();
  if (nu) return '<div class="capat"><h1>Piețe</h1><p>' + (d.stare === 'nepornit' ? 'Contul AI pornește după ce sursele trec verificarea. Atunci apare aici părerea lui despre fiecare piață. Graficele merg de pe acum.' : 'Lista piețelor apare după primul calcul al contului. Graficele merg de pe acum.') + '</p></div><div class="r-piete singur"><section class="fisa" data-k="fisa">' + graficul() + '</section></div>';
  const V = filtrate(d), x = T0.find(p => p.piata === S.piata) || null;
  const rand = p => '<tr data-k="' + esc(p.piata) + '"' + (x === p || !S.piata && p.piata === S.implicita ? ' class="ales"' : '') + '><td class="c-nume"><a href="#piete/' + encodeURIComponent(p.piata) + '"' + (x === p ? ' aria-current="true"' : '') + '><b>' + esc(p.piata) + '</b></a>' + (p.in_cont ? ' <span class="et">în cont</span>' : '') + (altNume(p) ? '<small>' + esc(p.nume) + '</small>' : '') + '</td><td class="c-sens">' + sens(p.sens) + '</td><td class="c-put n">' + putere(p) + '</td><td class="c-pret n">' + pret(p.pret) + '</td><td class="c-zi n">' + semnat(p.zi_pct, 1, '%') + '</td><td class="c-motiv">' + (p.motiv ? esc(p.motiv) : '<span class="gol">—</span>') + '</td></tr>';
  return '<div class="capat"><h1>Piețe</h1><p>AI-ul urmărește ' + numar(T0.length, 'o piață', 'piețe') + (L + H ? ': ' + L + ' LONG, ' + H + ' SHORT și ' + (T0.length - L - H) + ' fără părere.' : '. Părerea despre fiecare apare după primul calcul.') + '</p></div><div class="r-piete' + (x ? ' cu-ales' : '') + '"><section class="m-lista"><div class="cap-tab"><label class="cauta">' + icon('cauta') + '<input type="search" id="q" data-act="m-q" value="' + esc(f.q) + '" placeholder="Caută piața" aria-label="Caută o piață" autocomplete="off"></label><div class="comut" role="group" aria-label="Părerea AI-ului">' +
    [['', 'Toate'], ['LONG', 'LONG'], ['SHORT', 'SHORT'], ['fara', 'Fără părere'], ['cont', 'În cont']].map(([k, t]) => buton('m-ce', k, t, f.ce === k)).join('') + '</div>' + (cl.length > 1 ? alege('m-clasa', f.clasa, '', [['', 'Toate felurile'], ...cl.map(c => [c, Maj(c)])]) : '') + alege('m-ord', f.ord, 'Ordinea', Object.entries(ORD_M).map(([k, v]) => [k, v[0]])).replace('class="alege"', 'class="alege numai-mic"') + '</div>' +
    (V.length ? '<table class="tab t-piete"><caption class="ascuns">Părerea AI-ului despre fiecare piață</caption><thead><tr>' + cap('m-ord', f, ORD_M, 'nume') + cap('m-ord', f, ORD_M, 'sens') + cap('m-ord', f, ORD_M, 'putere', 'n') + '<th scope="col" class="n">Preț</th>' + cap('m-ord', f, ORD_M, 'zi', 'n') + '<th scope="col">De ce</th></tr></thead><tbody>' + V.map(rand).join('') + '</tbody></table>' : '<p class="liber">Nicio piață nu se potrivește. Șterge căutarea sau alege „Toate”.</p>') + '</section>' +
    '<section class="fisa cu-lista" data-k="fisa" tabindex="-1" aria-label="Piața aleasă">' + fisa(d) + '</section></div>';
}
function fisa(d) {
  const T0 = lista(d.piete), p = T0.find(x => x.piata === (S.piata || S.implicita)), z = p && lista(d.pozitii).find(x => x.piata === p.piata);
  if (!p) return S.piata ? '<a class="inapoi" href="#piete">Toate piețele</a><p class="liber">Contul AI nu urmărește piața „' + esc(S.piata) + '”.</p>' : graficul();
  return '<a class="inapoi" href="#piete">Toate piețele</a><h2 class="fisa-nume">' + numePiata(p) + '</h2><p class="fisa-pret"><b>' + pret(p.pret) + '</b> USD <span>' + semnat(p.zi_pct, 1, '%') + ' azi</span></p><p class="fisa-parere">' + sens(p.sens) + (nr(p.putere) && sensul(p.sens) ? ' <span>putere ' + Math.round(100 * Math.abs(p.putere)) + ' din 100</span>' : '') + '</p><p>' + (p.motiv ? esc(Maj(String(p.motiv))) + (/[.!?]$/.test(p.motiv) ? '' : '.') : 'Motivul nu a fost scris.') + '</p>' +
    (z ? '<p class="fisa-cont">În cont: ' + sensPoz(z.sens) + ' ' + usd(z.valoare_usd, 0) + ', de ' + deLa(z.de_la) + ', intrare la ' + pret(z.pret_intrare) + ', acum ' + rez(z.castig_usd) + '.' + (z.motiv && z.motiv !== p.motiv ? ' ' + esc(z.motiv) : '') + '</p>' : '<p class="fisa-cont">Contul nu ține această piață acum.</p>') + graficul();
}
const graficul = () => '<div id="vizCorp" class="grafic" data-fix></div><p class="g-nota">Pe grafic, albastru înseamnă că prețul a urcat, violet că a scăzut.</p>';
async function citestePerechi() {
  if (S.perechi || S.perechiLucru || Date.now() - S.perechiLa < 45000) return; S.perechiLucru = 1; S.perechiLa = Date.now();
  try { const r = await fetch('/api/decizii/grafic?interval=1d&pereche=', { headers: { 'X-Panou': 'monitor' } }), d = await r.json(); if (!r.ok || !Array.isArray(d.piete)) throw Error(d.eroare || 'cod ' + r.status); S.perechi = new Map(d.piete.map(p => [p.moneda, p.pereche])); S.perechiEr = ''; }
  catch (e) { S.perechiEr = 'Graficele nu se pot citi acum (' + e.message + '). Reîncerc singur.'; }
  S.perechiLucru = 0; deseneaza();
}
/* Graficul cu figuri (static/grafic.js) și rețeaua vie (static/viu.js) sunt componentele existente. Ele citesc numele de mai jos, la fel ca în pagina din
   Arhivă; graficului i se dă piața pe drumul pe care îl știe: ca și cum ar fi aleasă în lista lui. */
Object.defineProperties(window, { page: { get: () => $('vizCorp')?.clientWidth ? 'vizual' : '' }, tab: { get: () => S.ecran !== 'creier' ? 'grafic' : S.vede ? 'viu' : '' }, paused: { get: () => false } });
window.esc = esc; window.show = (id, html) => { const e = $(id); if (e && e.innerHTML !== html) e.innerHTML = html; };
window.when = t => nr(t) ? cand(t < 1e11 ? 1000 * t : t) : '—';
const LUAT = {};
window.get = async (cale, ms = 20000) => {       // cel mult o cerere la 19 s pentru aceeași adresă, oricât ar umbla omul între ecrane
  const v = LUAT[cale]; if (v && Date.now() - v.t < 19000) return v.d;
  const c = new AbortController(), id = setTimeout(() => c.abort(), ms);
  try {
    const r = await fetch('/api/' + cale, { cache: 'no-store', headers: { 'X-Panou': 'monitor' }, signal: c.signal }); if (!r.ok) throw Error('cod ' + r.status); const d = await r.json();
    if (!d || typeof d !== 'object') throw Error('răspuns gol'); if (d.se_calculeaza) return d;
    LUAT[cale] = { t: Date.now(), d }; setTimeout(deseneaza); return d;
  } finally { clearTimeout(id); }
};
const luat = cale => (LUAT[cale] || {}).d || null;
function grafic(d) {
  if (S.ecran === 'creier') return reteaVie(); const c = $('vizCorp'), lat = c && c.clientWidth; if (!lat) return; citestePerechi();       // ascuns pe ecran îngust: nu se citește degeaba
  const spune = t => { S.grafPer = ''; if (c.__t !== t || c.querySelector('svg')) { c.innerHTML = '<p class="liber" role="status">' + esc(t) + '</p>'; c.__t = t; } };
  if (!window.vizGrafic) return spune('Graficul nu s-a încărcat. Reîncarcă pagina.'); if (!S.perechi) return spune(S.perechiEr || 'Se citește graficul…');
  const sim = S.piata || S.implicita, per = sim ? S.perechi.get(sim) : [...S.perechi.values()][0];
  if (!per) return spune('Pentru ' + sim + ' nu există încă grafic. Avem grafice pentru primele ' + S.perechi.size + ' de monede după volum.');
  if (c.querySelector('.gf') && (!sim || S.grafPer === per)) { if (c.__lat !== lat) { c.__lat = lat; window.vizGrafic(); } return; }
  S.grafPer = per; c.__t = ''; c.__lat = lat;
  const i = document.createElement('input'); i.type = 'hidden'; i.id = 'gfPiata'; i.value = per; c.replaceChildren(i); i.dispatchEvent(new Event('change', { bubbles: true }));
}

// ---- Creier ------------------------------------------------------------------------------------------------------------------------------
window.VIU_STIL = { text: 14, pozitii: 'Exercițiu', culori: { fundal: '#071736', alb: '#dfe9fa', verde: '#2f9fe6', albastru: '#2f9fe6', rosu: '#7e62e6', roz: '#7e62e6', mov: '#5c79b3', gri: '#4f6490', inel: '#5c79b3' }, get etichete() { return ($('viuCanvas')?.clientWidth || 999) >= 700; } };
let ochi = null;
function reteaVie() {            // pornește o singură dată pe ecran; cât desenul nu se vede (derulat mai jos), animația și citirea stau
  const c = $('vizCorp'); if (!c || c.__viu) return; c.__viu = 1; if (ochi) ochi.disconnect();
  if (!window.vizViu) { c.innerHTML = '<p class="muted">Desenul nu s-a încărcat. Reîncarcă pagina.</p>'; return; }
  ochi = new IntersectionObserver(L => { const v = L[L.length - 1].isIntersecting, nou = v && !S.vede; S.vede = v; if (nou) window.vizViu(); }, { rootMargin: '60px' });
  S.vede = true; ochi.observe(c); window.vizViu();
}
function retea() {
  const V = luat('monitor/viu') || {}, v = V.voci || {}, T0 = (V.pozitii || {}).total || {}, re = lista(V.retele).filter(r => !r.eroare), um = lista(v.umbra).filter(u => !u.eroare), a = v.ansamblu || {}, nV = lista(v.lista).length, sb = Array.isArray(v.simboluri) ? v.simboluri.length : 0, pb = lista(V.probleme), rele = pb.filter(x => x.grav === 'rosu').length;
  const tr = [['Piețele', sb ? numar(sb, 'o piață', 'piețe') + ', cu prețurile de ' + when(v.ts) + '.' : 'Prețurile tuturor piețelor urmărite.'],
    ['Ce se măsoară', (lista(V.familii).length ? Maj(lista(V.familii).map(f => String(f.nume).toLowerCase()).join(', ')) : 'Mișcarea prețului, volatilitatea, volumul, ora') + '.'],
    ['Rețelele neuronale', re.length ? re.map(r => numar(r.neuroni, 'un neuron', 'neuroni') + ' pentru ' + String(r.orizont || '—').replace(' min', ' de minute').replace(' h', ' ore')).join(', ') + '. ' + (um.length && um.every(u => !u.intra_in_decizie) ? 'Sunt în probă: nu intră în decizie.' : '') : 'Învață din prețuri și cresc neuron cu neuron.'],
    ['Vocile', (nV ? Maj(numar(nV, 'o voce', 'voci')) + ', f' : 'F') + 'iecare cu felul ei de a citi piața.'],
    ['Decizia', nr(a.sus) && nr(a.jos) ? 'Vocile adunate: ' + numar(a.sus, 'o piață', 'piețe') + ' în sus, ' + a.jos + ' în jos.' : 'Vocile adunate într-o singură părere pe fiecare piață.'],
    ['Exercițiul', (nr(T0.long) && nr(T0.short) ? T0.long + ' LONG și ' + T0.short + ' SHORT, cu bani virtuali. ' : '') + 'E contul de probă al motorului, separat de Contul AI.']];
  return '<section class="retea" id="s-retea"><div class="retea-cap"><h2>Rețeaua vie</h2><p class="legenda"><span><i class="p-sus"></i>în sus, LONG</span><span><i class="p-jos"></i>în jos, SHORT</span><span><i class="p-gol"></i>fără efect</span></p><p class="retea-ce">Drumul informației prin motorul de analiză, acum. Fiecare punct e ceva real: o piață, un neuron sau o poziție.</p></div>' +
    '<div id="vizCorp" class="retea-desen" data-fix></div><ol class="trepte">' + tr.map(([n, t]) => '<li><b>' + n + '</b><span>' + esc(t) + '</span></li>').join('') + '</ol></section>' +
    (pb.length ? '<details class="slabe" data-k="slabe"><summary>Slăbiciuni văzute acum în rețea: ' + pb.length + (rele ? ', ' + (rele === 1 ? 'una importantă' : rele + ' importante') : '') + '</summary><ol>' + pb.map(x => '<li><b>' + esc(x.unde) + (x.grav === 'rosu' ? ' <span class="et">important</span>' : '') + '</b><span>' + esc(x.text) + '</span></li>').join('') + '</ol><p><button type="button" class="simplu" data-act="copiaza">Copiază lista</button> <span class="sters" role="status">' + esc(S.copiat || '') + '</span></p></details>' : '');
}
const NIVEL = t => !nr(t) ? ['', 'fără cifre încă'] : t >= 3 ? ['Dovadă puternică', 'peste pragul 3'] : t >= 2 ? ['Dovadă promițătoare', 'peste 2, sub 3'] : ['Dovadă slabă', 'sub pragul 2'];
const ST_S = { in_cont: ['în cont', 'da'], in_exercitiu: ['în exercițiu', 'ex'], oprita: ['oprită', 'nu'] };
function sursa(s, max) {
  const v = s.dovada || {}, n = NIVEL(v.t), st = ST_S[s.stare] || [String(s.stare ?? '—').replace(/_/g, ' '), 'nu'], ver = laData(s.verdict_la);
  const b = (e, x) => '<div><dt>' + e + '</dt><dd class="b2" aria-hidden="true">' + (nr(x) && s.stare !== 'oprita' ? '<i class="' + ton(x, 1) + '" style="width:' + (100 * Math.min(1, Math.abs(x) / max)).toFixed(1) + '%"></i>' : '') + '</dd><dd class="n">' + rez(x, '%', 1) + '</dd></div>';
  return '<article data-k="' + esc(s.id) + '" class="sursa"><div class="s-ce"><h3>' + esc(s.nume || Maj(String(s.id ?? '—').replace(/_/g, ' '))) + ' <span class="et ' + st[1] + '">' + esc(st[0]) + '</span></h3><p>' + (s.ce_face ? esc(s.ce_face) : 'Descrierea nu a fost scrisă.') + '</p>' + (s.castiga_cand ? '<p class="cand">Câștigă când ' + esc(String(s.castiga_cand).replace(/\.$/, '')) + '.</p>' : '') + '</div>' +
    '<div class="s-dov"><h4>Pe trecut, după costuri</h4><dl class="dov">' + b('Pe an, în anii de învățare', v.net_an_pct) + b('Pe an, în anii ținuți închiși', v.inchis_net_an_pct) + b('Cea mai mare scădere', scadere(v)) + '</dl></div>' +
    '<div class="s-sig"><h4>' + (n[0] || 'Puterea dovezii') + '</h4><div class="tscala" aria-hidden="true"><b style="left:50%"></b><b style="left:75%"></b>' + (nr(v.t) ? '<i style="left:' + (100 * Math.max(0, Math.min(1, v.t / 4))).toFixed(1) + '%"></i>' : '') + '</div><p>' + Maj((nr(v.t) ? 'scor ' + cifre(v.t, 1) + ', ' : '') + n[1]) + '.' + (nr(v.sharpe) ? ' Câștig pe unitatea de risc: ' + cifre(v.sharpe, 1) + '.' : '') + '</p></div>' +
    '<div class="s-acum"><h4>' + (s.stare === 'in_cont' ? 'În cont, până acum' : s.stare === 'in_exercitiu' ? 'În exercițiu, până acum' : 'Rezultat') + '</h4><p class="s-bani">' + rez(s.castig_usd) + '</p><p>' + (s.stare === 'in_cont' ? 'Ponderea în cont: ' + cifre(s.pondere_pct, 0, '%') + '.' : s.stare === 'in_exercitiu' ? 'Se măsoară separat, fără bani din cont.' : 'Nu mai primește bani.') + ' ' + (s.verdict != null ? 'Verdict: <b>' + esc(rezultat(s.verdict)) + '</b>.' : ver ? 'Verdict pe ' + ziMare(ver) + '.' : 'Data verdictului nu e fixată.') + '</p></div></article>';
}
async function copiaza() {
  const V = luat('monitor/viu') || {}, spune = t => { S.copiat = t; deseneaza(); };
  try { await navigator.clipboard.writeText('Electric Wall TAI, rețeaua vie, ' + when(V.calculat_la) + '\n' + lista(V.probleme).map((x, i) => (i + 1) + '. ' + (x.grav === 'rosu' ? '[important] ' : '') + x.unde + ': ' + x.text).join('\n')); spune('Copiat.'); }
  catch { spune('Nu s-a putut copia. Selectează lista cu mouse-ul.'); }
  setTimeout(spune, 4000, '');
}
function creier(d) {
  const cap0 = b => '<div class="capat"><h1>Creier</h1><p class="salt">' + b.map(([k, n]) => '<button type="button" data-act="salt" data-v="' + k + '">' + n + '</button>').join('') + '</p></div>' + retea();
  if (d.stare === 'nepornit') return cap0([['s-surse', 'Surse de profit']]) + gol('Surse de profit', 'Sunt la verificare. Cele care trec apar aici, fiecare cu ce face, când câștigă, dovada pe trecut și data verdictului.', '<li><a href="/arhiva#vizual/trend">Trend săptămânal</a><span>rezultatul pe fiecare an, în Arhivă</span></li><li><a href="/arhiva#vizual/decizii">Decizii și dovezi</a><span>verificările făcute până acum, în Arhivă</span></li>', 'Cum trece o sursă verificarea',
    '<ol class="pasi scurt"><li><b>Regula se scrie întâi</b><span>înainte de orice rezultat, cu toate variantele numărate.</span></li><li><b>Se alege pe anii până în 2024</b><span>cu tot cu monedele dispărute între timp.</span></li><li><b>Se scad costurile reale</b><span>și trebuie să rămână pe plus chiar dacă ele cresc cu jumătate.</span></li><li><b>Anii 2025 și 2026 se deschid o singură dată</b><span>după ce alegerea e scrisă; apoi nu se mai schimbă nimic.</span></li><li><b>Urmează exercițiul cu bani virtuali</b><span>și un verdict la o dată fixată dinainte.</span></li></ol>', 's-surse');
  const R = { in_cont: 0, in_exercitiu: 1, oprita: 2 }, L = lista(d.surse).slice().sort((a, b) => (R[a.stare] ?? 3) - (R[b.stare] ?? 3) || (b.pondere_pct || 0) - (a.pondere_pct || 0)), n = k => L.filter(s => s.stare === k).length;
  const max = Math.max(10, ...L.filter(s => s.stare !== 'oprita').flatMap(s => { const v = s.dovada || {}; return [v.net_an_pct, v.inchis_net_an_pct, v.scadere_max_pct].filter(nr).map(Math.abs); }));
  const t = [[n('in_cont'), 'în cont'], [n('in_exercitiu'), 'în exercițiu'], [n('oprita'), n('oprita') === 1 ? 'oprită' : 'oprite']].filter(x => x[0]).map(x => x.join(' ')).join(', ');
  return cap0([['s-surse', 'Surse de profit'], ['s-inv', 'Ce a învățat']]) + '<section id="s-surse"><div class="capat"><h2>Surse de profit</h2><p>' + (L.length ? Maj(numar(L.length, 'o sursă', 'surse')) + ': ' + t + '. Anii ținuți închiși sunt cei pe care regula nu i-a văzut când a fost aleasă. Trecutul nu garantează viitorul, de aceea fiecare sursă are o dată de verdict.' : 'Sursele de profit nu au fost scrise încă.') + '</p></div>' + (L.length ? '<div class="surse">' + L.map(s => sursa(s, max)).join('') + '</div>' : '') + '</section>' + invatarea(d);
}
function invatarea(d) {
  const x = d.invatare || {}, J = lista(x.jurnal).slice().sort((a, b) => (b.la || 0) - (a.la || 0));
  return '<div class="registru r-inv" id="s-inv"><section><h2>Învățarea de noapte</h2><p>' + (x.mesaj ? esc(x.mesaj) : 'Încă nu a avut loc nicio noapte de învățare.') + (nr(x.ultima) ? ' <span class="sters">Ultima: ' + cand(x.ultima) + '.</span>' : '') + '</p><dl class="duel"><div><dt>Campionul, cel care decide</dt><dd>' + esc(x.campion) + '</dd></div><div><dt>Candidatul de azi-noapte</dt><dd>' + esc(x.candidat) + '</dd></div></dl><p class="sters">Candidatul ia locul campionului numai dacă îl bate pe date pe care nu le-a văzut.</p></section>' +
    '<section><h2>Jurnal</h2>' + (J.length ? '<ol class="jurnal">' + J.slice(0, 12).map(j => '<li data-k="' + esc(j.la) + '"><time>' + cand(j.la) + '</time><span>' + esc(j.text) + '</span></li>').join('') + '</ol>' : '<p class="liber">Jurnalul se scrie după prima noapte.</p>') + '</section></div>';
}

// ---- Companie ----------------------------------------------------------------------------------------------------------------------------
const ROLURI = [['Directorul de investiții (CIO)', 'alege din propunerile birourilor și împarte banii'], ['Directorul de risc (CRO)', 'poate opri orice intrare; își calculează singur limitele'], ['Directorul financiar (CFO)', 'măsoară rezultatul după costuri, față de o alegere la întâmplare'], ['Directorul de operațiuni (COO)', 'pornește fiecare ciclu o singură dată, la timp'],
  ['20 de birouri', 'câte unul pe grup de piețe: monede, acțiuni, metale, energie, indici'], ['200 de analiști', 'zece roluri în fiecare birou: trend, revenire, volatilitate, lichiditate, finanțare, știri, valoare relativă, starea pieței, LONG și SHORT']];
const ARHIVA = [['monitor', 'Ansamblul vechi', 'prima pagină de până acum'], ['vizual/trend', 'Trend săptămânal', 'portofoliul virtual și anii de probă'], ['vizual/model', 'Model antrenat', 'modelul zilnic față de martor'], ['vizual/decizii', 'Decizii și dovezi', 'fiecare decizie, cu argumentele ei'], ['companie/birouri', 'Birouri și analiști', 'cine a propus, cine a refuzat'], ['modele', 'Modele AI', 'ce învață fiecare voce'], ['vizual/viu', 'Rețeaua vie', 'cum circulă informația'], ['portofoliu', 'Portofoliul vechi', 'contul de simulare și închiderile lui'], ['jurnal', 'Jurnal', 'mesajele motorului'], ['panou/economie', 'Panoul complet', 'toate secțiunile paginii clasice']];
function companie(d) {
  const P = lista(d.pozitii), c = d.cont || {}, e = d.executie || {}, x = d.invatare || {}, u = praguri(d).find(p => p.rezultat == null), a = surseIn(d, 'in_cont').length, b = surseIn(d, 'in_exercitiu').length, pornit = d.stare !== 'nepornit';
  const pasi = [['Sursele', 'caută fiecare alt fel de câștig și propun piețe.', a || b ? a + ' în cont, ' + b + ' în exercițiu' : ''], ['Managerul contului', 'adună propunerile și împarte banii după risc.', P.length ? numar(P.length, 'o poziție', 'poziții') + ', levier ' + cifre(c.levier, 2, '×') : ''], ['Execuția', 'așteaptă un preț bun, ca să plătească mai puțin.', nr(e.asteptare_pct) ? cifre(e.asteptare_pct, 0) + '% din tranzacții au așteptat' : ''],
    ['Judecătorul', 'verifică rezultatul la date fixate dinainte.', u ? 'următoarea: ' + ziMare(u.t) : ''], ['Învățarea', 'antrenează în fiecare noapte un candidat nou.', x.campion ? 'campion: ' + x.campion : '']];
  return '<div class="capat"><h1>Companie</h1><p>Cine lucrează la Contul AI și unde găsești tot ce a fost înainte.</p></div><section class="pasi-sect"><h2>Drumul unei decizii prin Contul AI</h2>' + (pornit ? '' : '<p class="liber">Contul AI pornește după ce sursele trec verificarea. Atunci decizia va trece prin cinci mâini:</p>') + '<ol class="pasi">' + pasi.map(([n, t, v]) => '<li><b>' + n + '</b><span>' + t + '</span>' + (v ? '<em>' + esc(v) + '</em>' : '') + '</li>').join('') + '</ol></section>' +
    '<div class="registru r-comp"><section><h2>Compania de analiști</h2><p>Lucrează în continuare lângă Contul AI, cu bani virtuali. Paginile ei sunt în Arhivă.</p><dl class="roluri">' + ROLURI.map(([n, t]) => '<div><dt>' + n + '</dt><dd>' + t + '</dd></div>').join('') + '</dl></section><section><h2>Arhiva</h2><p>Toate paginile vechi sunt acolo, neschimbate.</p><p><a class="buton" href="/arhiva">' + icon('arhiva') + 'Deschide Arhiva</a></p><ul class="legaturi">' + ARHIVA.map(([h, n, t]) => '<li><a href="/arhiva#' + h + '">' + n + '</a><span>' + t + '</span></li>').join('') + '</ul></section></div>';
}

// ---- cadrul: meniu, stare, anunțuri, ceas ------------------------------------------------------------------------------------------------
const gol = (titlu, text, leg, h, extra, id) => '<div class="capat"' + (id ? ' id="' + id + '"><h2>' + titlu + '</h2>' : '><h1>' + titlu + '</h1>') + '<p>' + text + '</p></div><div class="gol-doua sus"><section><h2>' + h + '</h2>' + extra + '</section><section><h2>Până atunci</h2><ul class="legaturi">' + leg + '</ul></section></div>';
const FA = { acasa, portofoliu, piete, creier, companie };
function meniu() { pune($('meniu'), ECRANE.map(([k, n]) => '<a href="#' + k + '"' + (S.ecran === k ? ' aria-current="page"' : '') + '>' + icon(k) + '<span>' + n + '</span></a>').join('')); }
function stareJos() {
  const d = S.d, st = d && STARI[d.stare] || ['—', 'gri'], t = d && nr(d.la) ? d.la : S.primit;
  pune($('stare'), S.er ? '<b class="atent"><i></i>Fără legătură</b>' + (t ? '<span>date de la ' + ora(t) + '</span>' : '') : d ? '<b class="' + st[1] + '"><i></i>' + esc(st[0]) + '</b>' + (nr(d.la) ? '<span>date de la ' + ora(d.la) + '</span>' : '') : '<b class="gri"><i></i>Se citește</b>');
}
function anunt() {
  const d = S.d, t = d && nr(d.la) ? d.la : S.primit; let x = '';
  if (S.er && d) x = '<b>Motorul nu răspunde.</b> Cifrele sunt cele de la ' + ora(t) + '<span data-varsta="' + t + '">' + varsta(t) + '</span>. Reîncerc singur la 15 secunde.';
  else if (d && lucreaza(d) && nr(d.la) && Date.now() - d.la > VECHI) x = '<b>Contul nu a mai scris date de ' + durata(Date.now() - d.la, true) + '.</b> Cifrele sunt cele de ' + cand(d.la) + ', nu cele de acum.';
  else if (d && d.stare === 'oprit') x = '<b>Contul este oprit.</b> ' + esc(d.mesaj || 'Motivul nu a fost scris.');
  else if (d && d.stare === 'pauza') x = '<b>Contul e în pauză.</b> ' + esc(d.mesaj || 'Pierderea zilei a atins limita.');
  pune($('anunt'), x ? '<p class="anunt">' + icon('atentie') + '<span>' + x + '</span></p>' : '');
}
function implicita(d) {          // piața arătată la deschidere: cea mai mare poziție care are grafic, altfel cel mai puternic semnal
  if (S.implicita && lista(d.piete).some(p => p.piata === S.implicita) && (!S.perechi || S.perechi.has(S.implicita))) return S.implicita;
  const P = lista(d.pozitii).slice().sort((a, b) => marime(b) - marime(a)), M = lista(d.piete), are = x => M.some(p => p.piata === x.piata) && cuGrafic(x);
  return ((P.find(are) || M.filter(are).sort((a, b) => (b.putere || 0) - (a.putere || 0))[0] || M[0] || {}).piata) || '';
}
function deseneaza() {
  const d = S.d, e = $('ecran'); meniu(); stareJos(); anunt();
  if (!d) { pune(e, S.er ? '<div class="capat"><h1>Motorul nu răspunde încă</h1><p>' + esc(S.er) + ' Reîncerc singur la 15 secunde. Dacă nu se schimbă nimic în două minute, pornește din nou aplicația cu Porneste.bat.</p></div>' : '<p class="citeste">Se citește contul…</p>'); return; }
  S.implicita = implicita(d);
  try { pune(e, '<div data-k="' + S.ecran + '" class="ecran e-' + S.ecran + '">' + FA[S.ecran](d) + '</div>'); }
  catch (x) { console.error(x); pune(e, '<div class="capat"><h1>Ecranul nu s-a putut desena</h1><p>Datele contului au un câmp neașteptat (' + esc(x.message) + '). Celelalte ecrane merg.</p></div>'); }
  e.querySelectorAll('select[data-val]').forEach(s => { if (s.value !== s.dataset.val && document.activeElement !== s) s.value = s.dataset.val; });
  if (S.ecran === 'acasa') curba(); grafic(d);
  const c = d.cont || {}, n = ECRANE.find(x => x[0] === S.ecran)[1]; document.title = (nr(c.azi_pct) && lucreaza(d) ? semnat(c.azi_pct, 2, '%') + ' azi | ' : '') + (S.ecran === 'acasa' ? 'Contul AI' : n) + ' | Electric Wall TAI';
}
let lucru = false, ratate = 0;
async function citeste() {
  if (lucru || document.hidden) return; lucru = true; const c = new AbortController(), id = setTimeout(() => c.abort(), 12000); let er = '';
  try {
    const r = await fetch('/api/cont-ai', { cache: 'no-store', headers: { 'X-Panou': 'monitor' }, signal: c.signal });
    if (!r.ok) er = r.status === 404 ? 'Motorul pornit este dintr-o versiune fără Contul AI.' : 'Citirea a dat codul ' + r.status + '.';
    else {
      const d = await r.json(); if (!d || typeof d !== 'object' || !d.stare) er = 'Răspunsul a venit gol.';
      else if (d.stare === 'nepornit' && S.d && S.d.stare !== 'nepornit' && !ratate) er = 'Fișierul contului lipsește.';      // se crede abia la a doua citire
      else { S.d = d; S.primit = Date.now(); }
    }
  } catch (e) { er = e.name === 'SyntaxError' ? 'Răspunsul nu se poate citi.' : 'Nu primesc niciun răspuns.'; }
  clearTimeout(id); lucru = false; ratate = er ? ratate + 1 : 0;
  if (ratate === 1) setTimeout(citeste, 3000); else S.er = er;      // o singură citire ratată nu e o pană: se mai încearcă o dată, apoi se spune
  deseneaza();
}
function mergi() {
  if (window.eAdresaVeche()) return location.replace('/arhiva' + location.hash);
  const [e, p] = location.hash.slice(1).split('/'), ec = ECRANE.some(x => x[0] === e) ? e : 'acasa', alt = ec !== S.ecran, inainte = S.piata; let q = '';
  try { q = ec === 'piete' && p ? decodeURIComponent(p) : ''; } catch { /* adresă stricată: lista întreagă */ }
  const y = scrollY; S.ecran = ec; S.piata = q; deseneaza();
  if (alt) { scrollTo(0, 0); return; }
  const r = $('ecran').querySelector('.r-piete'), ingust = r && getComputedStyle(r).getPropertyValue('--ingust').trim() === '1';
  if (ingust && q && !inainte) { S.derulat = y; scrollTo(0, 0); } else if (ingust && !q && inainte) scrollTo(0, S.derulat || 0);
}
const noapteaSistem = matchMedia('(prefers-color-scheme: dark)');
function tema(schimba) {         // fără alegere = tema sistemului; butonul spune ce urmează
  const r = document.documentElement, t = r.dataset.tema; let noapte = t ? t === 'noapte' : noapteaSistem.matches;
  if (schimba === true) { noapte = !noapte; if (noapte === noapteaSistem.matches) delete r.dataset.tema; else r.dataset.tema = noapte ? 'noapte' : 'zi'; tine('ai-tema', r.dataset.tema || ''); }
  $('tema').innerHTML = icon(noapte ? 'soare' : 'luna') + '<span>' + (noapte ? 'Temă luminoasă' : 'Temă întunecată') + '</span>'; $('tema').setAttribute('aria-label', noapte ? 'Treci pe tema luminoasă' : 'Treci pe tema întunecată');
}

document.addEventListener('click', e => {
  if (e.target.closest('.sari')) { e.preventDefault(); $('main').focus(); return; }
  const b = e.target.closest('button[data-act]');
  if (!b) { const r = e.target.closest('tr[data-k]'); if (r && !e.target.closest('a') && !String(getSelection())) r.querySelector('a')?.click(); return; }
  const v = b.dataset.v, a = b.dataset.act, ord = (f, O) => { if (f.ord === v) f.jos = !f.jos; else { f.ord = v; f.jos = !O[v][2]; } };
  if (a === 'per') { S.per = v; tine('ai-interval', v); } else if (a === 'p-sens') S.poz.sens = v; else if (a === 'p-ord') ord(S.poz, ORD_P); else if (a === 'm-ord') ord(S.pt, ORD_M); else if (a === 'm-ce') S.pt.ce = v;
  else if (a === 'salt') { const x = $(v); if (x) { x.scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: 'start' }); } return; }
  else if (a === 'copiaza') { copiaza(); return; }
  deseneaza();
});
document.addEventListener('click', e => { if (e.target.id === 'viuCanvas') e.stopPropagation(); }, true);      // în desen, un clic nu te scoate din pagină (în Arhivă deschide paginile vechi)
document.addEventListener('change', e => {
  const t = e.target; if (t.id === 'gfPiata' && t.tagName === 'SELECT') { S.grafPer = t.value; const m = [...(S.perechi || [])].find(x => x[1] === t.value); if (m && S.d && lista(S.d.piete).some(p => p.piata === m[0])) { S.piata = m[0]; history.replaceState(null, '', '#piete/' + encodeURIComponent(m[0])); deseneaza(); } return; }
  const a = t.dataset && t.dataset.act; if (t.tagName !== 'SELECT' || !a) return; const v = t.value;
  if (a === 'p-sursa') S.poz.sursa = v; else if (a === 'm-clasa') S.pt.clasa = v; else if (a === 'p-ord') { S.poz.ord = v; S.poz.jos = !ORD_P[v][2]; } else if (a === 'm-ord') { S.pt.ord = v; S.pt.jos = !ORD_M[v][2]; }
  deseneaza();
});
document.addEventListener('input', e => { if (e.target.id === 'q') { S.pt.q = e.target.value; deseneaza(); } });
for (const ev of ['pointermove', 'pointerdown']) document.addEventListener(ev, e => { const el = e.target.closest && e.target.closest('#curba'); if (!el) return ascunde(); if (!C) return; const r = el.getBoundingClientRect(); arata(Math.round((e.clientX - r.left) / (C.X(C.w.sf) || 1) * (C.w.t.length - 1))); });
document.documentElement.addEventListener('pointerleave', ascunde); document.addEventListener('focusout', e => { if (e.target.id === 'curba') ascunde(); });
document.addEventListener('keydown', e => { if (e.target.id !== 'curba' || !C) return; const n = C.w.t.length - 1, p = { ArrowLeft: -1, ArrowRight: 1, PageUp: -Math.round(n / 10), PageDown: Math.round(n / 10), Home: -n, End: n }[e.key]; if (p) { e.preventDefault(); arata(C.i + p); } else if (e.key === 'Escape') ascunde(); });
addEventListener('hashchange', mergi); document.addEventListener('visibilitychange', () => { if (!document.hidden) citeste(); });
noapteaSistem.addEventListener('change', () => tema());
setInterval(citeste, PAS);
setInterval(() => { if (document.hidden) return; const schimba = (e, t) => { if (e.textContent !== t) e.textContent = t; }; document.querySelectorAll('[data-pana]').forEach(e => schimba(e, panaLa(+e.dataset.pana))); document.querySelectorAll('[data-varsta]').forEach(e => schimba(e, varsta(+e.dataset.varsta))); }, 1000);
document.addEventListener('DOMContentLoaded', () => {
  $('tema').onclick = () => tema(true); tema(); let lat = ''; new ResizeObserver(() => { const w = innerWidth + 'x' + innerHeight; if (w !== lat) { lat = w; curba(); if (S.d) grafic(S.d); } }).observe(document.body); mergi(); citeste();
});
window.contAI = { S, deseneaza, cifre, semnat, numar, durata, cand, potriveste, puncte };   // pentru teste, din consolă
})();
