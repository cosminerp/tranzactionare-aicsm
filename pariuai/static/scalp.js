/* [TAI-SCALP-01] Pagina „Scalping”: registrul de predicții cu rezultate întârziate + regulile din cărți, măsurate.
   Numai afișare: nu trimite ordine și nu schimbă setări. Orice cifră vine din registru sau din fișierul de rezultate. */
(function () {
  const S = { perioada: 'azi', simbol: '', directie: '', fel: 'taker', grup: null, caz: null, d: null, rez: null, timer: 0, de: '', pana: '' };
  const n = (x, z = 1) => x == null || isNaN(x) ? '—' : Number(x).toLocaleString('ro-RO', { minimumFractionDigits: z, maximumFractionDigits: z });
  const i0 = x => x == null ? '—' : Number(x).toLocaleString('ro-RO');
  const semn = (x, z = 1, u = ' pb') => x == null ? '—' : '<b class="' + (x > 0 ? 'scalp-plus' : x < 0 ? 'scalp-minus' : '') + '">' + (x > 0 ? '+' : '') + n(x, z) + u + '</b>';
  const pret = x => x == null ? '—' : Number(x).toLocaleString('ro-RO', { maximumSignificantDigits: 7 });
  const scurt = s => String(s || '').replace('/USD:USD', '');
  const aici = () => page === 'vizual' && tab === 'scalp';

  function cap(d) {
    const t = (d.rezumat || {}).total || {};
    const stare = d.cauza && !d.rezumat ? '' : 'Registrul a pornit la ' + esc(d.pornit_ro || '—') + ' · ' + i0((d.piete || []).length) + ' piețe urmărite · ' + i0(d.in_asteptare) + ' predicții își așteaptă scadența' +
      (d.ultimul_pas_s != null ? ' · ultimul pas acum ' + i0(d.ultimul_pas_s) + ' s' : '') + (d.sarite_intarziate ? ' · ' + i0(d.sarite_intarziate) + ' bare sosite prea târziu, nefolosite' : '') +
      (d.ultima_eroare ? ' · ultima eroare: ' + esc(d.ultima_eroare) : '');
    return '<div class="scalp-cap"><span class="scalp-sim">SIMULAT</span><div><b>Nicio predicție de aici nu devine ordin.</b> Fiecare e scrisă înainte de rezultat și evaluată o singură dată, la 33 de minute după semnal. ' +
      'Cost socotit: ' + n(d.cost_taker_pb, 0) + ' pb dus-întors la piață, ' + n(d.cost_maker_pb, 1) + ' pb cu intrare pe limită (versiunea ' + esc(d.cost_versiune) + '). Ora afișată: România.' +
      '<div class="muted">' + stare + '</div></div></div>' +
      (S.rez ? '<p class="scalp-verdict"><b>Verdictul măsurătorilor:</b> ' + esc(S.rez.verdict) + '</p>' : '');
  }
  function filtre(d) {
    const per = [['azi', 'Azi'], ['7', '7 zile'], ['30', '30 de zile'], ['interval', 'Interval ales']];
    const sim = [...new Set([...(d.piete || []), ...(((d.rezumat || {}).pe_simbol || []).map(x => x.cheie))])].sort();
    return '<div class="scalp-filtre">' + per.map(([k, v]) => '<button data-sper="' + k + '" aria-pressed="' + (S.perioada === k) + '">' + v + '</button>').join('') +
      (S.perioada === 'interval' ? '<label>de la <input type="datetime-local" id="scalpDe" value="' + esc(S.de) + '"></label><label>până la <input type="datetime-local" id="scalpPana" value="' + esc(S.pana) + '"></label><button id="scalpAplica">Aplică</button>' : '') +
      '<select id="scalpSim" aria-label="Piața"><option value="">Toate piețele</option>' + sim.map(s => '<option value="' + esc(s) + '"' + (S.simbol === s ? ' selected' : '') + '>' + esc(scurt(s)) + '</option>').join('') + '</select>' +
      '<select id="scalpDir" aria-label="Direcția">' + [['', 'LONG și SHORT'], ['LONG', 'Numai LONG'], ['SHORT', 'Numai SHORT']].map(([k, v]) => '<option value="' + k + '"' + (S.directie === k ? ' selected' : '') + '>' + v + '</option>').join('') + '</select>' +
      '<select id="scalpFel" aria-label="Execuția">' + [['taker', 'La piață, după scriere'], ['maker', 'Pe limită, după scriere'], ['taker_inainte', 'Vechi: la piață, preț dinaintea scrierii'], ['maker_inainte', 'Vechi: pe limită, dinaintea scrierii']].map(([k, v]) => '<option value="' + k + '"' + (S.fel === k ? ' selected' : '') + '>' + v + '</option>').join('') + '</select></div>';
  }
  function totaluri(r) {
    const t = r.total, g = (lista, cheie) => (lista || []).find(x => x.cheie === cheie) || { predictii: 0, evaluate: 0, net_pb: null, net_usd_la_1000: null };
    const kpi = (et, val, sub, grup) => '<button class="kpi scalp-kpi" data-sgrup="' + (grup || '') + '" aria-pressed="' + (S.grup === (grup || null) && !!grup) + '"><span class="muted">' + et + '</span><b>' + val + '</b><span class="muted">' + sub + '</span></button>';
    const L = g(r.pe_directie, 'LONG'), Sh = g(r.pe_directie, 'SHORT'), I = g(r.pe_decizie, 'intra'), Rf = g(r.pe_decizie, 'refuzat');
    return '<div class="scalp-kpiuri">' +
      kpi('Predicții', i0(t.predictii), i0(t.evaluate) + ' evaluate · ' + i0(t.executate) + ' cu intrare simulată', '') +
      kpi('Net, dacă le urmam pe toate', semn(t.net_pb, 1), t.net_usd_la_1000 == null ? 'încă nimic la scadență' : semn(t.net_usd_la_1000, 2, ' USD') + ' la 1.000 USD pe tranzacție') +
      kpi('LONG', i0(L.predictii), 'net ' + semn(L.net_pb, 1), 'directie:LONG') + kpi('SHORT', i0(Sh.predictii), 'net ' + semn(Sh.net_pb, 1), 'directie:SHORT') +
      kpi('Ar fi intrat', i0(I.predictii), 'net ' + semn(I.net_pb, 1), 'decizie:intra') + kpi('Refuzate (cost neacoperit)', i0(Rf.predictii), 'dacă intram: ' + semn(Rf.net_pb, 1), 'decizie:refuzat') + '</div>' +
      '<div class="scalp-doua"><div><h3>Pe reguli</h3><table class="scalp-t"><thead><tr><th>Regulă</th><th>Predicții</th><th>Evaluate</th><th>Câștigate</th><th>Net total</th></tr></thead><tbody>' +
      ((r.pe_regula || []).map(x => '<tr class="scalp-rand' + (S.grup === 'regula:' + x.cheie ? ' ales' : '') + '" data-sgrup="regula:' + esc(x.cheie) + '"><td>' + esc(x.cheie) + '</td><td>' + i0(x.predictii) + '</td><td>' + i0(x.evaluate) + '</td><td>' + i0(x.castigate) + '</td><td>' + semn(x.net_pb, 1) + '</td></tr>').join('') || '<tr><td colspan="5" class="muted">nicio predicție în interval</td></tr>') +
      '</tbody></table></div><div id="scalpCaz">' + caz() + '</div></div>';
  }
  function alese(r) {
    if (!S.grup) return r.randuri;
    const [c, v] = S.grup.split(':');
    return r.randuri.filter(x => String(x[c]) === v);
  }
  function lista(r) {
    const toate = alese(r), rr = toate.slice(0, S.nr || 25), rest = toate.length - rr.length;   // 25 de rânduri la vedere, restul la cerere
    return '<h3>Tranzacțiile care compun totalul' + (S.grup ? ' — ' + esc(S.grup.replace(':', ' = ')) + ' <button data-sgrup="">arată tot</button>' : '') + '</h3>' +
      '<table class="scalp-t"><thead><tr><th>Ora</th><th>Piață</th><th>Regulă</th><th>Direcție</th><th>Decizie</th><th>Net estimat</th><th>Brut realizat</th><th>Net realizat</th><th>Ieșire</th></tr></thead><tbody>' +
      (rr.map(x => '<tr class="scalp-rand' + (S.caz === x.id ? ' ales' : '') + '" data-scaz="' + x.id + '"><td>' + esc(x.ora) + '</td><td>' + esc(scurt(x.simbol)) + '</td><td>' + esc(x.regula) + '</td><td>' + x.directie + '</td><td>' +
        (x.decizie === 'intra' ? 'ar fi intrat' : 'refuzată') + '</td><td>' + semn(x.net_estimat_pb, 1) + '</td><td>' + semn(x.brut_pb, 1) + '</td><td>' + (x.ts_evaluat == null ? '<span class="muted">la scadență</span>' : x.executat ? semn(x.net_pb, 1) : '<span class="muted">neexecutată</span>') +
        '</td><td>' + esc(x.ts_evaluat == null ? '—' : ({ stop: 'stop', tinta: 'țintă', timp: 'timp expirat', prag: 'stop mutat' }[x.motiv_iesire] || x.motiv_iesire)) + '</td></tr>').join('') ||
        '<tr><td colspan="9" class="muted">' + esc(S.d.cauza || 'nicio predicție pentru filtrul ales') + '</td></tr>') + '</tbody></table>' +
      (rest > 0 ? '<p><button data-smult="1">Arată încă ' + i0(Math.min(50, rest)) + ' din ' + i0(rest) + '</button></p>' : '') +
      (r.randuri.length >= r.limita ? '<p class="muted">Se arată cele mai noi ' + i0(r.limita) + ' rânduri; totalurile de sus cuprind tot intervalul.</p>' : '');
  }
  function caz() {
    const x = S.caz && S.d && S.d.rezumat ? S.d.rezumat.randuri.find(y => y.id === S.caz) : null;
    if (!x) return '<h3>Un caz concret</h3><p class="muted">Apasă pe un rând din lista de jos ca să vezi prețul de decizie, prețul accesibil, prognoza, costurile, netul estimat și netul realizat.</p>';
    const rand = (a, b) => '<tr><td>' + a + '</td><td>' + b + '</td></tr>', e = x.intrari || {};
    return '<h3>' + esc(scurt(x.simbol)) + ' · ' + esc(x.regula) + ' · ' + x.directie + ' · ' + esc(x.ora) + '</h3><table class="scalp-t scalp-caz"><tbody>' +
      rand('Preț de decizie (închiderea barei)', pret(x.pret_decizie)) +
      rand('Preț accesibil în acel moment', x.bid != null ? 'cumpărare ' + pret(x.ask) + ' · vânzare ' + pret(x.bid) + ' (spread ' + n(x.spread_pb, 1) + ' pb)' : '<span class="muted">colectorul nu avea cotație pentru piața asta în ultimele 15 s</span>') +
      rand('Prognoza brută (mișcarea măsurată a regulii)', semn(x.prognoza_bruta_pb, 2)) + rand('Costuri (' + esc(x.cost_versiune) + ')', n(x.cost_pb, 1) + ' pb') +
      rand('Net estimat', semn(x.net_estimat_pb, 2)) + rand('Decizia', (x.decizie === 'intra' ? 'ar fi intrat' : 'refuzată') + ' — ' + esc(x.motiv)) +
      rand('Stop · țintă', n(e.stop_pb, 1) + ' pb · ' + n(e.tinta_pb, 1) + ' pb') +
      rand('Preț de intrare la evaluare', x.ts_evaluat == null ? '<span class="muted">se află la scadență</span>' : pret(x.pret_intrare)) +
      rand('Brut realizat', semn(x.brut_pb, 2)) + rand('Net realizat', x.ts_evaluat == null ? '<span class="muted">la scadență</span>' : x.executat ? semn(x.net_pb, 2) + ' = ' + semn(x.net_pb / 10, 2, ' USD') + ' la 1.000 USD' : esc(x.motiv_iesire)) +
      rand('Identificator', '<code>' + esc(x.id) + '</code>') + '</tbody></table>';
  }
  function masurat(c, cheie) { const m = (c.masurat || {})[cheie]; return m ? semn(m[2], 1, '') + ' <span class="muted">(' + i0(m[0]) + ')</span>' : '—'; }
  function biblioteca() {
    const z = S.rez; if (!z) return '<p class="muted">Rezultatele măsurătorilor nu au putut fi citite (se reîncearcă la următoarea împrospătare).</p>';
    const c = z.catalog || [], mm = z.marime || {}, cel = k => ((mm[k] || {}).celule || []);
    return '<details><summary>Regulile din cărți și cursuri, măsurate · ' + i0(c.length) + ' reguli</summary><p class="muted">Net după cost, în pb pe tranzacție; în paranteză numărul de tranzacții. „Final” = perioada pusă deoparte și deschisă o singură dată.</p>' +
      '<table class="scalp-t scalp-cat"><thead><tr><th>Nr.</th><th>Regula</th><th>Sursa</th><th>Stare</th><th>1 min LONG</th><th>1 min SHORT</th><th>1 oră final LONG</th><th>1 oră final SHORT</th><th>Concluzie</th></tr></thead><tbody>' +
      c.map(x => '<tr><td>' + esc(x.nr) + '</td><td class="larg">' + esc(x.regula) + '</td><td>' + esc(x.sursa) + '</td><td>' + esc(x.stare_text) + '</td><td>' + masurat(x, '1_minut/dezvoltare/L') + '</td><td>' + masurat(x, '1_minut/dezvoltare/S') +
        '</td><td>' + masurat(x, '1_ora/final/L') + '</td><td>' + masurat(x, '1_ora/final/S') + '</td><td class="larg">' + esc(x.concluzie || x.stare_text) + '</td></tr>').join('') + '</tbody></table>' +
      '<div class="scalp-doua"><div><h2>Puterea impulsului</h2><p class="muted">Modelul pe oră, septembrie–noiembrie: cu cât e mai clară prognoza, ce nimerește și ce levier ar primi.</p><table class="scalp-t"><thead><tr><th>Claritate</th><th>Prognoze</th><th>Corecte</th><th>Net</th><th>Avantaj / cost</th><th>Levier</th></tr></thead><tbody>' +
      (z.putere_impuls || []).map(x => '<tr><td>' + esc(x.treapta) + '</td><td>' + i0(x.prognoze) + '</td><td>' + n(x.corecte_pct, 1) + '%</td><td>' + semn(x.net_pb, 1) + '</td><td>' + n(x.avantaj_pe_cost, 2) + '</td><td>' + x.levier_pe_care_l_ar_primi + '×' + (x.levier_pe_care_l_ar_primi > 2 ? ' <span class="muted">dacă ar fi validat</span>' : '') + '</td></tr>').join('') +
      '</tbody></table><h2>Candidații, pe perioada pusă deoparte</h2><table class="scalp-t"><thead><tr><th>Candidat</th><th>Rezultat</th><th>De ce nu trece</th></tr></thead><tbody>' +
      (z.candidati || []).map(x => '<tr><td class="larg">' + esc(x.nume) + '</td><td class="larg">' + esc(x.final) + '</td><td class="larg">' + esc(x.de_ce_nu) + '</td></tr>').join('') + '</tbody></table></div>' +
      '<div><h2>Ce mișcare cer 1, 3 și 5 USD</h2><p class="muted">Cost 21 pb. Cât de des se atinge ținta înaintea stopului și cât rămâne în medie, fără avantaj de direcție.</p><table class="scalp-t"><thead><tr><th>Poziție</th><th>Țintă</th><th>Mișcare</th><th>1 min: atinge</th><th>1 min: net mediu</th><th>1 oră: atinge</th><th>1 oră: net mediu</th></tr></thead><tbody>' +
      cel('1_minut').map((x, k) => { const o = cel('1_ora')[k] || {}; return '<tr><td>' + i0(x.marime_usd) + ' USD</td><td>+' + x.tinta_usd + ' USD</td><td>' + n(x.miscare_necesara_pb, 0) + ' pb</td><td>' + n(x.atinge_tinta_pct, 1) + '%</td><td>' + semn(x.net_mediu_usd, 2, ' USD') + '</td><td>' + n(o.atinge_tinta_pct, 1) + '%</td><td>' + semn(o.net_mediu_usd, 2, ' USD') + '</td></tr>'; }).join('') +
      '</tbody></table></div></div></details>';
  }
  function deseneaza() {
    const d = S.d;
    if (!document.getElementById('scalpSus')) show('vizCorp', '<section class="scalp"><div id="scalpSus"></div><div id="scalpFiltre"></div><div id="scalpTot" class="panel"></div><div id="scalpLista" class="panel"></div><div id="scalpBib" class="panel"></div></section>');
    show('scalpSus', cap(d)); show('scalpFiltre', filtre(d));
    if (d.rezumat) { show('scalpTot', totaluri(d.rezumat)); show('scalpLista', lista(d.rezumat)); }
    else { show('scalpTot', '<p class="muted" role="status">' + esc(d.cauza || 'Registrul nu poate fi citit acum.') + '</p>'); show('scalpLista', ''); }
    const b = document.getElementById('scalpBib'); if (b.dataset.gata !== String(!!S.rez)) { b.dataset.gata = String(!!S.rez); b.innerHTML = biblioteca(); }
  }
  async function incarca() {
    const q = new URLSearchParams({ perioada: S.perioada === 'interval' ? 'azi' : S.perioada, simbol: S.simbol, directie: S.directie, fel: S.fel });
    if (S.perioada === 'interval' && S.de && S.pana) { q.set('de_la', new Date(S.de).getTime() / 1000); q.set('pana_la', new Date(S.pana).getTime() / 1000); }
    let d; try { d = await get('monitor/scalp?' + q, 15000); } catch { d = null; }
    if (!aici()) return;
    if (!S.rez) { try { S.rez = await get('monitor/scalp_rezultate', 15000); } catch { } }
    if (!d) { if (!S.d) show('vizCorp', '<p class="panel muted" role="status">Registrul de predicții nu poate fi citit acum. Se reîncearcă.</p>'); return; }
    S.d = d; deseneaza();
  }
  document.addEventListener('click', e => {
    if (!aici()) return;
    const p = e.target.closest('[data-sper]'), g = e.target.closest('[data-sgrup]'), c = e.target.closest('[data-scaz]');
    if (e.target.closest('[data-smult]')) { S.nr = (S.nr || 25) + 50; deseneaza(); return; }
    if (p || g) S.nr = 25;
    if (p) { S.perioada = p.dataset.sper; if (S.perioada !== 'interval' || (S.de && S.pana)) incarca(); else deseneaza(); }
    else if (e.target.id === 'scalpAplica') { S.de = document.getElementById('scalpDe').value; S.pana = document.getElementById('scalpPana').value; incarca(); }
    else if (g) { S.grup = g.dataset.sgrup || null; deseneaza(); }
    else if (c) { S.caz = c.dataset.scaz; deseneaza(); document.getElementById('scalpCaz').scrollIntoView({ block: 'nearest' }); }
  });
  document.addEventListener('change', e => {
    if (!aici()) return;
    if (/^scalp(Sim|Dir|Fel)$/.test(e.target.id)) S.nr = 25;
    if (e.target.id === 'scalpSim') { S.simbol = e.target.value; incarca(); }
    if (e.target.id === 'scalpDir') { S.directie = e.target.value; incarca(); }
    if (e.target.id === 'scalpFel') { S.fel = e.target.value; incarca(); }
  });
  window.vizScalp = function () {
    clearInterval(S.timer); incarca();
    S.timer = setInterval(() => { if (!aici()) { clearInterval(S.timer); return; } if (!document.hidden && !paused && S.perioada !== 'interval') incarca(); }, 30000);
  };
})();
