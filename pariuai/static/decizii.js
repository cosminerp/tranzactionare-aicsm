/* [Mandat 30 h · H09–H11] Pagina „Decizii și dovezi” (#vizual/decizii). Numai citire: /api/decizii, /api/decizii/fisa, /api/decizii/relatii.
   Un singur flux de actualizare (60 s), oprit când pagina e ascunsă sau pusă pe pauză; cererile nu se suprapun. Filtrele se păstrează. */
(function () {
  const GOL = { sursa: 'birou', ore: '24', birou: '', sens: '', tip: '', maturitate: '', motiv: '', versiune: '', instrument: '', q: '', pagina: 0 };
  const mem = (() => { try { return JSON.parse(sessionStorage.getItem('deciziiPagina') || '{}'); } catch { return {}; } })();
  const S = { sect: mem.sect || 'rezultat', f: Object.assign({}, GOL, mem.f || {}), la: '', agent: null, lista: null, rel: null, sumar: null, fise: {}, er: {}, la_ms: {}, lucru: {}, timer: 0, tasta: 0 };
  const SECT = [['rezultat', 'Rezultat'], ['lent', 'Trend săptămânal'], ['prognoze', 'Prognoze și poziții'], ['decizii', 'Decizii'], ['companie', 'Companie'], ['invatare', 'Învățare'], ['calculator', 'Calculator']];
  const NS = { birou: 'Birouri (umbră)', firma: 'Firma virtuală', motor: 'Contul de simulare' };
  const aici = () => page === 'vizual' && (tab === 'decizii' || tab === 'trend');
  const tine = () => { try { sessionStorage.setItem('deciziiPagina', JSON.stringify({ sect: S.sect, f: S.f })); } catch { /* rămâne în memorie */ } };
  const nr = (x, z = 2) => typeof x === 'number' && isFinite(x) ? x.toLocaleString('ro-RO', { maximumFractionDigits: z }) : '—';
  const semn = (x, u = '') => typeof x === 'number' && isFinite(x) ? '<b class="' + (x > 0 ? 'dz-plus' : x < 0 ? 'dz-minus' : '') + '">' + (x > 0 ? '+' : '') + nr(x) + (u ? ' ' + esc(u) : '') + '</b>' : '—';
  const ora = t => t ? new Date(t).toLocaleString('ro-RO', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—';
  const buton = (id, t) => '<a href="#vizual/decizii/' + encodeURIComponent(id) + '">' + t + '</a>';
  const zero = (a, b) => a == null || b == null ? '—' : nr(a, 0) + ' / ' + nr(b, 0);

  // ---- starea datelor: actuale, vechi, oră în viitor, sursă oprită -----------------------------------------------------------------------
  function stare(k, ts, as) {
    if (S.er[k]) return ['rau', S.er[k] + (S.la_ms[k] ? ' Valorile de mai jos sunt citite la ' + ora(S.la_ms[k]) + '.' : '')];
    if (!as) return ['', 'Se citește…'];
    if (!ts) return ['rau', 'Sursa nu are nicio decizie în interval.'];
    const v = as - ts;
    if (v < -300000) return ['rau', 'Ultima decizie are o oră din viitor (' + ora(ts) + '). Ceasurile nu se potrivesc.'];
    if (v > 8400000) return ['rau', 'Date vechi: ultima decizie e din ' + ora(ts) + '. Nu reprezintă activitatea de acum.'];
    return ['bun', 'Date actuale · ultima bară ' + ora(ts) + ' · citit la ' + ora(as)];
  }
  const banda = (k, ts, as) => { const [c, t] = stare(k, ts, as); return '<p class="dz-stare ' + c + '" role="status">' + esc(t) + '</p>'; };

  async function ia(k, cale, ms) {
    if (S.lucru[k]) return; S.lucru[k] = 1;
    try {
      const d = await get(cale, ms || 45000);
      if (!d || typeof d !== 'object' || d.eroare) throw Error((d && d.eroare) || 'răspuns gol');
      S.la_ms[k] = d.as_of || Date.now(); S.er[k] = ''; return d;
    } catch (e) {
      S.er[k] = /404/.test(e.message) ? 'Motorul pornit este dintr-o versiune fără această pagină.' : 'Sursa nu răspunde (' + e.message + ').';
    } finally { S.lucru[k] = 0; }
  }
  const interogare = f => Object.entries(f).filter(([, v]) => v !== '' && v != null).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
  async function citeste(fortat) {
    if (!aici() || (document.hidden && !fortat)) return;
    const id = cerut;
    if (id) { const c = id + '|' + S.la; const d = await ia('fisa', 'decizii/fisa?id=' + encodeURIComponent(id) + (S.la ? '&la=' + S.la : '')); if (d) S.fise[c] = d; }
    else if (S.sect === 'decizii') { const c = interogare(S.f); const d = await ia('lista', 'decizii?' + c); if (d) S.lista = d; if (c !== interogare(S.f)) return citeste(fortat); }
    else if (S.sect === 'companie' || S.sect === 'invatare') { const d = await ia('rel', 'decizii/relatii?ore=24'); if (d) S.rel = d; }
    else if (S.sect === 'lent') { const d = await ia('lent', 'decizii/lent'); if (d) S.lent = d; }
    else if (S.sect === 'prognoze') { const d = await ia('prog', 'decizii/prognoze', 60000); if (d) S.prog = d; }
    else if (S.sect === 'rezultat') {
      const [a, b, c, r] = await Promise.all(['birou', 'firma', 'motor'].map(s => ia('s_' + s, 'decizii?sursa=' + s + '&ore=24&pe_pagina=200')).concat([ia('rel', 'decizii/relatii?ore=24')]));
      S.sumar = { birou: a || (S.sumar || {}).birou, firma: b || (S.sumar || {}).firma, motor: c || (S.sumar || {}).motor }; if (r) S.rel = r;
    }
    if (aici()) deseneaza();
  }

  // ---- secțiunile ------------------------------------------------------------------------------------------------------------------------
  function rezultat() {
    const R = S.sumar || {}, t = (S.rel || {}).totaluri;
    const card = s => {
      const d = R[s]; if (!d) return '<article class="dz-card"><h3>' + NS[s] + '</h3>' + banda('s_' + s, null, null) + '</article>';
      const m = (d.randuri || []).filter(x => x.tip === 'intrare' && typeof x.rezultat === 'number'), p = m.filter(x => x.rezultat > 0).length;
      return '<article class="dz-card"><h3>' + NS[s] + '</h3>' + banda('s_' + s, d.ultima_decizie, d.as_of) + '<div class="dz-cifre"><div><b>' + nr(d.intrari, 0) + '</b>intrări</div><div><b>' + nr(d.refuzuri, 0) + '</b>refuzuri</div><div><b>' + nr(d.mature, 0) + '</b>mature</div></div>' +
        '<p>' + (m.length ? 'Intrări mature afișate: ' + p + ' din ' + m.length + ' pe plus, suma ' + semn(m.reduce((a, x) => a + x.rezultat, 0), m[0].unitate) : 'Nicio intrare matură în ultimele 24 de ore.') + '</p><button data-dz-sursa="' + s + '">Vezi deciziile</button></article>';
    };
    return '<p class="dz-nota">Ultimele 24 de ore. Cele trei surse au conturi și unități diferite, de aceea nu se adună între ele.</p><div class="dz-trei">' + ['motor', 'firma', 'birou'].map(card).join('') + '</div>' +
      (t ? '<article class="dz-card"><h3>Cât a contat compania</h3><p>' + nr(t.au_emis, 0) + ' din ' + nr(t.definiti, 0) + ' analiști au emis. ' + nr(t.folositi, 0) + ' au fost folosiți într-o decizie, dintre care ' + nr(t.folositi_ca_martor, 0) + ' doar cu regula martor. <b>' + nr(t.au_schimbat_o_decizie, 0) + ' au schimbat cel puțin o decizie.</b></p><button data-dz-sect="companie">Vezi analiștii</button></article>' : '');
  }
  function lent() {
    const d = S.lent; if (!d) return '<p class="dz-stare ' + (S.er.lent ? 'rau' : '') + '" role="status">' + esc(S.er.lent || 'Se citește…') + '</p>';
    const H = d.istoric, P = d.pozitii || [], C = d.inchise || {}, as = (d.as_of || 0) * 1000, vechi = !as || Date.now() - as > 1200000;
    const st = !as ? ['rau', 'Portofoliul: ' + (d.stare || 'indisponibil') + '.'] : vechi ? ['rau', 'Ultima evaluare e din ' + ora(as) + '. Nu arată starea de acum.'] : ['bun', (d.scris_la ? 'Poziții alese la ' + ora(d.scris_la * 1000) + ' · evaluate la ' + ora(as) : 'Pregătit') + ' · următoarea alegere: ' + ora(d.urmatoarea * 1000)];
    let h = '<p class="dz-stare ' + st[0] + '" role="status">' + esc(st[1]) + '</p><h2>Trend săptămânal, cu bani virtuali</h2><p>O dată pe săptămână alege până la 40 de piețe: LONG pe cele care urcă de 2–16 săptămâni, SHORT pe cele care scad. Regula a fost verificată pe tot istoricul și e înghețată.</p>';
    if (d.scris_la) h += '<div class="dz-cifre"><div><b>' + nr(d.capital) + '</b>capital virtual, din ' + nr(d.capital_initial, 0) + ' USD</div><div>' + semn(d.deschise_net_usd, 'USD').replace('<b', '<b style="font-size:1.35rem"') + 'pozițiile deschise</div><div><b>' + nr(P.length, 0) + '</b>poziții, ' + nr(d.expunere_pct, 0) + '% din capital</div><div><b>' + nr(C.n, 0) + '</b>închise' + (C.n ? ', ' + nr(100 * C.plus / C.n, 0) + '% pe plus' : '') + '</div></div>';
    if (P.length) h += '<table class="dz-tab"><thead><tr><th>Piața</th><th>Sens</th><th>Sumă</th><th>Tăria trendului</th><th>Intrare</th><th>Acum</th><th>Net</th></tr></thead><tbody>' + P.map(x => '<tr><td data-e="Piața"><b>' + esc(x.moneda) + '</b></td><td data-e="Sens">' + esc(x.sens) + '</td><td data-e="Sumă">' + nr(x.valoare_usd) + ' USD</td><td data-e="Tăria">' + nr(Math.abs(x.trend) * 100, 0) + '%</td><td data-e="Intrare">' + nr(x.pret_in, 6) + '</td><td data-e="Acum">' + nr(x.pret_acum, 6) + '</td><td data-e="Net">' + semn(x.net_usd, 'USD') + '</td></tr>').join('') + '</tbody></table>';
    if (H) { const A = Object.entries(H.pe_an_pct), m = Math.max(...A.map(a => Math.abs(a[1])));
      h += '<h3>Ce ar fi făcut în trecut, văzând doar ce se știa atunci</h3><p>' + nr(H.decizii, 0) + ' de poziții din ' + H.de_la + ' încoace. După costuri: ' + semn(H.net_pct_pe_an, '% pe an') + ', iar din 2023: ' + semn(H.din_2023_pct_pe_an, '% pe an') + '. Cea mai mare scădere pe drum: ' + nr(H.scadere_max_pct, 0) + '%.</p><table class="dz-tab"><thead><tr><th>An</th><th>Net după costuri</th></tr></thead><tbody>' + A.map(([a, v]) => '<tr><td data-e="An">' + a + '</td><td data-e="Net"><span class="dz-bara"><i style="width:' + 100 * Math.abs(v) / m + '%;background:' + (v < 0 ? '#b3263c' : '#00744f') + '"></i></span>' + semn(v, '%') + '</td></tr>').join('') + '</tbody></table>' +
      '<p class="dz-nota">Slăbiciuni găsite: cu intrarea întârziată o săptămână rămân ' + nr(H.intarziere_o_saptamana_pct, 1) + '% pe an, iar fără cele mai bune 10 săptămâni ' + nr(H.fara_10_saptamani_pct, 1) + '%. Verificare din 24.12 pe altă bursă (Binance, 592 de monede, inclusiv 204 scoase de la listare, din 2018): +23,1% pe an, t 2,21, pe plus în toți anii. Promițător, nu dovedit. Trecutul nu garantează viitorul, de aceea rulează întâi cu bani virtuali.</p>'; }
    return h;
  }
  function prognoze() {
    const d = S.prog; if (!d) return S.er.prog ? banda('prog', null, null) : '<p class="dz-stare" role="status">Se compară prognozele cu pozițiile. Prima citire poate dura câteva secunde.</p>';
    const T = Math.min(d.directia_la || 0, d.m26_la || 0) * 1000, N = d.numarate || {}, C = d.contul || {}, U = d.urmat || [];
    const sg = (x, ales) => x ? '<b>' + (x.sens > 0 ? 'Sus' : 'Jos') + '</b> ' + nr(x.p * 100, 0) + '%' + (x.masurat_pct == null ? '' : ' <small>în fapt ' + nr(x.masurat_pct, 0) + '%</small>') + (ales && x.ales ? ' <span class="dz-et da">ales</span>' : '') : '—';
    const cel = U.filter(x => x.n).every(x => x.net_mediu_pb < 0), q = S.fp || '', P = (d.piete || []).filter(x => !q || (q === 'acord' ? x.acord : x.pozitie));
    return banda('prog', T, d.calculat_la * 1000) + '<h2>Ce spun prognozele și ce face contul</h2><p>Acum, din ' + nr(N.cu_ambele, 0) + ' piețe cu ambele prognoze, ' + nr(N.de_acord, 0) + ' au același sens. Contul are ' + (N.pozitii === 1 ? 'o poziție deschisă' : nr(N.pozitii, 0) + ' poziții deschise') + '.' + (cel ? ' Cine ar fi urmat prognozele în ultimele ' + nr(d.zile, 0) + ' zile ar fi pierdut după costuri, de aceea contul nu le copiază.' : '') + '</p>' +
      '<table class="dz-tab"><thead><tr><th>Dacă urmam</th><th>Tranzacții</th><th>Sens nimerit</th><th>Net pe tranzacție</th><th>Net, câte 1.000 USD</th></tr></thead><tbody>' + U.map(x => '<tr><td data-e="Dacă urmam"><b>' + esc(x.nume) + '</b></td><td data-e="Tranzacții">' + nr(x.n, 0) + '</td><td data-e="Sens nimerit">' + (x.corect_pct == null ? '—' : nr(x.corect_pct, 1) + '%') + '</td><td data-e="Net / tranzacție">' + semn(x.net_mediu_pb, 'pb') + '</td><td data-e="Net total">' + semn(x.net_usd, 'USD virtuali') + '</td></tr>').join('') +
      '<tr><td data-e="Dacă urmam"><b>Contul de simulare, deschise efectiv</b></td><td data-e="Tranzacții">' + nr(C.n, 0) + '</td><td data-e="Pe plus">' + (C.plus_pct == null ? '—' : nr(C.plus_pct, 1) + '% pe plus') + '</td><td data-e="Net / tranzacție">' + (C.n ? semn(C.net_usd / C.n, 'USD') : '—') + '</td><td data-e="Net total">' + semn(C.net_usd, 'USD virtuali') + '</td></tr></tbody></table><p class="dz-nota">50% înseamnă cât datul cu banul. Netul include spreadul, comisioanele și finanțarea unde e cunoscută. 100 pb = 1%.</p>' +
      (() => { const A = (d.siguranta || {}).directia || [], B = (d.siguranta || {}).m26 || []; return A.length || B.length ? '<h3>Cât de sigur a fost și cât a nimerit</h3><table class="dz-tab"><thead><tr><th>Când spune</th><th>Direcția, 6 ore, nimerește</th><th>M26, o oră, nimerește</th></tr></thead><tbody>' + (A.length ? A : B).map((x, i) => { const v = y => y && y.nimerit_pct != null ? '<b>' + nr(y.nimerit_pct, 1) + '%</b> din ' + nr(y.n, 0) : 'prea puține cazuri'; return '<tr><td data-e="Când spune">' + nr(x.de_la * 100, 0) + '–' + nr(x.pana_la * 100, 0) + '%</td><td data-e="Direcția">' + v(A[i]) + '</td><td data-e="M26">' + v(B[i]) + '</td></tr>'; }).join('') + '</tbody></table>' : ''; })() +
      '<h3>Piață cu piață, acum</h3><div class="dz-comut" role="group" aria-label="Filtru">' + [['', 'Toate'], ['acord', 'De acord'], ['poz', 'Cu poziție']].map(([k, n]) => '<button data-dz-fp="' + k + '" aria-pressed="' + (q === k) + '">' + n + '</button>').join('') + '</div>' +
      (P.length ? '<table class="dz-tab"><thead><tr><th>Piața</th><th>Direcția, 6 ore</th><th>M26, o oră</th><th>Poziție</th><th>De ce</th></tr></thead><tbody>' + P.slice(0, 60).map(x => '<tr><td data-e="Piața"><b>' + esc(x.piata) + '</b></td><td data-e="Direcția, 6 ore">' + sg(x.directia) + '</td><td data-e="M26, o oră">' + sg(x.m26, 1) + '</td><td data-e="Poziție">' + (x.pozitie > 0 ? 'LONG' : x.pozitie < 0 ? 'SHORT' : 'nu') + '</td><td data-e="De ce">' + esc(x.motiv) + '</td></tr>').join('') + '</tbody></table>' + (P.length > 60 ? '<p class="dz-nota">Primele 60 din ' + nr(P.length, 0) + ', cele mai aproape de intrare întâi.</p>' : '') : '<p class="dz-gol">Nicio piață în această categorie acum.</p>') + ((d.erori || []).length ? '<p class="dz-stare rau">Surse indisponibile: ' + esc(d.erori.join(', ')) + '</p>' : '');
  }
  const sel = (k, et, o) => '<label>' + et + '<select data-dz-f="' + k + '">' + o.map(([v, n]) => '<option value="' + esc(v) + '"' + (String(S.f[k]) === v ? ' selected' : '') + '>' + esc(n) + '</option>').join('') + '</select></label>';
  function decizii() {
    const d = S.lista, o = (d || {}).optiuni || {}, f = S.f, opt = (k, toate) => { const v = (o[k] || []).slice(); if (f[k] && !v.includes(f[k])) v.push(f[k]); return [['', toate], ...v.map(x => [x, x])]; };
    const n = Object.keys(GOL).filter(k => !['sursa', 'pagina', 'ore'].includes(k) && f[k] !== '').length;
    let h = '<div class="dz-filtre">' + sel('sursa', 'Sursa', Object.entries(NS)) + sel('ore', 'Interval', [['6', '6 ore'], ['24', '24 de ore'], ['72', '3 zile'], ['168', '7 zile'], ['336', '14 zile']]) + sel('birou', 'Birou', opt('birou', 'toate')) +
      sel('tip', 'Tip', [['', 'toate'], ['intrare', 'intrare'], ['refuz', 'refuz']]) + sel('sens', 'Sens', opt('sens', 'toate')) + sel('maturitate', 'Maturitate', opt('maturitate', 'toate')) + sel('motiv', 'Motiv', opt('motiv', 'toate')) + sel('versiune', 'Versiune', opt('versiune', f.sursa === 'birou' ? 'toate' : 'principală')) +
      '<label class="dz-cauta">Caută<input type="search" id="dzQ" data-dz-f="q" value="' + esc(f.q) + '" placeholder="instrument, birou, motiv" autocomplete="off"></label><button data-dz-reset' + (n ? '' : ' disabled') + '>Resetează</button></div>';
    if (!d) return h + banda('lista', null, null);
    h += banda('lista', d.ultima_decizie, d.as_of) + '<p class="dz-nota">' + nr(d.total, 0) + ' decizii: ' + nr(d.intrari, 0) + ' intrări, ' + nr(d.refuzuri, 0) + ' refuzuri, ' + nr(d.mature, 0) + ' mature' + (d.total !== d.total_nefiltrat ? ' · din ' + nr(d.total_nefiltrat, 0) + ' în interval' : '') + (d.plafon_atins ? ' · intervalul e prea mare, se văd numai cele mai noi 20.000 de rânduri' : '') + '</p>';
    if (!(d.randuri || []).length) return h + '<p class="dz-gol">Nicio decizie nu se potrivește. Schimbă filtrele sau apasă Resetează.</p>';
    h += '<table class="dz-tab"><thead><tr><th>Ora</th><th>Instrument</th><th>Birou</th><th>Decizie</th><th>Motiv</th><th>Rezultat</th></tr></thead><tbody>' + d.randuri.map(x => '<tr><td data-e="Ora">' + ora(x.emis_la || x.ts) + '</td><td data-e="Instrument">' + buton(x.id, x.instrument && x.instrument !== '—' ? '<b>' + esc(x.instrument) + '</b> ' + esc(x.sens || '') : 'fără candidat') + '</td><td data-e="Birou">' + esc((x.birou || '—') + (x.birou_nume ? ' · ' + x.birou_nume : '')) + '</td><td data-e="Decizie"><span class="dz-et ' + (x.tip === 'intrare' ? 'da' : '') + '">' + esc(x.tip) + '</span></td><td data-e="Motiv">' + esc(x.motiv || '—') + '</td><td data-e="Rezultat">' +
      (typeof x.rezultat === 'number' ? semn(x.rezultat, x.unitate) + (x.tip === 'refuz' ? '<small> candidatul refuzat</small>' : '') : esc(x.efect || x.maturitate || '—')) + '</td></tr>').join('') + '</tbody></table>';
    const pag = Math.ceil(d.total / d.pe_pagina);
    return h + (pag > 1 ? '<div class="dz-pag"><button data-dz-pag="-1"' + (d.pagina ? '' : ' disabled') + '>Înapoi</button><span>Pagina ' + (d.pagina + 1) + ' din ' + pag + '</span><button data-dz-pag="1"' + (d.pagina + 1 < pag ? '' : ' disabled') + '>Înainte</button></div>' : '');
  }
  function fisa(id) {
    const x = S.fise[id + '|' + S.la], sus = '<div class="dz-sus"><button data-dz-inapoi>Înapoi la listă</button><div class="dz-comut" role="group" aria-label="Momentul privit"><button data-dz-la="emitere" aria-pressed="' + (S.la === 'emitere') + '">Cum era la decizie</button><button data-dz-la="" aria-pressed="' + (!S.la) + '">Acum</button></div></div>';
    if (!x) return sus + '<p class="dz-stare ' + (S.er.fisa ? 'rau' : '') + '" role="status">' + esc(S.er.fisa || 'Se citește fișa…') + '</p>';
    const P = x.previziune || {}, C = x.cost || {}, R = x.rezultat || {}, L = (a, gol) => (a || []).length ? '<ul>' + a.map(v => '<li>' + esc(v) + '</li>').join('') + '</ul>' : '<p class="dz-gol">' + gol + '</p>';
    const rez = R.stare === 'matur' ? (R.net_usd != null ? semn(R.net_usd, 'USD virtuali') + (R.net != null ? ' (' + nr(R.net) + ' pb)' : '') : R.net != null ? semn(R.net, R.unitate) : 'Candidatul refuzat ar fi făcut ' + semn(R.contrafactual, R.unitate)) + '<p>' + esc(R.explicatie || (R.motiv_iesire ? 'Ieșire: ' + R.motiv_iesire : 'Net după costuri.')) + ' Cunoscut din ' + ora(R.la) + '.</p>'
      : '<b>' + esc(R.stare === 'efect necunoscut' ? 'Efect necunoscut' : 'În așteptare') + '</b><p>' + esc(R.explicatie || (R.matur_la ? 'Se maturizează la ' + ora(R.matur_la) + '.' : S.la ? 'La momentul deciziei rezultatul nu exista.' : 'Poziția nu s-a închis.')) + '</p>';
    return sus + '<div class="dz-titlu"><h2>' + esc((x.tip === 'intrare' ? 'Intrare' : 'Refuz') + (x.instrument && x.instrument !== '—' ? ' ' + x.instrument + ' ' + (x.sens || '') : ' fără candidat')) + '</h2><p>' + esc((x.sursa_nume || '') + ' · ' + (x.birou || '—') + ' ' + (x.birou_nume || '') + ' · decizie scrisă la ') + ora(x.emis_la) + '</p><p class="dz-nota">' + esc(x.influenta || '') + '</p></div>' +
      '<div class="dz-doua"><article class="dz-card"><h3>Rezultat</h3>' + rez + '</article><article class="dz-card"><h3>Previziune</h3><dl><dt>Orizont</dt><dd>' + nr(P.orizont_h, 0) + ' ore, ' + esc(P.sens || '—') + '</dd><dt>Net estimat</dt><dd>' + (P.asteptat_pb == null ? 'nu a fost înregistrat' : nr(P.asteptat_pb) + ' pb') + '</dd><dt>Încredere</dt><dd>' + (P.probabilitate == null ? 'nu există' : nr(P.probabilitate * 100, 0) + '% · ' + esc(P.calibrare || '')) + '</dd><dt>Cost estimat</dt><dd>' + (C.total_pb == null ? 'nu a fost înregistrat' : nr(C.total_pb) + ' pb') + (C.finantare_pb == null ? '' : ', finanțare ' + nr(C.finantare_pb) + ' pb') + '</dd></dl></article></div>' +
      '<div class="dz-doua"><article class="dz-card"><h3>Pentru</h3>' + L(x.pro, 'Niciun argument pentru, înregistrat.') + '</article><article class="dz-card"><h3>Împotrivă</h3>' + L(x.contra, 'Niciun argument împotrivă, înregistrat.') + '</article></div>' +
      '<article class="dz-card"><h3>Cine a schimbat decizia</h3>' + ((x.schimbat_de || []).length ? '<ul>' + x.schimbat_de.map(v => '<li><b>' + esc(v.rol + ' ' + v.nume) + '</b>: fără el, decizia era ' + esc(v.fara_el) + '</li>').join('') + '</ul>' : '<p class="dz-gol">' + (x.sursa === 'birou' ? 'Niciun rol singur nu ar fi schimbat decizia.' : 'Pentru această sursă nu se măsoară decizia fără fiecare rol.') + '</p>') + '</article>' +
      '<article class="dz-card"><h3>Lecția</h3>' + ((x.lectie || []).length ? '<ul>' + x.lectie.map(v => '<li>' + (v.text ? esc(v.text) : '<b>' + esc(v.rol) + '</b>: nota ' + nr(v.scor, 3) + (v.reantrenat_la ? ', reantrenat la ' + ora(v.reantrenat_la) : ', încă fără reantrenare')) + '</li>').join('') + '</ul>' : '<p class="dz-gol">' + (S.la ? 'La momentul deciziei lecția nu exista.' : 'Nicio lecție înregistrată.') + '</p>') + '</article>' +
      '<details class="dz-card" open><summary>Ce se știa la decizie (' + (x.stiut || []).length + ')</summary><ul class="dz-dovezi">' + (x.stiut || []).map(v => '<li><b>' + esc((v.rol ? v.rol + ' ' : '') + v.nume) + '</b><span>' + esc(v.valoare) + (v.martor ? ' (regula martor)' : '') + '</span><code>' + esc(v.id || '') + '</code></li>').join('') + '</ul></details>' +
      '<details class="dz-card"' + (x.lant_complet ? '' : ' open') + '><summary>Lanțul de dovezi: ' + (x.lant_complet ? 'nicio verigă lipsă' : 'lipsesc ' + esc((x.verigi_lipsa || []).join(', '))) + '</summary><ol class="dz-dovezi">' + (x.lant || []).map(v => '<li class="' + (v.stare === 'lipsă' ? 'rau' : '') + '"><b>' + esc(v.veriga) + '</b><span>' + esc(v.stare + (v.detaliu ? ': ' + v.detaliu : '')) + (v.la ? ' · ' + ora(v.la) : '') + '</span><code>' + esc(v.id || '') + '</code></li>').join('') + '</ol></details>';
  }
  function companie() {
    const r = S.rel; if (!r || !r.pornita) return banda('rel', null, r && r.as_of);
    const B = r.birouri || [], A = {}; (r.analisti || []).forEach(a => { A[a.analist] = a; });
    const roluri = (r.roluri || []), ult = Math.max(0, ...B.map(b => b.ultima_decizie || 0)), t = r.totaluri || {};
    const st = a => !a ? ['', '·', 'nedefinit'] : a.decisiva ? ['dec', nr(a.decisiva, 0), 'a schimbat ' + a.decisiva + ' decizii'] : a.consumata ? [a.martor ? 'mar' : 'con', '', a.martor ? 'folosit cu regula martor' : 'folosit, fără să schimbe decizia'] : a.observata ? ['obs', '', 'a emis, nefolosit'] : ['', '', 'nu a emis în 24 h'];
    const a = A[S.agent], card = a ? '<article class="dz-card" id="dzAgent"><h3>' + esc(a.analist + ' · ' + a.nume) + '</h3><p>' + esc(st(a)[2]) + '. Predă către ' + esc(a.destinatar || '—') + '.</p><dl><dt>Ultima emitere</dt><dd>' + ora(a.ultima_emitere) + '</dd><dt>Model folosit</dt><dd>' + esc(a.model || '—') + '</dd><dt>Folosit în</dt><dd>' + nr(a.consumata, 0) + ' decizii</dd><dt>Blocaj</dt><dd>' + esc(a.blocaj || 'niciunul') + '</dd></dl><p class="dz-leg">' +
      (a.decisiva_id ? buton(a.decisiva_id, 'Decizia pe care a schimbat-o') : '') + (a.consumata_id ? buton(a.consumata_id, 'Ultima decizie în care a fost folosit') : '') + '<a href="#companie/analisti/' + encodeURIComponent(a.analist) + '">Fișa completă a analistului</a></p></article>' : '<p class="dz-nota">Alege o căsuță ca să vezi analistul și deciziile lui.</p>';
    return banda('rel', ult, r.as_of) + '<p class="dz-nota">Ultimele 24 de ore: ' + zero(t.birouri_cu_decizii, t.birouri) + ' birouri au decis, ' + zero(t.au_emis, t.definiti) + ' analiști au emis, ' + nr(t.au_schimbat_o_decizie, 0) + ' au schimbat o decizie. Liniile sunt birouri, coloanele sunt roluri.</p>' + card +
      '<div class="dz-leg-cul"><span><i class="dec"></i>a schimbat decizii (numărul lor)</span><span><i class="con"></i>folosit</span><span><i class="mar"></i>folosit cu regula martor</span><span><i class="obs"></i>a emis, nefolosit</span><span><i></i>fără emitere</span></div>' +
      '<div class="dz-mat"><div class="cap"><span></span>' + roluri.map(x => '<span title="' + esc(x.nume) + '">' + esc(x.rol) + '</span>').join('') + '</div>' + B.map(b => '<div><span class="nume" title="' + esc(b.lipsa || '') + '"><b>' + esc(b.birou) + '</b> ' + esc(b.nume || '') + '<small>' + (b.lipsa ? 'fără decizii' : (b.intrari === 1 ? '1 intrare' : nr(b.intrari, 0) + ' intrări') + ' din ' + nr(b.decizii, 0)) + '</small></span>' +
        roluri.map(x => { const k = b.birou + '-' + x.rol, [c, n, d] = st(A[k]); return '<button class="' + c + '" data-dz-agent="' + k + '" aria-pressed="' + (S.agent === k) + '" aria-label="' + esc(k + ' ' + x.nume + ': ' + d) + '" title="' + esc(x.nume + ': ' + d) + '">' + n + '</button>'; }).join('') + '</div>').join('') + '</div>';
  }
  function invatare() {
    const r = S.rel; if (!r || !r.pornita) return banda('rel', null, r && r.as_of);
    const m = Math.max(1, ...(r.roluri || []).map(x => x.decizii_schimbate));
    return banda('rel', Math.max(0, ...(r.birouri || []).map(b => b.ultima_decizie || 0)), r.as_of) + '<p class="dz-nota">De câte ori ar fi fost alta decizia fără fiecare rol, în ultimele 24 de ore. A schimba o decizie nu înseamnă a o îmbunătăți: notele stau în fișa fiecărei decizii mature.</p><table class="dz-tab"><thead><tr><th>Rol</th><th>Au emis / definiți</th><th>Folosiți cu regula martor</th><th>Decizii schimbate</th></tr></thead><tbody>' +
      (r.roluri || []).map(x => '<tr><td data-e="Rol"><b>' + esc(x.rol) + '</b> ' + esc(x.nume) + '</td><td data-e="Au emis / definiți">' + zero(x.au_emis, x.definiti) + '</td><td data-e="Folosiți cu regula martor">' + nr(x.folositi_ca_martor, 0) + '</td><td data-e="Decizii schimbate"><span class="dz-bara"><i style="width:' + 100 * x.decizii_schimbate / m + '%"></i></span>' + nr(x.decizii_schimbate, 0) + '</td></tr>').join('') + '</tbody></table><p class="dz-leg"><a href="#companie/analisti">Registrul analiștilor</a><a href="#modele">Modele și lecții</a></p>';
  }
  function calculator() {
    const p = pulse; if (!p) return '<p class="dz-stare rau" role="status">Fără legătură cu motorul. Nu există nicio măsurătoare de arătat.</p>';
    const r = p.pc || {}, g = r.gpu || {}, L = (p.pasi || []).map(x => x[3]).filter(x => typeof x === 'number').sort((a, b) => a - b), q = a => L.length ? nr(L[Math.min(L.length - 1, Math.floor(a * L.length))], 1) + ' ms' : 'indisponibil';
    const varsta = Date.now() / 1000 - p.ts, pas = (p.pasi || []).length ? p.ts - p.pasi[p.pasi.length - 1][0] : null, v = (x, u, z = 1) => typeof x === 'number' && isFinite(x) ? nr(x, z) + ' ' + u : 'indisponibil', gv = g.ts && p.ts - g.ts > 12;
    const st = varsta > 30 ? ['rau', 'Citire veche de ' + nr(varsta, 0) + ' s. Nu reprezintă starea de acum.'] : !p.activ ? ['rau', 'Observatorul este oprit. Se văd ultimele măsurători.'] : pas != null && pas > 4 ? ['rau', 'Observatorul e în urmă cu ' + nr(pas, 0) + ' s.'] : ['bun', 'Observatorul lucrează. Ultimul pas acum ' + (pas == null ? '—' : nr(Math.max(0, pas), 1)) + ' s.'];
    const T = (t, a) => '<article class="dz-card"><h3>' + t + '</h3><dl>' + a.map(([k, x]) => '<dt>' + k + '</dt><dd>' + x + '</dd>').join('') + '</dl></article>', er = [p.eroare, ...(p.erori || [])].filter(Boolean);
    return '<p class="dz-stare ' + st[0] + '" role="status">' + esc(st[1]) + '</p><div class="dz-doua">' + T('Calculatorul', [['Procesor, total', v(r.cpu, '%')], ['Procesor, aplicația', v(r.proces, '%')], ['Memorie', r.ram ? nr(r.ocupat, 1) + ' din ' + nr(r.ram, 1) + ' GiB' : 'indisponibil'], ['Memorie, aplicația', v(r.rss, 'GiB', 2)], ['Placa video', gv ? 'citire veche' : v(g.util, '%', 0)], ['Memorie video', gv ? 'citire veche' : g.vram_folosit_mb == null ? 'indisponibil' : nr(g.vram_folosit_mb, 0) + ' din ' + nr(g.vram_total_mb, 0) + ' MiB']]) +
      T('Observatorul', [['Întârziere p50', q(.5)], ['Întârziere p95', q(.95)], ['Întârziere p99', q(.99)], ['Întârziere maximă', q(1)], ['Pași măsurați', nr(L.length, 0)], ['Secunde ratate', p.ratate == null ? 'indisponibil' : nr(p.ratate, 0)], ['Erori', er.length ? esc(er.join(', ')) : 'niciuna']]) + '</div><p class="dz-nota">Încărcarea e a întregului calculator și nu se atribuie niciunui analist. Un senzor care nu răspunde apare „indisponibil”.</p>';
  }

  // ---- cadrul ----------------------------------------------------------------------------------------------------------------------------
  function deseneaza() {
    const id = cerut;
    if (!document.getElementById('dzCorp')) show('vizCorp', '<section class="dz"><nav class="dz-sect" role="tablist" aria-label="Secțiuni">' + SECT.map(([k, n]) => '<button role="tab" data-dz-sect="' + k + '">' + n + '</button>').join('') + '</nav><div id="dzCorp"></div></section>');
    document.querySelectorAll('.dz-sect button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.dzSect === (id ? 'decizii' : S.sect))));
    const e = document.activeElement, q = e && e.id === 'dzQ' ? [e.value, e.selectionStart] : null, foc = e && e.dataset && e.dataset.dzF && !q ? e.dataset.dzF : null, des = [...document.querySelectorAll('#dzCorp details')].map(x => x.open);
    show('dzCorp', id ? fisa(id) : { rezultat, lent, prognoze, decizii, companie, invatare, calculator }[S.sect]());
    if (id && des.length) document.querySelectorAll('#dzCorp details').forEach((x, i) => { if (i in des) x.open = des[i]; });
    if (q) { const x = document.getElementById('dzQ'); if (x) { x.value = q[0]; x.focus(); x.setSelectionRange(q[1], q[1]); } }
    if (foc) document.querySelector('[data-dz-f="' + foc + '"]')?.focus();
  }
  document.addEventListener('click', e => {
    if (!aici()) return;
    const b = e.target.closest('button'); if (!b || !b.closest('.dz')) return; const d = b.dataset;
    if (d.dzSect) { S.sect = d.dzSect; tine(); if (cerut) { location.hash = 'vizual/decizii'; return; } deseneaza(); citeste(true); }
    else if ('dzFp' in d) { S.fp = d.dzFp; deseneaza(); }
    else if (d.dzSursa) { S.f = Object.assign({}, GOL, { sursa: d.dzSursa }); S.lista = null; S.sect = 'decizii'; tine(); deseneaza(); citeste(true); }
    else if ('dzReset' in d) { S.f = Object.assign({}, GOL, { sursa: S.f.sursa }); tine(); const q = document.getElementById('dzQ'); if (q) q.value = ''; deseneaza(); citeste(true); }
    else if (d.dzPag) { S.f.pagina = Math.max(0, S.f.pagina + Number(d.dzPag)); tine(); citeste(true); }
    else if ('dzInapoi' in d) { S.la = ''; S.sect = 'decizii'; tine(); location.hash = 'vizual/decizii'; }
    else if ('dzLa' in d) { S.la = d.dzLa; deseneaza(); citeste(true); }
    else if (d.dzAgent) { S.agent = d.dzAgent; deseneaza(); document.getElementById('dzAgent')?.scrollIntoView({ block: 'nearest' }); }
  });
  const schimba = e => {
    if (!aici()) return; const k = e.target.dataset && e.target.dataset.dzF; if (!k || S.f[k] === e.target.value) return;
    if (k === 'sursa') S.f = Object.assign({}, GOL, { sursa: e.target.value, ore: S.f.ore }); else { S.f[k] = e.target.value; S.f.pagina = 0; }
    tine(); clearTimeout(S.tasta); S.tasta = setTimeout(() => citeste(true), e.type === 'input' ? 250 : 0);
  };
  document.addEventListener('input', schimba); document.addEventListener('change', schimba);
  document.addEventListener('keydown', e => { if (aici() && cerut && e.key === 'Escape') { S.la = ''; location.hash = 'vizual/decizii'; } });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && aici() && !paused) citeste(); });
  setInterval(() => { if (aici() && !paused && !document.hidden) { S.sect === 'calculator' && !cerut ? deseneaza() : ++S.timer % 12 === 0 && citeste(); } }, 5000);
  // pagina Piețe: lângă probabilitățile afișate stă cât s-a nimerit efectiv
  async function nota() {
    const e = document.getElementById('masurat31'); if (!e) return;
    if (page !== 'piete') { e.hidden = true; return; }
    if (!S.prog || Date.now() - (S.la_ms.prog || 0) > 900000) { const d = await ia('prog', 'decizii/prognoze', 60000); if (d) { S.prog = d; S.la_ms.prog = Date.now(); } }
    const U = (S.prog || {}).urmat || [], a = U.find(x => /^Direc/.test(x.nume)), b = U.find(x => /^M26, o or/.test(x.nume));
    e.hidden = page !== 'piete' || !(a && a.n && b && b.n); if (e.hidden) return;
    show('masurat31', 'Măsurat în ultimele ' + nr(S.prog.zile, 0) + ' zile: Direcția calculată (la 6 ore) a nimerit sensul în <b>' + nr(a.corect_pct, 1) + '%</b> din cazuri, M26 (la o oră) în <b>' + nr(b.corect_pct, 1) + '%</b>. După costuri, urmate pe toate, ' + (a.net_mediu_pb < 0 && b.net_mediu_pb < 0 ? 'ambele pierd' : 'rezultatul e ' + nr(a.net_mediu_pb, 1) + ' și ' + nr(b.net_mediu_pb, 1) + ' pb') + '. <a href="#vizual/decizii" id="spreProg">Vezi comparația cu pozițiile</a>');
  }
  document.addEventListener('click', e => { if (e.target.id === 'spreProg') { S.sect = 'prognoze'; tine(); } });
  window.addEventListener('hashchange', () => setTimeout(nota, 0)); setInterval(() => { if (!document.hidden && !paused) nota(); }, 60000); setTimeout(nota, 1500);
  // ---- prima pagină: portofoliul de trend săptămânal, cu toate pozițiile lui
  let acasaLucru = 0;
  async function acasa() {
    const el = document.getElementById('trend33'); if (!el || page !== 'monitor' || document.hidden || paused || acasaLucru) return;
    acasaLucru = 1; const d = await ia('acasa', 'decizii/lent'); acasaLucru = 0; if (d) S.acasa = d;
    const x = S.acasa; if (!x) { el.innerHTML = '<h2>Trend săptămânal</h2><p class="muted">' + esc(S.er.acasa || 'Se citește…') + '</p>'; return; }
    const P = x.pozitii || [], C = x.inchise || {}, as = (x.as_of || 0) * 1000, vechi = !as || Date.now() - as > 1200000 || S.er.acasa;
    const sm = (v, z) => typeof v !== 'number' ? '—' : '<span class="' + (v > 0 ? 'plus' : v < 0 ? 'minus' : '') + '">' + (v > 0 ? '+' : '') + nr(v, z) + '</span>';
    let h = '<div class="linie31"><div><small>PORTOFOLIU VIRTUAL · DIRECȚIA NOUĂ</small><h2>Trend săptămânal</h2></div><a class="right" href="#vizual/trend">Vezi istoricul pe ani →</a></div>';
    if (vechi) h += '<p class="minus">' + esc(S.er.acasa || 'Ultima evaluare e din ' + ora(as) + '. Nu arată starea de acum.') + '</p>';
    if (!x.scris_la) h += Date.now() < x.urmatoarea * 1000 ? '<p><b>Primele tranzacții: ' + ora(x.urmatoarea * 1000) + '.</b> Atunci se închide săptămâna, iar AI-ul alege până la 40 de piețe. Alegerea durează cam 20 de minute.</p>' : '<p><b>AI-ul își alege acum primele poziții.</b> Citește istoricul fiecărei piețe; durează cam 20 de minute.</p>';
    else {
      h += '<div class="t33-cifre"><div><b>' + nr(P.length, 0) + '</b>poziții deschise</div><div><b>' + nr(x.capital) + '</b>USD virtuali, din ' + nr(x.capital_initial, 0) + '</div><div><b>' + sm(x.deschise_net_usd) + '</b>USD net acum</div><div><b>' + nr(C.n, 0) + '</b>închise' + (C.n ? ', ' + nr(100 * C.plus / C.n, 0) + '% pe plus' : '') + '</div></div>';
      h += '<div class="t33-lista">' + P.map(p => '<div><b>' + esc(p.moneda) + '</b><span class="muted">' + esc(p.sens) + ' ' + nr(p.valoare_usd, 0) + ' USD</span>' + sm(p.net_usd) + '</div>').join('') + '</div><p class="muted">Alese la ' + ora(x.scris_la * 1000) + ', evaluate la ' + ora(as) + '. Următoarea alegere: ' + ora(x.urmatoarea * 1000) + '.</p>';
    }
    if (el.innerHTML !== h) el.innerHTML = h;
  }
  window.addEventListener('hashchange', () => setTimeout(acasa, 0)); document.addEventListener('visibilitychange', acasa); setInterval(acasa, 60000); setTimeout(acasa, 300);
  window.vizDecizii = () => { if (tab === 'trend') S.sect = 'lent'; deseneaza(); citeste(true); };
})();
