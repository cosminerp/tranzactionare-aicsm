/* Interfața Contului AI: șase ecrane, nicio bibliotecă. Citește stările scrise de procesele aplicației; o singură adresă primește comenzi, POST /api/dirijor.
   La fiecare citire se schimbă pe ecran numai ce diferă; pagina nu sare, iar selecția, derularea și textul scris rămân. Un câmp null se arată „—”, niciodată 0.
   Pe ecranele contului curajos și ale creierelor, bara e ce s-a măsurat, iar linia e ce s-a promis. */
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
  perechi: null, perechiEr: '', perechiLa: 0, grafPer: '', jurCe: '', jurDes: {},
  cont: citit('ai-cont') || 'curajos', toate: {}, post: {}, gresit: {}, vrea: {}, zi: '', cere: '', conect: 0, citit: +citit('ai-citit') || 0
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
const pret = v => nr(v) ? v.toLocaleString(RO, { maximumSignificantDigits: Math.abs(v) >= 1000 ? 7 : Math.abs(v) < .001 ? 3 : 5 }).replace('-', '−') : '—';
const numar = (n, unu, multe) => n === 1 ? unu : n === 0 ? unu.replace(/^o /, 'nicio ').replace(/^un /, 'niciun ') : (n < 1000 ? n : fmt(n, 0)) + (n % 100 >= 1 && n % 100 <= 19 ? ' ' : ' de ') + multe;
const Maj = s => s ? s[0].toUpperCase() + s.slice(1) : s;
const D = {};
const data = (t, k, o) => (D[k] ??= new Intl.DateTimeFormat(k === 'cheie' ? 'sv-SE' : RO, { timeZone: TZ, ...o })).format(t);
const cheie = t => data(t, 'cheie', { year: 'numeric', month: '2-digit', day: '2-digit' });
const ora = t => nr(t) ? data(t, 'ora', { hour: '2-digit', minute: '2-digit', hour12: false }) : '—';
const oraS = t => nr(t) ? data(t, 'oraS', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) : '—';
const ziMic = t => data(t, 'ziMic', { day: 'numeric', month: 'short' });
const ziAn = t => nr(t) ? data(t, 'ziAn', { day: 'numeric', month: 'short', year: 'numeric' }) : '—';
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
function pune(el, html) {
  if (el.__html === html) return; el.__html = html; T.innerHTML = html; const f = document.activeElement; potriveste(el, T.content);
  if (f && f !== document.activeElement && el.contains(f)) f.focus({ preventScroll: true });      // un nod mutat pierde tastatura: i se dă înapoi
}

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
  luna: 'M20 14.500A8.500 8.500 0 0 1 9.500 4 8.500 8.500 0 1 0 20 14.500', urca: 'M4 18 11 11l3 3 6-8m-5 0h5v5', coboara: 'M4 6l7 7 3-3 6 8m-5 0h5v-5', sta: 'M3 12h18m-4-4 4 4-4 4', reia: 'M20 12a8 8 0 1 1-2.400-5.700M20 3.500V8h-4.500', atentie: 'M12 4 2.500 20h19zM12 10v4.500m0 2.500v.1', cauta: 'M17 10.500a6.500 6.500 0 1 1-13 0 6.500 6.500 0 0 1 13 0M15.500 15.500 21 21'
};
Object.assign(IC, { dirijor: 'M8.500 18a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0M7.800 16.200 19.500 4.500M5 11.500C5.500 8 7.500 5.700 10.500 4.800M12.800 19.200c3-.9 5-3.200 5.700-6.400', lacat: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', trimite: 'M4 12 20 4.500 14 20l-3-6.500zM11 13.500 20 4.500' });
const icon = k => '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="' + IC[k] + '"/></svg>';
const ECRANE = [['acasa', 'Acasă'], ['dirijor', 'Dirijor'], ['portofoliu', 'Portofoliu'], ['piete', 'Piețe'], ['creier', 'Creier'], ['companie', 'Companie']];
const buton = (act, v, txt, ales, extra = '') => '<button type="button" data-act="' + act + '" data-v="' + esc(v) + '" aria-pressed="' + !!ales + '"' + extra + '>' + txt + '</button>';
const alege = (act, v, et, opt) => '<label class="alege">' + (et ? '<span>' + et + '</span>' : '') + '<select data-act="' + act + '" data-val="' + esc(v) + '"' + (et ? '' : ' aria-label="' + esc(opt[0][1]) + '"') + '>' + opt.map(([k, n]) => '<option value="' + esc(k) + '">' + esc(n) + '</option>').join('') + '</select></label>';
const numeSursa = (d, id) => { const s = lista(d.surse).find(x => x.id === id); return s && s.nume || Maj(String(id ?? '').replace(/_/g, ' ')); };
const surseText = (d, L) => (Array.isArray(L) ? L : []).filter(Array.isArray).map(([id, p], i, a) => numeSursa(d, id) + (a.length > 1 && nr(p) ? ' ' + cifre(100 * p, 0) + '%' : '')).join(', ');
const altNume = p => p.nume && scoate(p.nume) !== scoate(p.piata);
const numePiata = p => altNume(p) ? '<b>' + esc(p.nume) + '</b> <span class="cod">' + esc(p.piata) + '</span>' : '<b>' + esc(p.piata) + '</b>';
const marime = p => Math.abs(p.valoare_usd || 0), idSurse = p => (Array.isArray(p.surse) ? p.surse : []).filter(Array.isArray).map(x => x[0]);
const motiv = x => x ? esc(omeneste(x)) : '<span class="gol">motivul nu a fost scris</span>';
const ziContului = s => nr(laData(s)) ? ', ' + ziMic(laData(s)) : '';      // „, 26 dec.”: ziua contului curajos, scrisă de el, aceeași la Acasă și în Creier
const candva = t => nr(t) && t > 14e11;                    // înainte de 2014 = „nu se știe de când”
/* Siguranța vine de la motor ca șansă din 100 ca avantajul să fie adevărat; aici i se spune pe nume */
const sigur = q => { const p = nr(q) ? Math.round(q) : null; return p == null ? 'Încă nu se știe' : p >= 95 ? 'Foarte sigur' : p >= 85 ? 'Destul de sigur' : p >= 70 ? 'Semne bune' : p >= 50 ? 'Încă nu se știe' : 'Mai degrabă noroc'; };
const dinSuta = p => Math.max(1, Math.min(99, Math.round(p))) + ' din 100', baraSig = p => '<div class="sig" aria-hidden="true"><i style="width:' + Math.max(1, Math.min(99, Math.round(p))) + '%"></i></div>';
const punct = t => t && !/[.!?…]$/.test(t) ? t + '.' : t;
const omeneste = t => String(t).replace(/ \(scor [^)]*\)/g, '').replace(/; \d+ din \d+ ferestre spun (LONG|SHORT)/g, '').replace(/în clasamentul pe 7 zile/g, 'în clasament').replace(/, deci (LONG|SHORT)(?=\.|$)/g, '');
const motivOm = t => omeneste(punct(String(t))).replace(/ ?Invers spune: ([^.]+)\./g, (m, a) => ' ' + a.replace(/, ([^,]+)$/, ' și $1') + (/, /.test(a) ? ' cred' : ' crede') + ' invers.').replace(/: (Coboară|Urcă): /g, (m, v) => ': ' + v.toLowerCase() + ', ').replace(/: Locul (\d+ din \d+ în clasament(?:ul modelului)?): /g, ': locul $1, ').replace(/ Ținută 7 zile\./g, '').trim();
function motive(d, p) {          // motivul unei poziții, desfăcut pe surse: [numele, partea, textul]; fără text = sursa trage în sens invers
  const t = String(p.motiv || ''), L = (Array.isArray(p.surse) ? p.surse : []).filter(Array.isArray).map(([id, w]) => ({ n: numeSursa(d, id), w, i: t.indexOf(numeSursa(d, id) + ': ') })), P = L.filter(x => x.i >= 0).sort((a, b) => a.i - b.i);
  if (!P.length) return t ? [{ n: '', w: null, t: omeneste(t) }] : [];
  P.forEach((x, k) => { x.t = omeneste(t.slice(x.i + x.n.length + 2, k + 1 < P.length ? P[k + 1].i : undefined).trim()); });
  return [...P.sort((a, b) => (b.w || 0) - (a.w || 0)), ...L.filter(x => x.i < 0)];
}
function pescurt(d, p) {         // pentru Acasă: motivul sursei celei mai mari, apoi cine e de acord și cine nu
  const M = motive(d, p); if (!M.length) return ''; const da = M.slice(1).filter(x => x.t).map(x => x.n), nu = M.filter(x => !x.t).map(x => x.n), e = L => L.join(' și ');
  return M[0].t + (da.length ? ' ' + e(da) + (da.length > 1 ? ' sunt' : ' e') + ' de acord.' : '') + (nu.length ? ' ' + e(nu) + (nu.length > 1 ? ' cred' : ' crede') + ' invers.' : '');
}
const miscari = d => Array.isArray(d.jurnal) ? lista(d.jurnal).filter(x => x.unde !== 'exercitiu').sort((a, b) => (b.la || 0) - (a.la || 0)) : null;
const cumpara = x => /^(Deschide LONG|Mărește LONG|Trece pe LONG|Micșorează SHORT|Închide SHORT)/.test(x.ce);
function ture(L) {               // mișcările dintr-o noapte stau împreună
  const R = []; for (const x of L) { const u = R[R.length - 1]; if (u && u[u.length - 1].la - x.la < 3 * 36e5) u.push(x); else R.push([x]); } return R;
}
const incasat = L => L.some(x => nr(x.castig_usd)) ? suma(L, x => x.castig_usd) : null;
const randMiscare = (x, cuMotiv) => '<li data-k="' + esc([x.la, x.piata, x.ce, x.sursa].join()) + '"><div><span class="r-nume"><b>' + esc(x.nume || x.piata) + '</b></span><span class="r-sens">' + (cumpara(x) ? 'Cumpărat' : 'Vândut') + '<b>' + usd(x.valoare_usd, 0) + '</b></span>' + (nr(x.castig_usd) ? rez(x.castig_usd) : '<span class="n gol">încă deschis</span>') + '<span class="r-motiv">' + esc(x.ce || '—') + (cuMotiv ? '. ' + motiv(x.motiv) : '') + '</span></div></li>';
const STARI = { nepornit: ['Nepornit', 'gri'], incalzire: ['Se pregătește', 'gri'], ruleaza: ['Lucrează', 'bun'], pauza: ['În pauză', 'atent'], oprit: ['Oprit', 'atent'] };
const lucreaza = d => ['ruleaza', 'incalzire', 'pauza'].includes(d.stare);
const surseIn = (d, st) => lista(d.surse).filter(s => s.stare === st);
const scoate = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

function praguri(d) {          // verificările fixate dinainte, în ordine; verdictul surselor din cont intră numai dacă nu e deja pe listă
  const L = lista(d.judecator).map(x => ({ t: laData(x.data), ce: x.ce || 'Verificare', rezultat: x.rezultat ?? null, minus: x.sansa_minus_pct, loc: Array.isArray(x.interval_pct) && x.interval_pct.length === 2 && x.interval_pct.every(nr) ? x.interval_pct : null, prag: x.prag_pct, total: x.total_pct, gata: x.rezultat != null || nr(x.total_pct) })).filter(x => x.t);
  const v = surseIn(d, 'in_cont').filter(s => s.verdict == null).map(s => laData(s.verdict_la)).filter(Boolean).sort((a, b) => a - b)[0];
  if (v && !L.some(x => x.loc || Math.abs(x.t - v) < 4 * ZI)) L.push({ t: v, ce: 'Verdictul surselor', rezultat: null });
  return L.sort((a, b) => a.t - b.t);
}
const tu = t => String(t).replace(/Repornește numai \S+\.$/, 'Îl repornești numai tu.');      // motorul scrie numele; pagina vorbește cu omul
const inProba = d => /proba de \d+ (de )?minute/.test(d && d.mesaj || '') && !(nr(d.la) && Date.now() - d.la > 25 * 60000);      // versiune nouă la probă: contul stă pe loc cel mult 13 minute

// ---- contul curajos, creierele, Dirijorul: fiecare își scrie singur starea; momentele lor sunt în secunde -------------------------------------
const MOD = { curajos: {}, creiere: {}, dirijor: {}, parcurs: {} };       // d = ultima stare bună, la = când a venit, nu = nu a pornit, ratate = citiri la rând fără răspuns
const sec = t => nr(t) && t > 14e8 && t < 4e9 ? 1000 * t : null;
const viu = n => MOD[n].d && !MOD[n].nu ? MOD[n].d : null, stiu = n => MOD[n].la || MOD[n].ratate;
const contul = () => S.cont !== 'prudent' && viu('curajos') ? 'curajos' : 'prudent';
const faraCl = c => ['neinstalat', 'neconectat'].includes(c.stare);
/* Fereastra de conectare: se știe că e deschisă din vorbele Dirijorului sau de la apăsarea butonului (`conectare_expira` e altceva: până când ține conectarea făcută) */
const seConecteaza = c => faraCl(c) && (Date.now() - S.conect < 20 * 60000 || /^S-a deschis/.test(c.text || ''));
const celNou = D => lista(D.discutie).reduce((a, x) => !a || (x.t || 0) > (a.t || 0) || x.t === a.t && x.id > a.id ? x : a, null);
const gandeste = D => { const c = D.claude || {}, u = celNou(D); return c.stare === 'gandeste' || c.stare === 'gata' && !!u && u.cine === 'cosmin' && ['trimis', 'gandeste'].includes(u.stare); };      // și cât mesajul abia ajunge la el
const seLucreaza = D => gandeste(D) || seConecteaza(D.claude || {});
function ritm(n) {               // la câte milisecunde se citește fiecare, după ce se vede; pe ascuns nu se citește nimic
  const e = S.ecran, D = viu('dirijor'); if (n === 'parcurs') return e !== 'creier' ? 0 : MOD[n].nu ? 15000 : 5000; if (MOD[n].nu) return 30000;
  if (n === 'curajos') return e === 'acasa' && S.cont !== 'prudent' ? 5000 : e === 'dirijor' || e === 'creier' && !viu('parcurs') ? 10000 : 60000;
  if (n === 'creiere') return e === 'creier' ? 15000 : e === 'companie' || e === 'dirijor' ? 60000 : 0;
  return e === 'dirijor' ? Date.now() - (MOD.dirijor.post || 0) < 8000 ? 1000 : D && seLucreaza(D) ? 2500 : 8000 : 45000;      // imediat după o comandă, des: atunci se schimbă lucrurile
}
function primeste(n, d) {
  const m = MOD[n], gol = !d || typeof d !== 'object' || d.stare === 'nepornit' || n === 'dirijor' && !d.claude && !d.setari || n === 'parcurs' && (d.pornit === false || !d.azi && !d.acum && !d.drumuri);
  if (gol && viu(n) && !m.unGol) { m.unGol = 1; m.cerut = 0; return; }       // un fișier lipsă o clipă, cât se rescrie, nu golește ecranul
  if (n === 'curajos' && !gol) { const u = Math.max(0, ...lista(d.ultimele).map(x => sec(x.t) || 0)); m.vazut = m.ultima ?? u; m.ultima = u; }      // ce e mai nou decât citirea dinainte se vede o clipă marcat
  if (n === 'parcurs' && !gol) m.vazut = m.d ? sec(m.d.scris_la) : null;
  Object.assign(m, { unGol: 0, nu: gol, la: Date.now(), ratate: 0 }); if (!gol) m.d = d;
}
async function citesteModul(n) {
  const m = MOD[n], t0 = Date.now(); if (m.lucru) return; m.lucru = 1; m.cerut = t0; const c = new AbortController(), id = setTimeout(() => c.abort(), 10000);
  try {
    const r = await fetch('/api/' + n, { cache: 'no-store', headers: { 'X-Panou': 'monitor' }, signal: c.signal });
    if (r.status === 404) primeste(n, null); else if (!r.ok) throw Error('cod ' + r.status);
    else { const d = await r.json(); if (!(m.post >= t0)) primeste(n, d); }                 // o citire pornită înaintea unei comenzi nu acoperă răspunsul comenzii
  } catch { m.ratate = (m.ratate || 0) + 1; }
  clearTimeout(id); m.lucru = 0; deseneaza();
}
function citesteModule() { if (document.hidden) return; for (const n in MOD) { const r = ritm(n); if (r && Date.now() - (MOD[n].cerut || 0) >= r) citesteModul(n); } }
async function comanda(cheie, corp, gata) {      // o singură trimitere odată pentru fiecare lucru (al doilea clic nu face nimic); întoarce true dacă a reușit
  if (S.post[cheie]) return false; S.post[cheie] = 1; delete S.gresit[cheie]; deseneaza();
  const c = new AbortController(), id = setTimeout(() => c.abort(), 20000), m = MOD.dirijor; let er = '';
  try {
    const r = await fetch('/api/dirijor', { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Panou': 'monitor' }, body: JSON.stringify(corp), signal: c.signal }); let d = null; try { d = await r.json(); } catch { /* răspuns care nu e JSON */ }
    if (r.ok && d && typeof d === 'object' && !d.eroare) { m.post = Date.now(); primeste('dirijor', d); }
    else er = d && d.eroare ? String(d.eroare) : r.status === 404 ? 'Dirijorul nu a pornit încă.' : r.ok ? 'Răspunsul nu se poate citi.' : 'Aplicația a răspuns cu codul ' + r.status + '.';
  } catch (e) { er = e.name === 'AbortError' ? 'Nu a venit niciun răspuns în 20 de secunde.' : 'Aplicația nu răspunde acum.'; m.cerut = 0; }
  clearTimeout(id); delete S.post[cheie]; if (er) S.gresit[cheie] = er; if (gata) gata(!er); deseneaza(); return !er;
}
const gresit = (cheie, ce) => S.gresit[cheie] ? '<p class="gresit" role="alert">' + icon('atentie') + '<span><b>' + ce + '</b> ' + esc(punct(S.gresit[cheie])) + '</span></p>' : '';
const comutCont = () => viu('curajos') ? '<div class="comut c-cont" role="group" aria-label="Contul arătat">' + buton('cont', 'curajos', 'Curajos', contul() === 'curajos') + buton('cont', 'prudent', 'Prudent', contul() !== 'curajos') + '</div>' : '';
/* PF_XBTUSD → Bitcoin; la acțiunile tokenizate, X-ul din coadă nu face parte din nume */
const codPiata = s => { const b = String(s ?? '').replace(/^[A-Z]{2}_/, '').replace(/USDT?$/, ''); return b === 'XBT' ? 'BTC' : b === 'XDG' ? 'DOGE' : b.replace(/^(GLD|QQQ|SPY|TSLA|NVDA|MSTR|HOOD|GOOGL|CRCL|AAPL|SPCX|OPENAI|AMZN|COIN|META|OURA|MOONSHOT|ANT)X$/, '$1') || '—'; };
const NUME = Object.fromEntries('BTC Bitcoin,ETH Ethereum,SOL Solana,DOGE Dogecoin,ADA Cardano,LINK Chainlink,AVAX Avalanche,LTC Litecoin,BCH Bitcoin Cash,DOT Polkadot,TRX TRON,XMR Monero,HBAR Hedera,UNI Uniswap,SHIB Shiba Inu,XLM Stellar,ZEC Zcash,HYPE Hyperliquid,TAO Bittensor,ATOM Cosmos,FIL Filecoin,ETC Ethereum Classic,ICP Internet Computer,INJ Injective,APT Aptos,ARB Arbitrum,OP Optimism,NVDA Nvidia,TSLA Tesla,AAPL Apple,AMZN Amazon,GOOGL Google,META Meta,MSTR Strategy,COIN Coinbase,HOOD Robinhood,CRCL Circle,MU Micron,SNDK SanDisk,INTC Intel,SPY S&P 500,QQQ Nasdaq 100,GLD Aur,XAU Aur,XAG Argint'.split(',').map(x => [x.slice(0, x.indexOf(' ')), x.slice(x.indexOf(' ') + 1)]));
const piataVie = s => { const c = codPiata(s); return numePiata({ piata: c, nume: NUME[c] }); }, piataScurt = s => { const c = codPiata(s); return NUME[c] || c; };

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
  return { st, sf, t, c, b, cp: pc(c, c[0]), bp: pc(b, b[0]), lc: linie(C, c[0]), lb: btc ? linie(K, b[0]) : [], text: ales === 'tot' && d.tot || P[3], btc, altul: d.altul || 'Bitcoin' };
}
function dateCurba() {           // contul arătat și linia cu care se compară: Bitcoin la cel prudent, drumul țintei la cel curajos
  if (contul() !== 'curajos') return S.d || {};
  const c = viu('curajos'), C = serie(c.curba).filter(p => sec(p[0])).map(p => [sec(p[0]), p[1]]), T = tintaZi(c), D = { curba: C, altul: 'Ținta', tot: 'în viața asta' }; if (C.length < 2 || !nr(T)) return D;
  const a = C[0][0], b = C[C.length - 1][0], n = Math.min(400, Math.max(2, Math.ceil(4 * (b - a) / ZI))); D.btc = Array.from({ length: n + 1 }, (_, i) => { const t = a + (b - a) * i / n; return [t, 100 * (1 + T / 100) ** ((t - a) / ZI)]; }); return D;
}
const scadere = c => nr(c.scadere_max_pct) ? -Math.abs(c.scadere_max_pct) : null;
const randErou = (n, u, p, extra = '') => '<div><dt>' + n + '</dt>' + (u === undefined ? '' : '<dd>' + rez(u ?? null) + '</dd>') + '<dd>' + rez(p, '%') + '</dd>' + extra + '</div>';
function graficErou(D) {
  const W = fereastra(D, 1), pr = perioada(D), T = !!D.altul, a = W && W.btc ? W.bp[1] : null;
  return '<div class="erou-grafic"><div class="erou-sus"><p class="legenda"><span><i class="l-cont"></i>Contul ' + rez(W ? W.cp[1] : null, '%') + '</span><span><i class="' + (T ? 'l-tinta' : 'l-btc') + '"></i>' + (T ? 'Ținta' + (W && W.sf - W.st >= ZI ? ' ' + semnat(a, 2, '%') : '') : 'Bitcoin ' + rez(a, '%')) + '</span><span class="cand">' + (W ? W.text : '') + '</span></p>' +
    '<div class="comut" role="group" aria-label="Perioada graficului">' + PERIOADE.map(p => buton('per', p[0], p[1], pr.ales === p[0], pr.libere.includes(p[0]) ? '' : ' disabled title="Contul nu are încă atâta istoric"')).join('') + '</div></div>' +
    '<div id="curba" data-fix tabindex="0" role="img" aria-label="Graficul contului față de ' + (T ? 'țintă' : 'Bitcoin') + '"></div></div>';
}
function erou(d) {
  const c = d.cont || {};
  return '<section class="erou" aria-label="Valoarea contului"><div class="erou-bani">' + comutCont() + '<h1>Valoarea contului' + (nr(d.la) ? ' <span>' + cand(d.la).replace(/^azi /, '') + '</span>' : '') + '</h1><p class="suma"><b>' + cifre(c.valoare_usd) + '</b> <span>USD virtuali</span></p>' +
    '<dl class="erou-rez">' + randErou('Azi', c.azi_usd ?? null, c.azi_pct) + randErou('De la început', c.total_usd ?? null, c.total_pct) + randErou('Cea mai mare scădere', undefined, scadere(c)) + '</dl></div>' + graficErou(d) + '</section>';
}
function acum(d) {
  const P = lista(d.pozitii), O = lista(d.ordine), n = s => P.filter(p => sensul(p.sens) === s).length, L = n('LONG'), H = n('SHORT'), u = d.urmatoarea || {}, c = d.cont || {}, a = d.decizia || {};
  const cu = L && H ? ': ' + L + ' LONG, care câștigă dacă prețul urcă, și ' + H + ' SHORT, care câștigă dacă prețul scade' : L && L === P.length ? (L > 1 ? ', toate' : ',') + ' LONG: câștigă dacă prețul urcă' : H && H === P.length ? (H > 1 ? ', toate' : ',') + ' SHORT: câștigă dacă prețul scade' : '';
  const ce = P.length ? 'Ține <b>' + numar(P.length, 'o poziție', 'poziții') + '</b>' + cu + '.' : d.stare === 'incalzire' ? 'Încă nu ține nicio poziție.' : 'Nu ține nicio poziție.';
  const t = { incalzire: '<b>Se pregătește.</b> ' + esc(d.mesaj || 'Strânge prețuri și calculează.') + ' ', pauza: '<b>E în pauză:</b> nu deschide poziții noi. ', oprit: '<b>Este oprit.</b> ' }[d.stare] || '';
  const spus = d.stare === 'ruleaza' && !inProba(d) ? String(d.mesaj || '').replace(/^(Contul r|R)ulează cu bani virtuali\.?\s*/, '').replace(String(a.text || '\u0000'), '').trim() : '';
  const rar = surseIn(d, 'in_cont').filter(s => /numai joia/i.test(s.reguli || '')), des = surseIn(d, 'in_cont').filter(s => !rar.includes(s)), joi = nr(u.la) && new Date(u.la).getUTCDay() === 4, trend = rar.length > 1 && rar.every(s => /^Trend/.test(s.nume)) ? 'trendurile' : rar.map(s => s.nume).join(' și '), noapte = nr(u.la) && u.la - Date.now() < 30 * 36e5 && +data(u.la, 'oraN', { hour: 'numeric', hour12: false }) % 24 < 7;
  return '<section class="acum"><div><h2>Ce face AI-ul acum</h2><p>' + t + ce + (O.length ? ' ' + Maj(numar(O.length, 'un ordin', 'ordine')) + ' așteaptă un preț mai bun.' : '') + '</p>' + (nr(c.marime_dupa_frana_pct) && c.marime_dupa_frana_pct < 100 ? '<p>Frâna ține pozițiile la ' + cifre(c.marime_dupa_frana_pct, 0) + '% din mărime, fiindcă contul a scăzut.</p>' : '') + (spus ? '<p class="sters">' + esc(spus) + '</p>' : '') +
    (candva(a.la) ? '<p class="sters">Ultima alegere: ' + cand(a.la) + (nr(a.intarziere_ore) && a.intarziere_ore > 2 ? ', cu ' + cifre(a.intarziere_ore, 0) + ' ore întârziere' : '') + '.</p>' : '') + '</div>' +
    '<div class="acum-urm"><h2>' + (noapte ? 'Ce face la noapte' : 'Următoarea decizie') + '</h2>' + (d.stare === 'oprit' ? '<p>Nicio decizie cât timp contul e oprit.</p>' : '<p>' + (nr(u.la) ? '<b class="pana" data-pana="' + u.la + '">' + panaLa(u.la) + '</b> <span class="sters">' + cand(u.la) + '</span>' : '<b>—</b>') + '</p>' + (u.ce ? '<p>' + esc(u.ce) + '</p>' : '') + (rar.length && des.length && d.stare !== 'incalzire' ? '<p class="sters">' + (joi ? 'E joi, deci se mută și ' + esc(trend) + '.' : 'Alege din nou ' + esc(des.map(s => s.nume).join(' și ')) + '; ' + esc(trend) + ' se mută numai joia.') + '</p>' : '')) + '</div>' + catDeSigur(d) + '</section>';
}
function catDeSigur(d) {
  const p = (d.cont || {}).siguranta_pct, t0 = (d.cont || {}).start_la; if (!nr(p)) return ''; const z = nr(t0) ? Math.max(0, Math.round((Date.now() - t0) / ZI)) : null;
  return '<div class="acum-sig"><h2>Cât de sigur e</h2><p><b class="pana">' + sigur(p) + '</b> <span class="sters">' + dinSuta(p) + '</span></p>' + baraSig(p) + '<p class="sters">Șansa ca regula să câștige cu adevărat, nu din noroc. ' + (z == null || !candva((d.decizia || {}).la) && d.stare === 'incalzire' ? 'Vine numai din trecut: contul nu a făcut încă nicio alegere.' : z > 90 ? '' : 'Vine mai ales din trecut: contul lucrează de ' + (z ? zile(z) : 'mai puțin de o zi') + '.') + '</p>' + (nr((d.cont || {}).asteptat_an_pct) ? '<p>Cinstit de așteptat: circa <b>' + cifre(d.cont.asteptat_an_pct, 0) + '% pe an</b>.</p>' : '') + '</div>';
}
function jurnalScurt(d) {        // ultima noapte de lucru: cele mai mari mișcări, cu rezultatul lor
  const J = miscari(d); if (!J) return ''; const u = ture(J)[0], b = u ? incasat(u) : null;
  return '<section class="a-jur"><h2>Ce a cumpărat și ce a vândut' + (u ? ' <span class="sters">' + cand(u[u.length - 1].la) + '</span>' : '') + '</h2>' + (u ? '<p class="sters">' + Maj(numar(u.length, 'o mișcare', 'mișcări')) + (b == null ? '' : ', rezultat ' + rez(b)) + '. Cele mai mari:</p><ul class="randuri">' + u.slice().sort((x, y) => Math.abs(y.valoare_usd || 0) - Math.abs(x.valoare_usd || 0)).slice(0, 9).map(x => randMiscare(x)).join('') + '</ul><p class="mai"><a href="#portofoliu" data-sari="s-jur">Tot jurnalul, cu motive</a></p>' : '<p class="liber">Prima mișcare apare după prima decizie.</p>') + '</section>';
}
function pozitiiMari(d) {
  const P = lista(d.pozitii).slice().sort((a, b) => marime(b) - marime(a)), n = 10;      // pe ecran scund se văd primele 6 (ai.css)
  if (!P.length) return '<section class="a-poz"><h2>Ce ține și de ce</h2><p class="liber">' + (d.stare === 'incalzire' ? 'Primele poziții apar după prima decizie' + (d.urmatoarea && nr(d.urmatoarea.la) ? ', ' + cand(d.urmatoarea.la) : '') + '.' : 'Contul nu ține nicio poziție.') + '</p></section>';
  return '<section class="a-poz"><h2>Ce ține și de ce</h2><ul class="randuri">' + P.slice(0, n).map(p => '<li data-k="' + esc(p.piata) + '"><a href="#piete/' + encodeURIComponent(p.piata) + '"><span class="r-nume">' + numePiata(p) + '</span><span class="r-sens">' + sensPoz(p.sens) + '<b>' + usd(p.valoare_usd, 0) + '</b></span>' + rez(p.castig_usd) + '<span class="r-motiv">' + (esc(pescurt(d, p)) || motiv('')) + '</span></a></li>').join('') + '</ul>' +
    '<p class="mai"><a href="#portofoliu">' + (P.length > 6 ? 'Vezi toate cele ' + numar(P.length, 'o poziție', 'poziții') : 'Vezi portofoliul') + '</a></p></section>';
}
function bareSurse(d) {
  const L = surseIn(d, 'in_cont').sort((a, b) => (nr(b.castig_usd) ? b.castig_usd : -1e18) - (nr(a.castig_usd) ? a.castig_usd : -1e18)), ex = surseIn(d, 'in_exercitiu').length;
  const sus = Math.max(0, ...L.map(s => s.castig_usd || 0)), jos = Math.max(0, ...L.map(s => -(s.castig_usd || 0))), tot = sus + jos || 1, z = 100 * jos / tot;
  const bara = v => { if (!nr(v) || !rot(v, 2)) return ''; const w = 100 * Math.abs(v) / tot; return '<i class="' + ton(v) + '" style="left:' + (v < 0 ? z - w : z).toFixed(1) + '%;width:' + w.toFixed(1) + '%"></i>'; };
  return '<section class="a-surse"><h2>De unde vine ' + (suma(L, s => s.castig_usd) < 0 ? 'pierderea' : 'câștigul') + ' <span class="sters">în USD</span></h2>' + (L.length ? '<ul class="bare">' + L.map(s => '<li data-k="' + esc(s.id) + '"><span>' + esc(numeSursa(d, s.id)) + '</span><span class="bara" aria-hidden="true">' + bara(s.castig_usd) + (jos ? '<b style="left:' + z.toFixed(1) + '%"></b>' : '') + '</span>' + rez(s.castig_usd, '') + '</li>').join('') + '</ul>' : '<p class="liber">Nicio sursă nu are încă bani din cont.</p>') +
    '<p class="mai sters">' + (ex ? (ex === 1 ? 'Încă una e în exercițiu, fără bani din cont. ' : 'Încă ' + ex + ' sunt în exercițiu, fără bani din cont. ') : '') + '<a href="#creier" data-sari="s-surse">Vezi dovezile</a></p></section>';
}
function siguranta(d) {
  const L = praguri(d), c = d.cont || {}, t0 = c.start_la, az = Date.now(), urm = L.find(x => !x.gata && x.t >= az - ZI) || L.find(x => !x.gata), bare = L.some(x => x.loc || nr(x.minus)), areSig = nr(c.siguranta_pct);
  let h = '<section class="a-sigur"><h2>' + (areSig ? 'Când aflăm sigur' : 'Cât de sigur e') + '</h2>'; if (!L.length || urm && !nr(t0)) return h + '<p>Data verificării nu e fixată încă. Până la un verdict, și câștigul, și pierderea pot fi întâmplare.</p></section>';
  const tr = Math.max(0, Math.round((az - t0) / ZI)), lipsa = urm ? Math.ceil((urm.t - az) / ZI) : 0, poz = t => Math.min(100, Math.max(0, 100 * (t - t0) / (L[L.length - 1].t - t0 || 1)));
  h += '<p>' + (!urm ? '<b>Verificările s-au încheiat.</b>' + (bare ? '' : ' Ultimul verdict: ' + esc(rezultat(L[L.length - 1].rezultat)) + '.') : d.stare === 'oprit' ? 'Contul e oprit, deci verificările rămase așteaptă repornirea.' : (areSig ? '' : '<b>Încă nedovedit.</b> Contul lucrează de ' + (tr ? zile(tr) : 'mai puțin de o zi') + '. ') + (lipsa > 0 ? 'Verificarea următoare vine peste ' + zile(lipsa) + '. Până atunci, și câștigul, și pierderea pot fi întâmplare.' : 'Verificarea era pe ' + ziMare(urm.t) + ' și rezultatul nu a fost scris încă.')) + '</p>';
  if (bare) return h + verificari(d, L, urm) + '</section>';
  if (!urm) return h + '</section>';
  h += '<div class="drum" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + Math.round(poz(az)) + '" aria-label="Drumul până la ultimul verdict"><i style="width:' + poz(az).toFixed(1) + '%"></i>' + L.map(x => '<b class="' + (x.gata ? 'gata' : x === urm ? 'urm' : '') + '" style="left:' + poz(x.t).toFixed(1) + '%"></b>').join('') + '</div>';
  return h + '<ul class="verdicte">' + L.map(x => '<li' + (x === urm ? ' class="urm"' : '') + '><span>' + ziMare(x.t) + '</span><span>' + esc(x.ce) + (x.gata ? ': <b>' + esc(rezultat(x.rezultat)) + '</b>' : '') + '</span></li>').join('') + '</ul></section>';
}
function verificari(d, L, urm) { // pe aceeași scară: între ce câștiguri ajung 8 conturi din 10, unde se oprește contul și, după dată, unde a ajuns
  const c = d.cont || {}, V = [0, ...L.flatMap(x => [...(x.loc || []), x.prag, x.total])].filter(nr), jos = Math.min(...V, -1), sus = Math.max(...V, 1), X = v => (100 * (v - jos) / (sus - jos)).toFixed(1) + '%', redus = nr(c.risc_tinta_acum_pct) && c.risc_tinta_acum_pct < .8 * c.risc_marime_intreaga_pct, varf = /la −?-?(\d+(?:,\d+)?)% față de vârf/.exec(c.regula_oprire || '');
  const bucata = (a, b, cl) => b > a ? '<i class="' + cl + '" style="left:' + X(a) + ';right:' + (100 - parseFloat(X(b))).toFixed(1) + '%"></i>' : '', prag = v => rot(v, 1) ? cifre(v, Number.isInteger(v) ? 0 : 1, '%') : 'zero';
  const spus = x => x.rezultat == null ? '' : Maj(rezultat(x.rezultat).replace(nr(x.total) ? /^[+−-]?[\d.,]+% de la pornire[.,]?\s*/ : /^$/, '').replace(/Siguranță (\d+)%/, 'Siguranță $1 din 100'));
  return (urm ? '<p class="sters">Mai jos: câte din 100 de conturi ca al nostru sunt încă pe minus atunci. Bara arată unde ajung 8 din 10' + (redus ? ', la mărime întreagă; acum pozițiile sunt mai mici' : '') + '.</p>' : '') +
    '<ol class="verif">' + L.map(x => { const [a, b] = x.loc || [], nota = x.gata ? spus(x) : nr(x.prag) ? 'Sub ' + prag(x.prag) + ', contul se oprește' : ''; return '<li data-k="v' + x.t + '"' + (x === urm ? ' class="urm"' : '') + '><p class="v-cap"><b>' + ziAn(x.t) + '</b>' + (x.gata ? nr(x.total) ? rez(x.total, '%', 1) : '' : nr(x.minus) ? '<span><b>' + cifre(x.minus, 0) + '</b> din 100 pe minus</span>' : '') + '</p>' +
      (x.loc ? '<p class="v-rand"><span class="ascuns">8 din 10 ajung între</span><span>' + semnat(a, 1, '%') + '</span><span class="v-bara" aria-hidden="true">' + bucata(a, Math.min(b, 0), 'v-jos') + bucata(Math.max(a, 0), b, 'v-sus') + '<b style="left:' + X(0) + '"></b>' + (nr(x.prag) ? '<u style="left:' + X(x.prag) + '"></u>' : '') + (nr(x.total) ? '<em style="left:' + X(x.total) + '"></em>' : '') + '</span><span>' + semnat(b, 1, '%') + '</span></p>' : '') + (nota ? '<p class="v-nota">' + esc(nota) + '.</p>' : '') + '</li>'; }).join('') + '</ol>' +
    (c.regula_oprire && d.stare !== 'oprit' ? '<p class="sters">' + (varf ? 'Oricând ajunge la −' + varf[1] + '% față de vârf, contul se oprește. Îl repornești numai tu.' : esc(tu(c.regula_oprire))) + '</p>' : '');
}
const rezultat = r => String(r === true ? 'trecut' : r === false ? 'nu a trecut' : typeof r === 'object' ? r.text || r.verdict || 'scris' : r).replace(/\.$/, '');
function piataAcum(d) {
  const r = d.regim || {}, x = { urcare: ['urca', 'Piața urcă'], coborare: ['coboara', 'Piața coboară'], lateral: ['sta', 'Piața stă pe loc'] }[scoate(r.acum)];
  return '<section class="a-piata"><h2>Starea pieței</h2><p class="regim">' + (x ? icon(x[0]) + '<b>' + x[1] + '</b>' + (candva(r.de_la) ? ' <span>de ' + deLa(r.de_la) + '</span>' : '') : '<b>—</b> <span>încă nu se știe</span>') + '</p>' + balanta(d) + '</section>';
}
function balanta(d) {
  const P = lista(d.pozitii), v = (d.cont || {}).valoare_usd, f = s => P.filter(p => sensul(p.sens) === s), pc = s => nr(v) && v > 0 ? 100 * suma(f(s), p => Math.abs(p.valoare_usd)) / v : null;
  const a = pc('SHORT'), b = pc('LONG'), n = (d.cont || {}).expunere_neta_pct; if (!P.length || a == null) return '';
  const m = Math.max(a, b, 1);
  return '<div class="balanta"><div class="b-cap"><span>' + semn('SHORT') + 'SHORT ' + cifre(a, 0) + '%</span><span>LONG ' + cifre(b, 0) + '%' + semn('LONG') + '</span></div><div class="b-bara" aria-hidden="true"><span><i class="short" style="width:' + (100 * a / m).toFixed(1) + '%"></i></span><span><i class="long" style="width:' + (100 * b / m).toFixed(1) + '%"></i></span></div>' +
    '<p>' + (!nr(n) ? 'Procente din valoarea contului.' : Math.abs(n) < Math.min(15, .25 * (a + b)) ? 'Procente din cont. Cele două părți sunt aproape egale, deci contează puțin încotro merge piața.' : n > 0 ? 'Înclinat spre urcare cu ' + cifre(n, 0) + '% din cont.' : 'Înclinat spre coborâre cu ' + cifre(-n, 0) + '% din cont.') + '</p></div>';
}
/* Cele trei porți de pe Acasă, cât contul nu a pornit: desene simple, fără cifre (cifrele sunt pe ecranele lor) */
const PORTI = [
  ['creier', 'Rețeaua vie', 'Cum circulă informația prin motorul de analiză, chiar acum.', () => { const A = [[14, 48], [30, 30], [32, 66]], M = [[104, 14], [112, 38], [104, 62], [114, 84]], V = [[196, 20], [200, 48], [196, 76]], Z = [264, 48], F = [[306, 26], [306, 70]], fir = (a, b) => '<path d="M' + a + 'C' + [(a[0] + b[0]) / 2, a[1], (a[0] + b[0]) / 2, b[1]] + ' ' + b + '"/>', p = (a, r, c) => '<circle cx="' + a[0] + '" cy="' + a[1] + '" r="' + r + '"' + (c ? ' class="' + c + '"' : '') + '/>';
    return A.flatMap(a => M.map(m => fir(a, m))).join('') + M.flatMap(m => V.map(q => fir(m, q))).join('') + V.map(q => fir(q, Z)).join('') + F.map(f => fir(Z, f)).join('') + A.map(a => p(a, 4)).join('') + M.map((m, i) => p(m, 6, i % 2 ? 'v' : 'a')).join('') + V.map((q, i) => p(q, 7, i === 1 ? 'a' : 'v')).join('') + p(Z, 13, 'm') + p(F[0], 9, 'a') + p(F[1], 9, 'v'); }],
  ['companie', 'Organigrama', 'Cine lucrează, cui dă munca mai departe și ce a făcut în ultimele 24 de ore.', () => { let h = '<rect x="2" y="2" width="40" height="92" rx="3"/>'; for (let r = 0; r < 3; r++) for (let c = 0; c < 4; c++) { const x = 66 + 66 * c, y = 2 + 34 * r; h += '<path d="M' + (x - 24) + ' ' + (y + 12) + 'h20m-5 -4 5 4-5 4"/><rect x="' + x + '" y="' + y + '" width="42" height="24" rx="3"' + (r ? '' : ' class="m"') + '/>'; } return h; }],
  ['piete', 'Graficele piețelor', 'Prețul, figurile și nivelurile calculate pentru 60 de monede.', () => { const P = [50, 62, 40, 52, 26, 38, 18, 34, 50, 44, 66, 54, 70, 60]; return P.slice(1).map((y, i) => { const a = P[i], x = 14 + 23 * i, sus = y < a; return '<path class="' + (sus ? 'a' : 'v') + '" d="M' + x + ' ' + (Math.min(a, y) - 7) + 'V' + (Math.max(a, y) + 9) + '"/><rect class="' + (sus ? 'a' : 'v') + '" x="' + (x - 5) + '" y="' + Math.min(a, y) + '" width="10" height="' + Math.max(4, Math.abs(a - y)) + '"/>'; }).join('') + '<path class="l" d="M140 8 312 52"/><path class="l" d="M8 82 312 82"/>'; }]
];
function acasa(d) {
  if (contul() === 'curajos') return acasaCurajos(viu('curajos'));
  if (d.stare === 'nepornit') return '<section class="erou gol"><div><h1>Contul AI nu a pornit încă</h1><p class="mare">Contul AI pornește după ce sursele trec verificarea. Va lucra numai cu bani virtuali, pe prețurile reale de pe Kraken.</p></div></section>' +
    '<nav class="porti" aria-label="Ce merge de pe acum">' + PORTI.map(([h, n, t, f]) => '<a href="#' + h + '"><svg viewBox="0 0 320 96" aria-hidden="true">' + f() + '</svg><h2>' + n + '</h2><p>' + t + '</p></a>').join('') + '</nav>' +
    '<div class="gol-doua sus"><section><h2>Ce vei vedea aici după pornire</h2><ul class="puncte"><li>câți bani are contul și cât a câștigat sau a pierdut azi;</li><li>curba lui față de Bitcoin;</li><li>cele mai mari poziții, fiecare cu motivul în cuvinte;</li><li>de unde vine câștigul și când vine verdictul.</li></ul></section>' +
    '<section><h2>Ce rulează deja, în Arhivă</h2><ul class="legaturi"><li><a href="/arhiva#vizual/trend">Trend săptămânal</a><span>portofoliu virtual, o alegere pe săptămână</span></li><li><a href="/arhiva#vizual/model">Model antrenat</a><span>portofoliu virtual, o alegere pe zi</span></li></ul></section></div>';
  const j = jurnalScurt(d);
  return erou(d) + acum(d) + '<div class="registru r-acasa' + (j ? ' cu-jur' : '') + '">' + pozitiiMari(d) + j + bareSurse(d) + siguranta(d) + piataAcum(d) + '</div>';
}

// ---- Acasă: contul curajos ------------------------------------------------------------------------------------------------------------------
const tintaZi = c => [(c || {}).tinta_pct_zi, ((viu('dirijor') || {}).tinta || {}).pct_zi].find(nr) ?? null;
const numeJuc = (c, id) => { const j = lista(c.jucatori).find(x => x.id === id); return j && j.nume || Maj(String(id ?? '').replace(/_/g, ' ')); };
function masura(m, T, jos = Math.min(0, m, T), sus = Math.max(0, m, T)) {      // bara = măsurat, linia = promis
  if (!nr(m) || !nr(T)) return '<span class="masura gol" aria-hidden="true"></span>'; const X = v => 100 * (Math.max(jos, Math.min(sus, v)) - jos) / (sus - jos || 1), a = X(Math.min(0, m)), b = X(Math.max(0, m));
  return '<span class="masura" aria-hidden="true"><i' + (m < 0 ? ' class="sub"' : '') + ' style="left:' + a.toFixed(1) + '%;width:' + (b - a).toFixed(1) + '%"></i><b style="left:' + X(T).toFixed(1) + '%"></b></span>';
}
function erouCurajos(c) {
  const k = c.cont || {}, v = c.viata || {}, T = tintaZi(c), m = k.net_24h_pct, de = sec(v.pornita_la), la = sec(c.scris_la), cere = [((viu('dirijor') || {}).tinta || {}).usd_zi_necesar, nr(T) && nr(k.valoare) ? k.valoare * T / 100 : null].find(nr);
  const prima = de && Date.now() - de < ZI && !(v.nr > 1), una = prima && nr(k.net_azi) && k.net_azi === k.net_total, spus = nr(T) ? 'Ținta: ' + cifre(T, 1, '%') + ' pe zi' + (nr(cere) ? ', adică ' + usd(cere, 0) : '') : '';
  const unde = !nr(m) ? 'se măsoară după prima zi' : m >= T ? 'țintă atinsă' : m > 0 ? Math.max(1, Math.round(100 * m / T)) + '% din țintă' : 'sub zero acum';
  return '<section class="erou cj" aria-label="Contul curajos"><div class="erou-bani">' + comutCont() + '<h1>Contul curajos' + (la ? ' <span>la ' + oraS(la) + '</span>' : '') + '</h1><p class="suma"><b>' + cifre(k.valoare) + '</b> <span>USD virtuali</span></p>' + (v.nr > 1 && nr(v.pus_total) ? '<p class="sters">Puși în total: ' + usd(v.pus_total, 0) + ', în ' + numar(v.nr, 'o viață', 'vieți') + '.</p>' : '') +
    '<dl class="erou-rez">' + randErou(una ? 'Azi, de la pornire' : 'Azi' + ziContului(k.zi), k.net_azi ?? null, k.net_azi_pct, prima && spus ? '<dd class="tinta"><span>' + spus + '</span><b>prima măsurătoare: ' + cand(de + ZI) + '</b></dd>' : '') + (prima ? '' : randErou('În 24 h', k.net_24h ?? null, m, spus ? '<dd class="tinta">' + masura(m, T) + '<span>' + spus + '</span><b>' + unde + '</b></dd>' : '')) +
    (una ? '' : randErou('Viața' + (nr(v.nr) ? ' ' + v.nr : ' asta') + (de ? ', de ' + durata(Date.now() - de, true) : ''), k.net_total ?? null, k.net_total_pct)) + '</dl></div>' + graficErou(dateCurba()) + '</section>';
}
function acumCurajos(c) {
  const k = c.cont || {}, x = c.conduce || {}, i = c.indrazneala || {}, de = sec(x.de_la), q = c.date || {}, pe = [q.piete_bune, q.piete_urmarite].find(nr), pl = lista(c.jucatori).find(j => j.id === 'plasa'), spune = !['merge', 'oprit', 'asteapta_date'].includes(c.stare) && c.text, n = (e, v) => '<div><dt>' + e + '</dt><dd>' + v + '</dd></div>';
  const tine = !nr(k.pozitii) ? '' : k.pozitii ? 'Ține <b>' + numar(k.pozitii, 'o poziție', 'poziții') + '</b>' + (nr(k.pozitii_usd) ? (k.pozitii > 1 ? ', în total ' : ' de ') + usd(k.pozitii_usd, 0) : '') + (k.levier >= 1.05 ? ', de ' + cifre(k.levier, 1) + ' ori cât contul' : k.levier >= .005 ? ', cât ' + cifre(100 * k.levier, 0) + '% din cont' : '') + '. ' : 'Nu ține nicio poziție acum. ', stau = (k.ordine_deschise > 0 ? Maj(numar(k.ordine_deschise, 'un ordin așteaptă', 'ordine așteaptă')) + ' un preț mai bun.' : '') + (pe ? ' Urmărește ' + numar(pe, 'o piață', 'piețe') + '.' : '');
  const facut = !nr(k.tranzactii_azi) ? '' : k.tranzactii_azi ? 'Azi a făcut <b>' + numar(k.tranzactii_azi, 'o tranzacție', 'tranzacții') + '</b>' + (nr(k.pct_castigatoare) && incheiate(c) >= PUTINE ? '; ' + cifre(k.pct_castigatoare, 0) + ' din 100 ies pe plus' : '') + '.' + (k.tranzactii_total === k.tranzactii_azi && k.pozitii > 0 && (k.pct_castigatoare === null || incheiate(c) < PUTINE && k.pozitii >= 5 * incheiate(c)) ? (k.pct_castigatoare === null ? ' Niciuna nu e încheiată' : ' Aproape toate sunt încă deschise') + ', deci rezultatul de sus se mișcă odată cu prețurile.' : '') : 'Azi nu a făcut încă nicio tranzacție.';
  return '<section class="acum tr"><div><h2>Ce face acum</h2>' + (tine || stau ? '<p>' + tine + stau + '</p>' : '') + (facut ? '<p>' + facut + '</p>' : '') + (tine || facut || spune ? '' : '<p>Încă nu se știe.</p>') +
    (x.nimeni ? '<p>Plasa mare nu mai deschide nimic: pe viu a pierdut. Creierele ei se antrenează mai departe, pe hârtie.</p>' : x.creier || x.nume ? '<p>' + (pl ? esc(pl.nume || 'Plasa') + ' e condusă de ' : 'Conduce ') + (x.creier ? 'creierul ' : '') + '<a href="#creier' + (x.creier ? '/' + encodeURIComponent(x.creier) + '">' : '" data-sari="s-fam">') + esc(x.nume || x.creier) + '</a>' + (x.creier ? '' : ', regula fixă') + (de ? ', de ' + durata(Date.now() - de, true) : '') + '.</p>' : '') + hotUltima() + (spune ? '<p class="sters">' + (/încălzire/.test(c.text) ? 'Strânge prețuri câteva minute, apoi începe.' : esc(punct(String(c.text)))) + '</p>' : '') + '</div>' +
    '<div><h2>Siguranța verificată</h2>' + vorba(c) + '</div>' +
    '<div><h2>Cât costă curajul</h2><dl class="mic">' + ((c.viata || {}).nr === 1 && Date.now() - sec(c.viata.pornita_la) < 36e5 ? '' : n('Cea mai proastă oră', rez(nr(k.cea_mai_proasta_ora_usd) ? -Math.abs(k.cea_mai_proasta_ora_usd) : null))) + n('Cea mai mare scădere', rez(scadere(k), '%', 1)) + (nr(k.comisioane_total) ? n('Comisioane și finanțare', rez((k.finantare_total || 0) - Math.abs(k.comisioane_total))) : '') + '</dl>' + (nr(i.zi_rea_usd) ? '<p class="sters">O cădere mare, ca pe 10 octombrie 2025, ar lua circa ' + usd(Math.abs(i.zi_rea_usd), 0) + (nr(i.zi_rea_ghinion_usd) ? '; cu ghinion, ' + usd(Math.abs(i.zi_rea_ghinion_usd), 0) : '') + '.' + (i.acum === 5 ? ' Treapta 5 folosește și un levier pe care Kraken nu îl dă în Europa.' : '') + '</p>' : i.text ? '<p class="sters">' + esc(punct(String(i.text))) + '</p>' : '') + (nr(i.acum) ? '<p class="mai"><a href="#dirijor" data-sari="s-maner">Îndrăzneala: ' + i.acum + ' din 5</a></p>' : '') + '</div></section>';
}
function hotUltima() {           // ce a schimbat Claude în ultima zi, cu legătura spre Dirijor; cât nu e conectat, asta e singurul lucru pe care îl poate face numai omul
  if (faraCl((viu('dirijor') || {}).claude || {}) && !/^Verific/.test(viu('dirijor').claude.text || '')) return '<p>Claude încă nu conduce: <a href="#dirijor">conectează-l, la Dirijor</a>.</p>';
  const h = lista((viu('dirijor') || {}).hotarari).filter(x => x.cine === 'claude' && x.stare === 'aplicata' && x.ce && sec(x.t) > Date.now() - ZI).sort((a, b) => b.t - a.t)[0];
  return h ? '<p>Claude a schimbat, ' + cand(sec(h.t)) + ': <a href="#dirijor" data-sari="s-hot">' + esc(String(h.ce).replace(/\.$/, '')) + '</a>.</p>' : '';
}
const PUTINE = 20;               // sub atâtea încheieri, un procent nu spune nimic: se scrie numai câte sunt
const incheiate = c => suma(lista(c.calibrare).filter(x => x.n > 0), x => x.n);
function vorba(c) {              // când a zis atât, câte au ieșit: pe trepte de siguranță
  const L = lista(c.calibrare).filter(x => nr(x.zis_pct) && nr(x.iesit_pct) && x.n > 0).sort((a, b) => a.zis_pct - b.zis_pct), N = suma(L, x => x.n); if (N < PUTINE) return '<p>Se verifică după primele ' + PUTINE + ' de tranzacții încheiate: când zice 60%, câte ies pe plus?' + (N ? ' Până acum ' + (N === 1 ? 's-a încheiat una' : 's-au încheiat ' + fmt(N, 0)) + '.' : '') + '</p>';
  const z = suma(L, x => x.zis_pct * x.n) / N, e = suma(L, x => x.iesit_pct * x.n) / N, cum = N < 50 ? 'Sunt încă puține.' : e < z - 4 ? 'Se crede mai sigur decât e; se corectează zilnic.' : e > z + 4 ? 'E mai bun decât spune.' : 'Se ține de cuvânt.';
  return '<p>Când zice <b>' + cifre(z, 0) + '%</b>, ies pe plus <b>' + cifre(e, 0) + '%</b>. ' + cum + '</p><table class="t-vorba"><thead><tr><th scope="col">A zis</th><th aria-hidden="true"></th><th scope="col">A ieșit</th><th scope="col">Din</th></tr></thead><tbody>' + L.slice().sort((a, b) => b.n - a.n).slice(0, 6).sort((a, b) => a.zis_pct - b.zis_pct).map(x => '<tr data-k="v' + esc(x.de_la ?? x.zis_pct) + '"><td>' + cifre(x.zis_pct, 0, '%') + '</td><td>' + (x.n < PUTINE ? '' : masura(x.iesit_pct, x.zis_pct, 0, 100)) + '</td><td><b>' + (x.n < PUTINE ? '—' : cifre(x.iesit_pct, 0, '%')) + '</b></td><td>' + fmt(x.n, 0) + '</td></tr>').join('') + '</tbody></table>';
}
function randViu(c, x, unul) {     // o poziție: cât de sigur, cât riscă, levierul, de când e ținută, de ce, câștigul de acum. unul = toate-s ale aceluiași jucător, spus deasupra
  const t = sec(x.deschisa_la), o = nr(x.orizont_s) ? durata(1000 * x.orizont_s) : '', pb = v => cifre(v / 100, 1, '%'), aproape = nr(x.lichidare_pb) && !(x.stop_pb < x.lichidare_pb);
  const mai = [nr(x.stop_pb) ? 'Stop la ' + pb(x.stop_pb) + '.' : '', aproape ? 'Lichidare la ' + pb(x.lichidare_pb) + '.' : ''].filter(Boolean).join(' ');
  return '<tr data-k="' + esc([x.piata, x.sens, x.jucator, t].join()) + '"><td class="v-nume">' + piataVie(x.piata) + '</td>' + celSig(x) + cel('v-risc', 'riscă din cont', x.risc_pct > 0 && x.risc_pct < .01 ? '&lt;0,01%' : cifre(x.risc_pct, x.risc_pct >= 10 ? 1 : 2, '%')) + celLev(x) +
    cel('v-tine', 'ținută de', deLa(t) + (o ? t && Date.now() - t > 1000 * x.orizont_s ? '<small class="voia">voia ' + o + '</small>' : '<small>din ' + o + '</small>' : '')) + '<td class="n v-rez">' + rez(x.net) + '</td><td class="v-dece"><span class="v-sens">' + sensPoz(x.sens) + ' <span class="n">' + usd(x.usd, x.usd > 0 && x.usd < 1 ? 2 : 0) + '</span>.</span> ' +
    (x.jucator && !unul ? '<b>' + esc(numeJuc(c, x.jucator)) + ':</b> ' : '') + (x.de_ce ? esc(motivOm(x.de_ce)) : !mai ? (unul ? 'Motivul' : 'motivul') + ' nu a fost scris.' : '') + (mai ? ' <span class="sters">' + mai + '</span>' : '') + '</td></tr>';
}
const cel = (cl, et, v) => '<td class="n ' + cl + '" data-e="' + et + '">' + v + '</td>', celLev = x => cel('v-lev', 'levier', cifre(x.levier, nr(x.levier) && Number.isInteger(x.levier) ? 0 : 1, '×'));
const celSig = x => cel('v-sig', 'siguranță', nr(x.siguranta_pct) ? '<b>' + cifre(x.siguranta_pct, 0, '%') + '</b><span class="put" aria-hidden="true"><i style="width:' + Math.max(0, Math.min(100, x.siguranta_pct)).toFixed(0) + '%"></i></span>' : '—');
function randIntreg(c, x, unul) {     // o tranzacție întreagă, de la deschidere la închidere, oricâte umpleri a avut
  const t = sec(x.inchisa_la), nou = t && MOD.curajos.vazut && t > MOD.curajos.vazut;
  return '<tr data-k="' + esc(['i', x.piata, x.sens, x.jucator, x.deschisa_la, x.inchisa_la].join()) + '"' + (nou ? ' class="nou"' : '') + '><td class="v-nume">' + piataVie(x.piata) + '</td>' + celSig(x) + cel('v-risc', 'USD', cifre(x.usd, 0)) + celLev(x) + cel('v-tine', 'a ținut', nr(x.deschisa_la) ? durata(1000 * (x.inchisa_la - x.deschisa_la), true) : '—') +
    '<td class="n v-rez">' + rez(x.net) + '</td><td class="v-dece"><span class="v-sens">' + sensPoz(x.sens) + ' închisă <time title="' + cand(t) + '">' + (Date.now() - t < 60000 ? 'chiar acum' : 'acum ' + durata(Date.now() - t, true)) + '</time>' + (x.buc > 2 ? ', din ' + numar(x.buc, 'o umplere', 'umpleri') : '') + '.</span> ' +
    (x.jucator && !unul ? '<b>' + esc(numeJuc(c, x.jucator)) + ':</b> ' : '') + (x.de_ce ? esc(unul ? Maj(motivOm(x.de_ce)) : motivOm(x.de_ce)) : (unul ? 'Motivul' : 'motivul') + ' nu a fost scris.') + '</td></tr>';
}
const capViu = tr => '<thead><tr><th scope="col">Piața</th><th scope="col" title="Cât de probabil e să iasă pe plus, după costuri">Siguranță</th><th scope="col"' + (tr ? '>USD' : ' title="Cât din cont se duce dacă iese prost">Riscă<br>din cont') + '</th><th scope="col" title="De câte ori e poziția mai mare decât banii puși deoparte pentru ea">Levier</th><th scope="col">' + (tr ? 'A ținut' : 'Ținută de') + '</th><th scope="col">' + (tr ? 'Rezultat' : 'Acum') + '</th><th scope="col" class="v-dece">De ce</th></tr></thead>';
const maiMult = (k, n, cat, text, ingust = cat) => n > ingust ? '<p class="mai' + (n > cat ? '' : ' la-ingust') + '"><button type="button" class="leg" data-act="toate" data-v="' + k + '" aria-expanded="' + !!S.toate[k] + '">' + (S.toate[k] ? 'Arată mai puține' : text) + '</button></p>' : '';
const faraClaude = (c, L) => claudeTr(c) ? L.filter(x => x.jucator !== 'claude') : L;      // ale lui au locul lor, mai sus
const pozVii = c => faraClaude(c, lista(c.pozitii)).slice().sort((a, b) => (nr(b.net) ? b.net : -1e9) - (nr(a.net) ? a.net : -1e9) || (b.usd || 0) - (a.usd || 0)), POZ_SUS = 8, unJuc = L => L.length > 1 && L[0].jucator && L.every(x => x.jucator === L[0].jucator) ? L[0].jucator : '';
function siguranteLor(P) {       // „de ce intră pe ceva mai slab decât datul cu banul?”: răspunsul, cu cifrele de acum
  const D = P.filter(p => p.jucator === 'directia'), s = D.map(p => p.siguranta_pct).filter(nr).map(Math.round), a = Math.min(...s), b = Math.max(...s), sub = s.some(x => x < 50);
  return s.length > 4 && b <= 56 ? (D.length === P.length ? 'Luată singură, fiecare are' : 'Cele puse de Direcția au, luate una câte una,') + ' șanse aproape ca la datul cu banul (' + (a === b ? '' : a + '–') + b + '%); contează toate la un loc.' + (sub ? ' Cele sub 50% țin echilibrul dintre LONG și SHORT.' : '') : sub ? 'Cele sub 50% nu ar merita singure; țin echilibrul dintre LONG și SHORT.' : '';
}
function pozitiiVii(c) {
  const P = pozVii(c), n = POZ_SUS, unul = unJuc(P), spus = [P.length > 1 ? 'De la cel mai mare câștig la cea mai mare pierdere.' : '', unul ? 'Toate sunt puse de ' + numeJuc(c, unul) + '.' : '', siguranteLor(P)].filter(Boolean).join(' ');
  return '<section class="v-poz"><h2>Ce ține și de ce</h2>' + (spus ? '<p class="sters">' + esc(spus) + '</p>' : '') + (P.length ? '<table class="t-viu' + (S.toate.poz ? ' toate' : '') + '">' + capViu(false) + '<tbody>' + (S.toate.poz ? P : P.slice(0, n)).map(p => randViu(c, p, unul)).join('') + '</tbody></table>' + maiMult('poz', P.length, n, 'Vezi toate cele ' + numar(P.length, 'o poziție', 'poziții'), 5) : '<p class="liber">' + (c.stare === 'incalzire' ? 'Prima poziție apare după ce strânge prețuri câteva minute.' : 'Când intră undeva, aici vezi cât de sigur e, cât riscă și de ce.') + '</p>') + '</section>';
}
// Cât aduce o poziție lăsată până la capăt. Cifrele din studiu: cercetare/orchestrator/directia_mare/rezultat_capital.json, 10.000 USD, 12.016 poziții.
function masuraVii(c) {
  const m = (c.intregi || {}).masura || {}, A = lista(m.ale).filter(x => x.n > 0); if (!A.length && !(m.taiate > 0)) return '';
  const q = (x, p) => { const t = (Array.isArray(x.praguri) ? x.praguri : []).find(y => y[0] === p) || [p, 0, 0]; return t[1] || t[2] ? '<b class="plus">' + t[1] + '</b> / <b class="minus">' + t[2] + '</b>' : '0'; };
  return '<section class="v-masura" id="s-masura"><h2>Cât aduce o poziție încheiată</h2>' +
    (A.length ? '<table class="t-masura"><thead><tr><th>Cine</th><th>Încheiate</th><th>Obișnuit</th><th>Peste 20 USD</th><th>Peste 100 USD</th></tr></thead><tbody>' + A.map(x => '<tr><td>' + esc(numeJuc(c, x.id)) + (x.id === 'plasa' && (c.conduce || {}).nimeni ? '<small>oprită</small>' : '') + '</td><td>' + fmt(x.n, 0) + '</td><td>' + usd(x.obisnuit, x.obisnuit < 10 ? 1 : 0) + '</td><td>' + q(x, 20) + '</td><td>' + q(x, 100) + '</td></tr>').join('') + '</tbody></table><p class="sters">Obișnuit: jumătate din poziții au ieșit cu mai mult de atât, în plus sau în minus. La praguri, întâi câte pe plus, apoi câte pe minus.</p>' : '') +
    '<p class="sters">' + (m.taiate > 0 ? (m.taiate === 1 ? 'Fără o poziție tăiată' : 'Fără cele ' + numar(m.taiate, '', 'poziții tăiate')) + ' când s-a schimbat suma de pornire, înainte să-și arate rezultatul. De acum contul nu se mai resetează. ' : '') + 'Direcția ține o poziție cam 7 zile. În studiu, la 10.000 USD, 44 din 100 s-au închis la peste 20 USD, în plus sau în minus, și 14 din 100 la peste 100.</p></section>';
}
const cheiaT = x => [x.piata, x.sens, x.jucator].join();
function tranzactiiVii(c) {
  const I = c.intregi || {}, L = faraClaude(c, lista(I.mari)), M = I.mici || {}, unul = unJuc(L), n = 10, U = lista(M.lista), ale = M.ale || [], des = S.toate.mici;
  const mici = M.umpleri > 0 ? '<div class="v-mici"><p><button type="button" class="leg" data-act="toate" data-v="mici" aria-expanded="' + !!des + '">' + numar(M.umpleri, 'o umplere mică', 'umpleri mici') + (ale.length === 1 && ale[0] === 'plasa' ? ' ale plasei' : '') + '</button>, împreună ' + rez(M.net) + '. <span class="sters">Azi, fiecare tranzacție sub 1 USD.</span></p>' +
    (des ? '<ol>' + U.map(x => '<li data-k="' + esc(['m', x.piata, x.jucator, x.deschisa_la, x.inchisa_la].join()) + '"><span>' + esc(piataScurt(x.piata)) + '</span>' + sensPoz(x.sens) + '<time>' + ora(sec(x.inchisa_la)) + '</time>' + rez(x.net, '') + '</li>').join('') + '</ol>' + (M.n > U.length ? '<p class="sters">Ultimele ' + U.length + ' din ' + fmt(M.n, 0) + '.</p>' : '') : '') + '</div>' : '';
  return '<section class="v-tr"><h2>Ultimele tranzacții</h2>' + (unul ? '<p class="sters">Toate sunt făcute de ' + esc(numeJuc(c, unul)) + '.</p>' : '') + mici + (L.length ? '<table class="t-viu' + (S.toate.tr ? ' toate' : '') + '">' + capViu(true) + '<tbody>' + (S.toate.tr ? L : L.slice(0, n)).map(x => randIntreg(c, x, unul)).join('') + '</tbody></table>' + maiMult('tr', L.length, n, 'Vezi ultimele ' + numar(L.length, 'o tranzacție', 'tranzacții'), 5) : '<p class="liber">' + (mici ? 'Nicio tranzacție încheiată cu peste 1 USD.' : 'Prima tranzacție încheiată apare aici, cu rezultatul și motivul ei.') + '</p>') + '</section>';
}
// ---- Acasă: tranzacțiile lui Claude ---------------------------------------------------------------------------------------------------------
const claudeTr = c => lista((c || {}).jucatori).find(x => x.id === 'claude' && x.loc) || null;
const IESIRE = { stop: 'la stop', tinta: 'la țintă', orizont: 'la termen', cerut: 'închisă de Claude', viata: 'închisă odată cu viața contului', scoasa: 'contract scos de bursă' };
function pozClaude(x) {          // o poziție a lui: câți bani e acum, cu cifră mare, și unde stă prețul între stop și țintă
  const s = x.sens === 'SHORT' ? -1 : 1, tot = x.stop_pct + x.tinta_pct, la = v => Math.max(0, Math.min(100, 100 * (v + x.stop_pct) / tot)), r = 100 * s * (x.acum / x.pret - 1), a = la(Math.min(r, 0)), b = la(Math.max(r, 0)), pana = sec(x.pana_la);
  return '<li data-k="ct' + esc(x.id) + '"><div class="ct-cap"><h3>' + piataVie(x.piata) + ' ' + sensPoz(x.sens) + '</h3><p class="ct-bani">' + rez(x.net, MIC + 'USD', 0) + '</p></div><p class="ct-suma"><b>' + usd(x.usd, 0) + '</b>, levier ' + cifre(x.levier, 1, '×') + '<span class="sters">De ' + deLa(sec(x.deschisa_la)) + (x.se_inchide ? ', se închide acum' : pana > Date.now() ? ', cel mult încă ' + durata(pana - Date.now(), true) : '') + '</span></p>' +
    (nr(r) && tot > 0 ? '<div class="ct-drum" aria-hidden="true"><i' + (r < 0 ? ' class="minus"' : '') + ' style="left:' + a.toFixed(1) + '%;width:' + (b - a).toFixed(1) + '%"></i><b style="left:' + la(0).toFixed(1) + '%"></b><u style="left:' + la(r).toFixed(1) + '%"></u></div>' : '') +
    '<div class="ct-lim"><span>Stop ' + pret(x.stop) + ' <b class="minus">' + semnat(x.stop_usd, 0, MIC + 'USD') + '</b></span><span>Țintă ' + pret(x.tinta) + ' <b class="plus">' + semnat(x.tinta_usd, 0, MIC + 'USD') + '</b></span></div><p class="ct-motiv">' + (x.motiv ? esc(punct(String(x.motiv))) : 'Motivul nu a fost scris.') + '</p></li>';
}
function inchisaClaude(x) {
  const m = x.martor || {}, are = nr(m.net);
  return '<li data-k="ci' + esc(x.id) + '"><div class="ci-n">' + piataVie(x.piata) + ' ' + sensPoz(x.sens) + '</div><p class="ci-bani">' + rez(x.net, MIC + 'USD', 0) + '</p><p class="ci-cum">' + usd(x.usd, 0) + (nr(x.levier) ? ', ' + cifre(x.levier, 1, '×') : '') + ', ' + (IESIRE[x.iesire] || 'închisă') + ', ' + cand(sec(x.inchisa_la)) + ', după ' + durata(1000 * (x.inchisa_la - x.deschisa_la), true) + '</p>' +
    '<p class="ci-martor">martor ' + (m.sens ? (are ? rez(m.net, MIC + 'USD', 0) : nr(m.acum) ? 'încă deschis, ' + rez(m.acum, MIC + 'USD', 0) : 'încă deschis') : '—') + '</p><p class="ct-motiv">' + (x.motiv ? esc(punct(String(x.motiv))) : '') + '</p></li>';
}
function aleLuiClaude(c) {
  const j = claudeTr(c); if (!j) return ''; const P = lista(j.pozitii).slice().sort((a, b) => (b.net || 0) - (a.net || 0)), L = lista(j.inchise), q = j.socoteala || {}, o = j.loc || {}, m = q.martor || [0, 0, 0], n = 5, R = lista(j.refuzuri).filter(x => sec(x.t) > Date.now() - ZI)[0], fara = faraCl((viu('dirijor') || {}).claude || {}), el = (viu('dirijor') || {}).elev, eu = el && lista(el.istoric).filter(x => nr(x.nota)).pop();
  const cap = [P.length ? 'Ține ' + numar(P.length, 'o poziție', 'poziții') + ', ' + usd(o.usd, 0) + ' din cel mult ' + usd(o.usd_max, 0) + '; acum sunt la ' + rez(suma(P, x => x.net), MIC + 'USD', 0) + '.' : 'Nu ține nimic acum.', nr(o.azi_usd) && (P.length || L.length) ? 'Azi: ' + rez(o.azi_usd, MIC + 'USD', 0) + '.' : '', o.oprit_azi ? 'A atins pierderea maximă pe o zi, ' + usd(Math.abs(o.azi_min_usd), 0) + ': nu mai deschide până mâine.' : ''].filter(Boolean).join(' ');
  const cat = q.n > 0 ? '<p class="ct-soc">De la început: ' + numar(q.n, 'o tranzacție închisă', 'tranzacții închise') + ', ' + (q.plus === 1 ? 'una' : fmt(q.plus || 0, 0)) + ' pe plus, ' + rez(q.usd, MIC + 'USD', 0) + '. ' + (m[0] > 0 ? 'La ' + (m[0] === 1 ? 'una dintre ele' : fmt(m[0], 0) + ' dintre ele') + ', Claude a făcut ' + rez(m[1], MIC + 'USD', 0) + ', iar martorul, cu sensul tras la sorți, ' + rez(m[2], MIC + 'USD', 0) + '.' + (m[0] < 30 ? ' <span class="sters">Sub 30 de perechi nu se poate trage o concluzie.</span>' : '') : '<span class="sters">Fiecare se compară cu un martor: aceeași tranzacție, cu sensul tras la sorți.</span>') + '</p>' : '';
  return '<section class="ct" id="s-claude"><div class="ct-titlu"><h2>Tranzacțiile lui Claude</h2><p>' + cap + '</p></div>' + (el && Array.isArray(el.trepte) ? '<p class="ct-elev">Elevul lui, o rețea a noastră, învață din notele lui: treapta ' + el.treapta + ' din ' + el.trepte.length + ', „' + esc(String(el.trepte[el.treapta - 1]).toLowerCase()) + '”' + (eu ? ', nota ' + cifre(eu.nota, 1) + ' la ultimul examen' : '') + '. <a href="#creier" data-sari="s-elev">Vezi elevul</a></p>' : '') + (P.length ? '<ul class="ct-poz">' + P.map(pozClaude).join('') + '</ul>' : '<p class="liber">' + (fara ? 'Claude nu e conectat: <a href="#dirijor">conectează-l, la Dirijor</a>.' : 'Când intră undeva, aici vezi câștigul în bani, stopul, ținta și motivul.') + '</p>') +
    (R ? '<p class="sters">Ce nu s-a putut, ' + cand(sec(R.t)) + ': ' + esc(piataScurt(R.piata)) + (R.sens ? ' ' + R.sens : '') + ', ' + esc(punct(String(R.de_ce))) + '</p>' : '') +
    (L.length ? '<h3 class="ct-h">Închise</h3>' + cat + '<ol class="ct-inchise">' + (S.toate.ct ? L : L.slice(0, n)).map(inchisaClaude).join('') + '</ol>' + maiMult('ct', L.length, n, 'Vezi ultimele ' + numar(L.length, 'o tranzacție', 'tranzacții')) : '') + '</section>';
}
function zilele(c) {             // fiecare zi față de țintă; o zi ieșită din scară e tăiată sus și își poartă cifra
  const T = tintaZi(c), t = (viu('dirijor') || {}).tinta || {}, p = c.putere || {}, L = lista(c.zile).filter(z => z.zi && nr(z.net_pct)).sort((a, b) => a.zi < b.zi ? -1 : 1).slice(-30), A = L.map(z => Math.abs(z.net_pct)).sort((a, b) => a - b), lim = Math.max(3 * (T || .5), 1.2 * (A[Math.floor(.8 * (A.length - 1))] || 0)), sus = Math.max(1.4 * (T || .5), Math.min(lim, Math.max(0, ...L.map(z => z.net_pct)))), jos = Math.max(-lim, Math.min(0, ...L.map(z => z.net_pct))), Y = v => 100 * (sus - Math.max(jos, Math.min(sus, v))) / (sus - jos);
  const z = L.find(x => x.zi === S.zi) || L[L.length - 1], ziua = x => ziMic(laData(x.zi)), n = (e, v) => '<div><dt>' + e + '</dt><dd>' + v + '</dd></div>', put = nr(p.masurata) && nr(p.necesara_05);
  return '<section class="v-zile"><h2>Fiecare zi față de țintă' + (nr(T) ? ' <span class="sters"><i class="l-tinta"></i> ' + cifre(T, 1, '%') + ' pe zi</span>' : '') + '</h2>' + (L.length ? '<div class="zile" style="--n:' + L.length + '">' + (nr(T) ? '<span class="z-tinta" style="top:' + Y(T).toFixed(1) + '%"></span>' : '') + '<span class="z-zero" style="top:' + Y(0).toFixed(1) + '%"></span><ul>' + L.map(x => { const v = x.net_pct, a = Y(Math.max(0, v)), b = Y(Math.min(0, v)), taiat = v > sus || v < jos; return '<li data-k="' + esc(x.zi) + '" data-zi="' + esc(x.zi) + '"' + (x === z ? ' class="ales"' : '') + ' title="' + esc(ziua(x) + ': ' + semnat(x.net_usd, 2, MIC + 'USD') + ', ' + semnat(v, 2, '%')) + '"><i class="' + ton(v) + (taiat ? ' taiat' : '') + '" style="top:' + a.toFixed(1) + '%;height:' + Math.max(1.5, b - a).toFixed(1) + '%"></i></li>'; }).join('') + '</ul></div><p class="z-spus"><b>' + ziua(z) + '</b> ' + (z.zi === (c.cont || {}).zi && S.zi !== z.zi ? '<span class="sters">e încă în curs.</span>' : rez(z.net_usd) + ' ' + rez(z.net_pct, '%') + (nr(z.tranzactii) ? ' <span class="sters">din ' + numar(z.tranzactii, 'o tranzacție', 'tranzacții') + '</span>' : '')) + '</p>' : '<p class="liber">Prima zi întreagă apare aici mâine.</p>') +
    '<dl class="mic">' + (nr(t.masurat_7z_pct) ? n('Media pe zi, în 7 zile', rez(t.masurat_7z_pct, '%')) : '') + (nr(t.de_la_inceput_pct_zi) ? n('Media pe zi, de la început', rez(t.de_la_inceput_pct_zi, '%')) : '') + (put ? n('Puterea semnalelor, din cât cere ținta', masura(p.masurata, p.necesara_05) + '<b>' + cifre(p.masurata, 1) + '</b> din ' + cifre(p.necesara_05, 1)) : '') + '</dl>' + (p.text ? '<p class="sters">' + esc(punct(String(p.text).replace(/^Puterea se poate măsura/, 'Cât de bune sunt semnalele se poate măsura').replace(/^Puterea măsurată e/, 'Puterea semnalelor e').replace(/; până acum sunt 0\.?$/, '.'))) + '</p>' : '') + '<p class="sters">' + (t.explicatie && !(Date.now() - sec((c.viata || {}).pornita_la) < ZI) ? esc(punct(String(t.explicatie))) : 'Ținta e o direcție, nu o promisiune.') + '</p></section>';
}
const scurt = t => { const s = punct(String(t || '').trim()), i = s.search(/\. (?=[A-ZĂÂÎȘȚ])/); return i < 0 ? [s, ''] : [s.slice(0, i + 1), s.slice(i + 2)]; };      // prima propoziție și restul
function casierul(c) {           // ce ar face casierul și ce ar fi adus împărțirea lui: o socoteală din aceleași rezultate, nu un fapt, deci fără culoarea câștigului
  const k = c.casier || {}, m = k.martor || {}, Z = (Array.isArray(m.pe_zile) ? m.pe_zile : []).filter(z => Array.isArray(z) && laData(z[0])).slice(-14).reverse(), bani = v => semnat(v, 2, MIC + 'USD');
  return k.text ? '<p class="sters">' + esc(punct(String(k.text).replace(/^Casierul stă în umbră: /, 'Casierul, cel care împarte banii între jucători, e încă în probă: ').replace('numără zilele vii', 'numără zilele lucrate pe viu'))) + (m.text ? ' ' + esc(punct(String(m.text))) : '') + '</p>' + (Z.length ? '<details class="reguli" data-k="casier"><summary>Socoteala pe zile</summary><p>' +
    Z.map(z => ziMic(laData(z[0])) + ': ' + bani(z[1]) + ' cu împărțirea lui, ' + bani(z[2]) + ' cu cea de ' + (k.stare === 'conduce' ? 'dinainte' : 'azi')).join('<br>') + '</p></details>' : '') : '';
}
function cineAduce(c) {
  const L = lista(c.jucatori).slice().sort((a, b) => (nr(b.net_total) ? b.net_total : -1e18) - (nr(a.net_total) ? a.net_total : -1e18)), sus = Math.max(0, ...L.map(s => s.net_total || 0)), jos = Math.max(0, ...L.map(s => -(s.net_total || 0))), tot = sus + jos || 1, z = 100 * jos / tot;
  const bara = v => { if (!nr(v) || !rot(v, 2)) return ''; const w = 100 * Math.abs(v) / tot; return '<i class="' + ton(v) + '" style="left:' + (v < 0 ? z - w : z).toFixed(1) + '%;width:' + w.toFixed(1) + '%"></i>'; };
  return '<section class="v-juc"><h2>Cine aduce banii</h2>' + (L.length ? '<ul class="bare b-juc">' + L.map(j => '<li data-k="' + esc(j.id) + '"><span>' + esc(j.nume || j.id) + (j.pornit === false ? ' <span class="et">oprit</span>' : '') + '</span><span class="bara" aria-hidden="true">' + bara(j.net_total) + (jos ? '<b style="left:' + z.toFixed(1) + '%"></b>' : '') + '</span>' + rez(j.net_total) + '<small>' + esc(scurt(j.text)[0]) + (j.tranzactii_azi === 0 ? ' Azi, nicio tranzacție.' : nr(j.net_azi) && nr(j.tranzactii_azi) && rot(j.net_azi, 2) === rot(j.net_total, 2) ? ' Azi, ' + numar(j.tranzactii_azi, 'o tranzacție', 'tranzacții') + '.' : nr(j.net_azi) ? ' Azi ' + rez(j.net_azi) + (nr(j.tranzactii_azi) ? ' din ' + numar(j.tranzactii_azi, 'o tranzacție', 'tranzacții') : '') + '.' : '') + '</small>' + (scurt(j.text)[1] ? '<details class="reguli" data-k="j' + esc(j.id) + '"><summary>Mai mult</summary><p>' + esc(scurt(j.text)[1]) + '</p></details>' : '') + '</li>').join('') + '</ul>' : '<p class="liber">Jucătorii apar după pornire.</p>') + casierul(c) + '</section>';
}
function vietile(c) {
  const v = c.viata || {}, L = lista(c.vieti).slice().sort((a, b) => (b.nr || 0) - (a.nr || 0)), de = sec(v.pornita_la);
  return '<section class="v-vieti"><h2>Viețile contului</h2><p>' + (nr(v.nr) ? 'E la viața <b>' + v.nr + '</b>' : 'Viața de acum') + (de ? ', pornită ' + cand(de) : '') + (nr(v.capital_start) ? ' cu ' + usd(v.capital_start, 0) : '') + '. ' + (!L.length ? 'Dacă se golește, aici scrie de ce și ce a învățat; apoi pornește alta.' : nr((c.cont || {}).net_toate_vietile) ? 'În toate viețile la un loc: ' + rez(c.cont.net_toate_vietile) + '.' : '') + '</p>' + (S.toate.vieti ? L : L.slice(0, 4)).map((x, i) => { const a = sec(x.de_la), b = sec(x.pana_la); return '<details class="viata" data-k="viata' + esc(x.nr) + '"' + (i ? '' : ' open') + '><summary><b>Viața ' + esc(x.nr) + '</b><span class="n">' + (nr(x.final) ? 'încheiată la ' + usd(x.final, 0) : '—') + '</span></summary>' + (a && b ? '<p class="sters">A ținut ' + durata(b - a, true) + (nr(x.maxim) ? ' și a urcat până la ' + usd(x.maxim, 0) : '') + '.</p>' : '') + '<p>' + (x.motiv ? esc(punct(Maj(String(x.motiv).trim()))) : 'Motivul nu a fost scris.') + '</p>' + (x.lectie ? '<p><b>Lecția:</b> ' + esc(punct(String(x.lectie).trim())) + '</p>' : '') + '</details>'; }).join('') + maiMult('vieti', L.length, 4, 'Vezi toate cele ' + numar(L.length, 'o viață', 'vieți')) + '</section>';
}
const acasaCurajos = c => erouCurajos(c) + aleLuiClaude(c) + acumCurajos(c) + '<div class="registru r-viu">' + pozitiiVii(c) + '<div>' + masuraVii(c) + tranzactiiVii(c) + '</div></div><div class="registru r-viu3">' + zilele(c) + cineAduce(c) + vietile(c) + '</div>';

// ---- curba contului față de Bitcoin sau de țintă ------------------------------------------------------------------------------------------------------
let C = null;
function pasFrumos(x) { const p = 10 ** Math.floor(Math.log10(x)), r = x / p; return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * p; }
function curba() {
  const el = $('curba'), D = dateCurba(); if (!el || !S.d && !D.altul) return; const W = el.clientWidth, H = el.clientHeight; if (W < 40) return;
  const w = fereastra(D, Math.max(60, Math.min(480, Math.round(W / 2.5)))), ch = [contul(), W, ...(!w ? ['gol'] : [H, w.st, w.sf, w.lc.length, w.c[w.c.length - 1], w.bp[w.bp.length - 1], S.per])].join();
  if (el.__ch === ch) return; el.__ch = ch; C = null;
  if (!w) { el.innerHTML = '<p class="curba-gol">' + (D.altul ? 'Curba apare după primele minute de lucru.' : D.stare === 'ruleaza' && !serie(D.curba).length ? 'Curba contului nu a fost scrisă încă.' : 'Curba apare după primele ore de lucru.') + '</p>'; el.setAttribute('aria-label', 'Graficul contului: încă fără date'); return; }
  const R = 58, B = 26, SUS = 8, toate = [0, ...w.lc.map(p => p[1]), ...w.lb.map(p => p[1])]; let jos = Math.min(...toate), sus = Math.max(...toate); const pas = pasFrumos(Math.max(sus - jos, .05) / 3.2);
  jos -= pas * .25; sus += pas * .25;
  const X = t => (t - w.st) / (w.sf - w.st) * (W - R), Y = p => SUS + (sus - p) / (sus - jos) * (H - B - SUS), z = pas < .1 ? 2 : pas < 1 ? 1 : 0, cale = L => L.map(p => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L');
  let h = '';
  for (let p = Math.ceil(jos / pas) * pas; p <= sus + 1e-9; p += pas) { const y = Y(p).toFixed(1), zero = Math.abs(p) < pas / 1e3; h += '<line class="' + (zero ? 'zero' : 'grila') + '" x1="0" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '"/><text x="' + (W - R + 8) + '" y="' + (+y + 5) + '">' + semnat(zero ? 0 : p, z, '%') + '</text>'; }
  const n = Math.max(2, Math.min(7, Math.floor((W - R) / 130))), lung = w.sf - w.st, et = t => lung <= 2 * ZI ? ora(t) : ziMic(t); let ultim = '';
  for (let i = 0; i < n; i++) { const t = w.st + lung * (i + .5) / n, e = et(t); if (e !== ultim) h += '<text class="ax" text-anchor="middle" x="' + X(t).toFixed(1) + '" y="' + (H - 6) + '">' + e + '</text>'; ultim = e; }
  if (w.btc) h += '<clipPath id="peste"><path d="M0 0L' + cale(w.lb) + 'L' + (W - R) + ' 0Z"/></clipPath><path class="avans" clip-path="url(#peste)" d="M0 ' + H + 'L' + cale(w.lc) + 'L' + (W - R) + ' ' + H + 'Z"/><path class="linie btc' + (D.altul ? ' tinta' : '') + '" d="M' + cale(w.lb) + '"/>';
  h += '<path class="linie cont" d="M' + cale(w.lc) + '"/>';
  const u = w.t.length - 1, punct = (cl, p) => '<circle class="' + cl + '" r="5" cx="' + (W - R) + '" cy="' + Y(p).toFixed(1) + '"/>';
  h += (w.btc && !D.altul ? punct('btc', w.bp[u]) : '') + punct('cont', w.cp[u]) + '<g class="cr" visibility="hidden"><line y1="' + SUS + '" y2="' + (H - B) + '"/>' + (w.btc ? '<circle class="btc' + (D.altul ? ' tinta' : '') + '" r="5"/>' : '') + '<circle class="cont" r="5"/></g>';
  const rt = [0, .25, .5, .75, 1].map(q => Math.round(q * u));
  el.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '" aria-hidden="true">' + h + '</svg><div class="nota" hidden></div>';
  el.setAttribute('aria-label', 'Contul față de ' + (D.altul ? 'țintă' : 'Bitcoin') + ', ' + w.text + '. ' + rt.map(i => cand(w.t[i]) + ': contul ' + semnat(w.cp[i], 2, '%') + (w.btc ? ', ' + w.altul + ' ' + semnat(w.bp[i], 2, '%') : '')).join('; ') + '.');
  C = { w, X, Y, W, i: u, g: el.querySelector('.cr'), nota: el.querySelector('.nota') };
}
function arata(i) {
  if (!C) return; const w = C.w; i = Math.max(0, Math.min(w.t.length - 1, i)); C.i = i; const x = C.X(w.t[i]);
  C.g.setAttribute('visibility', 'visible'); const l = C.g.querySelector('line'); l.setAttribute('x1', x); l.setAttribute('x2', x);
  for (const [cl, L] of [['btc', w.bp], ['cont', w.cp]]) { const p = C.g.querySelector('.' + cl); if (p) { p.setAttribute('cx', x); p.setAttribute('cy', C.Y(L[i])); } }
  C.nota.innerHTML = '<small>' + cand(w.t[i]) + '</small><span><i class="l-cont"></i><b>' + usd(w.c[i]) + '</b> ' + semnat(w.cp[i], 2, '%') + '</span>' + (w.btc ? '<span><i class="' + (w.altul === 'Bitcoin' ? 'l-btc' : 'l-tinta') + '"></i>' + w.altul + ' ' + semnat(w.bp[i], 2, '%') + '</span>' : '');
  C.nota.hidden = false; const lat = C.nota.offsetWidth; C.nota.style.left = Math.max(0, Math.min(C.W - lat, x > C.W / 2 ? x - lat - 14 : x + 14)) + 'px';
}
const ascunde = () => { if (C) { C.g.setAttribute('visibility', 'hidden'); C.nota.hidden = true; } };

const prudent = () => viu('curajos') ? ' ' + et('contul prudent') : '';      // cu două conturi, ecranele celui prudent o spun
// ---- Portofoliu --------------------------------------------------------------------------------------------------------------------------
const ORD_P = { nume: ['Piața', p => String(p.nume || p.piata), 1], sens: ['Sens', p => sensul(p.sens), 1], valoare: ['Valoare', p => p.valoare_usd], castig: ['Câștig, USD', p => p.castig_usd], procent: ['Câștig, %', p => p.castig_pct], vechime: ['Deschisă de', p => nr(p.de_la) ? -p.de_la : null] };
function ordoneaza(L, O, f) {
  const k = (O[f.ord] || Object.values(O)[0])[1], s = f.jos ? -1 : 1;
  return L.slice().sort((a, b) => { const x = k(a), y = k(b), gx = x == null || x !== x, gy = y == null || y !== y; if (gx || gy) return gx - gy; return s * (typeof x === 'string' ? x.localeCompare(y, 'ro') : x - y); });
}
const cap = (act, f, O, k, cl = '') => '<th scope="col"' + (cl ? ' class="' + cl + '"' : '') + (f.ord === k ? ' aria-sort="' + (f.jos ? 'descending' : 'ascending') + '"' : '') + '><button type="button" data-act="' + act + '" data-v="' + k + '">' + O[k][0].split(',')[0] + '<span class="sag" aria-hidden="true">' + (f.ord === k ? f.jos ? '▼' : '▲' : '') + '</span></button></th>';
function fasie(d) {              // numai ce nu e pe Acasă: valoarea contului, câștigul pe zi și scăderea stau acolo
  const c = d.cont || {}, P = lista(d.pozitii), g = P.length && P.some(p => nr(p.castig_usd)) ? suma(P, p => p.castig_usd) : null, x = (n, v, s) => '<div><dt>' + n + '</dt><dd>' + v + '</dd><dd class="sub">' + s + '</dd></div>', B = lista(d.burse).filter(b => nr(b.bani_usd) && rot(b.bani_usd, 2) > 0);
  const an = 'atât se poate legăna contul într-un an obișnuit', a = c.risc_tinta_acum_pct, i = c.risc_marime_intreaga_pct, r = v => cifre(v, Math.abs(v) < 10 && !Number.isInteger(v) ? 1 : 0, '%');
  const risc = nr(i) ? nr(a) ? x('Risc acum', r(a), an + (a < .8 * i ? '; la mărime întreagă ar fi circa ' + cifre(i, 0, '%') : '')) : x('Risc la mărime întreagă', r(i), an + '; se umple treptat, după prima decizie') : x('Risc țintit', cifre(a ?? c.risc_tinta_pct, 0, '%'), an + (nr(a) && nr(c.risc_tinta_pct) && Math.round(a) < Math.round(c.risc_tinta_pct) ? '; limita e ' + cifre(c.risc_tinta_pct, 0, '%') : ''));
  return '<dl class="fasie">' + x('Câștigul pozițiilor deschise', rez(g), 'se schimbă până la închidere') + x('Bani în poziții', cifre(c.expunere_bruta_pct, 0, '%'), 'din valoarea contului, adică levier ' + cifre(c.levier, 2, '×')) + risc +
    (B.length > 1 ? x('Banii pe burse', '<ul class="pe-burse">' + B.map(b => '<li>' + esc(b.nume || b.id) + ' ' + usd(b.bani_usd, 0) + '</li>').join('') + '</ul>', 'cu ' + B.map(b => cifre(b.deschis_usd, 0)).join(' și ') + ' USD în poziții') : '') + '</dl>' + note(d) + inghetate(d, new Set(P.map(p => p.piata)));
}
function note(d) {               // fapte despre cont, scrise în registru: miezul se vede, restul se deschide
  return lista(d.note).filter(x => x.text).map(x => { const t = String(x.text), i = t.indexOf(': '), cap = i > 20 && i < 220 ? t.slice(0, i) + '.' : '', rest = cap ? Maj(t.slice(i + 2)) : t; return cap ? '<details class="nota-cont" data-k="nota' + esc(x.la) + '"><summary>' + esc(cap) + '</summary><p>' + esc(rest) + (candva(x.la) ? ' Scris ' + cand(x.la) + '.' : '') + '</p></details>' : '<p class="nota-cont">' + esc(rest) + '</p>'; }).join('');
}
const din = t => { const s = cand(t); return (/^(azi|ieri|mâine)/.test(s) ? 'de ' : 'din ') + s; };
function inghetate(d, tinute) {  // un preț oprit la ultima valoare sigură se spune acolo unde se vede cifra lui; `tinute` = numai piețele acestea
  const L = lista(d.inghetate).filter(x => x.piata && (!tinute || tinute.has(x.piata))); if (!L.length) return '';
  return '<p class="anunt in-pagina">' + icon('atentie') + '<span><b>' + L.map(x => esc(x.piata) + ' stă la ' + pret(x.pret_sigur) + ' USD' + (candva(x.de_la) ? ', prețul ' + din(x.de_la) : '')).join('; ') + '.</b> ' + esc(punct(L[0].motiv || 'Prețul a sărit brusc și încă nu se știe de ce.')) + '</span></p>';
}
function deCe(d, p) {             // câte un rând pe sursă: cine, cât din poziție, de ce
  const M = motive(d, p), pc = w => nr(w) && M.length > 1 ? ' (' + cifre(100 * w, 0) + '%)' : ''; if (!M.length) return motiv('') + '<small>' + esc(surseText(d, p.surse) || 'sursa nu a fost scrisă') + '</small>';
  if (!M[0].n) return esc(M[0].t) + '<small>' + esc(surseText(d, p.surse) || 'sursa nu a fost scrisă') + '</small>';
  return M.map(x => '<p><b>' + esc(x.n) + '</b>' + pc(x.w) + (x.t ? ': ' + esc(x.t[0].toLowerCase() + x.t.slice(1)) : ' crede invers, de aceea poziția e mai mică.') + '</p>').join('');
}
function randPozitie(d, p) {
  return '<tr data-k="' + esc(p.piata + p.sens) + '"><td class="c-nume"><a href="#piete/' + encodeURIComponent(p.piata) + '">' + numePiata(p) + '</a></td><td class="c-sens">' + sensPoz(p.sens) + '<small>de ' + deLa(p.de_la) + '</small></td><td class="c-val n">' + usd(p.valoare_usd, 0) + '<small>' + cifre(p.pondere_pct, 1, '%') + ' din cont</small></td><td class="c-pret n">' + pret(p.pret) + '<small>intrare ' + pret(p.pret_intrare) + '</small></td>' +
    '<td class="c-cas n">' + rez(p.castig_usd) + '<small>' + rez(p.castig_pct, '%') + '</small></td><td class="c-timp n">' + deLa(p.de_la) + '</td><td class="c-motiv">' + deCe(d, p) + '</td></tr>';
}
function portofoliu(d) {
  if (d.stare === 'nepornit') return gol('Portofoliu', 'Contul AI pornește după ce sursele trec verificarea. Aici vor sta pozițiile deschise, ordinele care așteaptă, tranzacțiile închise și costurile.', '<li><a href="/arhiva#portofoliu">Portofoliul vechi</a><span>contul de simulare de până acum, în Arhivă</span></li>', 'Cum se citește',
    '<dl class="roluri"><div><dt>' + sens('LONG') + '</dt><dd>câștigă dacă prețul urcă</dd></div><div><dt>' + sens('SHORT') + '</dt><dd>câștigă dacă prețul scade</dd></div><div><dt>Levier</dt><dd>de câte ori mai mulți bani stau în poziții decât are contul</dd></div><div><dt>Finanțare</dt><dd>suma pe care o plătesc sau o primesc pozițiile, la fiecare oră, pe Kraken</dd></div></dl>');
  const f = S.poz, P = lista(d.pozitii), ids = [...new Set(P.flatMap(idSurse))], nL = P.filter(p => sensul(p.sens) === 'LONG').length, nH = P.filter(p => sensul(p.sens) === 'SHORT').length;
  if (f.sursa && !ids.includes(f.sursa)) f.sursa = '';
  const V = ordoneaza(P.filter(p => (!f.sens || sensul(p.sens) === f.sens) && (!f.sursa || idSurse(p).includes(f.sursa))), ORD_P, f), O = lista(d.ordine), I = lista(d.inchise).slice().sort((a, b) => (b.inchis || 0) - (a.inchis || 0));
  const cuJur = miscari(d), salt = [['s-poz', numar(P.length, 'o poziție', 'poziții')], ...(cuJur ? [['s-jur', 'jurnalul'], ['s-cost', 'costuri'], ['s-ord', numar(O.length, 'un ordin', 'ordine')]] : [['s-ord', numar(O.length, 'un ordin', 'ordine')], ['s-inc', numar(I.length, 'o tranzacție închisă', 'tranzacții închise')], ['s-cost', 'costuri']])];
  let h = '<div class="capat"><h1>Portofoliu' + prudent() + '</h1><p class="salt">' + salt.map(([k, n]) => '<button type="button" data-act="salt" data-v="' + k + '">' + n + '</button>').join('') + '</p></div>' + fasie(d) + '<div class="r-port' + (cuJur ? ' cu-jur' : '') + '"><section id="s-poz" class="s-poz"><div class="cap-tab"><h2>Poziții deschise</h2>';
  if (P.length) h += '<div class="comut" role="group" aria-label="Sensul">' + buton('p-sens', '', 'Toate ' + P.length, !f.sens) + buton('p-sens', 'LONG', 'LONG ' + nL, f.sens === 'LONG') + buton('p-sens', 'SHORT', 'SHORT ' + nH, f.sens === 'SHORT') + '</div>' + alege('p-sursa', f.sursa, '', [['', 'Toate sursele'], ...ids.map(i => [i, numeSursa(d, i)])]) + alege('p-ord', f.ord, 'Ordinea', Object.entries(ORD_P).map(([k, v]) => [k, v[0]])).replace('class="alege"', 'class="alege numai-mic"');
  h += '</div>' + (V.length ? '<table class="tab t-poz"><caption class="ascuns">Pozițiile deschise</caption><thead><tr>' + cap('p-ord', f, ORD_P, 'nume') + cap('p-ord', f, ORD_P, 'sens') + cap('p-ord', f, ORD_P, 'valoare', 'n') + '<th scope="col" class="n">Preț acum</th>' + cap('p-ord', f, ORD_P, 'castig', 'n') + cap('p-ord', f, ORD_P, 'vechime', 'n') + '<th scope="col">De ce</th></tr></thead><tbody>' + V.map(p => randPozitie(d, p)).join('') + '</tbody></table>'
    : '<p class="liber">' + (P.length ? 'Nicio poziție nu se potrivește filtrului.' : d.stare === 'incalzire' ? 'Primele poziții apar după prima decizie' + (d.urmatoarea && nr(d.urmatoarea.la) ? ', ' + cand(d.urmatoarea.la) : '') + '.' : 'Contul nu ține nicio poziție.') + '</p>') + '</section>';
  h += '<section id="s-ord" class="s-ord"><h2>Ordine care așteaptă</h2>' + (O.length ? '<ul class="randuri">' + O.map(o => '<li data-k="' + esc(o.piata + o.sens + o.de_la) + '"><div><span class="r-nume"><b>' + esc(o.piata) + '</b></span><span class="r-sens">' + sensPoz(o.sens) + '</span><span class="n">' + usd(o.valoare_usd, 0) + '</span><span class="r-motiv">' + (o.fel && o.fel !== 'asteapta' ? esc(Maj(String(o.fel).replace(/_/g, ' '))) : 'Așteaptă prețul') + ' ' + pret(o.pret) + ', de ' + deLa(o.de_la) + '</span></div></li>').join('') + '</ul>' : '<p class="liber">Niciun ordin nu așteaptă.</p>') + '</section>';
  h += costuri(d) + (cuJur ? jurnalul(d, cuJur, I) + '</div>' : '<section id="s-inc" class="s-inc"><h2>Tranzacții închise</h2>' + (I.length ? '<ul class="randuri">' + I.slice(0, 60).map(x => '<li data-k="' + esc(x.piata + x.sens + x.inchis) + '"><div><span class="r-nume"><b>' + esc(x.piata) + '</b></span><span class="r-sens">' + sensPoz(x.sens) + '</span>' + rez(x.castig_usd) + '<span class="r-motiv">Închisă ' + cand(x.inchis) + (nr(x.deschis) && nr(x.inchis) ? ', ținută ' + durata(x.inchis - x.deschis, true) : '') + '. ' + motiv(x.motiv) + ' <span class="r-cost">Cost' + MIC + usd(x.cost_usd) + ', finanțare' + MIC + semnat(x.finantare_usd, 2, MIC + 'USD') + '.</span></span></div></li>').join('') + '</ul>' + (I.length > 60 ? '<p class="liber">Cele mai noi 60 din ' + I.length + '.</p>' : '') : '<p class="liber">Nicio tranzacție închisă încă.</p>') + '</section></div>');
  return h;
}
function jurnalul(d, J, I) {     // tot ce a cumpărat și a vândut contul, pe nopți; ultima noapte e deschisă
  const f = S.jurCe, grup = (L, i) => {
    const V = L.filter(x => !f || (f === 'c') === cumpara(x)), b = incasat(V), k = String(L[L.length - 1].la), des = S.jurDes[k] ?? i === 0; if (!V.length) return '';
    return '<details class="tura" data-k="t' + k + '" data-tura="' + k + '"' + (des ? ' open' : '') + '><summary><b>' + Maj(cand(L[L.length - 1].la)) + '</b><span>' + numar(V.length, 'o mișcare', 'mișcări') + '</span>' + (b == null ? '' : rez(b)) + '</summary><ul class="randuri">' + V.map(x => randMiscare(x, true)).join('') + '</ul></details>';
  };
  return '<section id="s-jur" class="s-inc"><div class="cap-tab"><h2>Jurnalul</h2>' + (J.length ? '<div class="comut" role="group" aria-label="Ce mișcări">' + [['', 'Toate'], ['c', 'Cumpărat'], ['v', 'Vândut']].map(([k, t]) => buton('j-ce', k, t, f === k)).join('') + '</div>' : '') + '</div>' +
    (I.length ? '<p class="sters">' + (I.length < 60 ? 'A încheiat ' + numar(I.length, 'o poziție', 'poziții') : 'Ultimele ' + I.length + ' de poziții încheiate') + ', cu ' + rez(incasat(I)) + ' după costuri.</p>' : '') + (J.length ? ture(J).map(grup).join('') + (J.length >= 120 ? '<p class="sters">Sunt cele mai noi ' + J.length + ' de mișcări.</p>' : '') : '<p class="liber">Prima mișcare apare după prima decizie.</p>') + '</section>';
}
function costuri(d) {
  const e = d.executie || {}, tot = nr(e.comisioane_usd) && nr(e.spread_usd) ? e.comisioane_usd + e.spread_usd : null, r = (n, v, s, cl = '') => '<div' + (cl ? ' class="' + cl + '"' : '') + '><dt>' + n + (s ? '<small>' + s + '</small>' : '') + '</dt><dd>' + v + '</dd></div>';
  return '<section id="s-cost" class="s-cost"><h2>Costuri</h2><dl class="cont-cost">' + r('Comisioane', usd(e.comisioane_usd)) + r('Diferența dintre cumpărare și vânzare', usd(e.spread_usd)) + r('Plătit în total', usd(tot), '', 'total') +
    r(nr(e.economisit_usd) && e.economisit_usd < 0 ? 'Așteptarea a costat în plus' : 'Economisit prin așteptare', usd(nr(e.economisit_usd) ? Math.abs(e.economisit_usd) : null), nr(e.asteptare_pct) ? cifre(e.asteptare_pct, 0) + '% din ' + (nr(e.tranzactii) ? numar(e.tranzactii, 'o tranzacție', 'tranzacții') : 'tranzacții') + ' au așteptat un preț mai bun' + ((e.asteptare || {}).text ? '. ' + esc(e.asteptare.text) : '') : esc((e.asteptare || {}).text || '')) +
    r('Finanțare', rez(e.finantare_usd), 'minus = plătită, plus = încasată' + (e.ore_finantare_lipsa > 0 ? '; lipsesc ' + cifre(e.ore_finantare_lipsa, 0) + ' ore, trecute cu zero' : '')) + r('Cost mediu pe tranzacție', cifre(nr(e.cost_mediu_pb) ? e.cost_mediu_pb / 100 : null, 3, '%'), 'din suma mutată') + '</dl></section>';
}

// ---- Piețe -------------------------------------------------------------------------------------------------------------------------------
const ORD_M = { nume: ['Piața', p => String(p.piata), 1], sens: ['Părerea AI', p => sensul(p.sens) || null, 1], putere: ['Putere', p => p.putere], zi: ['24 h', p => p.zi_pct] };
const cuGrafic = p => !S.perechi || S.perechi.has(p.piata);
function filtrate(d) {
  const f = S.pt, q = scoate(f.q).trim();
  return ordoneaza(lista(d.piete).filter(p => (!q || scoate(p.piata + ' ' + (p.nume || '')).includes(q)) && (!f.clasa || p.clasa === f.clasa) && (!f.ce || (f.ce === 'cont' ? p.in_cont : f.ce === 'fara' ? !sensul(p.sens) : sensul(p.sens) === f.ce))), ORD_M, f);
}
const putere = p => nr(p.putere) && sensul(p.sens) ? '<span class="put" title="Cât de puternic e semnalul, de la 0 la 100"><i class="' + sensul(p.sens).toLowerCase() + '" style="width:' + Math.round(100 * Math.min(1, Math.abs(p.putere))) + '%"></i></span>' + Math.round(100 * Math.abs(p.putere)) : '<span class="gol">—</span>';
function piete(d) {
  cereCreier();
  const T0 = lista(d.piete), f = S.pt, nu = d.stare === 'nepornit' || !T0.length, n = s => T0.filter(p => sensul(p.sens) === s).length, L = n('LONG'), H = n('SHORT'), cl = [...new Set(T0.map(p => p.clasa).filter(x => x && typeof x === 'string'))].sort();
  if (nu) return '<div class="capat"><h1>Piețe</h1><p>' + (d.stare === 'nepornit' ? 'Contul AI pornește după ce sursele trec verificarea. Atunci apare aici părerea lui despre fiecare piață. Graficele merg de pe acum.' : 'Lista piețelor apare după primul calcul al contului. Graficele merg de pe acum.') + '</p></div><div class="r-piete singur"><section class="fisa" data-k="fisa">' + graficul() + '</section></div>' + geometria();
  const V = filtrate(d), x = T0.find(p => p.piata === S.piata) || null;
  const rand = p => '<tr data-k="' + esc(p.piata) + '"' + (x === p || !S.piata && p.piata === S.implicita ? ' class="ales"' : '') + '><td class="c-nume"><a href="#piete/' + encodeURIComponent(p.piata) + '"' + (x === p ? ' aria-current="true"' : '') + '><b>' + esc(p.piata) + '</b></a>' + (p.in_cont ? ' <span class="et">în cont</span>' : '') + (altNume(p) ? '<small>' + esc(p.nume) + '</small>' : '') + '</td><td class="c-sens">' + sens(p.sens) + '</td><td class="c-put n">' + putere(p) + '</td><td class="c-pret n">' + pret(p.pret) + '</td><td class="c-zi n">' + semnat(p.zi_pct, 1, '%') + '</td><td class="c-motiv">' + (esc(motivPiata(d, p)) || '<span class="gol">—</span>') + '</td></tr>';
  return '<div class="capat"><h1>Piețe' + prudent() + '</h1><p>AI-ul ' + (T0.length > L + H ? 'urmărește ' : 'are acum o părere despre ') + numar(T0.length, 'o piață', 'piețe') + (L + H ? ': ' + L + ' LONG' + (T0.length > L + H ? ', ' + H + ' SHORT și ' + (T0.length - L - H) + ' fără părere.' : ' și ' + H + ' SHORT.') : '. Părerea despre fiecare apare după primul calcul.') + '</p></div><div class="r-piete' + (x ? ' cu-ales' : '') + '"><section class="m-lista"><div class="cap-tab"><label class="cauta">' + icon('cauta') + '<input type="search" id="q" data-act="m-q" value="' + esc(f.q) + '" placeholder="Caută piața" aria-label="Caută o piață" autocomplete="off"></label><div class="comut" role="group" aria-label="Părerea AI-ului">' +
    [['', 'Toate'], ['LONG', 'LONG'], ['SHORT', 'SHORT'], ...(T0.length > L + H ? [['fara', 'Fără părere']] : []), ['cont', 'În cont']].map(([k, t]) => buton('m-ce', k, t, f.ce === k)).join('') + '</div>' + (cl.length > 1 ? alege('m-clasa', f.clasa, '', [['', 'Toate felurile'], ...cl.map(c => [c, Maj(c)])]) : '') + alege('m-ord', f.ord, 'Ordinea', Object.entries(ORD_M).map(([k, v]) => [k, v[0]])).replace('class="alege"', 'class="alege numai-mic"') + '</div>' +
    (V.length ? '<table class="tab t-piete"><caption class="ascuns">Părerea AI-ului despre fiecare piață</caption><thead><tr>' + cap('m-ord', f, ORD_M, 'nume') + cap('m-ord', f, ORD_M, 'sens') + cap('m-ord', f, ORD_M, 'putere', 'n') + '<th scope="col" class="n">Preț</th>' + cap('m-ord', f, ORD_M, 'zi', 'n') + '<th scope="col">De ce</th></tr></thead><tbody>' + V.map(rand).join('') + '</tbody></table>' : '<p class="liber">Nicio piață nu se potrivește. Șterge căutarea sau alege „Toate”.</p>') + '</section>' +
    '<section class="fisa cu-lista" data-k="fisa" tabindex="-1" aria-label="Piața aleasă">' + fisa(d) + '</section></div>' + geometria();
}
function motivPiata(d, p) {      // de ce crede asta: poziția din cont, altfel sursa care ține piața în același sens; un motiv care spune invers nu se arată
  const z = lista(d.pozitii).find(x => x.piata === p.piata && sensul(x.sens) === sensul(p.sens)); if (z && z.motiv) return pescurt(d, z); if (/^Nu intră acum/.test(p.motiv || '')) return p.motiv;
  for (const s of [...surseIn(d, 'in_cont'), ...surseIn(d, 'in_exercitiu').filter(s => !s.alaturi && s.id !== 'formator')]) { const e = lista((s.exercitiu || {}).pozitii).find(x => x.piata === p.piata && sensul(x.sens) === sensul(p.sens) && x.motiv); if (e) return numeSursa(d, s.id) + (s.stare === 'in_cont' ? '' : ', în exercițiu') + ': ' + omeneste(e.motiv); }
  const spus = (/deci (LONG|SHORT)/.exec(p.motiv || '') || [])[1]; return spus && spus !== sensul(p.sens) ? '' : omeneste(p.motiv || '');
}
function fisa(d) {
  const T0 = lista(d.piete), p = T0.find(x => x.piata === (S.piata || S.implicita)), z = p && lista(d.pozitii).find(x => x.piata === p.piata);
  if (!p) return S.piata ? '<a class="inapoi" href="#piete">Toate piețele</a><p class="liber">Contul AI nu urmărește piața „' + esc(S.piata) + '”.</p>' : graficul();
  return '<a class="inapoi" href="#piete">Toate piețele</a><h2 class="fisa-nume">' + numePiata(p) + '</h2><p class="fisa-pret"><b>' + pret(p.pret) + '</b> USD <span>' + semnat(p.zi_pct, 1, '%') + ' în 24 h</span></p><p class="fisa-parere">' + sens(p.sens) + (nr(p.putere) && sensul(p.sens) ? ' <span>putere ' + Math.round(100 * Math.abs(p.putere)) + ' din 100</span>' : '') + '</p>' +
    (z ? '<p class="fisa-cont">În cont: ' + usd(z.valoare_usd, 0) + ', acum ' + rez(z.castig_usd) + '.</p><div class="fisa-dece">' + deCe(d, z) + '</div>' : '<p>' + (esc(punct(Maj(motivPiata(d, p)))) || 'Motivul nu a fost scris.') + '</p><p class="fisa-cont">Contul nu ține această piață acum.</p>') + graficul();
}
/* Creierul geometric: formele proaspete, desenate pe barele lor. Două linii la canal, pană, dreptunghi și triunghi; o linie la trend; orizontală la suport și rezistență; un chenar la lumânări; altfel drumul prin puncte */
function desenForma(x) {
  const B = x.bare, W = 320, H = 156, n = B.length, V = [...B.flatMap(b => [b[1], b[2]]), ...x.puncte.map(p => p[1])], a = Math.min(...V), z = Math.max(...V), d = z - a || 1, jos = Math.max(a - .3 * d, Math.min(a, x.stop, x.tinta)) - .03 * d, sus = Math.min(z + .3 * d, Math.max(z, x.stop, x.tinta)) + .03 * d;
  const l = (W - 4) / (n + 3), X = i => 2 + l * (i + .5), Y = v => (H - 2 - (v - jos) / (sus - jos) * (H - 4)).toFixed(1), P = x.puncte, k = P[P.length - 1][0], lin = (p, q, m) => { const s = (q[1] - p[1]) / (q[0] - p[0] || 1); return 'M' + X(p[0]).toFixed(1) + ' ' + Y(p[1]) + 'L' + X(m).toFixed(1) + ' ' + Y(p[1] + s * (m - p[0])); };
  const f = /^(canal|pana|dreptunghi|triunghi)/.test(x.tip) && P.length >= 5 ? lin(P[0], P[1], k) + lin(P[2], P[3], k) : /trend/.test(x.tip) ? lin(P[0], P[1], k) : /(suport|rezistenta)/.test(x.tip) ? lin(P[0], [P[0][0] + 1, P[0][1]], k) : /^(inghitire|steaua|trei_|interioara|coada)/.test(x.tip) ? '' : 'M' + P.map(p => X(p[0]).toFixed(1) + ' ' + Y(p[1])).join('L');
  const i0 = P[0][0], i1 = Math.max(k, i0), cut = f ? '' : '<rect class="gf-chenar" x="' + (X(i0) - l).toFixed(1) + '" y="' + (Y(Math.max(...B.slice(i0, i1 + 1).map(b => b[1]))) - 4) + '" width="' + (l * (i1 - i0 + 2)).toFixed(1) + '" height="' + (Y(Math.min(...B.slice(i0, i1 + 1).map(b => b[2]))) - Y(Math.max(...B.slice(i0, i1 + 1).map(b => b[1]))) + 8).toFixed(1) + '"/>';
  const nivel = (v, cl) => v > jos && v < sus ? '<path class="' + cl + '" d="M' + X(k).toFixed(1) + ' ' + Y(v) + 'H' + W + '"/>' : '';
  return '<svg class="gf" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(x.nume) + '"><path class="gf-fir" d="' + B.map((b, i) => 'M' + X(i).toFixed(1) + ' ' + Y(b[1]) + 'V' + Y(b[2])).join('') + '"/><path class="gf-sus" d="' + B.map((b, i) => b[3] >= b[0] ? 'M' + X(i).toFixed(1) + ' ' + Y(b[0]) + 'V' + (Y(b[3]) - .6).toFixed(1) : '').join('') + '" style="stroke-width:' + (l * .68).toFixed(1) + '"/><path class="gf-jos" d="' + B.map((b, i) => b[3] < b[0] ? 'M' + X(i).toFixed(1) + ' ' + Y(b[0]) + 'V' + (+Y(b[3]) + .6).toFixed(1) : '').join('') + '" style="stroke-width:' + (l * .68).toFixed(1) + '"/>' +
    nivel(x.tinta, 'gf-tinta') + nivel(x.stop, 'gf-stop') + (f ? '<path class="gf-forma" d="' + f + '"/>' : cut) + P.map((p, i) => '<circle cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]) + '" r="' + (i === P.length - 1 ? 4 : 2.8) + '"' + (i === P.length - 1 ? ' class="gf-acum"' : '') + '/>').join('') + '</svg>';
}
const forma1 = x => { const r = x.reusita; return '<li data-k="gf' + esc(x.piata + x.tip + x.tf) + '"><div class="gf-cap"><h3>' + piataVie(x.piata) + ' ' + sensPoz(x.sens) + '</h3><span class="sters">' + esc(x.ceas) + '</span></div>' + desenForma(x) + '<p><b>' + esc(x.nume) + '</b><span class="sters">' + cand(sec(x.la)) + '; de atunci ' + semnat(x.misca_pct, 1, '%') + '</span></p>' + (r ? '<p class="sters">Din 100 ca ea au ieșit pe plus ' + cifre(r[0], 0) + '; la întâmplare, ' + cifre(r[1], 0) + '.</p>' : '') + '</li>'; };
function geometria() {
  const G = luat('geometrie'); if (!G || G.stare !== 'merge') return ''; const L = lista(G.acum), e = G.examen, T = e ? lista(e.trimestre) : [], m = Math.max(.5, ...T.map(x => Math.abs(x.net_pct))), v = G.alese || {}, w = G.viu || {}, n = S.toate.gf ? 12 : 6;
  return '<section class="geo" id="s-geo"><div class="ct-titlu"><h2>Geometria, acum</h2><p>' + esc(G.text || '') + (Array.isArray(G.dese) && G.dese.length ? ' Cele mai dese: ' + G.dese.slice(0, 3).map(x => esc(String(x[0]).toLowerCase()) + ' (' + x[1] + ')').join(', ') + '.' : '') + '</p></div>' +
    (L.length ? '<ul class="gf-lista">' + L.slice(0, n).map(forma1).join('') + '</ul>' + maiMult('gf', L.length, 6, 'Vezi încă ' + (L.length - 6)) : '<p class="liber">Nicio formă proaspătă acum.</p>') +
    '<p class="sters gf-leg">Linia albastră e forma; punctul mare, bara care a confirmat-o. Verde întrerupt: ținta; roșu întrerupt: stopul.</p>' +
    (e ? '<div class="gf-ex"><div><h3>Examenul geometriei <small>' + cand(sec(e.la)) + '</small></h3><p>Nota ' + cifre(e.nota, 1) + ', de la 10 trece. A ales ' + fmt(e.n, 0) + ' de forme din ultimii trei ani, fără să știe ce urmează: în medie ' + semnat(e.net_pct, 2, '%') + ' fiecare, după costuri. Toate formele, fără să aleagă: ' + semnat(e.toate_pct, 2, '%') + '.</p>' + (G.bani ? '' : '<p class="sters">' + (e.trecut ? 'A trecut examenul.' : e.net_pct > 0 ? 'Câștigă și după costuri, dar încă prea puțin ca să fim siguri că nu e noroc.' : 'Știe să aleagă, dar ce câștigă se duce pe costuri.') + ' Primește bani după trei examene trecute la câte 30 de zile unul de altul, dacă și formele alese pe viu ies pe plus. Până atunci, părerea ei o văd Claude și elevul lui.</p>') + '</div>' +
      '<div class="gf-trim" role="img" aria-label="Rezultatul pe fiecare din cele ' + T.length + ' trimestre; ' + e.plus + ' pe plus">' + T.map(x => '<i title="' + data(sec(x.de_la), 'luna', { month: 'long', year: 'numeric' }) + ': ' + semnat(x.net_pct, 2, '%') + '"><u class="' + (x.net_pct >= 0 ? 'sus' : 'jos') + '" style="height:' + (48 * Math.abs(x.net_pct) / m).toFixed(1) + '%"></u></i>').join('') + '</div><p class="sters">' + e.plus + ' din ' + T.length + ' trimestre pe plus. ' + (w.n ? 'Pe viu: ' + numar(w.n, 'o formă încheiată', 'forme încheiate') + ', ' + cifre(100 * w.plus / w.n, 0) + ' din 100 pe plus' + (v.n >= 30 ? '; cele alese: ' + semnat(v.net_pct, 2, '%') + ' în medie' : '') + '.' : 'Pe viu numără de când a pornit.') + ' Învață în fiecare noapte din ' + fmt(G.invatat_din, 0) + ' de forme.</p></div>' : '<p class="sters">Dă primul examen la noapte; a învățat din ' + fmt(G.invatat_din, 0) + ' de forme.</p>') + '</section>';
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
  const tr = [['Piețele', sb ? numar(sb, 'o piață', 'piețe') + (nr(v.ts) ? ', cu prețuri până ' + when(Math.min(v.ts + 3600, Date.now() / 1000)) : '') + '.' : 'Prețurile tuturor piețelor urmărite.'],
    ['Ce se măsoară', (lista(V.familii).length ? Maj(lista(V.familii).map(f => String(f.nume).toLowerCase()).join(', ')) : 'Mișcarea prețului, volatilitatea, volumul, ora') + '.'],
    ['Rețelele neuronale', re.length ? re.map(r => numar(r.neuroni, 'un neuron', 'neuroni') + ' pentru ' + String(r.orizont || '—').replace(' min', ' de minute').replace(' h', ' ore')).join(', ') + '. ' + (um.length && um.every(u => !u.intra_in_decizie) ? 'Sunt în probă: nu intră în decizie.' : '') : 'Învață din prețuri și cresc neuron cu neuron.'],
    ['Vocile', (nV ? Maj(numar(nV, 'o voce', 'voci')) + ', f' : 'F') + 'iecare cu felul ei de a citi piața.'],
    ['Decizia', nr(a.sus) && nr(a.jos) ? 'Vocile adunate: ' + numar(a.sus, 'o piață', 'piețe') + ' în sus, ' + a.jos + ' în jos.' : 'Vocile adunate într-o singură părere pe fiecare piață.'],
    ['Contul de exercițiu', (nr(T0.long) && nr(T0.short) ? T0.long + ' LONG și ' + T0.short + ' SHORT, cu bani virtuali. ' : '') + 'E al motorului, separat de Contul AI.']];
  return '<section class="retea" id="s-retea"><div class="retea-cap"><h2>Rețeaua vie</h2><p class="legenda"><span><i class="p-sus"></i>în sus, LONG</span><span><i class="p-jos"></i>în jos, SHORT</span><span><i class="p-gol"></i>fără efect</span></p><p class="retea-ce">Motorul de analiză, acum. Fiecare punct e ceva real: o piață, un neuron sau o poziție.<span class="cu-cursor"> Pune cursorul pe el ca să afli ce e.</span></p></div>' +
    '<div id="vizCorp" class="retea-desen" data-fix></div><ol class="trepte">' + tr.map(([n, t]) => '<li><b>' + n + '</b><span>' + esc(t) + '</span></li>').join('') + '</ol></section>' +
    (pb.length ? '<details class="slabe" data-k="slabe"><summary>Slăbiciuni văzute acum în rețea: ' + pb.length + (rele ? ', ' + (rele === 1 ? 'una importantă' : rele + ' importante') : '') + '</summary><ol>' + pb.map(x => '<li><b>' + esc(x.unde) + (x.grav === 'rosu' ? ' <span class="et">important</span>' : '') + '</b><span>' + esc(x.text) + '</span></li>').join('') + '</ol><p><button type="button" class="simplu" data-act="copiaza">Copiază lista</button> <span class="sters" role="status">' + esc(S.copiat || '') + '</span></p></details>' : '');
}
function firCurba(C, baza) {     // drumul exercițiului, fără cifre: linia dreaptă e punctul de plecare
  const L = serie(C); if (L.length < 3) return ''; const v = L.map(p => p[1]), jos = Math.min(baza, ...v), sus = Math.max(baza, ...v), W = 220, H = 40, X = t => (t - L[0][0]) / (L[L.length - 1][0] - L[0][0] || 1) * W, Y = x => 3 + (sus - x) / (sus - jos || 1) * (H - 6);
  return '<svg class="fir" viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="' + W + '" y1="' + Y(baza).toFixed(1) + '" y2="' + Y(baza).toFixed(1) + '"/><path d="M' + L.map(p => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L') + '"/></svg>';
}
/* Sursele cu bani din cont și exercițiile au aceeași formă: ce face, ce se știe din trecut, cât de sigur e și când vine verdictul, câți bani a făcut */
const numeS = s => s.nume || Maj(String(s.id ?? '—').replace(/_/g, ' ')), et = (t, da) => t ? ' <span class="et' + (da ? ' da' : '') + '">' + esc(t) + '</span>' : '';
const sCe = (s, semn) => '<div class="s-ce"><h3>' + esc(numeS(s)) + (semn || '') + '</h3><p>' + (s.ce_face ? esc(s.ce_face) : 'Descrierea nu a fost scrisă.') + '</p>' + (s.castiga_cand ? '<p class="cand">Câștigă când ' + esc(String(s.castiga_cand).replace(/\.$/, '')) + '.</p>' : '') + (s.reguli ? '<details class="reguli" data-k="r' + esc(s.id) + '"><summary>Regulile</summary><p>' + esc(s.reguli) + '</p></details>' : '') + '</div>';
const sSig = (q, v) => '<div class="s-sig"><h4>Cât de sigur e</h4>' + (nr(q) ? '<p class="s-vorba"><b>' + sigur(q) + '</b> ' + dinSuta(q) + '</p>' + baraSig(q) : '<p>Încă nu se știe.</p>') + '<p>' + v + '</p></div>';
const sBani = (t, bani, C, txt) => '<div class="s-acum"><h4>' + t + '</h4><p class="s-bani">' + rez(bani) + '</p>' + firCurba(C, 10000) + '<p>' + txt + '</p></div>';
const sMic = (t, L) => '<div class="s-dov"><h4>' + t + '</h4><dl class="mic">' + L.map(([n, v]) => '<div><dt>' + n + '</dt><dd>' + v + '</dd></div>').join('') + '</dl></div>';
const peste = t => { const z = Math.ceil((t - Date.now()) / ZI); return z > 0 ? 'peste ' + zile(z) : ''; };
function trecut(s, max) {
  const v = s.dovada || {}, b = (e, y) => '<div><dt>' + e + '</dt><dd class="b2" aria-hidden="true">' + (nr(y) && s.stare !== 'oprita' ? '<i class="' + ton(y, 1) + '" style="width:' + (100 * Math.min(1, Math.abs(y) / max)).toFixed(1) + '%"></i>' : '') + '</dd><dd class="n">' + rez(y, '%', 1) + '</dd></div>';
  return '<div class="s-dov"><h4>Pe trecut, după costuri</h4>' + ([v.net_an_pct, v.inchis_net_an_pct, v.scadere_max_pct].some(nr) ? '<dl class="dov">' + [['Pe an, în anii de învățare', v.net_an_pct], ['Pe an, în anii ținuți închiși', v.inchis_net_an_pct], ['Cea mai mare scădere', scadere(v)]].filter(x => nr(x[1])).map(x => b(...x)).join('') + '</dl>' : '<p>Nu are cifre din trecut; se judecă numai după exercițiu.</p>') + '</div>';
}
function verdictul(s) {          // a venit, vine peste atâtea zile, sau trebuia să vină
  const v = laData(s.verdict_la), t = s.verdict == null ? '' : rezultat(s.verdict); if (t) return /^A ieșit singură/.test(t) ? '<b>' + esc(t) + '</b>.' : 'Verdict: <b>' + esc(t) + '</b>.';
  return !v ? 'Data verdictului nu e fixată.' : peste(v) ? 'Verdict pe ' + ziMare(v) + ', ' + peste(v) + '.' : 'Verdictul era pe ' + ziMare(v) + ' și nu a fost scris încă.';
}
function sursa(s, max) {
  const inCont = s.stare === 'in_cont';
  return '<article data-k="' + esc(s.id) + '" class="sursa">' + sCe(s, inCont ? '' : et(s.stare === 'oprita' ? 'oprită' : String(s.stare ?? '—').replace(/_/g, ' '))) + trecut(s, max) + sSig((s.dovada || {}).siguranta_pct, verdictul(s)) + sBani(inCont ? 'Adus în cont, până acum' : 'Rezultat', inCont ? s.castig_usd : s.exercitiu_usd ?? s.castig_usd, (s.exercitiu || {}).curba, inCont ? 'Poartă ' + cifre(s.pondere_pct, 0, '%') + ' din riscul contului.' : 'Nu mai primește bani.') + '</article>';
}
const NOTE_EX = { pereche_neutra: 'Cu bani adevărați nu se poate face din România: Kraken nu lasă clienții din Spațiul Economic European să cumpere acțiuni tokenizate pe registru (verificat pe 25.12.2026). Rămâne exercițiu.' };
const deZile = z => !nr(z) ? '' : z >= 1 ? 'În ' + zile(Math.round(z)) + '.' : 'A început azi.';
function exercitiu(s, max) {     // cu banii lui, separați de cont
  const x = s.exercitiu || {}, bani = s.exercitiu_usd ?? s.castig_usd, are = nr(bani), B = lista(x.burse), per = Array.isArray(x.perechi), prag = /peste (\d+)% pe an pe capitalul folosit/.exec(s.reguli || '');
  const parti = per && are ? [['finanțare', x.finantare_usd], ['costuri', nr(x.cost_usd) ? -x.cost_usd : null], ['dividende', x.dividende_usd || null]].filter(q => nr(q[1])).map(q => q[0] + ' ' + rez(q[1], '')).join(', ') : '';
  return '<article data-k="' + esc(s.id) + '" class="sursa">' + sCe(s, x.iesit ? et('oprit definitiv') : x.oprit ? et('așteaptă') : are ? et('lucrează', 1) : et('nu a început')) +
    (B.length ? sMic('Banii la cele ' + (B.length === 2 ? 'două' : B.length) + ' burse', B.map(b => [esc(b.nume || b.id), '<b>' + usd(b.bani_usd) + '</b><small>' + (b.deschis_usd > 0 ? usd(b.deschis_usd, 0) + ' în poziții' : 'nimic deschis') + (nr(b.marja_pct) && b.marja_pct < 20 ? '; puțini bani, se mută singuri' : '') + '</small>'])) : trecut(s, max)) + sSig((s.dovada || {}).siguranta_pct, verdictul(s)) +
    sBani('Rezultat până acum', are ? bani : null, x.curba, are ? deZile(s.zile_exercitiu) + (parti ? ' Din care ' + parti + '.' : '') + (nr(x.net_an_capital_pct) ? ' Pe an, pe banii folosiți: ' + rez(x.net_an_capital_pct, '%', 1) + (prag ? '; îi trebuie peste ' + prag[1] + '%' : '') + '.' : '') : 'Exercițiul nu a început.') + (NOTE_EX[s.id] ? '<p class="s-nota">' + NOTE_EX[s.id] + '</p>' : '') + (per && are ? perechi(s, x) : '') + '</article>';
}
function perechi(s, x) {         // câte un rând pe pereche; peste 10, restul se deschid la cerere
  const L = lista(x.perechi); if (!L.length) return x.iesit ? '' : '<p class="s-per liber">Nicio pereche deschisă' + (x.oprit ? ': câștigul din finanțare e prea mic acum. Intră din nou singur când crește.' : ' acum.') + '</p>';
  const toate = L.length <= 10 || (S.perToate || {})[s.id], un = new Set(L.map(p => p.sens)).size === 1 ? L[0].sens : '', dif = L.some(p => nr(p.diferenta_an_pct)), sirul = t => String(t || '').replace('perpetuul', 'contractul ei');
  return '<div class="s-per"><p><b>' + Maj(numar(L.length, 'o pereche deschisă', 'perechi deschise')) + '</b>' + (un ? ', ' + (L.length > 1 ? 'fiecare ' : '') + esc(sirul(un)) : '') + '. Amândouă părțile sunt la fel de mari, deci prețul contează puțin.' + (nr(x.capital_folosit_pct) ? ' Folosesc ' + cifre(x.capital_folosit_pct, 1, '%') + ' din cei 10.000 USD.' : '') + '</p><table class="t-per"><thead><tr><th scope="col">Perechea</th><th scope="col" class="n">Fiecare parte</th><th scope="col" class="n">Câștig</th><th scope="col" class="n p-fin">din care finanțare</th><th scope="col" class="n">' + (dif ? 'Diferența' : 'Finanțarea') + ' pe an</th><th scope="col" class="n">Ținută de</th></tr></thead><tbody>' +
    (toate ? L : L.slice(0, 8)).map(p => '<tr data-k="' + esc(p.piata + (p.sens || '')) + '"><th scope="row">' + esc(p.piata) + (un ? '' : '<small>' + esc(sirul(p.sens)) + '</small>') + '</th><td class="n p-val">' + usd(p.valoare_usd, 0) + '</td><td class="n p-cas">' + rez(p.castig_usd) + '</td><td class="n p-fin">' + rez(p.finantare_usd) + '</td><td class="n p-an">' + cifre(p.diferenta_an_pct ?? p.finantare_an_pct, 1, '%') + '</td><td class="n p-timp">' + deLa(p.de_la) + '</td></tr>').join('') + '</tbody></table>' +
    (L.length > 10 ? '<p><button type="button" class="simplu" data-act="per-toate" data-v="' + esc(s.id) + '" aria-expanded="' + !!toate + '">' + (toate ? 'Arată mai puține' : 'Vezi toate cele ' + numar(L.length, 'o pereche', 'perechi')) + '</button></p>' : '') + '</div>';
}
function exercitii(d, max = 10) {  // toate într-un singur loc; „Plasa adâncă” o singură dată, din fișierul ei
  const L = surseIn(d, 'in_exercitiu'), p = plasa(L.find(s => s.id === 'formator')), n = L.filter(s => s.id !== 'formator').length + (p ? 1 : 0); if (!n) return '';
  return '<section id="s-exe"><div class="capat"><h2>Exerciții, fără bani din cont</h2><p>' + (n > 1 ? 'Fiecare are' : 'Are') + ' 10.000 USD virtuali ai lui și nu schimbă valoarea contului. Poate intra în cont numai după un verdict bun.</p>' + inghetate(d) + '</div><div class="surse">' + (L.some(s => s.id === 'formator') ? L.map(s => s.id === 'formator' ? p : exercitiu(s, max)).join('') : L.map(s => exercitiu(s, max)).join('') + p) + '</div></section>';
}
async function copiaza() {
  const V = luat('monitor/viu') || {}, spune = t => { S.copiat = t; deseneaza(); };
  try { await navigator.clipboard.writeText('Pascal, rețeaua vie, ' + when(V.calculat_la) + '\n' + lista(V.probleme).map((x, i) => (i + 1) + '. ' + (x.grav === 'rosu' ? '[important] ' : '') + x.unde + ': ' + x.text).join('\n')); spune('Copiat.'); }
  catch { spune('Nu s-a putut copia. Selectează lista cu mouse-ul.'); }
  setTimeout(spune, 4000, '');
}
/* Creierul în 3D (static/ai/creier3d.js) se încarcă numai aici; își citește singur greutățile și minutul, iar pagina îi dă numele */
const API3D = { creiere: () => stiu('creiere') && lista((viu('creiere') || {}).creiere).filter(x => x.stare === 'viu' || x.stare === 'campion').map((x, _i, L) => ({ id: x.id, nume: numeC(x), usd_zi: (x.viu || {}).usd_zi, nascut_la: x.nascut_la, invatat: x.invatat, copil: (k => k && { nume: numeC(k), text: 'la examen' })(lista((viu('creiere') || {}).creiere).find(k => k.stare === 'candidat' && lista(k.parinti).includes(x.id))) })), piata: piataScurt, ora, cand };
function neuronii() {
  const e = $('s-neuroni'); if (!e) return; if (window.Creier3D) { window.Creier3D.monteaza(e, API3D); return; } if (S.n3) return; S.n3 = 1; const s = document.createElement('script'); s.src = '/static/ai/creier3d.js'; s.onload = neuronii; s.onerror = () => { S.n3 = 0; }; document.head.append(s);
}
/* Elevul lui Claude: întâi răspunde el, apoi vede nota; 5 din 10 = la noroc */
const notaS = v => nr(v) ? '<b class="el-n ' + (v > .25 ? 'sus' : v < -.25 ? 'jos' : '') + '">' + semnat(v, Number.isInteger(v) ? 0 : 1) + '</b>' : '<span class="sters">—</span>';
function elevul() {
  const e = (viu('dirijor') || {}).elev; if (!e || !Array.isArray(e.trepte)) return ''; const u = e.ultima, H = lista(e.istoric).filter(x => nr(x.nota)), q = e.dreptate || {}, c = q.claude || {}, l = q.elev || {}, h = e.hartie || {}, D = lista(h.deschise), I = lista(h.inchise), nota = H.length ? H[H.length - 1].nota : null;
  const drept = (n, x) => '<div><dt>' + n + '</dt><dd>' + (x.n ? '<b>' + cifre(x.pct, 0) + '</b> din 100<small>' + numar(x.n, 'o notă', 'note') + ', în medie ' + semnat(x.medie_pct, 2, '%') + '</small>' : '<span class="sters">se află după 24 de ore</span>') + '</dd></div>';
  const tr = x => '<li><span>' + piataVie(x.piata) + ' ' + sensPoz(x.sens) + '<small>' + (nr(x.inchisa_la) ? (IESIRE[x.iesire] || 'închisă') + ', ' + cand(sec(x.inchisa_la)) : 'deschisă de ' + deLa(sec(x.de_la))) + (x.bani ? ', cu bani' : '') + '</small></span>' + (nr(x.net) ? rez(x.net, MIC + 'USD', 0) : '—') + '</li>';
  return '<section class="elev" id="s-elev"><div class="ct-titlu"><h2>Elevul lui Claude</h2><p>O rețea a noastră învață din notele pe care Claude le dă piețelor la fiecare gândire, ca încetul cu încetul să facă singură. Întâi răspunde ea, apoi vede nota lui.</p></div>' +
    '<ol class="el-trepte">' + e.trepte.map((n, i) => '<li' + (i + 1 < e.treapta ? ' class="gata"' : i + 1 === e.treapta ? ' class="aici" aria-current="step"' : '') + '><i>' + (i + 1) + '</i>' + esc(n) + '</li>').join('') + '</ol><p class="el-ce">' + esc(e.text || '') + ' <span class="sters">' + (e.lectii ? Maj(numar(e.lectii, 'o lecție', 'lecții')) + ', ' + numar(e.note, 'o notă', 'note') + '.' : 'Prima lecție vine la următoarea gândire a lui Claude.') + '</span></p>' +
    '<div class="el-patru"><div><h3>Ultima lecție' + (u ? ' <small>' + cand(sec(u.t)) + '</small>' : '') + '</h3>' + (u ? '<table class="el-tab"><thead><tr><th scope="col">Piața</th><th scope="col">Claude</th><th scope="col">Elevul</th></tr></thead><tbody>' + lista(u.randuri).slice(0, 8).map(r => '<tr><td>' + piataVie(r.piata) + '</td><td>' + notaS(r.claude) + '</td><td>' + notaS(r.elev) + '</td></tr>').join('') + '</tbody></table><p class="sters">De la −3, cade, la +3, urcă, în următoarele 24 de ore.' + (u.cate > 8 ? ' Au mai primit notă ' + numar(u.cate - 8, 'o piață', 'piețe') + '.' : '') + '</p>' : '<p class="liber">Încă nicio lecție.</p>') + '</div>' +
    '<div><h3>Nota lui la examene' + (nr(nota) ? ' <small>ultima: ' + cifre(nota, 1) + '</small>' : '') + '</h3>' + (H.length ? '<div class="el-bare" role="img" aria-label="Notele la examene, de la 0 la 10; ultima ' + cifre(nota, 1) + '">' + H.slice(-24).map(x => '<i style="height:' + (10 * x.nota).toFixed(0) + '%" class="' + (x.nota >= 6 ? 'bun' : x.nota > 5 ? '' : 'slab') + '" title="' + cand(sec(x.t)) + ': ' + cifre(x.nota, 1) + '"></i>').join('') + '</div><p class="sters">Cât de des spune la fel ca Claude, înainte să-i vadă nota. Linia e 5: la noroc.</p>' : '<p class="liber">Dă primul examen la a doua lecție.</p>') + '<h3 class="el-h2">Cine a avut dreptate, după 24 de ore</h3><dl class="el-dr">' + drept('Claude', c) + drept('Elevul', l) + '</dl></div>' +
    '<div><h3>Ce crede acum' + (nr(e.spus_la) ? ' <small>' + ora(sec(e.spus_la)) + '</small>' : '') + '</h3>' + (lista(e.acum).length ? '<ul class="el-acum">' + e.acum.map(x => '<li><span>' + piataVie(x.piata) + '</span>' + notaS(x.nota) + '</li>').join('') + '</ul>' : '<p class="liber">Răspunde singur după prima lecție, la fiecare sfert de oră.</p>') + '</div>' +
    '<div><h3>Tranzacțiile lui, pe hârtie</h3>' + (D.length || I.length ? '<ul class="el-tr">' + [...D, ...I].slice(0, 7).map(tr).join('') + '</ul>' + (h.n ? '<p class="sters">' + Maj(numar(h.n, 'una încheiată', 'încheiate')) + ': ' + semnat(h.net, 0, MIC + 'USD') + '; aceleași, cu sensul tras la sorți: ' + semnat(h.martor, 0, MIC + 'USD') + '.</p>' : '') : '<p class="liber">Încep la treapta a treia: câte 1.500 USD virtuali, cu stop și țintă, fără să atingă contul.</p>') + '</div></div></section>';
}
/* Catalogul: fiecare creier, cu ultimul lui examen și cu ce face pe viu. Datele vin din fișierele straturilor, ale fabricii și ale elevului */
const CERE_EX = { grafic: 'să prezică mișcarea din forma prețului', ordine: 'să prezică din ordinele grăbite', burse: 'să prezică din celelalte burse', multime: 'să prezică din banii mulțimii', evenimente: 'să lege știrile de preț', lume: 'să prezică din aur, petrol și acțiuni', legatura_scurta: 'să bată simpla adunare a simțurilor, pe minute', legatura_lunga: 'să bată simpla adunare a simțurilor, pe ore', indoiala: 'să știe când se înșală celelalte' };
function catalogul() {
  const X = luat('straturi') || {}, N = X.noapte || {}, LN = N.linii || {}, L = lista(X.creiere).filter(x => CERE_EX[x.id]), F = lista((viu('creiere') || {}).creiere).filter(x => ['viu', 'campion'].includes(x.stare)), e = (viu('dirijor') || {}).elev; if (!L.length && !F.length) return '';
  const la = lista(N.la_lucru).map(x => x.creier), bun = (t, cl) => '<b class="cat-v ' + cl + '">' + t + '</b>', viul = x => { const s = lista(x.scor).filter(y => nr(y.dreptate_pct)).sort((a, b) => b.cazuri - a.cazuri)[0]; return s ? cifre(s.dreptate_pct, 0) + ' din 100 <small>' + numar(s.zile, 'o zi', 'zile') + '</small>' : '<span class="sters">încă nu</span>'; };
  const rand = (n, ce, v, viu_, urm) => '<tr><th scope="row">' + esc(n) + '<small>' + esc(ce) + '</small></th><td data-e="Examenul">' + v + '</td><td data-e="Pe viu">' + viu_ + '</td><td data-e="Învățarea">' + urm + '</td></tr>';
  const R = L.map(x => { const l = LN[x.id] || {}, trecut = !x.umbra; return rand(x.nume, CERE_EX[x.id], bun(trecut ? 'Trecut' : 'Picat', trecut ? 'da' : 'nu') + (trecut ? '' : '<small>' + esc(Maj(String(x.umbra).replace(/^la examen /, '').replace(/^nu a trecut: /, ''))) + '</small>'), viul(x), la.includes(x.id) ? 'învață chiar acum' : (nr(l.incercari) ? numar(l.incercari, 'un copil încercat', 'copii încercați') + (l.schimbari ? ', ' + numar(l.schimbari, 'unul i-a luat locul', 'i-au luat locul') : '') : 'îl dă din nou azi-noapte')); });
  const C = F.map(x => { const q = x.examen || {}, v = x.viu || {}; return rand(numeC(x), 'să țină plasa mai bine decât regula fixă', bun(q.trecut ? 'Trecut' : 'Picat', q.trecut ? 'da' : 'nu') + (nr(q.usd_zi) ? '<small>pe trecut ' + semnat(q.usd_zi, 0, MIC + 'USD') + ' pe zi</small>' : ''), nr(v.usd_zi) ? semnat(v.usd_zi, 0, MIC + 'USD') + ' pe zi <small>' + numar(Math.round(v.zile || 0), 'o zi', 'zile') + '</small>' : '<span class="sters">pe hârtie</span>', ((viu('curajos') || {}).conduce || {}).nimeni ? 'nu conduce: pe viu, plasa a pierdut' : nr(x.copii) && x.copii ? numar(x.copii, 'un copil', 'copii') : 'așteaptă un copil mai bun'); });
  const u = e && lista(e.istoric).filter(x => nr(x.nota)).pop(), E = e ? [rand('Elevul lui Claude', 'să dea aceeași notă ca Claude, înainte să o vadă', u ? bun(cifre(u.nota, 1), u.nota >= 6 ? 'da' : 'nu') + '<small>din 10; de la 6 trece</small>' : '<span class="sters">încă nu</span>', ((e.dreptate || {}).elev || {}).n ? cifre(e.dreptate.elev.pct, 0) + ' din 100' : '<span class="sters">încă nu</span>', 'la fiecare gândire a lui Claude')] : [];
  const g = luat('geometrie') || {}, ge = g.examen; if (g.stare === 'merge') E.push(rand('Geometria', 'să aleagă din 48 de forme pe cele care aduc bani, după costuri', ge ? bun(ge.trecut ? 'Trecut' : 'Picat', ge.trecut ? 'da' : 'nu') + '<small>Nota ' + cifre(ge.nota, 1) + '; ' + ge.plus + ' din ' + lista(ge.trimestre).length + ' trimestre pe plus</small>' : '<span class="sters">încă nu</span>', (g.viu || {}).n ? cifre(100 * g.viu.plus / g.viu.n, 0) + ' din 100 <small>' + numar(g.viu.n, 'o formă', 'forme') + '</small>' : '<span class="sters">încă nu</span>', 'în fiecare noapte' + (g.incercari ? '; ' + numar(g.incercari, 'un copil încercat', 'copii încercați') : '')));
  const t = (ge && ge.trecut ? 1 : 0) + L.filter(x => !x.umbra).length + F.filter(x => (x.examen || {}).trecut).length;
  return '<section class="catalog" id="s-catalog"><div class="ct-titlu"><h2>Catalogul examenelor</h2><p>' + (N.text ? esc(punct(Maj(N.text))) + ' ' : '') + 'Au trecut ' + t + ' din ' + (L.length + F.length + (ge ? 1 : 0)) + '. Examenul se dă pe zile pe care creierul nu le-a văzut niciodată. Cine pică se antrenează mai departe și îl dă din nou; până atunci nu primește bani.</p></div><table class="cat-tab"><thead><tr><th scope="col">Creierul și ce i se cere</th><th scope="col">Examenul</th><th scope="col">Pe viu nimerește</th><th scope="col">Învățarea</th></tr></thead><tbody>' + [...E, ...R, ...C].join('') + '</tbody></table></section>';
}
function creier(d) {
  const cap0 = b => '<div class="n3-rama"><section class="n3" id="s-neuroni" data-fix aria-label="Creierul, neuron cu neuron"></section><div class="capat"><h1>Creier</h1><p class="salt">' + b.map(([k, n]) => '<button type="button" data-act="salt" data-v="' + k + '">' + n + '</button>').join('') + '</p></div></div>' + elevul() + catalogul() + drumul() + retea();
  const R = { in_cont: 0, oprita: 1 }, L = lista(d.surse).filter(s => s.stare !== 'in_exercitiu').sort((a, b) => (R[a.stare] ?? 2) - (R[b.stare] ?? 2) || (b.pondere_pct || 0) - (a.pondere_pct || 0)), n = surseIn(d, 'in_cont').length, o = surseIn(d, 'oprita').length;
  const max = Math.max(10, ...lista(d.surse).filter(s => s.stare !== 'oprita').flatMap(s => { const v = s.dovada || {}; return [v.net_an_pct, v.inchis_net_an_pct, v.scadere_max_pct].filter(nr).map(Math.abs); })), ex = exercitii(d, max), lab = laborator(), fam = familia(), salt = [...((viu('dirijor') || {}).elev ? [['s-elev', 'Elevul'], ['s-catalog', 'Examene']] : []), ['s-retea', 'Rețeaua vie'], ['s-fam', 'Familia'], ['s-surse', 'Surse de profit'], ...(ex ? [['s-exe', 'Exerciții']] : []), ...(lab ? [['s-lab', 'Laboratorul']] : [])];
  if (d.stare === 'nepornit') return cap0(salt) + fam + gol('Surse de profit', 'Sunt la verificare. Cele care trec apar aici, fiecare cu ce face, când câștigă, dovada pe trecut și data verdictului.', '<li><a href="/arhiva#vizual/trend">Trend săptămânal</a><span>rezultatul pe fiecare an, în Arhivă</span></li><li><a href="/arhiva#vizual/decizii">Decizii și dovezi</a><span>verificările făcute până acum, în Arhivă</span></li>', 'Cum trece o sursă verificarea',
    '<ol class="pasi scurt"><li><b>Regula se scrie întâi</b><span>înainte de orice rezultat, cu toate variantele numărate.</span></li><li><b>Se alege pe anii până în 2024</b><span>cu tot cu monedele dispărute între timp.</span></li><li><b>Se scad costurile reale</b><span>și trebuie să rămână pe plus chiar dacă ele cresc cu jumătate.</span></li><li><b>Anii 2025 și 2026 se deschid o singură dată</b><span>după ce alegerea e scrisă; apoi nu se mai schimbă nimic.</span></li><li><b>Urmează exercițiul cu bani virtuali</b><span>și un verdict la o dată fixată dinainte.</span></li></ol>', 's-surse') + ex + lab;
  return cap0([...salt, ['s-inv', 'Ce a învățat']]) + fam + '<section id="s-surse"><div class="capat"><h2>Surse de profit</h2><p>' + (n ? Maj(numar(n, 'o sursă are', 'surse au')) + ' bani din ' + (viu('curajos') ? 'contul prudent' : 'cont') + (o ? '; ' + (o === 1 ? 'una a fost oprită' : o + ' au fost oprite') : '') + '. Anii ținuți închiși sunt cei pe care regula nu i-a văzut când a fost aleasă. Trecutul nu garantează viitorul, de aceea fiecare sursă are o dată de verdict.' : L.length || ex ? 'Nicio sursă nu are acum bani din cont.' : 'Sursele de profit nu au fost scrise încă.') + '</p></div>' + (L.length ? '<div class="surse">' + L.map(s => sursa(s, max)).join('') + '</div>' : '') + '</section>' + ex + lab + invatarea(d);
}
const numeModel = m => { const r = /(\d{4})-(\d\d)$/.exec(m || ''); return r ? 'cel din ' + data(Date.UTC(+r[1], +r[2] - 1, 15), 'luna', { month: 'long', year: 'numeric' }) : m; };
function invatarea(d) {
  const x = d.invatare || {}, J = lista(x.jurnal).slice().sort((a, b) => (b.la || 0) - (a.la || 0));
  return '<div class="registru r-inv" id="s-inv"><section><h2>Ce a învățat</h2><p>' + (x.mesaj ? esc(x.mesaj) : 'Încă nu a avut loc nicio noapte de învățare.') + (nr(x.ultima) ? ' <span class="sters">Ultima: ' + cand(x.ultima) + '.</span>' : '') + '</p><dl class="duel"><div><dt>Modelul care decide</dt><dd>' + esc(numeModel(x.campion)) + '</dd></div>' + (x.candidat ? '<div><dt>Modelul nou, la probă</dt><dd>' + esc(numeModel(x.candidat)) + '</dd></div>' : '') + '</dl><p class="sters">Un model nou intră în lucru numai dacă trece verificarea; altfel rămâne cel de dinainte.</p></section>' +
    '<section><h2>Jurnal</h2>' + (J.length ? '<ol class="jurnal">' + J.slice(0, 12).map(j => '<li data-k="' + esc(j.la) + '"><time>' + cand(j.la) + '</time><span>' + esc(j.text) + '</span></li>').join('') + '</ol>' : '<p class="liber">Aici apare ce s-a învățat, după fiecare antrenare.</p>') + '</section></div>';
}

// ---- Creier: drumul, de la informație la faptă și la învățătură ------------------------------------------------------------------------------
/* Șase stații pe o linie vie. Banda se subțiază cum se subțiază numerele: multe informații, puține fapte. O boabă de lumină pleacă numai când numărul unei stații chiar a crescut. */
const STATII = [['afla', 'aflate', 'Află', 'prețuri, ordine, lichidări, știri'], ['intelege', 'intelese', 'Înțelege', 'ce înseamnă: sensul, siguranța, cât ține'], ['hotaraste', 'hotarate', 'Hotărăște', 'merită sau nu, câți bani, ce levier'], ['face', 'facute', 'Face', 'cumpără, vinde, închide'], ['iese', 'iesite', 'Vede ce a ieșit', 'câștig sau pierdere, după costuri'], ['invata', 'invatate', 'Învață', 'corectează siguranța, naște creiere']];
const multe = n => n >= 1e7 ? cifre(n / 1e6, 1) + ' milioane' : fmt(n, 0), azi = t => nr(t) && cheie(t) === cheie(Date.now()), actiune = s => sensul(s) === 'SHORT' ? 'vândut' : 'cumpărat', deL = x => cifre(x, Number.isInteger(x) ? 0 : x < 1 ? 2 : 1, '×');
function parcursul() {           // fișierul drumului; cât lipsește, liniștit, din ce spune starea contului curajos
  const p = viu('parcurs'), c = viu('curajos'); if (p) return { zi: p.zi, azi: p.azi || {}, acum: p.acum || {}, surse: lista(p.surse), drumuri: lista(p.drumuri), scris: sec(p.scris_la) }; if (!c) return { azi: {}, acum: {}, surse: [], drumuri: [], gol: true };
  const q = c.date || {}, U = lista(c.ultimele), n = [q.piete_bune, q.piete_urmarite].find(nr), deschis = x => U.find(y => /^deschi/.test(y.ce || '') && cheiaT(y) === cheiaT(x) && !(y.t > x.t)) || {}, inv = s => { const x = lista(c.calibrare).find(y => nr(y.de_la) && nr(y.pana_la) && s >= y.de_la && s < y.pana_la); return x && nr(x.iesit_pct) && x.n >= PUTINE ? { text: 'la siguranță ' + x.de_la + '–' + x.pana_la + '%: ' + cifre(x.iesit_pct, 0) + ' din 100 pe plus, din ' + fmt(x.n, 0) } : undefined; };
  const drum = (x, t, e) => ({ id: [cheiaT(x), t].join(), piata: x.piata, jucator: x.jucator, t, afla: { text: x.de_ce }, intelege: { sens: x.sens, siguranta_pct: x.siguranta_pct, tine_s: x.orizont_s }, hotaraste: { usd: x.usd, levier: x.levier, risc_pct: x.risc_pct }, face: { text: actiune(x.sens), pret: deschis(x).pret }, ...(e ? { iese: { t, text: 'închisă la ' + pret(x.pret), net_usd: x.net }, invata: inv(x.siguranta_pct) } : {}) });
  const L = [...U.filter(x => /^închi/.test(x.ce || '')).map(x => drum(x, x.t, 1)), ...lista(c.pozitii).map(x => drum(x, x.deschisa_la))].sort((a, b) => (b.t || 0) - (a.t || 0)), a = L[0], e = L.find(x => x.iese), nume = d => piataScurt(d.piata) + ': ';
  return { azi: { facute: (c.cont || {}).tranzactii_azi }, surse: [], drumuri: L, acum: { afla: n ? 'citește ' + numar(n, 'o piață', 'piețe') + ' de pe Kraken' + (q.binance === 'legat' ? ' și prețul de pe Binance' : '') : '', ...(a ? { intelege: nr(a.intelege.siguranta_pct) ? nume(a) + 'siguranță ' + cifre(a.intelege.siguranta_pct, 0, '%') : '', hotaraste: nr(a.hotaraste.usd) ? nume(a) + 'intră cu ' + usd(a.hotaraste.usd, 0) : '', face: nume(a) + a.face.text } : {}), ...(e && nr(e.iese.net_usd) ? { iese: nume(e) + semnat(e.iese.net_usd, 2, MIC + 'USD') } : {}), ...(e && e.invata ? { invata: e.invata.text } : {}) } };
}
const prud = t => String(t ?? '').replace(/Contului AI/g, 'contului prudent').replace(/Contul AI/g, 'Contul prudent');      // procesul îi spune cum îi spunea când era singur
const putineD = t => String(t).replace(/^la siguranță (\d+[–-]\d+%): \d+ din 100 pe plus, din (\d+)$/, (m, s, n) => +n < PUTINE ? 'la siguranță ' + s + ': ' + numar(+n, 'o tranzacție încheiată', 'tranzacții încheiate') + '; e prea devreme pentru un procent' : m);
const ultD = d => Math.max(d.t || 0, ...STATII.map(([k]) => (d[k] || {}).t || 0));      // ora ultimei întâmplări din poveste
const felD = d => (d.hotaraste || {}).nu || d.stare === 'refuzata' ? 'nu' : d.iese || d.stare === 'inchisa' ? 'gata' : 'lucru';
function pasii(d, R) {           // fiecare pas: [fapta, amănuntul de sub ea, ce mai e de spus când se deschide povestea]; un pas care nu a venit încă lipsește
  const a = d.afla && { ...d.afla, text: d.afla.text ? prud(d.afla.text) : d.afla.text }, i = d.intelege && { ...d.intelege, text: d.intelege.text ? motivOm(d.intelege.text) : d.intelege.text }, h = d.hotaraste, f = d.face, e = d.iese, v = d.invata, fel = felD(d), tx = x => x && x.text ? esc(punct(Maj(String(x.text)))) : '', cat = x => durata(1000 * x, true), prima = x => String((x || {}).text || '').split(/[;:(]|,(?!\d)/)[0].trim();
  const s = a && R.surse.find(q => q.id === a.sursa), t = sec(d.t), abat = /(\d[\d.,]*%) (sub|peste)/.exec((a || {}).text || ''), inv = /(\d+[–-]\d+%)\D+(\d+ din 100)\D*?(?:din ([\d.]+))?\D*$/.exec((v || {}).text || ''), cum = /^(\S+) (.+?) la /.exec((f || {}).text || ''), dt = f && a && nr(f.t) && nr(a.t) ? f.t - a.t : null, motiv = h && h.nu ? String(h.nu) : 'nu a scris de ce', tot = /tot contul/.test((h || {}).text || ''), parte = /\(([\d.,]+%) din cont\)/.exec((h || {}).text || '');
  return [['<b class="dr-nume">' + esc(piataScurt(d.piata)) + '</b>' + (t ? ' <time>' + (azi(t) ? ora(t) : cand(t)) + '</time>' : ''), abat ? abat[1] + ' ' + abat[2] + ' prețul corect' : esc(prima(a).replace(/^alegerea contului prudent$/, 'din contul prudent')), tx(a), s ? esc(prud(s.nume)) : ''],
    i ? [[sensul(i.sens) ? sens(i.sens) : '', nr(i.siguranta_pct) ? '<b>' + cifre(i.siguranta_pct, 0, '%') + '</b> sigur' : ''].filter(Boolean).join(' ') || 'A înțeles', nr(i.tine_s) ? i.tine_s < 60 ? 'ține sub un minut' : 'ține cam ' + cat(i.tine_s) : '', tx(i)] : null,
    fel === 'nu' ? ['<b>A zis nu</b>', esc(motiv), ''] : h ? [nr(h.usd) ? '<b>' + usd(h.usd, 0) + '</b>' : 'A intrat', tot && parte ? parte[1] + ' din cont' : nr(h.levier) ? (tot ? 'tot contul la levier ' : 'levier ') + deL(h.levier) : '', (nr(h.usd) ? '' : tx(h) + ' ') + (tot && parte && nr(h.levier) ? 'Tot contul e la levier ' + deL(h.levier) + '. ' : '') + (nr(h.risc_pct) ? 'Riscă ' + (h.risc_pct > 0 && h.risc_pct < .01 ? 'sub 0,01%' : cifre(h.risc_pct, h.risc_pct < 1 ? 2 : 1, '%')) + ' din cont.' : '') + (d.creier ? ' A ales ' + esc(d.creier) + '.' : '')] : null,
    f ? [nr(f.pret) ? Maj((/^\S+/.exec(f.text || '') || [actiune((i || {}).sens)])[0]) + ' la <b>' + pret(f.pret) + '</b>' : esc(Maj(String(f.text || 'a intrat'))), nr(f.pret) && cum ? esc(cum[2]) : '', dt === 0 ? 'În aceeași secundă în care a aflat.' : dt > 0 && dt < 3600 ? 'La ' + (dt === 1 ? 'o secundă' : dt < 60 ? numar(dt, '', 'secunde') : cat(dt)) + ' după ce a aflat.' : ''] : null,
    e ? [nr(e.net_usd) ? rez(e.net_usd) : 'Încheiată', nr(e.durata_s) ? 'după ' + cat(e.durata_s) : '', tx(e) + (nr(e.net_pct) ? ' Adică ' + rez(e.net_pct, '%') + ' din sumă.' : '')] : fel === 'gata' ? ['Încheiată', '', 'Rezultatul nu a fost scris.'] : null,
    v ? inv && inv[3] && +inv[3].replace(/\./g, '') < PUTINE ? ['A învățat', 'la siguranță ' + inv[1], (+inv[3] === 1 ? 'O singură tranzacție încheiată' : inv[3] + ' tranzacții încheiate') + ' până acum; e prea devreme pentru un procent.'] : inv ? ['<b>' + inv[2] + '</b> pe plus', 'la siguranță ' + inv[1], inv[3] ? 'Din ' + inv[3] + ' încheiate până acum.' : ''] : ['A învățat', '', tx(v)] : null];
}
function poveste(d, id, R, des) {
  const P = pasii(d, R), n = P.reduce((m, p, i) => p ? i : m, 0), fel = felD(d), vaz = MOD.parcurs.vazut, nou = k => vaz && sec((d[STATII[k][0]] || {}).t) > vaz ? ' nou' : '', cl = i => i < n ? 'gata duce' : i > n ? 'gol' : fel === 'nu' ? 'oprit' : fel === 'lucru' ? 'lucru' : 'gata', de = sec((d.face || {}).t || d.t);
  const rand = (p, i) => '<span class="p ' + cl(i) + nou(i) + '">' + (p ? '<span class="p1">' + p[0] + '</span>' + (p[1] || p[3] ? '<span class="p2">' + (des && !i ? p[3] : p[1]) + '</span>' : '') : i === n + 1 && fel === 'lucru' ? '<span class="p1 sters">În lucru</span>' + (de ? '<span class="p2">' + (Date.now() - de < 60000 ? 'de câteva secunde' : 'de ' + durata(Date.now() - de, true)) + '</span>' : '') : '') + '</span>';
  return '<li class="dr ' + fel + (des ? ' des' : '') + '" data-k="d' + esc(id) + '"><button type="button" class="dr-cap" data-act="drum" data-v="' + esc(id) + '" aria-expanded="' + des + '">' + P.map(rand).join('') + '<span class="dr-rez">' + (des ? '<span class="sters">închide</span>' : fel === 'nu' ? 'A zis nu' : fel === 'lucru' ? 'În lucru' : P[4] ? P[4][0] : '') + '</span><span class="dr-fir" aria-hidden="true">' + P.map((p, i) => '<i class="' + cl(i) + '"></i>').join('') + '</span></button>' +
    (des ? '<ol class="dr-tot">' + P.map((p, i) => '<li class="' + cl(i) + '">' + (p ? '<h4>' + STATII[i][2] + '</h4>' + (i ? '<p class="dr-f">' + p[0] + (p[1] ? ', ' + p[1] : '') + '</p>' : '') + (p[2] ? '<p>' + p[2] + (p[3] ? ' <span class="sters">' + p[3] + '.</span>' : '') + '</p>' : '') : '') + '</li>').join('') + '</ol>' : '') + '</li>';
}
function sursaD(s) {             // de unde citește: câte azi și cât de proaspete
  const t = sec(s.ultima_la), v = t ? Date.now() - t : null, st = String(s.stare || ''), flux = nr(s.intarziere_ms), da = st === 'vie' && !(flux && v > 120000), rau = !da && !/a[sș]teapt|oprit/.test(st);
  const cum = da ? flux ? s.intarziere_ms < 10 ? 'la sub 0,01 s' : 'cu ' + cifre(s.intarziere_ms / 1000, s.intarziere_ms < 95 ? 2 : 1) + ' s în urmă' : t ? 'ultima ' + cand(t) : '' : /a[sș]teapt/.test(st) ? 'așteaptă' : /oprit/.test(st) ? 'oprită' : /urm/.test(st) ? 'rămasă în urmă' : (/rupt|cazut|refuz/.test(st) ? 'întreruptă' : 'tace') + (v > 0 ? ' de ' + durata(v, true) : '');
  return '<span class="' + (da ? 'vie' : rau ? 'tace' : 'sta') + '" data-k="' + esc(s.id) + '"><i></i>' + esc(prud(s.nume || s.id || 'altă sursă')) + (nr(s.azi) ? ' <b>' + multe(s.azi) + '</b>' : '') + (cum ? ', ' + cum : '') + '</span>';
}
function drumul() {
  const R = parcursul(), a = R.azi, ac = R.acum, F = viu('creiere'), ev = F ? lista(F.evenimente).filter(x => x.text && x.fel !== 'pensionare' && x.fel !== 'eroare' && azi(sec(x.t))).sort((x, y) => y.t - x.t) : [], lec = lista((viu('dirijor') || {}).lectii).filter(x => x.text && azi(sec(x.t))).sort((x, y) => y.t - x.t);
  const N = STATII.map(([, k]) => k === 'invatate' && (nr(a[k]) || ev.length || lec.length) ? (a[k] || 0) + lec.length + ev.filter(x => x.fel === 'nastere' || x.fel === 'promovare' && !nr(a[k])).length : nr(a[k]) ? a[k] : null); N.din = !!viu('parcurs') + '' + !!F + !!viu('dirijor'); S.drumN = N;
  const nas = ev[0] ? cand(sec(ev[0].t)).replace(/^azi /, '') + ': ' + String(ev[0].text).split(/[:(]/)[0].replace(/,? copilul lui.*/, '').trim() : lec[0] ? String(lec[0].text) : '', tace = R.scris && Date.now() - R.scris > 90000;
  const L = [...R.drumuri].sort((x, y) => ultD(y) - ultD(x)), nF = f => L.filter(d => felD(d) === f).length, ce = S.drumCe || '', V = ce ? L.filter(d => felD(d) === ce) : L, n = 8, Id = new Map(), luate = new Set();
  for (const d of L) { let k = felD(d) === 'nu' ? ['nu', d.piata, (d.intelege || {}).sens, d.jucator].join('-') : String(d.id); while (luate.has(k)) k += '+'; luate.add(k); Id.set(d, k); }
  let nu = 0; const fata = V.filter(d => ce || felD(d) !== 'nu' || nu++ < 3).slice(0, n), gata1 = ce ? null : V.find(d => d.iese), P0 = [...fata, ...V.filter(d => !fata.includes(d)).slice(0, n - fata.length)], P1 = S.toate.drum ? V : (gata1 && !P0.some(d => d.iese) ? [...P0.slice(0, n - 1), gata1] : P0).sort((x, y) => ultD(y) - ultD(x));      // la vedere, cel mult trei „nu” din opt, cât are ce arăta: contează și ce a făcut
  if (!P1.some(d => Id.get(d) === S.drumAuto)) S.drumAuto = L.length ? Id.get(P1.find(d => d.iese && d.invata) || P1.find(d => d.iese) || P1[0] || L[0]) : null;      // până alege el, stă deschisă o poveste întreagă
  const desc = S.drum === undefined ? S.drumAuto : S.drum;
  return '<section class="drum-s" id="s-drum"><div class="capat"><h2>Drumul</h2><p>Cum devine o informație faptă, apoi învățătură. Numerele ' + (R.zi ? 'sunt cele de azi' + ziContului(R.zi) + ', de la miezul nopții, ora României.' : 'se adună de la miezul nopții.') + (tace ? ' <b>Nu a mai scris de ' + durata(Date.now() - R.scris, true) + '.</b>' : '') + '</p></div>' +
    '<div class="drum-l"><svg id="drum-linie" class="drum-linie" data-fix aria-hidden="true"></svg><p class="intoarce" aria-hidden="true"><span>ce a învățat intră în calculul următor</span></p><ol class="statii">' + STATII.map(([k, , nume, ce2], i) => { const t = ac[k] ? esc(punct(Maj(putineD(ac[k]).replace(/^([A-Z0-9]{2,12}): /, (m, p) => piataScurt(p) + ': ')))) : '', plus = k === 'iese' && nr(a.iesite_plus) && a.iesite ? '<small>' + (a.iesite_plus === 0 ? 'niciuna' : a.iesite_plus === 1 ? 'una' : fmt(a.iesite_plus, 0)) + ' pe plus</small>' : ''; return '<li data-k="st' + i + '" data-st="' + i + '"><h3>' + nume + '</h3><p class="st-n"><b>' + (N[i] == null ? '' : multe(N[i])) + '</b>' + plus + '</p><p class="st-t">' + (t || '<span class="sters">' + Maj(ce2) + '.</span>') + '</p>' + (k === 'invata' && nas ? '<p class="st-t sters">' + esc(punct(Maj(nas))) + '</p>' : '') + '</li>'; }).join('') + '</ol></div>' +
    (R.surse.length ? '<p class="st-surse"><b>De unde citește</b>' + (S.toate.surseD ? R.surse : R.surse.slice(0, 7)).map(sursaD).join('') + (R.surse.length > 7 ? '<button type="button" class="leg" data-act="toate" data-v="surseD" aria-expanded="' + !!S.toate.surseD + '">' + (S.toate.surseD ? 'Arată mai puține' : 'și încă ' + numar(R.surse.length - 7, 'una', 'surse')) + '</button>' : '') + '</p>' : '') +
    '<div class="cap-tab drum-cap"><h3>Ultimele povești</h3>' + (L.length ? '<div class="comut" role="group" aria-label="Ce povești">' + [['', 'Toate ' + L.length], ['gata', 'Încheiate ' + nF('gata')], ['lucru', 'În lucru ' + nF('lucru')], ['nu', 'A zis nu ' + nF('nu')]].filter(x => !x[0] || nF(x[0])).map(([k, t]) => buton('drum-ce', k, t, ce === k)).join('') + '</div>' : '') + '</div>' +
    (V.length ? '<ol class="povesti">' + P1.map(d => poveste(d, Id.get(d), R, Id.get(d) === desc)).join('') + '</ol>' + maiMult('drum', V.length, n, 'Vezi toate cele ' + numar(V.length, 'o poveste', 'povești')) : '<p class="liber">' + (R.gol ? 'Contul curajos nu a pornit încă. Aici se va vedea drumul fiecărei tranzacții, și al celor la care zice nu.' : L.length ? 'Nicio poveste de felul acesta acum.' : 'Prima poveste apare aici îndată ce contul găsește ceva.') + '</p>') + '</section>';
}
function linia() {               // banda și nodurile, după ce stațiile și-au luat locul: culcată pe ecran lat, în picioare pe telefon
  const s = $('drum-linie'); if (!s) return; const G = s.parentElement.getBoundingClientRect(), Q = [...s.parentElement.querySelectorAll('[data-st]')].map(e => e.getBoundingClientRect()); if (!G.width || Q.length < 6) return;
  const cul = Math.abs(Q[0].top - Q[1].top) < 3, N = S.drumN || [], mx = Math.log10(2 + Math.max(0, ...N.filter(nr))), g = STATII.map((x, i) => N[0] > 0 && N[i] > 0 ? 3 + (cul ? 20 : 12) * Math.log10(1 + N[i]) / mx : 2), P = Q.map(q => (cul ? [q.left - G.left + 8, 42] : [27, q.top - G.top + 12]).map(Math.round));
  const ch = JSON.stringify([Math.round(G.width), Math.round(G.height), P, g.map(x => Math.round(2 * x)), N.map(x => x > 0)]); s.__P = { P, cul, g }; if (s.__ch === ch) return; s.__ch = ch;
  const pt = (i, z) => cul ? [P[i][0], P[i][1] + z * g[i]] : [P[i][0] + z * g[i], P[i][1]], cot = (a, b) => cul ? 'C' + (a[0] + b[0]) / 2 + ' ' + a[1] + ' ' + (a[0] + b[0]) / 2 + ' ' + b[1] + ' ' + b : 'C' + a[0] + ' ' + (a[1] + b[1]) / 2 + ' ' + b[0] + ' ' + (a[1] + b[1]) / 2 + ' ' + b, sus = STATII.map((x, i) => pt(i, -1)), jos = STATII.map((x, i) => pt(i, 1)).reverse();
  const cap = cul ? [[0, 42 - g[0]], [0, 42 + g[0]]] : [[27 - g[0], P[0][1] - 10], [27 + g[0], P[0][1] - 10]], banda = 'M' + cap[0] + 'L' + sus[0] + sus.slice(1).map((p, i) => cot(sus[i], p)).join('') + 'L' + jos[0] + jos.slice(1).map((p, i) => cot(jos[i], p)).join('') + 'L' + cap[1] + 'Z', a = P[5], b = P[1];
  const inapoi = cul ? 'M' + a[0] + ' ' + (a[1] - g[5] - 9) + 'V14q0-8-8-8H' + (b[0] + 8) + 'q-8 0-8 8V' + (b[1] - g[1] - 9) : 'M' + (a[0] - g[5] - 9) + ' ' + a[1] + 'H12q-8 0-8-8V' + (b[1] + 8) + 'q0-8 8-8h' + Math.max(1, b[0] - g[1] - 21);
  if (!s.querySelector('.boabe')) s.innerHTML = '<defs><marker id="sg-drum" viewBox="0 0 8 8" refX="6" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 8 4 0 8Z"/></marker></defs><g class="fix"></g><g class="boabe"></g>';
  s.setAttribute('width', Math.round(G.width)); s.setAttribute('height', Math.round(G.height)); s.querySelector('.fix').innerHTML = '<path class="banda" d="' + banda + '"/><path class="inapoi" d="' + inapoi + '" marker-end="url(#sg-drum)"/>' + P.map((p, i) => '<circle class="nod-d' + (N[i] > 0 ? ' plin' : '') + '" cx="' + p[0] + '" cy="' + p[1] + '" r="' + (N[i] > 0 ? 7 : 5) + '"/>').join('');
}
function curge(i, era) {       // o boabă de lumină până la stația al cărei număr a crescut, iar numărul urcă până la cel nou; ce s-a învățat se întoarce pe linia întreruptă
  const s = $('drum-linie'), g = s && s.querySelector('.boabe'); if (!g || !s.__P || linistit.matches) return; const { P, cul } = s.__P, tr = p => ({ transform: 'translate(' + p[0] + 'px,' + p[1] + 'px)' }), b = P[i], a = i ? P[i - 1] : cul ? [b[0] - 60, b[1]] : [b[0], b[1] - 26], nod = s.querySelectorAll('.nod-d')[i];
  const bob = (cadre, ms, dupa) => { const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); c.setAttribute('class', 'bob'); c.setAttribute('r', 5); g.append(c); c.animate(cadre, { duration: ms, delay: dupa, easing: 'cubic-bezier(.45,0,.25,1)', fill: 'both' }).onfinish = () => c.remove(); };
  bob([{ ...tr(a), opacity: 0 }, { opacity: 1, offset: .2 }, { opacity: 1, offset: .85 }, { ...tr(b), opacity: 0 }], 950, 260 * i); if (nod) nod.animate([{ strokeWidth: '3px' }, { strokeWidth: '15px', strokeOpacity: .35, offset: .4 }, { strokeWidth: '3px' }], { duration: 1000, delay: 260 * i + 800 });
  if (i === 5) { const c = P[1]; bob(cul ? [{ ...tr(b), opacity: 0 }, { ...tr([b[0], 6]), opacity: 1, offset: .1 }, { ...tr([c[0], 6]), opacity: 1, offset: .9 }, { ...tr(c), opacity: 0 }] : [{ ...tr(b), opacity: 0 }, { ...tr([4, b[1]]), opacity: 1, offset: .1 }, { ...tr([4, c[1]]), opacity: 1, offset: .9 }, { ...tr(c), opacity: 0 }], 2200, 2300); }
  const el = s.parentElement.querySelector('[data-st="' + i + '"] .st-n b'), la = (S.drumN || [])[i], t0 = performance.now() + 260 * i, spre = multe(la); if (!el || !(era > 0) || !(la > era) || la >= 1e7) return;
  const pas = t => { if (!el.isConnected || (S.drumN || [])[i] !== la) return; const k = Math.min(1, Math.max(0, (t - t0) / 900)); el.textContent = k < 1 ? multe(Math.round(era + (la - era) * (1 - (1 - k) ** 3))) : spre; if (k < 1) requestAnimationFrame(pas); }; requestAnimationFrame(pas);
}

// ---- Creier: familia creierelor ---------------------------------------------------------------------------------------------------------------
const TRAIESC = ['campion', 'viu', 'candidat'], numeC = x => String(x.nume || x.id), deGrup = k => (SURSE_I[k] || [Maj(String(k).replace(/_/g, ' '))])[0];
function aseaza(c) {             // cine trăiește are rândul lui; strămoșii stau pe linia primului urmaș; cine nu are urmași vii rămâne un punct mic lângă părinte
  const L = lista(c.creiere).filter(x => x.id != null && x.id !== ''), M = new Map(L.map(x => [x.id, x])), parinti = x => (Array.isArray(x.parinti) ? x.parinti : []).filter(p => M.has(p) && p !== x.id), tata = x => M.get(parinti(x)[0]), traieste = x => TRAIESC.includes(x.stare);
  const neam = x => { const N = [], v = new Set(); for (let q = x; q && !v.has(q.id); q = tata(q)) { v.add(q.id); N.push(q); } return N; };       // de la el în sus; un cerc în date nu blochează pagina
  const h = (viu('curajos') || {}).conduce || {}, P = new Set(), sef = h.creier == null && h.nume ? undefined : traieste(M.get(h.creier) || {}) ? M.get(h.creier) : L.find(x => x.stare === 'campion') || M.get(c.campion), drum = new Set(sef ? neam(sef).map(x => x.id) : []); for (const x of L) if (traieste(x)) for (const q of neam(x)) P.add(q.id);
  const copii = new Map(), rad = []; for (const x of L) if (P.has(x.id)) { const t = tata(x), ok = t && neam(t).every(q => q.id !== x.id); if (ok) copii.set(t.id, [...(copii.get(t.id) || []), x]); else rad.push(x); }
  const intai = (a, b) => drum.has(b.id) - drum.has(a.id) || (b.nascut_la || 0) - (a.nascut_la || 0), G = new Map(), gen = x => { if (!G.has(x.id)) { const N = neam(x); G.set(x.id, nr(x.generatie) ? x.generatie : N.length); } return G.get(x.id); };
  const R = [], prim = new Map(), S0 = lista(c.specii).map(x => x.id), rang = x => drum.has(x.id) ? -1 : S0.indexOf(x.specie) < 0 ? 99 : S0.indexOf(x.specie), specieSef = sef && sef.specie;
  const umbla = x => { const i = R.length; if (traieste(x)) R.push(x); for (const k of (copii.get(x.id) || []).sort(intai)) umbla(k); prim.set(x.id, (R[i] || x).id); };
  rad.sort((a, b) => (b.specie === specieSef) - (a.specie === specieSef) || rang(a) - rang(b) || intai(a, b)).forEach(umbla);
  const praf = L.filter(x => !P.has(x.id)).map(x => { const a = neam(x).find(q => P.has(q.id)); return { x, a }; }).filter(q => q.a);
  return { L, M, P, R, prim, tata, parinti, neam, gen, praf, copii: x => L.filter(k => parinti(k).includes(x.id)), sef, traieste };
}
const alesC = A => A.M.get(S.creier) || (latimea() > 1120 ? A.sef || A.R[0] : null) || null;      // pe ecran îngust fișa se deschide numai la atingere, ca să rămână arborele întreg
const nimicViu = x => x.stare !== 'candidat' && !!x.viu && !(x.viu.zile > 0) && !(x.viu.umpleri > 0) && !x.viu.net_usd;      // încă niciun ordin prins pe viu
const sprePutere = x => x.stare === 'candidat' ? x.examen || {} : x.viu || {};
function familia() {
  const c = viu('creiere'), cap = (t, x = '') => '<section class="fam" id="s-fam"><div class="capat"><h2>Familia creierelor</h2><p>' + t + '</p></div>' + x + '</section>';
  if (!c) return stiu('creiere') ? cap('Fabrica de creiere nu a pornit încă. De aici vei vedea cum se nasc, cine conduce și de ce sunt pensionate.') : cap('Se citește familia…');
  const A = aseaza(c), D = c.date || {}, urm = sec(c.urmatoarea_nastere_la), n = s => A.L.filter(x => x.stare === s).length, sp = lista(c.specii), tot = k => sp.some(x => nr(x[k])) ? suma(sp, x => x[k]) : null, traiesc = A.R.length, batran = A.R.filter(x => sec(x.nascut_la)).sort((a, b) => a.nascut_la - b.nascut_la)[0], cand1 = n('candidat'), nasc = tot('nascuti') ?? A.L.length, pens = tot('pensionati') ?? n('pensionat'), resp = tot('respinsi') ?? n('respins'), a = alesC(A), x = (t, v, sub) => '<div><dt>' + t + '</dt><dd>' + v + '</dd><dd class="sub">' + sub + '</dd></div>', larg = latimea() > 1120;
  const zC = +(/cel puțin (\d+) zile vii/.exec(c.regula || '') || [])[1] || 0, zMax = Math.floor(Math.max(0, ...A.R.map(x => (x.viu || {}).zile || 0)));
  S.arb = A; const tace = sec(c.scris_la) && MOD.creiere.la - sec(c.scris_la) > 10 * 60000, sef = ((viu('curajos') || {}).conduce || {}).nimeni ? 'Cu bani nu conduce niciunul: plasa a pierdut pe viu și nu mai deschide nimic. Creierele se întrec mai departe pe hârtie; primul cu șapte zile bune o pornește din nou. Cifrele de la examene vin dintr-un simulator prea optimist: pe viu ies mult mai mici.' : A.sef ? 'Conduce <b>' + esc(numeC(A.sef)) + '</b>' + (A.sef.stare === 'campion' ? ', fiindcă îl bate pe Bătrânul, regula fixă, pe zile adevărate.' : '.') : 'Conduce Bătrânul, regula fixă' + (!A.L.length ? '.' : zC && zMax < zC ? '. Un creier îl poate înlocui abia după ' + numar(zC, 'o zi', 'zile') + ' pe viu' + (zMax ? '; cel mai vechi are ' + numar(zMax, 'una', '').trim() : '') + '.' : ': niciun creier nu l-a bătut încă pe zile adevărate.'), text = (c.text && c.stare !== 'asteapta' ? esc(punct(String(c.text))) + ' ' : '') + (A.L.length ? sef : '') + (tace ? ' <b>Fabrica nu a mai scris de ' + durata(Date.now() - sec(c.scris_la), true) + '.</b>' : '');
  const cap1 = '<dl class="fasie f-cap">' + x('Trăiesc', fmt(traiesc, 0), cand1 ? cand1 === 1 ? 'unul e la examen' : cand1 + ' sunt la examen' : batran ? 'cel mai vechi, ' + esc(numeC(batran)) + ', de ' + durata(Date.now() - sec(batran.nascut_la), true) : 'niciunul încă') + x('S-au născut', fmt(nasc, 0), [pens && numar(pens, 'unul pensionat', 'pensionați'), resp && numar(resp, 'unul respins', 'respinși')].filter(Boolean).join(', ') || (nasc ? 'toți trăiesc' : 'încă niciunul')) +
    x('Următoarea naștere', urm > Date.now() ? '<span data-pana="' + urm + '">' + panaLa(urm) + '</span>' : urm ? 'acum' : '—', urm > Date.now() ? cand(urm) : c.stare === 'antreneaza' ? 'învață, apoi dă examenul' : urm ? 'începe imediat' : c.stare === 'oprit' ? 'fabrica e oprită' : 'nu e fixată') + x('Hrana lor', nr(D.umpleri) ? D.umpleri >= 1e6 ? cifre(D.umpleri / 1e6, 1) + ' milioane' : fmt(D.umpleri, 0) : '—', 'de ordine prinse' + (sec(D.de_la) ? ', de la ' + ziMic(sec(D.de_la)) : '') + (nr(D.azi_umpleri) ? '; azi ' + fmt(D.azi_umpleri, 0) : '')) + '</dl>';
  if (!A.L.length) return cap(text || 'Se antrenează singure și nasc altele.', cap1 + '<p class="f-gol">' + 'Până la prima naștere lucrează Bătrânul, regula fixă de dinaintea lor.' + '</p>');
  const V = A.R.map(sprePutere).flatMap(v => [v.usd_zi, v.usd_zi_batran]).filter(nr), jos = Math.min(0, ...V), sus = Math.max(1, ...V); let spec = null, h = '';
  for (const y of A.R) {
    if (y.specie !== spec) { spec = y.specie; const q = sp.find(z => z.id === spec) || {}; h += '<li class="f-spec" data-k="sp-' + esc(spec) + '"><b>' + esc(q.nume || Maj(String(spec ?? 'Creiere').replace(/_/g, ' '))) + '</b>' + (q.ce_fac ? '<span>' + esc(punct(String(q.ce_fac))) + '</span>' : '') + '</li>'; }
    const v = sprePutere(y), ales = a && a.id === y.id, st = y === A.sef ? 'conduce' : y.stare === 'candidat' ? 'la examen' : sec(y.nascut_la) ? 'de ' + durata(Date.now() - sec(y.nascut_la), true) : 'trăiește';
    h += '<li data-k="c-' + esc(y.id) + '"><button type="button" class="f-rand' + (y === A.sef ? ' sef' : '') + '" data-act="creier" data-v="' + esc(y.id) + '" data-rand="' + esc(y.id) + '" aria-pressed="' + !!ales + '"><span class="f-zona"></span><span class="f-nume"><b>' + esc(numeC(y)) + '</b><small>' + st + '</small></span><span class="f-bara">' + (nimicViu(y) ? '' : masura(v.usd_zi, v.usd_zi_batran, jos, sus)) + '</span><span class="f-bani">' + (nimicViu(y) ? '<span class="gol">încă nimic</span>' : rez(v.usd_zi ?? v.net_usd) + '<small>' + (nr(v.usd_zi_batran) ? 'Bătrânul ' + usd(v.usd_zi_batran) : nr(v.net_usd) ? 'până acum' : 'abia născut') + '</small>') + '</span></button>' + (!larg && ales ? fisaCreier(c, A, y) : '') + '</li>';
  }
  const doarFisa = !larg && a && !A.R.includes(a) ? fisaCreier(c, A, a) : '';
  return cap(text, cap1 + '<div class="f-doi"><div class="f-arbore"><div class="f-antet" aria-hidden="true"><span class="f-zona"><span>Generația</span><span class="f-gen" data-fix></span></span><span>Cine trăiește</span><span class="f-et">Pe zi, pe viu; linia e Bătrânul, regula fixă</span></div><div class="f-corp"><svg id="fam-fire" class="fam-fire" data-fix aria-hidden="true"></svg><ul>' + h + '</ul></div>' + (A.R.length ? '<p class="f-leg">' + [[A.sef, 'sef', 7, 'conduce'], [1, 'viu', 5.5, 'trăiește'], [cand1, 'cand', 5, 'la examen'], [A.P.size > A.R.length, 'stra', 4, 'strămoș pensionat'], [A.praf.length, 'praf', 2.6, 'fără urmași']].filter(q => q[0]).map(q => '<span><svg viewBox="0 0 16 16"><circle class="c-' + q[1] + '" cx="8" cy="8" r="' + q[2] + '"/></svg>' + q[3] + '</span>').join('') + '</p>' : '<p class="liber">Niciun creier nu trăiește acum.</p>') + doarFisa + '</div>' + (larg && a ? fisaCreier(c, A, a) : '') + '</div>' + intamplari(c, A));
}
const latimea = () => { const e = $('ecran'); return e && e.clientWidth || 1200; };
function fisaCreier(c, A, x) {
  const v = x.viu || {}, e = x.examen || {}, i = x.invatat || {}, leg = y => '<button type="button" class="leg" data-act="creier" data-v="' + esc(y.id) + '">' + esc(numeC(y)) + '</button>', P = A.parinti(x).map(k => A.M.get(k)), K0 = A.copii(x), K = K0.filter(y => y.stare !== 'respins'), nK = K0.length - K.length, viuE = A.traieste(x), sp = lista(c.specii).find(q => q.id === x.specie) || {}, G = Array.isArray(x.grupuri) ? x.grupuri : [];
  const r = (t, d) => '<div><dt>' + t + '</dt><dd>' + d + '</dd></div>', cat = (t, m, b, sub) => '<div class="f-cat"><p><b>' + t + '</b> <span class="sters">' + sub + '</span></p>' + masura(m, b) + '<p>' + rez(m) + ' pe zi; Bătrânul ' + (nr(b) ? usd(b) : '—') + '</p></div>';
  const st = x === A.sef ? ['conduce', 1] : { campion: ['trăiește', 1], viu: ['trăiește', 1], candidat: ['la examen', 0], pensionat: ['pensionat', 0], respins: ['respins la examen', 0] }[x.stare] || [x.stare, 0], cerut = { claude: 'cerut de Claude', cosmin: 'cerut de tine', fabrica: 'născut de la sine' }[x.cerut_de];
  return '<section class="fisa-c" data-k="fisa-c" aria-label="Fișa lui ' + esc(numeC(x)) + '"><div><h3>' + esc(numeC(x)) + et(st[0], st[1]) + '</h3><p class="sters">' + [Maj([sp.nume ? 'din neamul „' + esc(sp.nume) + '”' : '', nr(x.generatie) ? 'generația ' + x.generatie : ''].filter(Boolean).join(', ')), sec(x.nascut_la) ? 'Născut ' + cand(sec(x.nascut_la)) + (cerut ? ', ' + cerut : '') : ''].filter(Boolean).map(punct).join(' ') + '</p>' + (x.motiv && !(viuE && nr(e.usd_zi) && /la examen, Bătrânul/.test(x.motiv)) ? '<p class="f-motiv">' + esc(punct(Maj(String(x.motiv)))) + '</p>' : '') +
    (nr(v.usd_zi) ? cat('Pe viu', v.usd_zi, v.usd_zi_batran, (nr(v.zile) ? durata(v.zile * ZI, true) + ', ' : '') + 'în total ' + semnat(v.net_usd, 2, MIC + 'USD')) : nimicViu(x) ? '<div class="f-cat"><p><b>Pe viu</b> <span class="sters">încă niciun ordin prins</span></p></div>' : nr(v.net_usd) ? '<div class="f-cat"><p><b>Pe viu</b> <span class="sters">prima zi întreagă nu s-a încheiat</span></p><p>' + rez(v.net_usd) + ' până acum</p></div>' : '') + (nr(e.usd_zi) ? cat('La examen', e.usd_zi, e.usd_zi_batran, (nr(e.zile) ? e.din_studiu ? 'rețeta lui, pe ' + zile(e.zile) + ' ascunse din studiu' : zile(e.zile) + ' pe care nu le văzuse' : '') + (e.trecut === true ? ', trecut' : e.trecut === false ? ', picat' : ', încă nu s-a încheiat')) : '') +
    '</div><div><dl class="mic">' + r('Părinți', P.length ? P.map(leg).join(' și ') : Array.isArray(x.parinti) && x.parinti.length ? esc(x.parinti.join(', ')) : 'niciunul, e primul') + (K.length || nK ? r('Copii', K.slice(0, 6).map(leg).join(', ') + (K.length > 6 ? ' și încă ' + (K.length - 6) : '') + (nK ? (K.length ? ' și ' : '') + numar(nK, 'unul respins la examen', 'respinși la examen') : '')) : nr(x.copii) && x.copii ? r('Copii', fmt(x.copii, 0)) : '') + (G.length ? r('Învață din', G.map(g => esc(deGrup(g))).join(', ')) : '') +
    (nr(i.umpleri) ? r('A învățat pe', numar(i.umpleri, 'un ordin prins', 'ordine prinse') + (sec(i.de_la) && sec(i.pana_la) ? ', ' + ziMic(sec(i.de_la)) + ' – ' + ziMic(sec(i.pana_la)) : '')) : '') + (Array.isArray(x.straturi) && x.straturi.length ? r('Neuroni', x.straturi.filter(nr).join(' + ') + (nr(x.parametri) ? ', cu ' + numar(x.parametri, 'o legătură', 'legături') : '')) : '') + '</dl>' +
    (viuE && viu('dirijor') ? puneSef(x) + '<p class="f-cere"><button type="button" class="simplu" data-act="spune" data-v="' + esc('Fă un copil din ' + numeC(x) + ', care să învețe și din ') + '">Cere un copil</button> <button type="button" class="simplu" data-act="spune" data-v="' + esc('Pensionează-l pe ' + numeC(x) + '. Motivul meu: ') + '">Cere pensionarea</button><small>Se deschide discuția cu Claude, cu fraza începută.</small></p>' : '') + '</div></section>';
}
function puneSef(x) {            // omul poate pune el campionul; „fixat” se vede și se eliberează tot de aici
  const v = val('campion'), id = String(x.id), h = (viu('curajos') || {}).conduce || {}; if (typeof v !== 'string' || x.stare === 'candidat') return '';
  return '<p class="f-cere">' + (v !== id ? '<button type="button" class="simplu" data-act="sef" data-v="' + esc(id) + '"' + (S.post['s:campion'] ? ' aria-busy="true"' : '') + '>' + (S.arb && S.arb.sef === x ? 'Ține-l la conducere' : 'Pune-l să conducă') + '</button>' : '<b>' + (h.creier === x.id || !h.nume ? 'Conduce fiindcă ' + (lacat('campion') ? 'l-ai ales tu.' : 'l-a ales Claude.') : 'Preia conducerea în câteva secunde.') + '</b> <button type="button" class="simplu" data-act="sef" data-v="automat">Lasă să conducă cel mai bun</button> ' + lacat('campion')) + '</p>' + gresit('s:campion', 'Nu s-a schimbat.');
}
const faraFisaDe = A => x => { const t = String(x.text), b = A.M.get(x.creier), m = b && b.motiv ? String(b.motiv).replace(/[.\s]+$/, '') : '', i = m.length > 40 ? t.toLowerCase().indexOf(m.toLowerCase()) : -1; return i > 0 ? t.slice(0, i).replace(/[\s:;,.]+$/, '') : t; };      // ce scrie deja în fișa creierului nu se repetă în listă
function intamplari(c, A) {      // pensionările stau numai în lista lor, cu motivul; aici rămân nașterile, examenele și schimbările de conducere
  const faraFisa = faraFisaDe(A), E = lista(c.evenimente).filter(x => x.text && x.fel !== 'pensionare').sort((a, b) => (b.t || 0) - (a.t || 0)), plecat = x => x.plecat_la || x.nascut_la || 0, gata = s => A.L.filter(x => x.stare === s).sort((a, b) => plecat(b) - plecat(a)), Pe = gata('pensionat'), Re = gata('respins'), ales = S.stinsi || (Pe.length ? 'pensionat' : 'respins'), F = ales === 'pensionat' ? Pe : Re, n = 7; if (!E.length && !Pe.length && !Re.length) return '';
  return '<div class="registru f-jos"><section><h3>Ce s-a întâmplat</h3>' + (E.length ? '<ol class="jurnal">' + (S.toate.fam ? E : E.slice(0, n)).map(x => '<li data-k="' + esc([x.t, x.fel, x.creier].join()) + '"><time>' + (sec(x.t) ? cand(sec(x.t)) : '—') + '</time><span>' + esc(punct(faraFisa(x))) + '</span></li>').join('') + '</ol>' + maiMult('fam', E.length, n, 'Vezi toate cele ' + numar(E.length, 'o întâmplare', 'întâmplări')) : '<p class="liber">Încă nimic.</p>') + '</section>' +
    '<section><h3>Cine a plecat și de ce</h3>' + (Pe.length && Re.length ? '<div class="comut" role="group" aria-label="Cine a plecat">' + buton('stinsi', 'pensionat', 'Pensionați ' + Pe.length, ales === 'pensionat') + buton('stinsi', 'respins', 'Respinși la examen ' + Re.length, ales === 'respins') + '</div>' : '') + (F.length ? '<ul class="f-stinsi">' + (S.toate.stinsi ? F : F.slice(0, n)).map(x => '<li data-k="s-' + esc(x.id) + '"><button type="button" class="leg" data-act="creier" data-v="' + esc(x.id) + '">' + esc(numeC(x)) + '</button><span class="sters">' + (sec(x.plecat_la) ? cand(sec(x.plecat_la)).replace(/ la .*/, '') : x.stare === 'respins' ? 'respins' : 'pensionat') + '</span><span>' + (x.motiv ? esc(punct(Maj(String(x.motiv).replace(/^nu a trecut examenul: /, '')))) : 'Motivul nu a fost scris.') + '</span></li>').join('') + '</ul>' + maiMult('stinsi', F.length, n, 'Vezi toți cei ' + numar(F.length, 'unul', '').trim()) : '<p class="liber">Nimeni, până acum.</p>') + '</section></div>';
}
function arbore() {              // liniile se trag după ce rândurile și-au luat locul: pe orizontală generațiile, pe verticală neamurile
  const s = $('fam-fire'), A = S.arb; if (!s || !A) return; const G = s.parentElement.getBoundingClientRect(), z = s.parentElement.querySelector('.f-zona'); if (!z || !G.height) return; const W = Math.round(z.getBoundingClientRect().width), H = Math.round(G.height), Y = {};
  s.parentElement.querySelectorAll('[data-rand]').forEach(e => { const q = e.getBoundingClientRect(); Y[e.dataset.rand] = Math.round(q.top - G.top + q.height / 2); });
  const P = [...A.P].map(k => A.M.get(k)), g1 = Math.max(1, ...P.map(A.gen), ...A.praf.map(q => A.gen(q.x))), L0 = 12, incap = Math.max(1, Math.floor((W - 2 * L0 - 8) / 13)), g0 = Math.max(1, g1 - incap), pas = Math.min(46, (W - 2 * L0 - 8) / Math.max(1, g1 - g0)), X = g => g < g0 ? 1 : L0 + pas * (g - g0), y = x => Y[A.prim.get(x.id)] ?? Y[x.id], a = alesC(A), drum = new Set(a ? A.neam(a).map(x => x.id) : []);
  const ch = JSON.stringify([W, H, g0, Y, a && a.id, A.sef && A.sef.id, A.L.length, P.map(x => [x.id, x.stare])]); if (s.__ch === ch) return; s.__ch = ch; let h = '', sus = '', nod = '', ax = '';
  const cale = (x1, y1, x2, y2) => { const m = x1 + (x2 - x1) / 2, r = Math.min(7, Math.abs(y2 - y1) / 2, (x2 - x1) / 2), d = Math.sign(y2 - y1); return y1 === y2 ? 'M' + x1 + ' ' + y1 + 'H' + x2 : 'M' + x1 + ' ' + y1 + 'H' + (m - r) + 'q' + r + ' 0 ' + r + ' ' + r * d + 'V' + (y2 - r * d) + 'q0 ' + r * d + ' ' + r + ' ' + r * d + 'H' + x2; };
  for (const x of P) {
    const t = A.tata(x), x2 = A.traieste(x) ? Math.max(L0, X(A.gen(x))) : X(A.gen(x)), y2 = y(x), da = drum.has(x.id); if (y2 == null) continue; if (t && A.P.has(t.id) && y(t) != null) { const l = '<path class="' + (da && drum.has(t.id) ? 'da' : '') + '" d="' + cale(X(A.gen(t)), y(t), Math.max(x2, X(A.gen(t)) + 1), y2) + '"/>'; if (da) sus += l; else h += l; }
    if (a && a.id === x.id) for (const k of A.parinti(x).slice(1)) { const q = A.M.get(k); if (A.P.has(k) && y(q) != null) sus += '<path class="doi" d="M' + X(A.gen(q)) + ' ' + y(q) + 'L' + x2 + ' ' + y2 + '"/>'; }
    if (A.traieste(x)) h += '<path class="fir-r" d="M' + (x2 + 9) + ' ' + y2 + 'H' + (W - 2) + '"/>';
    const st = x === A.sef ? ['c-sef', 8] : x.stare === 'candidat' ? ['c-cand', 5.5] : A.traieste(x) ? ['c-viu', 6] : ['c-stra', 4]; if (A.gen(x) >= g0 || A.traieste(x)) nod += '<circle class="' + st[0] + (a && a.id === x.id ? ' ales' : '') + '" cx="' + x2 + '" cy="' + y2 + '" r="' + st[1] + '" data-c="' + esc(x.id) + '"><title>' + esc(numeC(x)) + '</title></circle>';
  }
  const loc = {}; for (const { x, a: p } of A.praf) { const g = A.gen(x), k = p.id + '|' + g, i = loc[k] = (loc[k] ?? -1) + 1, y0 = y(p); if (i > 5 || y0 == null || g < g0) continue; nod += '<circle class="c-praf' + (a && a.id === x.id ? ' ales' : '') + '" cx="' + (X(g) - 3 + 6 * (i % 2)) + '" cy="' + (y0 + 12 + 6 * (i >> 1)) + '" r="' + (a && a.id === x.id ? 4 : 2.3) + '" data-c="' + esc(x.id) + '"><title>' + esc(numeC(x)) + '</title></circle>'; }
  s.setAttribute('viewBox', '0 0 ' + W + ' ' + H); s.setAttribute('width', W); s.setAttribute('height', H); s.innerHTML = h + sus + nod;
  const an = s.closest('.f-arbore').querySelector('.f-gen'), rar = Math.ceil(24 / pas); if (an) { for (let g = g0; g <= g1; g++) if ((g - g0) % rar === 0) ax += '<i style="left:' + X(g).toFixed(0) + 'px">' + (g === g0 && g0 > 1 ? '…' : g) + '</i>'; an.innerHTML = ax; }
}

// ---- Creier: „Plasa adâncă” și „Laboratorul”, scrise de procesele lor; fără date nu se vede nimic din ele -----------------------------------
function cereCreier() {          // numai cât se vede ecranul: plasa la un minut, laboratorul la 10 minute (tabelul lui se schimbă o dată pe lună)
  if (document.hidden) return; S.cerut = S.cerut || {};
  for (const [c, ms] of [['plasa', 60000], ['laborator', 600000], ['straturi', 60000], ['geometrie', 60000]]) if (Date.now() - ((LUAT[c] || {}).t || 0) > ms && Date.now() - (S.cerut[c] || 0) > 30000) { S.cerut[c] = Date.now(); window.get(c, 12000).catch(() => { /* rămâne ce era */ }); }
}
const PLASA = { id: 'formator', nume: 'Plasa adâncă', ce_face: 'Ține ordine virtuale departe de preț, de ambele părți, și prinde vânzările și cumpărările grăbite.', castiga_cand: 'cineva cumpără sau vinde în grabă, iar prețul revine' };
function plasa(s) {              // cifrele vin din fișierul procesului ei (timpul în secunde), altfel de la cont, care citește același fișier; s = sursa „formator”, dacă există
  const p = luat('plasa') || {}, c = p.stare !== 'nepornit' && p.cont && typeof p.cont === 'object' ? p.cont : null, x = (s || {}).exercitiu || {}, are = c || nr((s || {}).exercitiu_usd); if (!are) return s ? exercitiu(s, 10) : '';
  const la = t => nr(t) ? t < 1e11 ? 1000 * t : t : null, K = serie(x.curba), scris = c ? la(p.scris_la) : K.length ? K[K.length - 1][0] : null, tace = c ? scris && LUAT.plasa.t - scris > 6e4 : x.vechi, stop = c ? p.stare === 'oprit' || !!c.oprit : /^oprit/i.test(s.mesaj || ''), n = v => nr(v) ? fmt(v, 0) : '—';
  const v1 = la(p.verdict_intermediar_la), v2 = c ? la(p.verdict_final_la) : laData(s.verdict_la), v = v1 && v1 > Date.now() ? v1 : v2, vd = c ? p.verdict && p.verdict.text : s.verdict, stare = c ? p.text : s.mesaj, z = c ? p.zile_de_la_pornire : s.zile_exercitiu, azi = c ? c.net_azi : x.azi_usd;
  const spus = String(stare || '').replace(/(\d+) piețe/g, (_, k) => numar(+k, 'o piață', 'piețe')).replace(/^Merge: o/, 'O');
  return '<article data-k="formator" class="sursa">' + sCe({ ...PLASA, reguli: (s || {}).nume === PLASA.nume ? s.reguli : '' }, stop ? et('oprit definitiv') : tace ? et('nu mai scrie') : p.stare === 'incalzire' ? et('se pregătește') : p.stare === 'asteapta_date' ? et('așteaptă date') : et('lucrează', 1)) +
    sMic('Azi', [['Rezultat, după costuri', rez(azi)], ...(c ? [['Ordine prinse', '<b>' + n(c.umpleri_azi) + '</b>' + (nr(c.umpleri_total) ? '<small>' + n(c.umpleri_total) + ' de la pornire</small>' : '')], ['Ordine care așteaptă', '<b>' + n(c.ordine_deschise) + '</b>' + (nr(c.piete_active) ? '<small>pe ' + numar(c.piete_active, 'o piață', 'piețe') + '</small>' : '')]] : [])]) +
    sSig(null, vd ? 'Socoteala de până acum: ' + esc(punct(simplu(vd))) + (v && peste(v) ? ' ' + (v === v2 ? 'Verdictul final' : 'Primul verdict') + ' pe ' + ziMare(v) + ', cel mai devreme.' : '') : !v ? 'Data verdictului nu e fixată.' : (v === v1 ? 'Primul verdict' : 'Verdictul final') + (peste(v) ? ' pe ' + ziMare(v) + ', cel mai devreme ' + peste(v) + '.' : ' așteaptă destule zile cu date bune.')) +
    sBani('Rezultat până acum', c ? c.net_total : s.exercitiu_usd, x.curba, deZile(z) + ' ' + (tace && !stop ? 'Nu a mai scris date' + (scris ? ' de ' + durata(Date.now() - scris, true) : '') + '; cifrele sunt de atunci.' : esc(punct(spus)))) + '</article>';
}
const VERD = { 'de propus': 'v-prop', 'de urmărit': 'v-urm', 's-a stricat': 'v-rau', nu: 'v-nu' };
const simplu = t => String(t || '').replace(/ \(t [^)]*\)/g, '').replace(/ și t \d+(,\d+)?/g, ' și o dovadă mai puternică').replace(/, t [-−]?\d+(,\d+)?/g, '').replace(/(^|[^\d\w])-(\d)/g, '$1−$2');
function laborator() {
  const L = luat('laborator'); if (!L || !lista(L.casute).length) return ''; const K0 = x => x.metoda + '|' + x.clasa, C = new Map(lista(L.casute).map(c => [K0(c), c])), N = new Map(lista(L.nu_se_aplica).map(c => [K0(c), c.motiv])), M = lista(L.metode).filter(m => lista(L.casute).some(c => c.metoda === m.id)), K = lista(L.clase).filter(k => lista(L.casute).some(c => c.clasa === k.id));
  const cl = K.some(k => k.id === S.labClasa) ? S.labClasa : (K.find(k => k.id === 'monede') || K[0] || {}).id, a = C.get(S.lab), zi = x => laData(x) ? ziMare(laData(x)) : '—', nrv = L.rezumat_verdicte || {}, sch = lista(L.schimbari).filter(x => x.text);
  const casuta = (m, k) => { const id = m.id + '|' + k.id, c = C.get(id); return '<td class="' + (k.id === cl ? 'c-ales' : '') + '"><button type="button" class="lab-c ' + (c ? VERD[c.verdict] || 'v-nu' : 'v-gol') + '" data-act="lab" data-v="' + esc(id) + '" aria-pressed="' + (S.lab === id) + '" aria-label="' + esc(m.nume + ', ' + k.nume + ': ' + (c ? c.verdict : 'nu se aplică')) + '">' + (c ? semnat(c.an_pct, 1, '%') + (nr(c.an_zile) && c.an_zile < 365 ? '<small>' + (c.an_zile < 60 ? zile(c.an_zile) : Math.round(c.an_zile / 30.4) + ' luni') + '</small>' : '') : '·') + '</button></td>'; };
  const rand = (n, v, z = 1) => '<div><dt>' + n + '</dt><dd>' + rez(v, '%', z) + '</dd></div>';
  return '<section class="lab" id="s-lab"><h2>Laboratorul</h2><p>' + esc(simplu(L.pe_scurt || L.mesaj)) + '</p>' + (L.stare === 'ruleaza' || L.stare === 'eroare' ? '<p class="sters">' + esc(L.mesaj) + '</p>' : '') + '<p class="sters">Laboratorul numai propune. Nu tranzacționează. Date până la ' + zi(L.date_pana_la) + (laData(L.urmatoarea) ? '; măsoară din nou pe ' + zi(L.urmatoarea) : '') + '.</p>' +
    (sch.length ? '<h3>Ce s-a schimbat' + (laData((L.comparat_cu || {}).pana) ? ' față de ' + zi(L.comparat_cu.pana) : '') + '</h3><ul class="puncte">' + sch.slice(0, 6).map(x => '<li>' + esc(simplu(x.text).replace(' · ', ', ')) + '</li>').join('') + '</ul>' : '') +
    '<div class="cap-tab"><p>Fiecare metodă, pe fiecare fel de piață: cât ar fi adus în ultimele 12 luni, după costuri. Apasă pe o cifră ca să vezi de ce.</p>' + alege('lab-clasa', cl, 'Piețe', K.map(k => [k.id, k.nume])).replace('class="alege"', 'class="alege numai-mic"') + '</div>' +
    '<p class="lab-leg">' + Object.entries(VERD).map(([v, c]) => '<span><i class="' + c + '"></i>' + v + (nr(nrv[v]) ? ' ' + nrv[v] : '') + '</span>').join('') + '</p><table class="t-lab"><thead><tr><th scope="col">Metoda</th>' + K.map(k => '<th scope="col" class="' + (k.id === cl ? 'c-ales' : '') + '" title="' + esc(k.nume) + '">' + esc((/^monede/.test(k.id) ? 'Monede ' : '') + String(k.scurt || k.nume).toLowerCase().replace(/^./, x => /^monede/.test(k.id) ? x : x.toUpperCase()).replace('sua', 'SUA').replace('asia', 'Asia')) + '</th>').join('') + '</tr></thead><tbody>' + M.map(m => '<tr><th scope="row">' + esc(m.nume) + '</th>' + K.map(k => casuta(m, k)).join('') + '</tr>').join('') + '</tbody></table>' +
    (S.lab && (a || N.has(S.lab)) ? '<div class="lab-fisa" data-k="lab-fisa"><div><h3>' + esc((a && a.nume || [M.find(m => m.id === S.lab.split('|')[0]), K.find(k => k.id === S.lab.split('|')[1])].map(x => x && x.nume).join(', ')).replace(' · ', ', ')) + '</h3>' + (a ? '<p><b>' + esc(Maj(a.verdict)) + '.</b> ' + esc(punct(Maj(simplu(a.motiv)))) + (a.neactualizata ? ' Cifrele sunt mai vechi: acum nu s-a putut calcula.' : '') + '</p><p class="sters">' + esc((M.find(m => m.id === a.metoda) || {}).ce_face || '') + ' ' + ({ in_cont: 'Lucrează în cont.', in_exercitiu: 'Lucrează în exercițiu.' }[a.stare] || 'Nu e folosită acum.') + '</p>' : '<p>Nu se aplică: ' + esc(N.get(S.lab)) + '.</p>') + '</div>' +
      (a ? '<dl>' + rand('Ultima lună încheiată', a.luna_pct) + rand('Ultimele ' + (nr(a.an_zile) && a.an_zile < 365 ? zile(a.an_zile) : '12 luni'), a.an_pct) + (nr(a.pornire_pct) ? rand('De la pornirea laboratorului', a.pornire_pct) : '') + rand('Cea mai mare scădere', nr(a.scadere_max_pct) ? -Math.min(100, a.scadere_max_pct) : null) + '</dl>' : '') + '</div>' : '') + '</section>';
}

// ---- Dirijorul: discuția cu Claude, hotărârile lui, ideile și mânerele omului ------------------------------------------------------------------
const STARI_CL = { gata: ['Claude e gata', 'bun'], gandeste: ['Claude gândește', 'bun'], neinstalat: ['Claude nu e instalat', 'gri'], neconectat: ['Claude nu e conectat', 'gri'], limita: ['Claude ia o pauză', 'atent'], eroare: ['Claude nu răspunde', 'atent'], oprit: ['Claude e oprit', 'gri'] };
const CINE = { cosmin: 'tu', claude: 'Claude', orchestrator: 'coordonatorul', aplicatia: 'aplicația' };
function scris(t) {              // textul cuiva: rânduri, liste și îngroșări; nimic din el nu devine cod
  const R = []; for (const r of esc(String(t ?? '')).replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').split(/\n/)) { const m = /^\s*(?:[-•*]|\d+[.)])\s+(.*)/.exec(r), u = R[R.length - 1], f = m ? 'ul' : r.trim() ? 'p' : ''; if (!f) R.push(['', []]); else if (u && u[0] === f) u[1].push(m ? m[1] : r); else R.push([f, [m ? m[1] : r]]); }
  return R.filter(x => x[0]).map(([f, L]) => f === 'ul' ? '<ul>' + L.map(x => '<li>' + x + '</li>').join('') + '</ul>' : '<p>' + L.join('<br>') + '</p>').join('');
}
const schita = k => citit('ai-schita-' + k) || '';      // textul netrimis rămâne și după o reîncărcare a paginii
const camp = (k, et, loc) => '<label class="ascuns" for="' + k + '">' + et + '</label><textarea id="' + k + '" data-k="' + k + '" data-fix data-schita="' + k + '" rows="1" maxlength="4000" enterkeyhint="send" placeholder="' + loc + '">' + esc(schita(k)) + '</textarea>';
function conectare(c) {          // parola nu trece niciodată prin pagină: conectarea se face numai în fereastra oficială
  const ast = seConecteaza(c), t = String(c.text || ''), b = (v, n, cl = 'buton') => '<button type="button" class="' + cl + '" data-act="claude" data-v="' + v + '"' + (S.post['claude'] ? ' aria-busy="true"' : '') + '>' + n + '</button>';
  if (!ast && /^Verific/.test(t)) return '<p class="d-conect" data-k="conect">' + esc(punct(t)) + '</p>';
  return '<div class="d-conect" data-k="conect"><h2>' + (ast ? 'Urmează pașii din fereastra deschisă' : 'Conectează Claude, ca să poți vorbi cu el') + '</h2>' + (ast ? '<p>Dacă nu vezi fereastra, caut-o în bara de jos a ecranului. Dacă te întreabă ceva, apasă D; apoi intră în contul tău pe pagina Claude din browser și apasă Authorize. Discuția pornește singură aici.</p>' + (S.incaNu ? '<p role="status"><b>Încă nu e conectat.</b> Termină pașii din fereastră, apoi apasă din nou.</p>' : '') :
    (t && !/^Claude nu e conectat/.test(t) ? '<p>' + esc(punct(t)) + '</p>' : '') + '<ol class="pasi"><li><b>Apeși pe buton</b></li><li><b>Se deschide fereastra de conectare</b><span>Dacă te întreabă ceva, apeși D.</span></li><li><b>Te conectezi tu, pe pagina oficială Claude</b><span>Se deschide în browser; la sfârșit apeși Authorize. Parola nu trece prin aplicație.</span></li></ol>') +
    '<p class="d-but">' + (ast ? b('verifica', 'M-am conectat') + b('conecteaza', 'Deschide fereastra din nou', 'simplu') : b('conecteaza', 'Conectează Claude')) + '</p>' + gresit('claude', 'Nu s-a putut.') + '</div>';
}
function discutia(D) {
  const c = D.claude || {}, st = STARI_CL[gandeste(D) ? 'gandeste' : c.stare] || ['Claude', 'gri'], fara = faraCl(c), L = lista(D.discutie).slice().sort((a, b) => (a.t || 0) - (b.t || 0) || (a.id || 0) - (b.id || 0)).slice(-80), u = L[L.length - 1], cand1 = ['gata', 'gandeste'].includes(c.stare) && sec(c.urmatorul_la), but = (v, n) => '<button type="button" class="simplu" data-act="claude" data-v="' + v + '"' + (S.post['claude'] ? ' aria-busy="true"' : '') + '>' + n + '</button>';
  let zi = '', h = ''; for (const m of L) {
    const t = sec(m.t), z = t ? cheie(t) : zi, cap = z !== zi ? '<li class="m-zi" data-k="z' + z + '">' + cand(t).replace(/ la .*/, '') + '</li>' : ''; zi = z; const o = '<time>' + ora(t) + '</time>', k = ' data-k="m' + esc(m.id) + '"';
    h += cap + (m.cine === 'cosmin' ? '<li class="m-tu"' + k + '><div class="m-text">' + scris(m.text) + '</div>' + o + (m.stare === 'eroare' ? '<span class="m-er">Nu a ajuns la Claude. <button type="button" class="leg" data-act="din-nou" data-v="' + esc(m.id) + '">Trimite din nou</button></span>' : '') + '</li>' : m.cine === 'aplicatia' ? '<li class="m-app"' + k + '>' + esc(peRomaneste(m.text)) + ' ' + o + '</li>' : '<li class="m-el"' + k + '><p class="m-cine"><b>' + esc(Maj(CINE[m.cine] || m.cine)) + '</b> ' + o + '</p><div class="m-text">' + scris(m.text) + '</div></li>');
  }
  if (S.trimis) h += '<li class="m-tu m-pleaca" data-k="m-pleaca"><div class="m-text">' + scris(S.trimis) + '</div><time>se trimite…</time></li>';
  if (gandeste(D)) h += '<li class="m-gand" data-k="m-gand"><span class="trei" aria-hidden="true"><i></i><i></i><i></i></span>Claude gândește…</li>';
  else if (u && u.cine === 'cosmin' && u.stare !== 'eroare' && !S.trimis && c.stare !== 'gata') h += '<li class="m-app" data-k="m-ast">' + (fara ? 'Îți răspunde după ce îl conectezi.' : c.stare === 'oprit' ? 'Îți răspunde după ce îl pornești.' : 'Îți răspunde îndată ce își revine.') + '</li>';
  const pas = nr(c.apeluri_azi) ? (c.apeluri_azi ? 'S-a gândit ' + (c.apeluri_azi === 1 ? 'o dată' : 'de ' + c.apeluri_azi + ' ori') + ' azi' : 'Azi nu s-a gândit încă') + (nr(c.apeluri_max) ? ', din cel mult ' + c.apeluri_max : '') + (c.raspunsuri_azi > 0 ? ', și ți-a răspuns ' + (c.raspunsuri_azi === 1 ? 'o dată' : 'de ' + c.raspunsuri_azi + ' ori') : '') + (cand1 > Date.now() ? '; urmează la ' + ora(cand1) : '') + '.' : '';
  return '<section class="d-chat" id="s-chat"><div class="d-cap"><h2 class="d-stare ' + st[1] + '"><i></i>' + st[0] + '</h2>' + (c.stare === 'gata' ? but('gandeste_acum', 'Gândește acum') : c.stare === 'oprit' ? but('porneste', 'Pornește-l') : c.stare === 'eroare' ? but('verifica', 'Verifică') : '') + (!fara && /[Aa]pasă „Conectează”/.test(c.text || '') ? but('conecteaza', 'Conectează') : '') + '<p class="sters">' + [fara ? '' : c.text ? esc(punct(String(c.text))) : '', fara ? '' : pas].filter(Boolean).join(' ') + '</p></div>' + (fara ? conectare(c) : (Date.now() - S.conect < 60000 ? '<p class="d-spus" role="status">S-a deschis fereastra de conectare; urmează pașii din ea.</p>' : '') + gresit('claude', 'Nu s-a putut.')) +
    (h || !fara ? '<ul class="d-fir" id="d-fir" data-k="d-fir" role="log" aria-label="Discuția cu Claude" tabindex="0">' + (h || '<li class="m-app" data-k="m-gol">Aici apare discuția cu Claude.</li>') + '</ul>' : '') + (!fara && !S.trimis && !L.some(m => m.cine === 'cosmin') ? '<div class="m-gol" data-k="m-incep"><p>Scrie-i ce vrei să se întâmple. De exemplu:</p>' + ['Ce faci acum cu contul?', 'De ce a pierdut azi?', 'Vreau mai multe tranzacții pe acțiuni.'].map(t => '<button type="button" class="simplu" data-act="scrie" data-v="' + t + '">' + t + '</button>').join('') + '</div>' : '') +
    '<div class="d-scrie" data-k="d-scrie">' + camp('mesaj', 'Mesajul tău pentru Claude', 'Scrie-i lui Claude…') + '<button type="button" class="buton" data-act="trimite" data-v="mesaj" aria-label="Trimite mesajul"' + (S.post['mesaj'] ? ' aria-busy="true"' : '') + '>' + icon('trimite') + '<span>Trimite</span></button></div><p class="sters d-ajutor"><span id="mesaj-n" data-fix role="status"></span><span class="cu-taste">Enter trimite, Shift+Enter trece pe rând nou.</span></p>' + gresit('mesaj', 'Nu s-a trimis; textul tău e în căsuță.') + '</section>';
}
/* Studiile vorbesc în puncte de bază (pb) și în „t”; omul, în procente și în „dovadă”. Se schimbă numai cuvintele: 12 pb = 0,12%, iar un t negativ nu se mai scrie, fiindcă minusul se vede deja în procente */
const peRomaneste = t => String(t ?? '').replace(/(?:[+−-]?\d+(?:,\d+)?(?:–| și | până la ))?[+−-]?\d[\d.]*(?:,\d+)? pb\b/g, m => { const p = m.slice(0, -3).replace(/[+−-]?\d[\d.]*(?:,\d+)?/g, x => { const v = parseFloat(x.replace(/^[+−-]/, '').replace(/\./g, '').replace(',', '.')) / 100; return (/^[+−-]/.exec(x) || [''])[0] + v.toLocaleString(RO, { minimumFractionDigits: v ? 2 : 0, maximumFractionDigits: v < .1 ? 3 : 2 }); }); return p.replace(/( și | până la )/, '%$1') + '%'; })
  .replace(/ ?\(t ([^)]*)\)/g, (m, x) => /(^|[^−\d,-])\d/.test(x) ? ' (dovada ' + x + ')' : '').replace(/[,;] t [−-]\d+(?:,\d+)?(?! din)/g, '').replace(/(^|[^\p{L}])t (?=[+−-]?\d|de cel puțin|peste|sub |din )/gu, (m, a, i) => a + (i || a ? 'dovada ' : 'Dovada ')).replace(/(ovada [−+\d,]+ din [\d,]+) cerut\b/g, '$1 cât trebuie').replace(/Sharpe/g, 'câștig față de risc');
const dovada = (t, prag) => nr(t) && nr(prag) ? '<p class="dovada">' + masura(Math.max(0, t), prag, 0, Math.max(prag * 1.3, t)) + '<span>Dovada: <b>' + cifre(t, 1) + '</b> din ' + cifre(prag, 1) + ' cât trebuie</span></p>' : '';
const treiP = '<span class="trei" aria-hidden="true"><i></i><i></i><i></i></span>';
function simIdee(s) {            // ce a ieșit când s-a încercat regula pe istoric
  if (!s) return ''; if (s.stare === 'asteapta') return '<p class="i-sim">' + treiP + 'Se încearcă pe istoric, în atelier.</p>'; if (s.stare !== 'gata' || !nr(s.n)) return '';
  return '<div class="i-sim">' + (s.n ? '<p>Pe istoric: ' + numar(s.n, 'o tranzacție', 'tranzacții') + (nr(s.net_pb) ? ', în medie ' + rez(s.net_pb / 100, '%') + ' după costuri' : '') + '.' + (s.pe_activ ? ' Din ele, ' + fmt(s.pe_activ, 0) + (s.pe_activ === 1 ? ' e' : ' sunt') + ' pe activul de bază, dinaintea contractului Kraken, nu pe contract.' : '') + (s.ascuns ? ' Pe ultimele 90 de zile, ținute ascunse: <b>' + esc(s.ascuns) + '</b>.' : '') + '</p>' + dovada(s.t, ((viu('dirijor') || {}).atelier || {}).prag_t) : '<p>Pe istoric nu a dat nicio tranzacție.</p>') + '</div>';
}
function atelierul(D) {          // simulările cerute de Claude și brațele mici pornite din ele
  const a = D.atelier; if (!a || a.stare === 'fara_istoric') return ''; const B = lista(a.brate), u = a.ultima, x = (t, v, sub) => '<div><dt>' + t + '</dt><dd>' + v + '</dd><dd class="sub">' + sub + '</dd></div>', mx = Math.max(1, ...B.flatMap(b => [b.net_pb, b.asteptat_pb]).filter(nr)), mn = Math.min(0, ...B.flatMap(b => [b.net_pb, b.asteptat_pb]).filter(nr));
  return '<section class="d-atel" id="s-atel"><div class="d-cap2"><h2>Atelierul</h2>' + (a.acum ? '<p class="a-acum">' + treiP + '<span>Încearcă acum: <b>' + esc(a.acum) + '</b></span></p>' : '') + '</div><p class="sters">Claude scrie o regulă, aplicația o încearcă pe tot istoricul, cu costurile adevărate. Ce trece pornește singur, cu 1.000 USD virtuali.</p>' +
    '<dl class="fasie f-cap">' + x('Reguli încercate', nr(a.cerute) ? fmt(a.cerute, 0) : '—', nr(a.azi) ? 'azi, de la Claude: ' + fmt(a.azi, 0) + (nr(a.cel_mult_pe_zi) ? ' din ' + a.cel_mult_pe_zi : '') : 'de la început') + x('Au trecut', nr(a.trecute) ? fmt(a.trecute, 0) : '—', a.trecute === 0 ? 'niciuna încă' : B.length ? numar(B.length, 'una lucrează pe viu', 'lucrează pe viu') : 'niciuna nu lucrează acum') + x('La rând', nr(a.asteapta) ? fmt(a.asteapta, 0) : '—', a.asteapta ? 'se încearcă una câte una' : 'așteaptă o idee nouă') + x('Dovada cerută', cifre(a.prag_t, 1), 'crește cu fiecare regulă încercată; sub 2 poate fi noroc') + '</dl>' +
    (u && u.nume ? '<p class="a-ultima"><b>Ultima: ' + esc(u.nume) + '</b>' + et(u.trece ? 'a trecut' : 'nu a trecut', u.trece) + (u.text ? ' <span class="sters">' + esc(punct(Maj(peRomaneste(u.text)))) + '</span>' : '') + '</p>' : '') +
    (B.length ? '<h3>Pe viu, cu bani virtuali</h3><ul class="brate">' + B.map((b, i) => { const t = sec(b.pornit_la); return '<li data-k="b' + i + esc(b.nume) + '"><p class="b-n"><b>' + esc(b.nume || 'Fără nume') + '</b><span class="sters">' + (t ? (azi(t) ? 'de azi, ' + ora(t) : 'de ' + durata(Date.now() - t, true)) + '; ' : '') + (nr(b.tranzactii) ? numar(b.tranzactii, 'o tranzacție', 'tranzacții') : 'fără tranzacții') + '</span></p><p class="b-b">' + masura(b.net_pb, b.asteptat_pb, mn, mx) + '<span class="sters">' + (nr(b.net_pb) ? rez(b.net_pb / 100, '%') + ' pe tranzacție' : 'nicio tranzacție încheiată') + (nr(b.asteptat_pb) ? '; pe istoric ' + semnat(b.asteptat_pb / 100, 2, '%') : '') + '</span></p><p class="b-r">' + (b.tranzactii ? rez(b.net_usd) : '—') + '</p>' + (b.in_cuvinte ? '<details data-k="d"><summary>Regula</summary><p>' + esc(b.in_cuvinte) + '</p></details>' : '') + '</li>'; }).join('') + '</ul>' : '') + '</section>';
}
const UNDE_R = { laborator: 'laboratorul', umbra: 'umbra ei, pe viu', atelier: 'atelierul', coordonator: 'un studiu nou' };
function rezerva(D) {            // ce s-a oprit și nu s-a aruncat: de ce, ce ar trezi-o, când se verifică
  const T = lista(D.rezerva).filter(x => !eSemnal(x)), L = T.filter(x => x.stare !== 'trezita'), Z = T.filter(x => x.stare === 'trezita' && Date.now() - sec(x.verificat_la) < 14 * ZI).sort((a, b) => b.verificat_la - a.verificat_la).slice(0, 3), n = 8, idee = x => lista(D.idei).find(i => i.id === x.idee) || {}; if (!T.length && !D.atelier) return '';
  const r = (t, d, cl = '') => d ? '<div' + (cl ? ' class="' + cl + '"' : '') + '><dt>' + t + '</dt><dd>' + d + '</dd></div>' : '', om = t => t ? esc(punct(Maj(peRomaneste(t)))) : '';
  const rand = x => { const id = esc(x.id), des = S.rez === String(x.id), t = sec(x.urmatoarea), v = sec(x.verificat_la), una = q => scoate(q).replace(/[.\s]+$/, ''), I = lista(x.istoric).filter((q, i, H) => q.text && una(q.text) !== una(x.ultimul) && !(x.cifra && una(q.text).includes(una(x.cifra))) && una(q.text) !== 'oprita' && H.findIndex(r => una(r.text) === una(q.text)) === i).slice(0, 6), unde = UNDE_R[x.unde] || '';
    return '<li class="rz' + (des ? ' des' : '') + '" data-k="r' + id + '"><button type="button" class="rz-cap" data-act="rez" data-v="' + id + '" aria-expanded="' + des + '"><span class="rz-n"><b>' + esc(x.nume || 'Fără nume') + '</b></span><span class="rz-d">' + (om(x.de_ce_oprit) || 'Motivul nu a fost scris.') + '</span><span class="rz-t">' + (om(x.trezire) || '—') + '</span><span class="rz-c">' + (t ? t < Date.now() ? 'acum' : ziMic(t) : 'fără dată') + (unde ? '<small>' + unde + '</small>' : '') + '</span></button>' +
      (des ? '<div class="rz-tot"><dl>' + r('Ce face', scoate(String(x.ce || '')).trim() === scoate(String(x.nume || '')).trim() ? '' : om(x.ce)) + r('Ce ar trezi-o', om(x.trezire), 'la-tel') + r('Cifra care a oprit-o', om(x.cifra)) + r('Ultima verificare' + (v ? ', pe ' + ziMic(v) : ''), om(x.ultimul)) + '</dl>' + (I.length ? '<ol class="rz-ist">' + I.map((q, i) => '<li data-k="' + i + '"><span class="sters">' + ziMic(sec(q.t)) + '</span> ' + om(q.text) + '</li>').join('') + '</ol>' : '') + '<p class="rz-but"><button type="button" class="simplu" data-act="trezeste" data-v="' + id + '"' + (S.post['rez' + x.id] ? ' aria-busy="true"' : '') + '>Încearc-o din nou</button><span class="sters">Trece în studiu, la idei.</span></p>' + gresit('rez' + x.id, 'Nu s-a putut.') + '</div>' : '') + '</li>'; };
  return '<section class="d-rez" id="s-rez"><h2>Rezerva</h2><p class="sters">' + (L.length ? Maj(numar(L.length, 'o idee oprită', 'idei oprite')) + ', ' + (L.length === 1 ? 'nu e aruncată' : 'niciuna aruncată') + '. ' : 'Aici stă ce nu a mers, cu cifra care a oprit-o. ') + 'Când se schimbă ce le-a oprit, se încearcă din nou.</p>' + (S.spus && S.spus.k === 'rez' ? '<p class="d-spus" role="status">' + S.spus.t + '</p>' : '') +
    (Z.length ? '<ul class="rz-trez">' + Z.map(x => { const k = PASI_I.indexOf(idee(x).stare); return '<li data-k="z' + esc(x.id) + '"><span class="et da">s-a trezit</span> <b>' + esc(x.nume) + '</b> <span class="sters">' + cand(sec(x.verificat_la)) + (k >= 0 ? '; acum e ' + NUME_I[k] : '') + '</span></li>'; }).join('') + '</ul>' : '') +
    (L.length ? '<div class="rz-antet" aria-hidden="true"><span>Ce s-a oprit</span><span>De ce</span><span>Ce ar trezi-o</span><span>Se verifică</span></div><ul class="rez">' + (S.toate.rez ? L : L.slice(0, n)).map(rand).join('') + '</ul>' + maiMult('rez', L.length, n, 'Vezi toate cele ' + L.length + ' din rezervă') : '') + '</section>';
}
const setari = () => (viu('dirijor') || {}).setari || {}, val = k => k in S.vrea ? S.vrea[k] : setari()[k];
const lacat = k => (Array.isArray(setari().fixate) ? setari().fixate : []).includes(k) ? '<span class="lacat" data-k="lacat">' + icon('lacat') + '<span>fixat de tine</span> <button type="button" class="leg" data-act="elibereaza" data-v="' + k + '" title="Îl lasă și pe Claude să schimbe">Eliberează</button></span>' : '';
async function seteaza(k, v) {   // ultima alegere câștigă: dacă omul mai schimbă o dată cât pleacă prima, se trimite și a doua
  S.vrea[k] = v; if (S.post['s:' + k]) { deseneaza(); return; }
  for (let trimis; JSON.stringify(trimis) !== JSON.stringify(S.vrea[k]);) { trimis = S.vrea[k]; const bun = await comanda('s:' + k, { tip: 'setare', cheie: k, valoare: trimis }, ok => { if (!ok || JSON.stringify(trimis) === JSON.stringify(S.vrea[k])) delete S.vrea[k]; }); if (!bun || !(k in S.vrea)) break; }
}
const comuta = (k, et, sub = '', [da, nu] = ['pornit', 'oprit']) => { const v = val(k) !== false; return '<div class="d-rand" data-k="r-' + k + '"><span id="et-' + k + '">' + et + (sub ? '<small>' + sub + '</small>' : '') + '</span>' + lacat(k) + '<button type="button" role="switch" class="comuta" data-act="comuta" data-v="' + k + '" aria-checked="' + v + '" aria-labelledby="et-' + k + '"' + (S.post['s:' + k] ? ' aria-busy="true"' : '') + '><i></i><span aria-hidden="true">' + (v ? da : nu) + '</span></button></div>' + gresit('s:' + k, 'Nu s-a schimbat.'); };
const trepte = (k, et, L) => '<div class="d-rand" data-k="r-' + k + '"><span>' + et + '</span>' + lacat(k) + '<div class="comut" role="group" aria-label="' + et + '">' + L.map(([v, n]) => buton('trepte', k + '=' + v, n, String(val(k)) === String(v))).join('') + '</div></div>' + gresit('s:' + k, 'Nu s-a schimbat.');
/* Cele cinci trepte: partea din pariul cel mai bun (regula din contract: la 60% siguranță, treapta 3 pune în joc 20% din cont) */
const TREPTE = [[.25, 'foarte prudent'], [.5, 'prudent'], [1, 'curajos'], [1.5, 'foarte curajos'], [2, 'la limită']];
function manerul() {
  const c = viu('curajos') || {}, i = c.indrazneala || {}, v = nr((c.cont || {}).valoare) ? c.cont.valoare : 10000, T = lista(i.trepte), a = nr(val('indrazneala')) ? val('indrazneala') : i.acum, t = TREPTE[a - 1], tr = n => T.find(q => q.nivel === n) || {}, x = tr(a), rea = T.length > 4 && T.every(q => nr(q.zi_rea_usd)), ghin = rea && nr(x.zi_rea_ghinion_usd) ? '; cu ghinion, la treapta ' + a + ', ' + usd(Math.abs(x.zi_rea_ghinion_usd), 0) : '';
  const spus = rea ? String(x.text || '').replace(/\s*O zi ca 10 octombrie 2025 ar costa circa [\d.]+ USD, la ghinion [\d.]+\.$/, '') : x.text, bani = n => nr(tr(n).usd_la_60) ? tr(n).usd_la_60 : Math.round(v * .2 * TREPTE[n - 1][0] / 10) * 10;
  return '<div class="maner"><div class="m-cap"><h2 id="et-indr">Îndrăzneala</h2><p>' + (t ? '<b>' + a + ' din 5</b>, ' + t[1] : '—') + '</p>' + lacat('indrazneala') + '</div><div class="m-trepte" role="group" aria-labelledby="et-indr"' + (S.post['s:indrazneala'] ? ' aria-busy="true"' : '') + '>' + TREPTE.map(([m, n], k) => '<button type="button" data-act="trepte" data-v="indrazneala=' + (k + 1) + '" aria-pressed="' + (a === k + 1) + '" class="' + (k < a ? 'plin' : '') + '" aria-label="Treapta ' + (k + 1) + ', ' + n + ': ' + usd(bani(k + 1), 0) + (rea ? '; într-o zi foarte rea ' + semnat(tr(k + 1).zi_rea_usd, 0, ' USD') : '') + '"' + (a !== k + 1 && tr(k + 1).text ? ' title="' + esc(tr(k + 1).text) + '"' : '') + '><i style="--h:' + m / 2 + '"></i><b>' + (k + 1) + '</b><span>' + fmt(bani(k + 1), 0) + ' <small>USD</small></span>' + (rea ? '<span class="minus">' + semnat(tr(k + 1).zi_rea_usd, 0) + ' <small>USD</small></span>' : '') + '</button>').join('') + '</div>' +
    '<p>' + (rea ? 'Câți USD pune în joc la o tranzacție de care e 60% sigur și, cu minus, câți ar lua o cădere mare, ca pe 10 octombrie 2025' + ghin + '.' : 'Atât pune în joc la o tranzacție de care e 60% sigur.') + (!spus && nr(i.usd_pe_ordin) && i.acum === a ? ' Un ordin al plasei are cel mult ' + usd(i.usd_pe_ordin, 0) + '.' : '') + '</p>' + (nr(i.acum) && i.acum !== a ? '<p><b>Contul o aplică în câteva secunde.</b></p>' : '') + (spus || i.text && i.acum === a ? '<p>' + esc(punct(String(spus || i.text))) + '</p>' : '') + (a === 5 ? '<p>Treapta 5 folosește și un levier pe care Kraken nu îl dă în Europa.</p>' : '') + gresit('s:indrazneala', 'Nu s-a schimbat.') + '</div>';
}
function manerele(D) {
  const M = [6, 12, 24, 48], mx = val('apeluri_max');
  return '<section class="d-maner" id="s-maner">' + manerul() + '<div class="d-randuri"><h2>Ce merge</h2>' + comuta('curajos_pornit', 'Contul curajos') + conduce() + comuta('creiere_pornit', 'Creierele se antrenează', '', ['da', 'nu']) + comuta('claude_pornit', 'Claude e pornit', 'oprit = nu gândește și nu răspunde', ['da', 'nu']) + trepte('putere', 'Cât muncește calculatorul', [['mica', 'Puțin'], ['medie', 'Mediu'], ['mare', 'Mult']]) + trepte('apeluri_max', 'De câte ori pe zi gândește Claude', (nr(mx) && !M.includes(mx) ? [...M, mx].sort((a, b) => a - b) : M).map(x => [x, x])) +
    '</div></section>';
}
function conduce() {             // campionul: ales singur după zilele vii, sau pus de om
  const v = val('campion'), F = viu('creiere'); if (typeof v !== 'string') return ''; const V = F ? aseaza(F).R.filter(x => x.stare !== 'candidat') : [], O = [['automat', 'Cel mai bun, ales singur'], ['batranul', 'Bătrânul, regula fixă'], ...V.map(x => [String(x.id), numeC(x)])]; if (!O.some(x => x[0] === v)) O.push([v, v]);
  return '<div class="d-rand" data-k="r-campion"><span>Cine conduce<small>creierul care alege ordinele plasei</small></span>' + lacat('campion') + alege('campion', v, '', O).replace('aria-label="' + esc(O[0][1]) + '"', 'aria-label="Cine conduce"') + '</div>' + gresit('s:campion', 'Nu s-a schimbat.');
}
const eSemnal = x => /^Pentru coordonator\b/i.test(x.titlu || x.nume || ''), titluI = t => { const s = String(t).replace(/^Pentru coordonator:?\s*/i, ''), a = /…$/.test(s) ? s.replace(/[,;:][^,;:]*…$/, '') : s; return Maj(a.length > 20 ? a : s); };      // un titlu tăiat se oprește la ultima virgulă
function semnale(L) {            // ce a văzut Claude că nu merge în aplicație: strâns, cu ce s-a făcut
  return L.length ? '<details class="reguli" data-k="semnale"><summary>Claude i-a semnalat coordonatorului: ' + L.length + '</summary><ul class="idei">' + L.map(x => { const gata = /^Rezolvat/i.test(x.motiv || '') || x.stare === 'respinsa', t = sec(x.schimbat_la) || sec(x.t); return '<li class="idee" data-k="s' + esc(x.id) + '"><p class="i-cap"><b>' + esc(titluI(x.titlu || x.text || 'Fără text')) + '</b> <span class="sters">' + (t ? cand(t) : '') + '</span>' + et(gata ? 'rezolvată' : 'încă deschisă', gata) + '</p><p class="sters">' + esc(punct(Maj(String(x.motiv || x.text || '').replace(/^Rezolvată: /i, '')))) + '</p></li>'; }).join('') + '</ul></details>' : '';
}
const PASI_I = ['noua', 'studiu', 'exercitiu', 'cont'], NUME_I = ['nouă', 'în studiu', 'în exercițiu', 'în cont'];
function ideea(x) {              // drumul ei: nouă, în studiu, în exercițiu, în cont; sau respinsă, cu motivul
  const k = PASI_I.indexOf(x.stare), resp = x.stare === 'respinsa', rz = x.stare === 'rezerva', s = simIdee(x.simulare), motiv = x.motiv && !(s && /(\d+ (de )?tranzacții|o tranzacție), [+−\d]|^Se calculează în atelier/.test(x.motiv)) ? esc(punct(peRomaneste(x.motiv))) : '', t = sec(x.schimbat_la) || sec(x.t), text = String(x.text || ''), titlu = titluI(x.titlu || '') || text.slice(0, 80) || 'Idee fără text', lung = text && scoate(text).trim() !== scoate(titlu).trim(), cere = S.cere === 'idee' + x.id;
  return '<li class="idee" data-k="i' + esc(x.id) + '"><p class="i-cap"><b>' + esc(titlu) + '</b> <span class="sters">' + (x.cine && x.cine !== 'cosmin' ? 'de la ' + esc(CINE[x.cine] || x.cine) + ', ' : '') + (t ? cand(t) : '') + '</span></p>' + (lung ? '<p class="i-text">' + esc(text) + '</p>' : '') + (resp ? '<p class="i-resp"><span class="et">respinsă</span> ' + (motiv || 'Motivul nu a fost scris.') + '</p>' : rz ? '<p class="i-resp"><span class="et">în rezervă</span> <button type="button" class="leg" data-act="rez-vezi" data-v="' + esc(x.id) + '">De ce și ce ar trezi-o</button></p>' : '<ol class="i-drum" aria-label="Unde a ajuns ideea">' + NUME_I.map((n, i) => '<li class="' + (i < k ? 'gata' : i === k ? 'aici' : '') + '"' + (i === k ? ' aria-current="step"' : '') + '>' + n + '</li>').join('') + '</ol>' + s + (motiv ? '<p class="sters">' + motiv + '</p>' : '')) +
    (!resp && !rz && k < 3 ? cere ? '<p class="i-sigur">O pui în rezervă? Nu se pierde. <button type="button" class="leg" data-act="idee-nu" data-v="' + esc(x.id) + '">Da</button> <button type="button" class="leg" data-act="cere" data-v="">Nu</button></p>' : '<p class="i-sigur"><button type="button" class="leg slab" data-act="cere" data-v="idee' + esc(x.id) + '">Pune-o deoparte</button></p>' : '') + gresit('idee' + x.id, 'Nu s-a schimbat.') + '</li>';
}
function idei(D) {
  const R = { cont: 0, exercitiu: 1, studiu: 2, noua: 3, rezerva: 4, respinsa: 5 }, L = lista(D.idei).slice().sort((a, b) => (R[a.stare] ?? 6) - (R[b.stare] ?? 6) || (b.schimbat_la || b.t || 0) - (a.schimbat_la || a.t || 0)), A = L.filter(x => !x.cine || x.cine === 'cosmin'), C1 = L.filter(x => !A.includes(x) && !eSemnal(x)), n = 5;
  return '<section class="d-idei" id="s-idei"><h2>Ideile mele</h2><div class="d-scrie" data-k="i-scrie">' + camp('idee', 'Ideea ta', 'Scrie o idee, cum îți vine…') + '<button type="button" class="buton" data-act="trimite" data-v="idee"' + (S.post['idee'] ? ' aria-busy="true"' : '') + '>Adaugă</button></div>' + gresit('idee', 'Nu s-a adăugat; textul tău e în căsuță.') +
    (A.length ? '<ul class="idei">' + (S.toate.idei ? A : A.slice(0, n)).map(ideea).join('') + '</ul>' + maiMult('idei', A.length, n, 'Vezi toate cele ' + numar(A.length, 'o idee', 'idei')) : '<p class="liber">Fiecare idee trece prin studiu și prin exercițiu înainte să primească bani din cont.</p>') + (C1.length ? '<h3>Propuse de ' + (C1.every(x => x.cine === 'claude') ? 'Claude' : 'Claude și de echipa lui') + '</h3><ul class="idei">' + (S.toate.idei2 ? C1 : C1.slice(0, 3)).map(ideea).join('') + '</ul>' + maiMult('idei2', C1.length, 3, 'Vezi toate cele ' + numar(C1.length, 'o propunere', 'propuneri')) : '') + semnale(L.filter(x => !A.includes(x) && eSemnal(x))) + '</section>';
}
function hotarari(D) {
  const L = lista(D.hotarari).slice().sort((a, b) => (b.t || 0) - (a.t || 0) || (b.id || 0) - (a.id || 0)), E = lista(D.lectii).slice().sort((a, b) => (b.t || 0) - (a.t || 0)), ST = { aplicata: ['aplicată', 1], respinsa: ['respinsă', 0], asteapta: ['așteaptă', 0] }, n = 6;
  const urmat = (x, i) => { const e = x.efect || {}; return nr(e.usd) && nr(e.ore) && !(i && L[i - 1].t === x.t && (L[i - 1].efect || {}).usd === e.usd) ? '<p class="h-dupa">Contul, în ' + durata(36e5 * e.ore, true) + ' de la ea: ' + rez(e.usd) + (nr(e.batranul_usd) ? '; Bătrânul ' + rez(e.batranul_usd) : '') + '</p>' : ''; };
  return '<section class="d-hot" id="s-hot"><h2>Ce s-a hotărât</h2>' + (L.length ? '<ul class="hot">' + (S.toate.hot ? L : L.slice(0, n)).map((x, i) => { const m = /^Simulare:/.test(x.ce || '') && /^(A trecut|Nu a trecut): /.exec(x.motiv || ''), s = m ? [m[1].toLowerCase(), m[1] === 'A trecut'] : ST[x.stare], t = sec(x.t); return '<li data-k="h' + esc(x.id) + '"><p><b>' + esc(x.ce || 'Fără text') + '</b>' + (s ? et(s[0], s[1]) : '') + '</p><p class="sters">' + esc(Maj(CINE[x.cine] || x.cine || 'cineva')) + (t ? ', ' + cand(t) : '') + '.' + (x.de_ce ? ' ' + esc(punct(String(x.de_ce))) : '') + (x.gresit_daca && x.stare !== 'respinsa' ? ' Se dovedește greșită dacă: ' + esc(punct(String(x.gresit_daca).replace(/^dacă /i, ''))) : '') + '</p>' + urmat(x, i) + (x.motiv && !m ? '<p class="h-motiv">' + (x.stare === 'respinsa' ? 'Oprită: ' : '') + esc(punct(peRomaneste(x.motiv))) + '</p>' : '') + '</li>'; }).join('') + '</ul>' + maiMult('hot', L.length, n, 'Vezi toate cele ' + numar(L.length, 'o hotărâre', 'hotărâri')) : '<p class="liber">Aici apare fiecare schimbare făcută de Claude sau de tine, cu motivul ei.</p>') +
    (E.length ? '<h3>Ce am învățat</h3><ul class="puncte">' + (S.toate.lectii ? E : E.slice(0, 4)).map(x => '<li data-k="l' + esc(x.id) + '">' + esc(punct(peRomaneste(x.text || '—'))) + '</li>').join('') + '</ul>' + maiMult('lectii', E.length, 4, 'Vezi toate cele ' + numar(E.length, 'o lecție', 'lecții')) : '') + '</section>';
}
/* O piață nu poate fi și favorită, și oprită: Dirijorul o scoate singur din cealaltă listă, iar pagina arată asta din clipa apăsării */
const listaP = k => { const L = x => Array.isArray(x) ? x : [], alta = S.vrea[k === 'piete_favorite' ? 'piete_oprite' : 'piete_favorite']; return L(val(k)).filter(p => k in S.vrea || !L(alta).includes(p)); };
function pieteDir() {            // favorite și oprite, cu banii făcuți pe fiecare piață în viața asta
  const F = listaP('piete_favorite'), O = listaP('piete_oprite'), P = lista((viu('curajos') || {}).piete), are = new Set(P.map(p => p.piata)), rang = p => F.includes(p.piata) ? 0 : O.includes(p.piata) ? 1 : 2;
  const L = [...P, ...[...F, ...O].filter(x => !are.has(x)).map(piata => ({ piata }))].sort((a, b) => rang(a) - rang(b) || Math.abs(b.net || 0) - Math.abs(a.net || 0)), n = Math.max(9, F.length + O.length + 4), sus = 'piete_favorite', jos = 'piete_oprite';
  const b = (k, p, on, t) => '<button type="button" data-act="piata" data-v="' + esc(k + '=' + p) + '" aria-pressed="' + on + '" aria-label="' + esc(t + ': ' + piataScurt(p)) + '">' + t + '</button>';
  return '<section class="d-piete" id="s-piete"><div class="d-cap2"><h2>Piețele contului curajos</h2>' + [sus, jos].filter(k => lacat(k)).map(k => '<span class="lacat">' + icon('lacat') + '<span>' + (k === sus ? 'favorite' : 'oprite') + ' fixate de tine</span> <button type="button" class="leg" data-act="elibereaza" data-v="' + k + '">Eliberează</button></span>').join('') + '</div><p class="sters">Favoritele au întâietate. Pe cele oprite nu mai intră.</p>' + gresit('s:' + sus, 'Nu s-a schimbat.') + gresit('s:' + jos, 'Nu s-a schimbat.') +
    (L.length ? '<table class="t-dp"><thead><tr><th scope="col">Piața</th><th scope="col" class="n">Rezultat</th><th scope="col" class="n t-n">Încheiate</th><th scope="col"></th></tr></thead><tbody>' + (S.toate.piete ? L : L.slice(0, n)).map(p => '<tr data-k="' + esc(p.piata) + '"><th scope="row">' + piataVie(p.piata) + '</th><td class="n">' + rez(p.net) + '</td><td class="n t-n">' + (nr(p.tranzactii) ? fmt(p.tranzactii, 0) : '—') + '</td><td><div class="comut" role="group" aria-label="' + esc(piataScurt(p.piata)) + '">' + b(sus, p.piata, F.includes(p.piata), 'Favorită') + b(jos, p.piata, O.includes(p.piata), 'Oprită') + '</div></td></tr>').join('') + '</tbody></table>' + maiMult('piete', L.length, n, 'Vezi toate cele ' + numar(L.length, 'o piață', 'piețe')) : '<p class="liber">Piețele apar după primele tranzacții ale contului curajos.</p>') + '</section>';
}
const SURSE_I = { valuri: ['Valurile de ordine', 'cumpărări și vânzări făcute în grabă'], binance: ['Prețul de pe Binance', 'se mișcă adesea înaintea celui de pe Kraken'], btc_eth: ['Bitcoin și Ethereum', 'trag după ele celelalte monede'], ora: ['Ora din zi', 'noaptea și la deschiderea burselor e altfel'], finantare: ['Finanțarea', 'cine plătește ca să țină o poziție'], trecut: ['Mișcarea de până acum', 'ultimele minute și ore'], clasa: ['Felul pieței', 'monedă, acțiune, metal, valută'] };
const surseDir = () => { const v = val('surse') || {}, K = [...new Set([...Object.keys(SURSE_I), ...Object.keys(v)])]; return '<section class="d-surse" id="s-info"><div class="d-cap2"><h2>Din ce învață creierele</h2>' + lacat('surse') + '</div><p class="sters">Ce oprești aici nu mai folosesc creierele născute de acum înainte.</p>' + gresit('s:surse', 'Nu s-a schimbat.') + K.map(k => { const [n, d] = SURSE_I[k] || [Maj(k.replace(/_/g, ' ')), ''], on = v[k] !== false; return '<div class="d-rand" data-k="i-' + esc(k) + '"><span id="et-i-' + esc(k) + '">' + esc(n) + (d ? '<small>' + d + '</small>' : '') + '</span><button type="button" role="switch" class="comuta" data-act="sursa-i" data-v="' + esc(k) + '" aria-checked="' + on + '" aria-labelledby="et-i-' + esc(k) + '"><i></i><span aria-hidden="true">' + (on ? 'da' : 'nu') + '</span></button></div>'; }).join('') + '</section>'; };
function dirijor() {
  const D = viu('dirijor'); if (!D) return '<div class="capat"><h1>Dirijorul nu a pornit încă</h1><p>De aici vei vorbi cu Claude, îi vei da idei și vei hotărî cât riscă contul curajos.</p></div>';
  const at = atelierul(D), rz = rezerva(D);
  return '<div class="capat"><h1>Dirijor</h1><p class="salt">' + [['s-chat', 'Discuția'], ['s-maner', 'Mânerele'], ['s-idei', 'Ideile mele'], ['s-hot', 'Hotărâri'], ...(at ? [['s-atel', 'Atelierul']] : []), ...(rz ? [['s-rez', 'Rezerva']] : []), ['s-piete', 'Piețe'], ['s-info', 'Din ce învață']].map(([k, n]) => '<button type="button" data-act="salt" data-v="' + k + '">' + n + '</button>').join('') + '</p></div><div class="r-dir">' + discutia(D) + manerele(D) + idei(D) + hotarari(D) + at + rz + pieteDir() + surseDir() + '</div>';
}
function dupaDirijor() {         // discuția stă la capătul ei; dacă omul a derulat în sus, nu e mutat. Un răspuns văzut nu mai are punct în meniu
  if (S.scrie) { const e = $('mesaj'); if (e) { e.value = S.scrie; S.scrie = ''; e.dispatchEvent(new Event('input', { bubbles: true })); e.focus(); e.setSelectionRange(e.value.length, e.value.length); } }
  const f = $('d-fir'); if (!f) return; const L = lista((viu('dirijor') || {}).discutie), u = L.length + (S.trimis ? 'x' : '') + (viu('dirijor') && gandeste(viu('dirijor')) ? 'g' : '');
  if (f.__u !== u) { if (f.__u === undefined || S.jos !== false) f.scrollTop = f.scrollHeight; f.__u = u; }
  const m = Math.max(0, ...L.filter(x => x.cine === 'claude' && nr(x.id)).map(x => x.id)); if (!document.hidden && m > S.citit) { S.citit = m; tine('ai-citit', m); }
}
async function trimiteText(k, text) {      // mesaj sau idee: textul pleacă din căsuță abia când a ajuns; la eroare se întoarce
  const e = $(k), t = String(text ?? (e ? e.value : '')).trim(); if (!t || S.post[k]) return; const dinCamp = text === undefined;
  if (k === 'mesaj') { S.trimis = t; S.jos = true; } if (dinCamp && e) { e.value = ''; e.dispatchEvent(new Event('input', { bubbles: true })); tine('ai-schita-' + k, t); }
  const bun = await comanda(k, { tip: k, text: t }, () => { if (k === 'mesaj') S.trimis = ''; }), c = $(k); if (!dinCamp) return;
  if (bun) { if (c && c.value) tine('ai-schita-' + k, c.value); else tine('ai-schita-' + k, ''); } else if (c && !c.value) { c.value = t; c.dispatchEvent(new Event('input', { bubbles: true })); }
}
const piataDir = (k, p) => { const L = listaP(k); seteaza(k, L.includes(p) ? L.filter(x => x !== p) : [...L, p]); };

// ---- Companie: organigrama ---------------------------------------------------------------------------------------------------------------
const ORE24 = 'decizii/relatii?ore=24', MOTOR24 = 'decizii?sursa=motor&ore=24&pe_pagina=1', FUNCTII = ['Analizează', 'Hotărăște', 'Oprește riscul', 'Pune banii', 'Verifică', 'Învață'];
function cereCompania() {        // numai cât se vede ecranul, cel mult o dată la 5 minute (paginile vechi cer aceleași adrese la un minut)
  if (document.hidden) return; S.cerut = S.cerut || {};
  for (const c of ['monitor/organigrama', ORE24, MOTOR24, 'straturi']) if (Date.now() - ((LUAT[c] || {}).t || 0) > 300000 && Date.now() - (S.cerut[c] || 0) > 60000) { S.cerut[c] = Date.now(); window.get(c, 75000).catch(() => { S.cerut[c + '!'] = 1; deseneaza(); }); }
}
/* Fiecare rol: [echipa, numele, ce face, ce a făcut în 24 de ore, de la cine primește, cui dă mai departe, unde se vede mai mult, lista din fișă, ce a făcut pe larg].
   Echipa și locul în echipă dau și săgeata: fiecare dă munca vecinului din dreapta, iar ce s-a învățat se întoarce la primul. */
function roluriCurajos() {       // a patra echipă, cât merge contul curajos; aceleași șase trepte ca la celelalte
  const c = viu('curajos'); if (!c) return {}; const k = c.cont || {}, i = c.indrazneala || {}, h = c.conduce || {}, F = viu('creiere'), n = F ? aseaza(F).R.length : 0, urm = F && sec(F.urmatoarea_nastere_la), J = lista(c.jucatori), Q = lista(c.calibrare).filter(x => nr(x.zis_pct) && nr(x.iesit_pct) && x.n > 0), N = suma(Q, x => x.n), med = f => cifre(suma(Q, x => f(x) * x.n) / N, 0, '%');
  return {
    creiere: ['curaj', 'Creierele', 'Rețele neuronale mici, fiecare cu felul ei de a citi piața. Conduce una singură: cea care l-a bătut pe Bătrânul, regula fixă.', [n ? n === 1 ? 'unul trăiește' : n + ' trăiesc' : '', h.nimeni ? 'niciunul nu conduce acum' : h.nume ? 'conduce ' + h.nume : ''].filter(Boolean).join('; ') || 'lucrează regula fixă', 'sursele de date', 'jucători', '<a href="#creier" data-sari="s-fam">Familia creierelor, în Creier</a>'],
    jucatori: ['curaj', 'Jucătorii', (J.length ? J.map(j => j.nume || j.id).join(', ') + ': f' : 'F') + 'iecare caută alt fel de câștig și propune tranzacții.', nr(k.tranzactii_azi) ? numar(k.tranzactii_azi, 'o tranzacție', 'tranzacții') + ' azi' : '—', 'creiere și Claude', 'paza curajului', '<a href="#acasa">Cine aduce banii, pe Acasă</a>', J.map(j => [j.nume || j.id, j.pornit === false ? 'oprit' : 'azi ' + semnat(j.net_azi, 2, MIC + 'USD')])],
    curajul: ['curaj', 'Paza curajului', 'Alege suma după cât de sigură e tranzacția și levierul după cât de aproape e stopul. Cât de îndrăzneț e în total hotărăști tu.', nr(i.acum) ? 'îndrăzneala ' + i.acum + ' din 5' : '—', 'jucători și mânerul tău', 'ordine', '<a href="#dirijor" data-sari="s-maner">Mânerul îndrăznelii, la Dirijor</a>'],
    ordinele: ['curaj', 'Ordinele', 'Trimite ordinele virtuale și ține pozițiile. Dacă se golește contul, închide tot și scrie de ce.', nr(k.pozitii) ? numar(k.pozitii, 'o poziție', 'poziții') + (k.ordine_deschise ? ', ' + numar(k.ordine_deschise, 'un ordin', 'ordine') + ' în așteptare' : '') : '—', 'paza curajului', 'verificarea siguranței', '<a href="#acasa">Pozițiile și tranzacțiile, pe Acasă</a>'],
    vorbele: ['curaj', 'Verificarea siguranței', 'Compară în fiecare zi ce a zis cu ce a ieșit și corectează.', N >= PUTINE ? 'a zis ' + med(x => x.zis_pct) + ', au ieșit ' + med(x => x.iesit_pct) : N ? 'are ' + numar(N, 'o tranzacție încheiată', 'tranzacții încheiate') + '; judecă de la ' + PUTINE : 'așteaptă primele tranzacții încheiate', 'tranzacțiile încheiate', 'fabrica de creiere și tine', '<a href="#acasa">Pe trepte de siguranță, pe Acasă</a>'],
    fabrica: ['curaj', 'Fabrica de creiere', 'Naște copii din creierele bune, îi pune la examen pe zile nevăzute și îi pensionează pe cei slabi.', !F ? 'nu a pornit încă' : F.stare === 'oprit' ? 'oprită din Dirijor' : F.stare === 'fara_date' ? 'așteaptă hrană' : urm > Date.now() ? 'următoarea naștere: ' + cand(urm) : 'se antrenează', 'verificarea siguranței', 'creiere', '<a href="#creier" data-sari="s-fam">Nașteri și pensionări, în Creier</a>']
  };
}
function roluriClaude() {        // Claude și elevul lui, apoi creierul în straturi: aceleași șase trepte
  const D = viu('dirijor') || {}, a = D.claude || {}, e = D.elev || {}, j = claudeTr(viu('curajos')) || {}, o = j.loc || {}, q = j.socoteala || {}, m = q.martor || [0, 0, 0], P = lista(j.pozitii), X = luat('straturi') || {}, C = Object.fromEntries(lista(X.creiere).map(x => [x.id, x])), S6 = lista(X.creiere).filter(x => x.strat === 1), ex = lista(X.creiere).filter(x => CERE_EX[x.id]), N = X.noapte || {}, urm = sec(a.urmatorul_la), sc = i => (C[i] || {}).scurt;
  return {
    c_dosar: ['claude', 'Dosarul', 'Strânge într-o pagină tot ce îi trebuie lui Claude: conturile, tabelul piețelor, știrile, ce cred straturile și cum a mers elevul.', nr(a.apeluri_azi) ? 'pregătit de ' + numar(a.apeluri_azi, 'o dată', 'ori') + ' azi' : '—', 'sursele de date și toate echipele', 'Claude', ''],
    c_claude: ['claude', 'Claude', 'Citește dosarul, hotărăște tranzacțiile lui, schimbă ce are voie în cont și dă note piețelor, pentru elev.', nr(a.apeluri_azi) ? numar(a.apeluri_azi, 'o gândire', 'gândiri') + ' azi' + (urm > Date.now() ? '; următoarea ' + (cheie(urm) === cheie(Date.now()) ? 'la ' + ora(urm) : cand(urm)) : '') : '—', 'dosar', 'limitele lui', '<a href="#dirijor">Discuția cu el, la Dirijor</a>'],
    c_limite: ['claude', 'Limitele lui', 'Le ține programul, nu Claude: cât pe o poziție, cât pierde la un stop, cât într-o zi.', nr(o.stop_max_usd) ? 'cel mult ' + usd(o.stop_max_usd, 0) + ' la un stop, ' + usd(Math.abs(o.azi_min_usd), 0) + ' pe zi' : '—', 'Claude', 'tranzacții', ''],
    c_bani: ['claude', 'Tranzacțiile lui', 'Poziții de 1.500–5.000 USD virtuali, pe monede, companii și mărfuri, cu stop și țintă.', P.length ? 'ține ' + numar(P.length, 'o poziție', 'poziții') + ', ' + usd(o.usd, 0) : q.n ? numar(q.n, 'o tranzacție încheiată', 'tranzacții încheiate') : 'nicio poziție acum', 'limitele lui', 'martor', '<a href="#acasa" data-sari="s-claude">Tranzacțiile, pe Acasă</a>', P.map(x => [piataScurt(x.piata) + ' ' + x.sens, semnat(x.net, 0, MIC + 'USD')])],
    c_martor: ['claude', 'Martorul', 'Face aceeași tranzacție, cu sensul tras la sorți. Dacă nu îl bate, alegerea lui Claude nu aduce nimic.', m[0] ? numar(m[0], 'o pereche', 'perechi') + ': Claude ' + semnat(m[1], 0, MIC + 'USD') + ', martorul ' + semnat(m[2], 0, MIC + 'USD') : 'nicio pereche încheiată', 'tranzacții', 'elev', ''],
    c_elev: ['claude', 'Elevul', 'O rețea a noastră învață din notele lui Claude, ca într-o zi să facă singură.', e.treapta ? 'treapta ' + e.treapta + ' din 5; ' + numar(e.note || 0, 'o notă', 'note') + ' învățate' : '—', 'notele lui Claude și prețul de după 24 de ore', 'dosar', '<a href="#creier" data-sari="s-elev">Lecțiile lui, în Creier</a>', (e.trepte || []).map((n, i) => [n, i + 1 < e.treapta ? 'trecută' : i + 1 === e.treapta ? 'acum' : 'urmează'])],
    s_simt: ['straturi', 'Simțurile', 'Rețele care nu văd una ce vede cealaltă: graficul, ordinele, celelalte burse, banii mulțimii, știrile, lumea, geometria.', S6.length ? S6.filter(x => x.stare === 'gandeste').length + ' din ' + S6.length + ' gândesc, pe ' + (X.piete || '—') + ' de piețe' : '—', 'sursele de date', 'legături', '<a href="#creier">Creierul, neuron cu neuron</a>', S6.map(x => [x.nume, x.scurt || x.stare])],
    s_leg: ['straturi', 'Legăturile', 'Învață pe care simț să-l creadă acum.', sc('legatura_scurta') ? 'ascultă ' + sc('legatura_scurta') : '—', 'simțuri', 'îndoială', '', ['legatura_scurta', 'legatura_lunga'].filter(i => C[i]).map(i => [C[i].nume, C[i].scurt || ''])],
    s_ind: ['straturi', 'Îndoiala', 'Caută unde se contrazic simțurile și scade încrederea.', sc('indoiala') || '—', 'legături', 'hotărâre', ''],
    s_hot: ['straturi', 'Hotărârea', 'Ceasul, Ieșirea, Plasa și Săgeata spun ce ar face contul. Deocamdată pe hârtie.', sc('sageata') || '—', 'îndoială', 'examen', '', ['ceasul', 'iesirea', 'plasa', 'sageata'].filter(i => C[i]).map(i => [C[i].nume, C[i].scurt || ''])],
    s_ex: ['straturi', 'Examenul', 'Fiecare rețea e judecată pe zile pe care nu le-a văzut. Cine pică nu e ascultat.', ex.length ? 'au trecut ' + ex.filter(x => !x.umbra).length + ' din ' + ex.length : '—', 'hotărâre și preț', 'învățare', '<a href="#creier" data-sari="s-catalog">Catalogul, în Creier</a>', ex.map(x => [x.nume, x.umbra ? 'picat' : 'trecut'])],
    s_noapte: ['straturi', 'Învățarea', 'Fiecare rețea își crește copii cu altă rețetă; cel care o bate pe zile nevăzute îi ia locul.', N.merge ? 'învață acum' + (lista(N.la_lucru).length ? ': ' + numar(N.la_lucru.length, 'un copil', 'copii') : '') : nr(N.copii) && N.t ? numar(N.copii, 'un copil judecat', 'copii judecați') + ', ' + cand(sec(N.t)) : 'începe la noapte, 01:10', 'examen', 'simțuri', '<a href="#creier" data-sari="s-catalog">Catalogul, în Creier</a>', (Array.isArray(N.azi_noapte) ? N.azi_noapte : []).slice(0, 8).map(x => [x, ''])],
  };
}
function rolurile(d) {
  const o = luat('monitor/organigrama') || {}, r = luat(ORE24) || {}, m = luat(MOTOR24) || {}, t = r.totaluri || {}, x = d.invatare || {}, ob = o.observator || {}, er = S.cerut || {}, de = Date.now() - ZI, gata = d.stare !== 'nepornit', u = praguri(d).find(p => p.rezultat == null);
  const Jz = (miscari(d) || []).filter(x => x.la >= de), I = lista(d.inchise), O = lista(d.ordine), Ld = [...lista(d.pozitii).filter(p => p.de_la >= de), ...I.filter(p => p.deschis >= de)].map(p => p.piata), Li = I.filter(p => p.inchis >= de).map(p => p.piata), desch = Ld.length, inch = Li.length, insir = L => [...new Set(L)].slice(0, 12).join(', ') + (new Set(L).size > 12 ? ' și altele' : ''), par = lista(d.piete).filter(p => sensul(p.sens)).length, gr = lista(r.roluri), bi = lista(r.birouri);
  const c = (v, f, k = ORE24) => nr(v) ? f(v) : er[k + '!'] && !LUAT[k] ? 'nu răspunde acum' : LUAT[k] ? '—' : 'se citește…', nou = (f, pana) => gata ? f() : pana;
  return {
    date: ['', 'Sursele de date', 'Aduc prețurile Kraken la fiecare secundă, știrile, finanțarea și cărțile de ordine. Observatorul verifică fiecare piață și notează cotațiile ciudate.', c(ob.piete, v => 'prețuri pentru ' + numar(v, 'un contract', 'contracte') + (nr((o.spot || {}).piete) ? ' și ' + numar(o.spot.piete, 'o piață spot', 'piețe spot') : '') + ', știri, finanțare, cărți de ordine', 'monitor/organigrama'), 'Kraken și publicațiile de știri', viu('curajos') ? 'toate cele patru echipe' : 'toate cele trei echipe', ''],
    ...roluriCurajos(), ...roluriClaude(),
    surse: ['cont', 'Sursele de profit', 'Fiecare caută alt fel de câștig și spune, pentru fiecare piață, LONG, SHORT sau nimic.', nou(() => par ? 'păreri despre ' + numar(par, 'o piață', 'piețe') : 'nicio părere încă', 'vor căuta câștigul'), 'sursele de date', 'managerul contului', '<a href="#creier">Dovezile fiecărei surse, în Creier</a>'],
    manager: ['cont', 'Managerul contului', 'Adună părerile surselor, împarte banii după risc și mută numai ce merită costul. Ce e LONG la o sursă și SHORT la alta se anulează.', nou(() => miscari(d) ? Jz.length ? 'a făcut ' + numar(Jz.length, 'o mișcare', 'mișcări') : 'nicio mișcare' : desch || inch ? [desch && 'a deschis ' + numar(desch, 'o poziție', 'poziții'), inch && 'a închis ' + (desch ? inch === 1 ? 'una' : inch : numar(inch, 'o poziție', 'poziții'))].filter(Boolean).join(', ') : 'nicio mutare', 'va împărți banii'), 'sursele de profit', 'paza contului', '<a href="#portofoliu">Pozițiile și motivul fiecăreia, în Portofoliu</a>', null, Jz.length ? [['A cumpărat ', Jz.filter(cumpara)], ['A vândut ', Jz.filter(x => !cumpara(x))]].filter(x => x[1].length).map(x => x[0] + insir(x[1].map(q => q.piata)) + '.').join(' ') : desch || inch ? (desch ? 'A deschis ' + insir(Ld) + '. ' : '') + (inch ? 'A închis ' + insir(Li) + '.' : '') : ''],
    paza: ['cont', 'Paza contului', 'Micșorează pozițiile când contul scade și închide tot dacă pierderea atinge limita ta, pe zi sau în total.', nou(() => d.stare === 'pauza' ? 'a oprit intrările' : d.stare === 'oprit' ? 'contul este oprit' : 'nicio oprire', 'va păzi limitele tale'), 'managerul contului și limitele tale', 'execuție', ''],
    executia: ['cont', 'Execuția', 'Așteaptă un preț bun înainte să cumpere sau să vândă, ca să plătească mai puțin.', nou(() => O.length ? numar(O.length, 'un ordin', 'ordine') + ' în așteptare' : 'niciun ordin în așteptare', 'va aștepta prețul bun'), 'paza contului', 'judecător', '<a href="#portofoliu">Ordinele și costurile, în Portofoliu</a>'],
    judecator: ['cont', 'Judecătorul', 'Verifică rezultatul la date fixate dinainte, după reguli scrise înainte de pornire. O sursă care nu trece nu mai primește bani.', nou(() => u ? 'următoarea dată: ' + ziMare(u.t) : 'nicio dată fixată', 'va da verdictul'), 'registrul contului', 'tine și antrenarea lunară', '<a href="#acasa">Toate datele, pe Acasă</a>'],
    noapte: ['cont', 'Antrenarea lunară', 'Antrenează din nou modelul zilnic, în prima noapte a lunii. Cel nou intră în lucru numai dacă trece verificarea.', nou(() => nr(x.ultima) ? 'ultima: ' + cand(x.ultima) : (/prima noapte din (\S+)/.exec(x.mesaj || '') || [])[1] ? 'urmează în ' + /prima noapte din (\S+)/.exec(x.mesaj)[1] : 'prima antrenare urmează', 'va antrena modele noi'), 'sursele de date și rezultatele verificate', 'sursele de profit', '<a href="#creier">Ce a învățat, în Creier</a>'],
    analisti: ['firma', nr(t.definiti) ? numar(t.definiti, 'un analist', 'analiști') : '200 de analiști', 'Zece meserii în fiecare birou. Fiecare scrie ce crede înainte să se afle rezultatul.', c(t.au_emis, v => v + ' au scris prognoze'), 'sursele de date', 'coordonatorul biroului lor', '<a href="/arhiva#companie/analisti">Fișa fiecărui analist, în Arhivă</a>',
      gr.map(g => [g.nume, g.au_emis + ' din ' + g.definiti + ' au scris, ' + (g.decizii_schimbate ? numar(g.decizii_schimbate, 'o decizie schimbată', 'decizii schimbate') : 'nicio decizie schimbată')]), nr(t.au_emis) && nr(t.au_schimbat_o_decizie) ? t.au_emis + ' au scris prognoze; fără ' + t.au_schimbat_o_decizie + ' dintre ei, biroul lor ar fi hotărât altfel măcar o dată.' : ''],
    birouri: ['firma', nr(t.birouri) ? numar(t.birouri, 'un birou', 'birouri') : '20 de birouri', 'Câte unul pe grup de piețe. Coordonatorul adună prognozele celor zece analiști ai lui și hotărăște: LONG, SHORT sau nimic. Directorul de operațiuni (COO) îi pornește o dată pe oră.', c(t.decizii, v => numar(v, 'o decizie', 'decizii')), 'analiștii biroului', 'directorul de risc', '<a href="/arhiva#companie/birouri">Fiecare birou, în Arhivă</a>',
      bi.slice().sort((a, b) => b.intrari - a.intrari || b.decizii - a.decizii).map(b => [b.nume, numar(b.decizii, 'o decizie', 'decizii') + (b.decizii ? ', ' + (b.intrari ? numar(b.intrari, 'o poziție', 'poziții') : 'nicio poziție') : '')]), nr(t.decizii) && nr(t.intrari) ? numar(t.decizii, 'O decizie', 'decizii') + ': ' + t.intrari + ' LONG sau SHORT, ' + (t.decizii - t.intrari) + ' fără poziție.' : ''],
    cro: ['firma', 'Directorul de risc (CRO)', 'Își calculează singur limitele, verifică fiecare intrare și o poate opri.', c(t.veto_cro, v => v ? numar(v, 'o intrare oprită', 'intrări oprite') : 'nicio intrare oprită'), 'birouri și limitele tale', 'directorul de investiții', '', null, t.veto_cro && bi.length ? 'A oprit intrări de la: ' + bi.filter(b => b.veto_cro).map(b => b.nume + (b.veto_cro > 1 ? ' (' + b.veto_cro + ')' : '')).join(', ') + '.' : ''],
    cio: ['firma', 'Directorul de investiții (CIO)', 'Strânge ideile aprobate într-un singur cont de exercițiu. Ideile opuse pe aceeași piață se anulează.', c(t.intrari, v => v ? numar(v, 'o idee primită', 'idei primite') : 'nicio idee primită'), 'directorul de risc', 'directorul financiar', '<a href="/arhiva#panou/firma">Contul companiei, în Arhivă</a>'],
    cfo: ['firma', 'Directorul financiar (CFO)', 'Măsoară fiecare decizie după costuri, când i se află rezultatul, și o compară cu o alegere la întâmplare.', c(bi.length ? suma(bi, b => b.mature) : null, v => numar(v, 'o decizie măsurată', 'decizii măsurate')), 'directorul de investiții', 'tine și Academie', '<a href="/arhiva#vizual/decizii">Deciziile și dovezile, în Arhivă</a>'],
    academia: ['firma', 'Academia', 'Examinează analiștii. Un model învățat rămâne în lucru numai dacă bate regula simplă; altfel încearcă altă idee.', c(nr(t.folositi) && nr(t.folositi_ca_martor) ? t.folositi - t.folositi_ca_martor : null, v => v + ' cu model învățat, ' + t.folositi_ca_martor + ' cu regula simplă'), 'directorul financiar', 'analiști', '<a href="/arhiva#modele">Modelele, în Arhivă</a>'],
    voci: ['motor', 'Vocile', 'Fiecare citește piața în felul ei' + (lista(o.voci).length ? ': ' + lista(o.voci).map(v => v.nume).join(', ') : '') + '. Două rețele neuronale lucrează lângă ele, în probă.', c(lista(o.voci).length || null, v => numar(v, 'o voce', 'voci') + ', la fiecare oră', 'monitor/organigrama'), 'sursele de date', 'coordonatorul vocilor', '<a href="#creier">Cum lucrează acum, în Creier</a>'],
    ceo: ['motor', 'Coordonatorul vocilor (CEO)', 'Adună vocile într-o singură părere pe fiecare piață și refuză ce nu acoperă costurile.', c(m.total, v => numar(v, 'o estimare', 'estimări'), MOTOR24), 'voci', 'paza pozițiilor', ''],
    pazap: ['motor', 'Paza pozițiilor', 'Verifică prețurile și stopurile fără oprire și închide poziția când limita e atinsă.', 'verifică fără oprire', 'coordonatorul vocilor și limitele tale', 'contul de exercițiu', ''],
    port: ['motor', 'Contul de exercițiu', 'Până la 100 de poziții cu bani virtuali. E contul de simulare de până acum, separat de Contul AI.', c(m.intrari, v => v ? 'a deschis ' + numar(v, 'o poziție', 'poziții') + (m.mature ? '; ' + (m.mature === 1 ? 'una s-a și închis' : m.mature + ' s-au și închis') : '') : 'nicio poziție nouă', MOTOR24), 'paza pozițiilor', 'verificare', '<a href="/arhiva#portofoliu">Portofoliul lui, în Arhivă</a>'],
    verif: ['motor', 'Verificarea', 'După o oră și după șase compară fiecare prognoză cu ce s-a întâmplat.', c(ob.prognoze_in_asteptare, v => numar(v, 'o prognoză', 'prognoze') + (v === 1 ? ' așteaptă' : ' își așteaptă') + ' rezultatul', 'monitor/organigrama'), 'contul de exercițiu', 'cercetare', ''],
    cercetare: ['motor', 'Cercetarea', 'La fiecare șase ore naște și antrenează variante noi, apoi le probează și pe zilele trecute' + (nr((o.cercetare || {}).experimente) ? ' (' + numar(o.cercetare.experimente, 'o probă', 'probe') + ' până acum)' : '') + '.', c((o.generatii || {}).concurenti, v => numar(v, 'o variantă', 'variante') + ' în concurs', 'monitor/organigrama'), 'verificare', 'voci', '<a href="/arhiva#modele">Modelele, în Arhivă</a>']
  };
}
const ECHIPE_VECHI = [['firma', 'Compania de analiști'], ['motor', 'Motorul de analiză']];      // scriu prognoze și dau examene, dar nu au trecut de costuri: se văd mai jos, pe scurt
const echipe = () => [...(viu('curajos') ? [['curaj', 'Contul curajos', 'condus de tine și de Claude']] : []), ['claude', 'Claude și elevul lui', 'el hotărăște, rețeaua noastră învață de la el'], ['straturi', 'Creierul în straturi', 'treisprezece rețele care gândesc în fiecare minut'], ['cont', viu('curajos') ? 'Contul prudent' : 'Contul AI', viu('curajos') ? 'cel de până acum, cu risc mic' : 'banii virtuali pe care îi vezi pe Acasă']];
const echipeVechi = R => '<details class="org-vechi" data-k="org-vechi"><summary>Două echipe mai vechi, în exercițiu, fără bani</summary><p>Scriu prognoze și sunt judecate la fel ca toți ceilalți, dar până acum ideile lor nu au acoperit costurile. De aceea nu au poziții; când o idee trece examenul, intră singură în cont.</p><div class="ov-doua">' + ECHIPE_VECHI.map(([e, n]) => '<div><h3>' + n + '</h3><dl>' + Object.keys(R).filter(k => R[k][0] === e).map(k => '<div><dt>' + esc(R[k][1]) + '</dt><dd>' + esc(R[k][3]) + '</dd></div>').join('') + '</dl></div>').join('') + '</div></details>';
function organigrama(d) {
  const R = rolurile(d), E = echipe(), ales = R[S.rol] ? S.rol : R.jucatori ? 'jucatori' : 'manager', nod = (k, r, c) => { const [, n, , azi] = R[k]; return '<button type="button" class="nod' + (c ? '' : ' n-date') + '" data-k="n-' + k + '" data-nod="' + k + '" data-act="rol" data-v="' + k + '" aria-expanded="' + (S.rol === k) + '"' + (c ? ' style="--r:' + r + ';--c:' + c + '"' : '') + '><b>' + esc(n) + '</b>' + (c ? '<em>' + FUNCTII[c - 1] + '</em>' : '') + '<span>' + esc(azi) + '</span></button>' + (ales === k ? fisaRol(R, k, c, d.stare === 'nepornit' && r === 1) : ''); };
  return '<section class="org-sect"><h2>Organigrama</h2><p>Sub fiecare nume scrie ce a făcut în ultimele 24 de ore. <span class="cu-sageti">Săgeata arată cui dă munca mai departe; linia întreruptă, că ce s-a învățat se întoarce la început.</span><span class="fara-sageti">Fiecare dă munca mai departe celui de sub el.</span> Apasă pe un nume pentru fișa lui.' + (nr((luat(ORE24) || {}).as_of) ? ' Citit ' + cand(luat(ORE24).as_of) + '.' : '') + '</p><div id="org" class="org' + (E.length > 3 ? ' patru' : '') + '"><svg id="org-fire" class="org-fire" data-fix aria-hidden="true"></svg>' +
    FUNCTII.map((f, i) => '<span class="o-fn" style="--c:' + (i + 1) + '">' + f + '</span>').join('') + nod('date') +
    E.map(([e, n, t], i) => '<div class="ech e-' + e + (i ? '' : ' plin') + '" data-k="ech-' + e + '"><h3 class="o-ech" style="--r:' + (i + 1) + '">' + n + ' <small>' + (e === 'cont' && d.stare === 'nepornit' ? 'pornește după ce sursele trec verificarea' : t) + '</small></h3>' + Object.keys(R).filter(k => R[k][0] === e).map((k, c) => nod(k, i + 1, c + 1)).join('') + '</div>').join('') + '</div>' + echipeVechi(R) + '</section>';
}
function fisaRol(R, k, c = 0, urmeaza = false) {
  const [, n, ce, azi, de, la, unde, tab, larg] = R[k];
  return '<div class="fisa-rol' + (S.rol ? '' : ' implicit') + (c ? '' : ' f-date') + '" data-k="fisa-rol" style="--c:' + c + '"><div><h3>' + esc(n) + '</h3><p>' + esc(ce) + '</p>' + (unde ? '<p class="mai">' + unde + '</p>' : '') + '</div><dl><div><dt>' + (urmeaza ? 'După pornire' : 'În ultimele 24 de ore') + '</dt><dd>' + esc(larg || Maj(azi)) + '</dd></div><div><dt>Primește de la</dt><dd>' + esc(Maj(de)) + '</dd></div><div><dt>Dă mai departe la</dt><dd>' + esc(Maj(la)) + '</dd></div></dl>' +
    (tab && tab.length ? '<ul class="lista-rol">' + tab.map(x => '<li><span>' + esc(x[0]) + '</span><span>' + esc(x[1]) + '</span></li>').join('') + '</ul>' : '') + '</div>';
}
function fire() {                // săgețile se desenează după ce cutiile și-au luat locul; pe telefon nu există
  const s = $('org-fire'), g = $('org'); if (!s || getComputedStyle(s).display === 'none') return; const G = g.getBoundingClientRect(), B = {}, W = Math.round(G.width), H = Math.round(G.height);
  g.querySelectorAll('[data-nod]').forEach(e => { const q = e.getBoundingClientRect(); B[e.dataset.nod] = [q.left - G.left, q.top - G.top, q.width, q.height].map(Math.round); });
  const ch = JSON.stringify([W, H, S.rol, B]); if (s.__ch === ch) return; s.__ch = ch;
  const culcat = B.surse[1] === B.manager[1], ales = S.rol || (culcat ? B.jucatori ? 'jucatori' : 'manager' : ''); let h = '', peste = '';
  const pune1 = (a, b, cale, inapoi) => { const q = a === ales || b === ales, p = '<path class="' + (inapoi ? 'inapoi ' : '') + (q ? 'ales' : '') + '" d="' + cale + '" marker-end="url(#' + (q ? 'sg2' : 'sg1') + ')"/>'; if (q) peste += p; else h += p; };
  for (const e of ['creiere', 'c_dosar', 's_simt', 'surse'].filter(k => B[k])) { const b = B[e], a = B.date; pune1('date', e, culcat ? 'M' + (a[0] + a[2]) + ' ' + (b[1] + b[3] / 2) + 'H' + (b[0] - 2) : 'M' + (b[0] + 9) + ' ' + (a[1] + a[3]) + 'V' + (b[1] - 2)); }
  for (const e of [...(B.creiere ? [['creiere', 'jucatori', 'curajul', 'ordinele', 'vorbele', 'fabrica']] : []), ['c_dosar', 'c_claude', 'c_limite', 'c_bani', 'c_martor', 'c_elev'], ['s_simt', 's_leg', 's_ind', 's_hot', 's_ex', 's_noapte'], ['surse', 'manager', 'paza', 'executia', 'judecator', 'noapte']].filter(L => L.every(k => B[k]))) {
    for (let i = 1; i < e.length; i++) { const a = B[e[i - 1]], b = B[e[i]]; pune1(e[i - 1], e[i], culcat ? 'M' + (a[0] + a[2]) + ' ' + (a[1] + a[3] / 2) + 'H' + (b[0] - 2) : 'M' + (a[0] + a[2] / 2) + ' ' + (a[1] + a[3]) + 'V' + (b[1] - 2)); }
    const z = B[e[5]], b = B[e[0]], x1 = z[0] + z[2] / 2, x2 = b[0] + b[2] / 2, y1 = z[1] + z[3], y2 = b[1] + b[3], d = 13, xr = z[0] + z[2];
    pune1(e[5], e[0], culcat ? 'M' + x1 + ' ' + y1 + 'V' + (y1 + d - 6) + 'q0 6 -6 6H' + (x2 + 6) + 'q-6 0 -6 -6V' + (y2 + 2) : 'M' + xr + ' ' + (z[1] + z[3] / 2) + 'h' + (d - 6) + 'q6 0 6 -6V' + (b[1] + b[3] / 2 + 6) + 'q0 -6 -6 -6H' + (b[0] + b[2] + 2), true);
  }
  const vf = (id, cl) => '<marker id="' + id + '" class="' + cl + '" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M1 1 9 5 1 9Z"/></marker>';
  s.setAttribute('viewBox', '0 0 ' + W + ' ' + H); s.setAttribute('width', W); s.setAttribute('height', H); s.innerHTML = '<defs>' + vf('sg1', '') + vf('sg2', 'ales') + '</defs>' + h + peste;
}
const ARHIVA = [['monitor', 'Ansamblul vechi', 'prima pagină de până acum'], ['vizual/trend', 'Trend săptămânal', 'portofoliul virtual și anii de probă'], ['vizual/model', 'Model antrenat', 'modelul zilnic față de martor'], ['vizual/decizii', 'Decizii și dovezi', 'fiecare decizie, cu argumentele ei'], ['companie/birouri', 'Birouri și analiști', 'cine a propus, cine a refuzat'], ['modele', 'Modele AI', 'ce învață fiecare voce'], ['vizual/retea', 'Rețeaua neuronală', 'neuronii și legăturile lor, unul câte unul'], ['portofoliu', 'Portofoliul vechi', 'contul de simulare și închiderile lui'], ['jurnal', 'Jurnal', 'mesajele motorului'], ['panou/economie', 'Panoul complet', 'toate secțiunile paginii clasice']];
function companie(d) {
  return '<div class="capat"><h1>Companie</h1><p>' + (viu('curajos') ? 'Patru' : 'Trei') + ' echipe lucrează acum pentru tine, fiecare cu șase roluri. Limitele le stabilești tu; niciun rol nu le poate depăși.</p></div>' + organigrama(d) +
    '<section class="arh-sect"><div><h2>Arhiva</h2><p>Toate paginile vechi sunt acolo, cu un meniu mai scurt.</p><p><a class="buton" href="/arhiva">' + icon('arhiva') + 'Deschide Arhiva</a></p></div><ul class="legaturi">' + ARHIVA.map(([h, n, t]) => '<li><a href="/arhiva#' + h + '">' + n + '</a><span>' + t + '</span></li>').join('') + '</ul></section>';
}

// ---- cadrul: meniu, stare, anunțuri, ceas ------------------------------------------------------------------------------------------------
const gol = (titlu, text, leg, h, extra, id) => '<div class="capat"' + (id ? ' id="' + id + '"><h2>' + titlu + '</h2>' : '><h1>' + titlu + '</h1>') + '<p>' + text + '</p></div><div class="gol-doua sus"><section><h2>' + h + '</h2>' + extra + '</section><section><h2>Până atunci</h2><ul class="legaturi">' + leg + '</ul></section></div>';
const FA = { acasa, dirijor, portofoliu, piete, creier, companie };
function meniu() {               // punctul de lângă Dirijor: Claude a răspuns, iar omul e pe alt ecran
  const nou = S.ecran !== 'dirijor' && lista((viu('dirijor') || {}).discutie).some(m => m.cine === 'claude' && m.id > S.citit);
  pune($('meniu'), ECRANE.map(([k, n]) => '<a href="#' + k + '"' + (S.ecran === k ? ' aria-current="page"' : '') + '>' + icon(k) + '<span>' + n + '</span>' + (k === 'dirijor' && nou ? '<i class="nou-m" title="Claude ți-a răspuns"></i><span class="ascuns">, răspuns nou</span>' : '') + '</a>').join(''));
}
/* Semnul lui Claude, sus pe fiecare ecran, din aceeași citire ca Dirijorul: [culoarea punctului, cuvintele]; apăsat, duce la discuție sau la pașii de conectare */
function semnCl(D) {
  const c = (D || {}).claude || {}, t = sec(c.urmatorul_la); if (!c.stare) return ['', '']; if (gandeste(D)) return ['gand', 'Claude gândește…'];
  if (faraCl(c)) return ['', /^Verific/.test(c.text || '') ? 'Claude: se verifică…' : 'Claude: neconectat'];
  return { gata: ['da', 'Claude: conectat'], limita: ['atent', 'Claude ia o pauză' + (t > Date.now() ? ' până ' + (cheie(t) === cheie(Date.now()) ? 'la ' + ora(t) : cand(t)) : '')], eroare: ['atent', 'Claude nu răspunde'], oprit: ['', 'Claude: oprit'] }[c.stare] || ['', ''];
}
function semnulLui() {
  const e = $('claude'), D = viu('dirijor'), [cl, n] = semnCl(D); if (!e) return; e.hidden = !n; if (e.className !== 'cl ' + cl) e.className = 'cl ' + cl; pune(e, n ? '<i></i><span>' + n + '</span>' : '');
  if (D && ['gata', 'gandeste'].includes((D.claude || {}).stare) && !S.salutat && citit('ai-claude') !== 'da') {      // prima conectare se spune o singură dată
    S.salutat = 1; tine('ai-claude', 'da'); const s = $('salut'); s.innerHTML = '<p><i></i><span><b>Claude s-a conectat.</b> De acum conduce contul curajos.</span></p>'; s.onclick = () => { s.innerHTML = ''; }; setTimeout(s.onclick, 16000);
  }
}
const STARI_C = { merge: ['Lucrează', 'bun'], incalzire: ['Se pregătește', 'gri'], asteapta_date: ['Așteaptă prețuri', 'atent'], oprit: ['Oprit', 'atent'] };
const cuCurajos = () => S.ecran === 'dirijor' || S.ecran === 'acasa' && contul() === 'curajos';      // ecranele la care starea contului prudent nu are ce căuta
const scurta = () => S.er && Date.now() - (S.erDe || 0) < 120000;      // primele două minute fără răspuns: de obicei e o repornire
function stareJos() {
  const d = S.d, st = d && STARI[d.stare] || ['—', 'gri'], t = d && nr(d.la) ? d.la : S.primit, pune1 = (cl, n, la) => pune($('stare'), '<b class="' + cl + '"><i></i>' + n + '</b>' + (la ? '<span>date de la ' + ora(la) + '</span>' : ''));
  const c = cuCurajos() && viu('curajos'); if (c && !S.er) { const x = STARI_C[c.stare] || ['—', 'gri'], tace = sec(c.scris_la) && Date.now() - sec(c.scris_la) > 90000; return pune1(tace ? 'atent' : x[1], tace ? 'Nu mai scrie' : x[0], sec(c.scris_la)); }
  if (d && inProba(d)) pune1('bun', 'Se actualizează', t); else if (S.er) pune1(d && scurta() ? 'gri' : 'atent', d && scurta() ? 'Reia legătura' : 'Fără legătură', t); else if (d) pune1(st[1], esc(st[0]), d.la); else pune1('gri', 'Se citește');
}
function anunt() {
  const d = S.d, t = d && nr(d.la) ? d.la : S.primit, gata = t + 13 * 60000; let x = '', calm = false;
  const cj = cuCurajos(), c = cj && viu('curajos'), cs = c && sec(c.scris_la);
  if (d && inProba(d)) { calm = true; x = '<b>Se instalează o versiune nouă a aplicației.</b> Contul își păstrează pozițiile și continuă singur' + (gata > Date.now() ? ', cel târziu pe la ' + ora(gata) : ' îndată ce se termină proba') + '. Cifrele sunt cele de la ' + ora(t) + '.'; }
  else if (d && scurta()) { calm = true; x = '<b>Aplicația nu răspunde de câteva clipe.</b> După o actualizare revine singură în cel mult două minute. Cifrele sunt cele de la ' + ora(t) + '.'; }
  else if (S.er && d) x = '<b>Motorul nu răspunde.</b> Cifrele sunt cele de la ' + ora(t) + '<span data-varsta="' + t + '">' + varsta(t) + '</span>. Reîncerc singur la 15 secunde.';
  else if (cj) {
    const tx = r => esc(punct(Maj(String(c.text || '').replace(r, '').trim())));
    if (c && c.stare === 'oprit') x = '<b>Contul curajos este oprit.</b> ' + tx(/^Oprit[^:.]*: /) + ' <a href="#dirijor" data-sari="s-maner">Pornește-l, la Dirijor</a>';
    else if (c && cs && Date.now() - cs > 90000) x = '<b>Contul curajos nu a mai scris date de ' + durata(Date.now() - cs, true) + '.</b> Cifrele sunt cele de ' + cand(cs) + ', nu cele de acum.';
    else if (c && c.stare === 'asteapta_date') x = '<b>Contul curajos așteaptă prețuri proaspete.</b> ' + (/deconectat/.test(c.text || '') ? 'Legătura cu Kraken s-a întrerupt.' : /în urmă/.test(c.text || '') ? 'Cele de la Kraken vin cu întârziere.' : /marcaj|registru/.test(c.text || '') ? 'Cele de la Kraken nu sunt la zi.' : tx(/^Așteaptă date: /)) + ' Reia singur; nu trebuie să faci nimic.';
  }
  else if (d && lucreaza(d) && nr(d.la) && Date.now() - d.la > VECHI) x = '<b>Contul nu a mai scris date de ' + durata(Date.now() - d.la, true) + '.</b> Cifrele sunt cele de ' + cand(d.la) + ', nu cele de acum.';
  else if (d && d.stare === 'oprit') x = '<b>Contul este oprit.</b> ' + esc(tu(Maj(String(d.mesaj || 'Motivul nu a fost scris.').replace(/^Oprit: /, ''))));
  else if (d && d.stare === 'pauza') x = '<b>Contul e în pauză' + (/^Pauză până mâine/.test(d.mesaj || '') ? ' până mâine' : '') + '.</b> ' + esc(Maj(String(d.mesaj || 'Pierderea zilei a atins limita.').replace(/^Pauză până mâine: /, '')));
  if (!x && S.ecran === 'acasa' && S.cont !== 'prudent' && MOD.curajos.nu) { calm = true; x = '<b>Contul curajos nu a pornit încă.</b> Până atunci vezi aici contul prudent.'; }
  pune($('anunt'), x ? '<p class="anunt' + (calm ? ' calm' : '') + '">' + icon(calm ? 'reia' : 'atentie') + '<span>' + x + '</span></p>' : '');
}
function implicita(d) {          // piața arătată la deschidere: cea mai mare poziție care are grafic, altfel cel mai puternic semnal
  if (S.implicita && lista(d.piete).some(p => p.piata === S.implicita) && (!S.perechi || S.perechi.has(S.implicita))) return S.implicita;
  const P = lista(d.pozitii).slice().sort((a, b) => marime(b) - marime(a)), M = lista(d.piete), are = x => M.some(p => p.piata === x.piata) && cuGrafic(x);
  return ((P.find(are) || M.filter(are).sort((a, b) => (b.putere || 0) - (a.putere || 0))[0] || M[0] || {}).piata) || '';
}
function deseneaza() {
  const d = S.d, e = $('ecran'); meniu(); semnulLui(); stareJos(); anunt();
  const inca = cuCurajos() ? !stiu(S.ecran === 'dirijor' ? 'dirijor' : 'curajos') : !d || S.ecran === 'acasa' && S.cont !== 'prudent' && !stiu('curajos') && Date.now() - S.pornit < 5000;
  if (inca) { pune(e, S.er ? '<div class="capat"><h1>Motorul nu răspunde încă</h1><p>' + esc(S.er) + ' Reîncerc singur la 15 secunde. Dacă nu se schimbă nimic în două minute, pornește din nou aplicația cu Porneste.bat.</p></div>' : '<p class="citeste">Se citește contul…</p>'); return; }
  if (d) S.implicita = implicita(d);
  try { pune(e, '<div data-k="' + S.ecran + '" class="ecran e-' + S.ecran + '">' + FA[S.ecran](d) + '</div>'); }
  catch (x) { console.error(x); pune(e, '<div class="capat"><h1>Ecranul nu s-a putut desena</h1><p>Datele contului au un câmp neașteptat (' + esc(x.message) + '). Celelalte ecrane merg.</p></div>'); }
  e.querySelectorAll('select[data-val]').forEach(s => { if (s.value !== s.dataset.val && document.activeElement !== s) s.value = s.dataset.val; });
  if (S.ecran === 'acasa') curba(); else if (S.ecran === 'dirijor') dupaDirijor(); if (S.ecran === 'companie') { cereCompania(); fire(); } else if (S.ecran === 'creier') { neuronii(); cereCreier(); linia(); const era = S.drumV || []; S.drumV = S.drumN; S.drumN.forEach((x, i) => { if (era.din === S.drumN.din && nr(era[i]) && x > era[i]) curge(i, era[i]); });      // numai ce a crescut de la o citire la alta, nu ce tocmai s-a încărcat
    arbore(); if (S.tarziu && viu('creiere') && stiu('parcurs')) { const x = $(S.tarziu); S.panaLa ??= Date.now() + 3000; if (Date.now() > S.panaLa) S.tarziu = ''; else if (x) x.scrollIntoView(); }      // cât se încarcă restul ecranului deasupra, rămâne la locul cerut
    } if (d) grafic(d);
  document.title = titlul(d);
}
function titlul(d) {             // cifra din filă e a contului care se vede: Portofoliul și Piețele sunt ale celui prudent, Dirijorul e al celui curajos, iar restul urmează comutatorul de pe Acasă. Cu două conturi, scrie și al cui e
  const cj = viu('curajos'), care = !cj ? '' : S.ecran === 'dirijor' ? 'curajos' : ['portofoliu', 'piete'].includes(S.ecran) ? 'prudent' : contul(), al = care === 'curajos', p = al ? (cj.cont || {}).net_azi_pct : ((d || {}).cont || {}).azi_pct;
  return (nr(p) && (al ? cj.stare === 'merge' : d && lucreaza(d)) ? semnat(p, 2, '%') + ' azi' + (care && S.ecran !== 'acasa' ? ', ' + care : '') + ' | ' : '') + (S.ecran === 'acasa' ? care ? 'Contul ' + care : 'Contul AI' : ECRANE.find(x => x[0] === S.ecran)[1]) + ' | Pascal';
}
let amprenta = '';
async function versiuneaPaginii() {      // o versiune nouă a paginii se încarcă singură, fără F5: la revenirea aplicației și la 10 minute; niciodată cât scrii într-un câmp
  if (document.hidden) return; const a = [];
  try {
    for (const f of ['ai.js', 'ai.css']) { const r = await fetch('/static/ai/' + f, { cache: 'no-store' }), e = r.ok && (r.headers.get('etag') || r.headers.get('last-modified')); if (r.body) r.body.cancel().catch(() => {}); if (!e) return; a.push(e); }
  } catch { return; }                     // aplicația repornește; se mai încearcă
  const n = a.join(' '); if (!amprenta) amprenta = n; else if (n !== amprenta && !document.querySelector('input:focus, select:focus, textarea:focus')) location.reload();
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
  clearTimeout(id); lucru = false; if (er && !ratate) S.erDe = Date.now(); if (!er && ratate) versiuneaPaginii(); ratate = er ? ratate + 1 : 0;
  if (ratate === 1) setTimeout(citeste, 3000); else S.er = er;      // o singură citire ratată nu e o pană: se mai încearcă o dată, apoi se spune
  deseneaza();
}
function mergi() {
  if (window.eAdresaVeche()) return location.replace('/arhiva' + location.hash);
  const [e, p] = location.hash.slice(1).split('/'), ec = ECRANE.some(x => x[0] === e) ? e : 'acasa', alt = ec !== S.ecran, inainte = S.piata; let q = '';
  try { q = ec === 'piete' && p ? decodeURIComponent(p) : ''; if (ec === 'creier' && p) { S.creier = decodeURIComponent(p); S.tarziu = 's-fam'; S.panaLa = null; } } catch { /* adresă stricată: lista întreagă */ }
  const y = scrollY; S.ecran = ec; S.piata = q; citesteModule(); deseneaza();
  if (alt) { const x = S.sari && $(S.sari); S.sari = ''; scrollTo(0, 0); if (x) x.scrollIntoView(); return; }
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
  const cc = e.target.closest('[data-c]'); if (cc) { S.creier = cc.dataset.c; deseneaza(); return; }
  const z = e.target.closest('[data-zi]'); if (z) { S.zi = z.dataset.zi; deseneaza(); return; }
  if (!b) { const r = e.target.closest('tr[data-k]'); if (r && !e.target.closest('a') && !String(getSelection())) r.querySelector('a')?.click(); return; }
  const v = b.dataset.v, a = b.dataset.act, ord = (f, O) => { if (f.ord === v) f.jos = !f.jos; else { f.ord = v; f.jos = !O[v][2]; } };
  if (a === 'cont') { S.cont = v; tine('ai-cont', v); if (v === 'curajos') MOD.curajos.cerut = 0; } else if (a === 'toate') S.toate[v] = !S.toate[v];
  else if (a === 'per') { S.per = v; tine('ai-interval', v); } else if (a === 'p-sens') S.poz.sens = v; else if (a === 'p-ord') ord(S.poz, ORD_P); else if (a === 'm-ord') ord(S.pt, ORD_M); else if (a === 'm-ce') S.pt.ce = v;
  else if (a === 'stinsi') S.stinsi = v; else if (a === 'j-ce') S.jurCe = v; else if (a === 'lab') S.lab = S.lab === v ? '' : v;
  else if (a === 'salt') { const x = $(v); if (x) { x.scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: 'start' }); } return; }
  else if (a === 'copiaza') { copiaza(); return; }
  else if (a === 'creier') { S.creier = S.creier === v && b.closest('.f-arbore li') && latimea() <= 1120 ? '' : v; deseneaza(); const f = document.querySelector('.fisa-c'); const larg = latimea() > 1120; if (f && !b.closest('.f-arbore li, .fisa-c')) (larg ? f.parentElement : f).scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: larg ? 'start' : 'nearest' }); return; }
  else if (a === 'drum') { const y = b.getBoundingClientRect().top, era = document.querySelector('.dr.des'); S.drum = era && era.contains(b) ? '' : v; deseneaza(); scrollBy({ top: b.getBoundingClientRect().top - y, behavior: 'instant' }); const f = document.querySelector('.dr.des'); if (f && f.getBoundingClientRect().bottom > innerHeight - 70) f.scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: 'start' }); return; }
  else if (a === 'rez') { const y = b.getBoundingClientRect().top; S.rez = S.rez === v ? '' : v; delete S.gresit['rez' + v]; deseneaza(); scrollBy({ top: b.getBoundingClientRect().top - y, behavior: 'instant' }); return; }
  else if (a === 'rez-vezi') { const x = lista((viu('dirijor') || {}).rezerva).find(q => String(q.idee) === v); if (x) { S.rez = String(x.id); S.toate.rez = true; } deseneaza(); const e = document.querySelector('.rz.des') || $('s-rez'); if (e) e.scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: 'center' }); return; }
  else if (a === 'trezeste') { const x = lista((viu('dirijor') || {}).rezerva).find(q => String(q.id) === v) || {}; comanda('rez' + v, { tip: 'rezerva', ce: 'trezeste', id: x.id }, ok => { if (ok) { S.rez = ''; S.spus = { k: 'rez', t: '„' + esc(x.nume) + '” e din nou în studiu; o găsești la idei.' }; setTimeout(() => { S.spus = null; deseneaza(); }, 12000); } }); return; }
  else if (a === 'drum-ce') { S.drumCe = v; S.toate.drum = false; }
  else if (a === 'spune') { tine('ai-schita-mesaj', v); S.scrie = v; location.hash = 'dirijor'; return; }
  else if (a === 'trimite') { trimiteText(v); return; }
  else if (a === 'din-nou') { const m = lista((viu('dirijor') || {}).discutie).find(x => String(x.id) === v); if (m) trimiteText('mesaj', m.text); return; }
  else if (a === 'scrie') { const e = $('mesaj'); if (e) { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); e.focus(); } return; }
  else if (a === 'claude') { S.incaNu = false; comanda('claude', { tip: 'claude', ce: v }, ok => { const c = (viu('dirijor') || {}).claude || {}; if (ok && v === 'conecteaza') S.conect = Date.now(); if (!faraCl(c) && v === 'verifica') S.conect = 0; S.incaNu = ok && v === 'verifica' && faraCl(c); }); return; }
  else if (a === 'sef') { seteaza('campion', v); return; }
  else if (a === 'comuta') { seteaza(v, val(v) === false); return; }
  else if (a === 'trepte') { const [k, x] = v.split('='), n = Number(x); if (String(val(k)) !== x) seteaza(k, x !== '' && !isNaN(n) ? n : x); return; }
  else if (a === 'sursa-i') { const x = val('surse') || {}; seteaza('surse', { ...Object.fromEntries(Object.keys(SURSE_I).map(k => [k, x[k] !== false])), ...x, [v]: x[v] === false }); return; }
  else if (a === 'piata') { const i = v.indexOf('='); piataDir(v.slice(0, i), v.slice(i + 1)); return; }
  else if (a === 'elibereaza') { comanda('s:' + v, { tip: 'elibereaza', cheie: v }); return; }
  else if (a === 'cere') { S.cere = v; S.spus = null; deseneaza(); const f = v ? document.querySelector('[data-act="idee-nu"]') : document.querySelector('[data-act="cere"]'); if (f) f.focus({ preventScroll: true }); return; }
  else if (a === 'idee-nu') { comanda('idee' + v, { tip: 'idee_stare', id: Number(v), stare: 'rezerva', motiv: 'Ai pus-o tu deoparte.' }, ok => { if (ok) S.cere = ''; }); return; }
  else if (a === 'per-toate') S.perToate = { ...S.perToate, [v]: !(S.perToate || {})[v] };
  else if (a === 'rol') { S.rol = S.rol === v ? '' : v; deseneaza(); const f = document.querySelector('.fisa-rol:not(.implicit)'); if (f) f.scrollIntoView({ behavior: linistit.matches ? 'auto' : 'smooth', block: 'nearest' }); return; }
  deseneaza();
});
document.addEventListener('toggle', e => { const k = e.target.dataset && e.target.dataset.tura; if (k) S.jurDes[k] = e.target.open; }, true);
for (const e of ['wheel', 'touchmove', 'keydown', 'pointerdown']) addEventListener(e, () => { S.tarziu = ''; }, { passive: true, capture: true });      // omul a pornit în altă parte: pagina nu îl mai trage înapoi
document.addEventListener('click', e => { const q = e.target.closest('a[data-sari]'); if (q) S.sari = q.dataset.sari; });
document.addEventListener('click', e => { if (e.target.id === 'viuCanvas') e.stopPropagation(); }, true);      // în desen, un clic nu te scoate din pagină (în Arhivă deschide paginile vechi)
document.addEventListener('change', e => {
  const t = e.target; if (t.id === 'gfPiata' && t.tagName === 'SELECT') { S.grafPer = t.value; const m = [...(S.perechi || [])].find(x => x[1] === t.value); if (m && S.d && lista(S.d.piete).some(p => p.piata === m[0])) { S.piata = m[0]; history.replaceState(null, '', '#piete/' + encodeURIComponent(m[0])); deseneaza(); } return; }
  const a = t.dataset && t.dataset.act; if (t.tagName !== 'SELECT' || !a) return; const v = t.value;
  if (a === 'campion') { seteaza('campion', v); return; } if (a === 'p-sursa') S.poz.sursa = v; else if (a === 'm-clasa') S.pt.clasa = v; else if (a === 'lab-clasa') { S.labClasa = v; S.lab = ''; } else if (a === 'p-ord') { S.poz.ord = v; S.poz.jos = !ORD_P[v][2]; } else if (a === 'm-ord') { S.pt.ord = v; S.pt.jos = !ORD_M[v][2]; }
  deseneaza();
});
document.addEventListener('input', e => {
  const t = e.target; if (t.id === 'q') { S.pt.q = t.value; deseneaza(); return; } const k = t.dataset && t.dataset.schita; if (!k) return;
  tine('ai-schita-' + k, t.value); inalta(t); const n = $(k + '-n'); if (n) n.textContent = t.value.length > 3600 ? 'Mai încap ' + (4000 - t.value.length) + ' de semne. ' : '';
});
const inalta = t => { if (typeof CSS !== 'undefined' && CSS.supports && CSS.supports('field-sizing', 'content')) return; t.style.height = 'auto'; t.style.height = Math.min(200, t.scrollHeight + 2) + 'px'; };      // unde browserul nu o face singur
document.addEventListener('keydown', e => {
  const k = e.target.dataset && e.target.dataset.schita; if (k && e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); trimiteText(k); }
  else if (e.key === 'Escape' && S.cere) { S.cere = ''; deseneaza(); }
});
document.addEventListener('scroll', e => { const f = e.target; if (f.id === 'd-fir') S.jos = f.scrollHeight - f.scrollTop - f.clientHeight < 60; }, true);
for (const ev of ['pointermove', 'pointerdown']) document.addEventListener(ev, e => { const el = e.target.closest && e.target.closest('#curba'); if (!el) return ascunde(); if (!C) return; const r = el.getBoundingClientRect(); arata(Math.round((e.clientX - r.left) / (C.X(C.w.sf) || 1) * (C.w.t.length - 1))); });
document.documentElement.addEventListener('pointerleave', ascunde); document.addEventListener('focusout', e => { if (e.target.id === 'curba') ascunde(); });
document.addEventListener('keydown', e => { if (e.target.id !== 'curba' || !C) return; const n = C.w.t.length - 1, p = { ArrowLeft: -1, ArrowRight: 1, PageUp: -Math.round(n / 10), PageDown: Math.round(n / 10), Home: -n, End: n }[e.key]; if (p) { e.preventDefault(); arata(C.i + p); } else if (e.key === 'Escape') ascunde(); });
addEventListener('hashchange', mergi); document.addEventListener('visibilitychange', () => { if (!document.hidden) { citeste(); citesteModule(); } });
noapteaSistem.addEventListener('change', () => tema());
S.pornit = Date.now(); setInterval(citeste, PAS); setInterval(versiuneaPaginii, 600000); setInterval(citesteModule, 1000);
setInterval(() => { if (document.hidden) return; const schimba = (e, t) => { if (e.textContent !== t) e.textContent = t; }; document.querySelectorAll('[data-pana]').forEach(e => schimba(e, panaLa(+e.dataset.pana))); document.querySelectorAll('[data-varsta]').forEach(e => schimba(e, varsta(+e.dataset.varsta))); }, 1000);
document.addEventListener('DOMContentLoaded', () => {
  $('tema').onclick = () => tema(true); tema(); let lat = ''; new ResizeObserver(() => { const w = innerWidth + 'x' + innerHeight; if (w !== lat) { lat = w; if (S.ecran === 'creier' && S.d) deseneaza(); curba(); fire(); linia(); arbore(); if (S.d) grafic(S.d); } }).observe(document.body); mergi(); citeste(); citesteModule(); versiuneaPaginii();
});
window.contAI = { S, aleLuiClaude, tranzactiiVii, pozitiiVii, deseneaza, cifre, semnat, numar, durata, cand, potriveste, puncte, rolurile, pescurt, sigur, motivPiata, plasa, exercitii, siguranta, catDeSigur, portofoliu, inProba, FA, LUAT, versiuneaPaginii, balanta, MOD, primeste, comanda, codPiata, aseaza, semnCl, drumul, parcursul, titlul };   // pentru teste, din consolă
})();
