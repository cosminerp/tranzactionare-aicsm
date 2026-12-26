/* [ASTRA 02 §9] Pagina „Astra” (#vizual/astra): patru secțiuni — Decizii, Birouri și lecții, Rezultate, Sistem.
   Temă luminoasă, accente roșii Electric. Vorbește numai cu aplicația locală (/api/monitor/astra*): nicio cerere plătită la
   deschidere, reîmprospătare sau filtrare. Cheia nu se afișează niciodată. Filtrele și secțiunea aleasă rămân la întoarcere. */
(function () {
  const PASTRAT = (() => { try { return JSON.parse(sessionStorage.getItem('astraPagina') || '{}'); } catch { return {}; } })();
  const S = { d: null, timer: 0, mesaj: '', scriu: false, sect: PASTRAT.sect || 'decizii', caz: null, birou: null, varianta: null, fereastra: PASTRAT.fereastra || '24 h',
    f: Object.assign({ perioada: '72h', simbol: '', sens: '', dezacord: '', birou: '', motiv: '', maturitate: '', rezultat: '', pagina: 1 }, PASTRAT.f || {}),
    dec: null, cz: null, bir: null, rez: null, rezCaz: null, sis: null, actualizat: 0 };
  const aici = () => page === 'vizual' && tab === 'astra';
  const pastreaza = () => { try { sessionStorage.setItem('astraPagina', JSON.stringify({ sect: S.sect, f: S.f, fereastra: S.fereastra })); } catch { /* fără stocare: rămâne în memorie */ } };
  const nr = (x, z = 2) => x == null || x === '' ? '—' : (typeof x === 'number' ? x.toLocaleString('ro-RO', { maximumFractionDigits: z }) : esc(String(x)));
  const usd = x => typeof x === 'number' ? '<span class="' + (x > 0 ? 'astra-plus' : x < 0 ? 'astra-minus' : '') + '">' + nr(x) + '</span>' : nr(x);
  const NM = x => x === 'nemăsurat' ? '<span class="astra-nm">nemăsurat</span>' : nr(x);
  const culoare = s => ({ 'OPRIT': 'astra-gri', 'TEST SINTETIC': 'astra-gri', 'CONFIGURAT FĂRĂ APEL': 'astra-galben', 'API ACTIV ÎN SIMULARE': 'astra-verde', 'INDISPONIBIL': 'astra-rosu' }[s] || 'astra-gri');
  const SECT = [['decizii', 'Decizii'], ['birouri', 'Birouri și lecții'], ['rezultate', 'Rezultate'], ['sistem', 'Sistem']];

  function cadru() {
    if (document.getElementById('astraSus')) return;
    show('vizCorp', '<section class="astra astra-luminos"><div id="astraSus" class="astra-bara"></div><nav class="astra-sect" role="tablist">' +
      SECT.map(([k, n]) => '<button role="tab" data-astra-sect="' + k + '">' + n + '</button>').join('') + '</nav><div id="astraCorp"></div></section>');
  }
  function bara() {
    const d = S.d || {};
    show('astraSus', '<span class="astra-sim">SIMULARE</span><span class="astra-sursa">Sursa: aplicația locală (registrul Astra, M26, cotațiile capturate) · actualizat ' +
      (S.actualizat ? new Date(S.actualizat).toLocaleTimeString('ro-RO') : '—') + '</span><span class="astra-stare ' + culoare(d.stare) + '" title="' + esc(d.de_ce || '') + '">API: ' + esc(d.stare || '—') + '</span>');
    document.querySelectorAll('[data-astra-sect]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.astraSect === S.sect)));
  }

  // ---- Decizii ----------------------------------------------------------------------------------------------------------
  const sel = (k, opt) => '<label>' + opt[0] + '<select data-astra-f="' + k + '">' + opt.slice(1).map(([v, n]) => '<option value="' + v + '"' + (S.f[k] === v ? ' selected' : '') + '>' + n + '</option>').join('') + '</select></label>';
  function decizii() {
    if (S.caz) return detaliuCaz();
    const r = S.dec, f = S.f;
    const filtre = '<div class="astra-filtre">' + sel('perioada', ['Perioada', ['24h', '24 h'], ['72h', '72 h'], ['14z', '14 zile']]) +
      '<label>Simbol<input data-astra-f="simbol" value="' + esc(f.simbol) + '" placeholder="BTC" size="7"></label>' +
      sel('birou', ['Birou', ['', 'toate'], ['trend', 'trend'], ['revenire', 'revenire'], ['relatii', 'relații'], ['stiri', 'știri'], ['maestri', 'maeștri'], ['ml', 'ML'], ['kronos', 'Kronos'], ['istoric', 'istoric']]) +
      sel('sens', ['Sens', ['', 'toate'], ['LONG', 'LONG'], ['SHORT', 'SHORT'], ['refuză', 'refuz'], ['așteaptă', 'așteaptă']]) +
      sel('dezacord', ['Dezacord', ['', 'toate'], ['da', 'da'], ['nu', 'nu']]) +
      '<label>Motiv<input data-astra-f="motiv" value="' + esc(f.motiv) + '" size="9"></label>' +
      sel('maturitate', ['Maturitate', ['', 'toate'], ['închis', 'închis'], ['deschis', 'deschis'], ['fără poziție', 'fără poziție'], ['necunoscut', 'necunoscut']]) +
      sel('rezultat', ['Rezultat', ['', 'toate'], ['plus', 'pe plus'], ['minus', 'pe minus'], ['zero', 'zero']]) + '</div>';
    if (!r) return filtre + '<p class="muted">Se citesc deciziile…</p>';
    const rows = r.randuri.map(x => '<tr data-astra-caz="' + esc(x.id) + '" tabindex="0"><td>' + esc(x.ora) + '</td><td>' + esc(x.instrument.split('/')[0]) + '</td><td>' + esc(x.tai) +
      '</td><td>' + esc(x.astra) + '</td><td class="astra-motiv">' + esc(x.motiv || '—') + '</td><td>' + (x.dezacord ? '<b class="astra-rosu">dezacord</b>' : '—') + '</td><td>' + nr(x.pret_accesibil, 6) +
      '</td><td>' + usd(x.net_usd) + '</td><td>' + esc(x.maturitate) + '</td></tr>').join('');
    return filtre + '<table class="astra-tab astra-click"><thead><tr><th>Ora</th><th>Instrument</th><th>Pascal</th><th>Astra</th><th>Motivul principal</th><th>Diferența</th><th>Preț accesibil</th><th>Net USD</th><th>Stare</th></tr></thead><tbody>' +
      (rows || '<tr><td colspan="9" class="muted">Niciun caz pentru filtrele alese.</td></tr>') + '</tbody></table>' +
      '<div class="astra-pag"><button data-astra-pag="-1"' + (r.pagina <= 1 ? ' disabled' : '') + '>‹</button> pagina ' + r.pagina + ' din ' + r.pagini + ' · ' + r.total + ' cazuri <button data-astra-pag="1"' + (r.pagina >= r.pagini ? ' disabled' : '') + '>›</button></div>' +
      '<p class="muted">Net = rezultatul poziției aplicației la 1.000 USD, după cost (intrare la prima cotație după decizie + 1 s, ieșire după o oră). Clic pe un rând pentru cronologie și dovezi.</p>';
  }
  function detaliuCaz() {
    const c = S.cz;
    if (!c) return '<button data-astra-inapoi>← înapoi la listă</button><p class="muted">Se citește cazul…</p>';
    const a = c.astra;
    return '<button data-astra-inapoi>← înapoi la listă (filtrele rămân)</button><h3>' + esc(c.instrument) + ' · cohorta ' + esc(c.ora) + '</h3>' +
      '<div class="astra-doua"><div><h4>Cronologie</h4><ol class="astra-cron">' + c.cronologie.map(x => '<li><b>' + esc(x.ora || '') + '</b> ' + esc(x.ce) + '</li>').join('') + '</ol>' +
      '<h4>Astra</h4>' + (!a ? '<p class="muted">Neîntrebat (apelurile sunt oprite).</p>' : '<p><b>' + esc(a.actiune || '') + '</b> — ' + esc(a.argument || '') + '</p><p>Contraargument: ' + esc(a.contraargument || '—') +
        '</p><p>Condiția de invalidare: ' + esc(a.invalidare || '—') + (a.conditie ? ' · condiția de intrare: ' + esc(a.conditie) : '') + '</p>') +
      '<h4>Ce s-a executat virtual</h4>' + (c.pozitii.length ? c.pozitii.map(p => { const z = p.rezultat || {}, i = z.intrare || {}, o = z.iesire || {}, k = z.cost || {};
        return '<p><b>' + esc(p.cine) + ' ' + esc(p.sens) + '</b>: intrare ' + nr(i.pret, 6) + ' (spread ' + nr(i.spread_pb) + ' pb), ieșire ' + nr(o.pret, 6) + ' · brut ' + nr(k.brut_pb) + ' pb, cost adăugat ' + nr(k.cost_adaugat_pb) + ' pb, finanțare ' + nr(k.finantare_pb) + ' pb → <b>net ' + usd(z.net_usd) + ' USD</b> (' + esc(z.stare || '') + ')</p>'; }).join('') : '<p class="muted">Fără poziție.</p>') +
      '</div><div><h4>Dovezile din dosar (' + c.dovezi.length + ')</h4><table class="astra-tab"><thead><tr><th>Probă</th><th>Valoare</th><th>Sursa</th><th>Citată</th></tr></thead><tbody>' +
      c.dovezi.map(d => '<tr><td>' + esc(d.nume) + '</td><td>' + (d.valoare == null ? '<span class="astra-nm">lipsă</span>' : nr(d.valoare, 4)) + '</td><td>' + esc(d.sursa) + '</td><td>' + (d.citata_de_astra ? '✓' : '') + '</td></tr>').join('') +
      '</tbody></table></div></div>';
  }

  // ---- Birouri și lecții --------------------------------------------------------------------------------------------------
  function birouri() {
    const b = S.bir, cl = (S.d || {}).elevi;
    if (!b) return '<p class="muted">Se citesc birourile…</p>';
    const x = S.birou && b.birouri.find(y => y.birou === S.birou);
    const carduri = '<div class="astra-org">' + b.birouri.map(y => '<button class="astra-birou' + (S.birou === y.birou ? ' activ' : '') + '" data-astra-birou="' + y.birou + '"><b>' + esc(y.birou) + '</b><span>' +
      (Array.isArray(y.a_furnizat) ? y.a_furnizat.length + ' date furnizate' : 'date: nemăsurat') + ' · ' + y.lectii.length + ' lecții · ' + y.elevi.length + ' elevi</span></button>').join('') + '</div>';
    let det = '<p class="muted">Clic pe un birou: ce date a dat, ce a învățat, ce a transmis.</p>';
    if (x) det = '<div class="astra-detaliu"><h3>Biroul ' + esc(x.birou) + '</h3><p>A furnizat: ' + (Array.isArray(x.a_furnizat) ? x.a_furnizat.map(esc).join(', ') : NM(x.a_furnizat)) + '</p>' +
      '<p>Elevi: ' + (x.elevi.length ? x.elevi.map(e => esc(e.nume) + ' (loc ' + e.loc + ', ' + nr(e.net_usd) + ' USD)').join('; ') : '—') + '</p>' +
      (x.lectii.length ? x.lectii.map(l => '<div class="astra-lectie"><b>Lecția ' + esc(l.id) + '</b> → ' + esc(l.elev) + ' · ' + esc(l.sursa) + '<p>' + esc(l.ipoteza) + '</p>' +
        '<p>Exemplu: ' + l.exemplu.map(esc).join(', ') + ' · contraexemplu: ' + l.contraexemplu.map(esc).join(', ') + '</p><p>Ce s-a modificat: ' + esc(l.ce_s_a_modificat) + ' · cazuri noi de la lecție: ' + l.cazuri_noi_de_la_lectie + '</p>' +
        '<p>Stări: ' + l.stari.map(s => esc(s.ora) + ' ' + esc(s.stare)).join(' → ') + '</p></div>').join('') : '<p class="muted">Nicio lecție încă pentru acest birou.</p>') +
      (x.birou === 'stiri' ? cuSiFara(b.cu_si_fara_lectie) : '') + '</div>';
    const top = cl && (cl.elevi || []).length ? '<h3>Cei '+cl.elevi.length+' elevi (decid singuri, fără Astra)</h3><table class="astra-tab"><thead><tr><th>Loc</th><th>Elev</th><th>Poziții</th><th>Câștigătoare</th><th>Net mediu (pb)</th><th>Net USD</th></tr></thead><tbody>' +
      cl.elevi.map(e => '<tr><td>' + e.loc + '</td><td>' + esc(e.nume) + '</td><td>' + nr(e.pozitii) + '</td><td>' + nr(e.castigatoare) + '</td><td>' + nr(e.net_pb_mediu) + '</td><td>' + usd(e.net_usd_total) + '</td></tr>').join('') +
      '</tbody></table><p class="muted">Antrenați pe ' + nr(cl.cazuri) + ' cazuri mature (' + cl.ore + ' ore), testați pe orele de după tăietură; numerar = 0 USD.</p>' : '<p class="muted">Clasamentul elevilor apare după prima antrenare.</p>';
    return carduri + det + top + '<details><summary>Instrucțiunea profesorului</summary><p>' + esc(b.profesor) + '</p></details>';
  }
  function cuSiFara(c) {
    const i = c.istoric, p = c.prospectiv || {};
    return '<h4>Cu și fără lecție</h4>' + (i && i !== 'nemăsurat' ? '<p>Pe istoric: ' + i.decizii_diferite + ' decizii diferite — ' + i.din_care_ajuta + ' au ajutat, ' + i.din_care_dauneaza + ' au dăunat (' + usd(i.efect_usd) + ' USD). ' + esc(i.nota) + '</p>' : '<p>Pe istoric: <span class="astra-nm">nemăsurat</span></p>') +
      '<p>Prospectiv (pe zi): instruitul ' + usd(p.D_instruit_usd_pe_zi) + ' USD, geamănul fără lecție ' + usd(p.D_geaman_usd_pe_zi) + ' USD.</p>';
  }

  // ---- Rezultate ----------------------------------------------------------------------------------------------------------
  const NUMEV = { A: 'A · decizia aplicației', A2: 'A2 · aplicația, cu întârzierea Astrei', B: 'B · deciziile Astrei', C: 'C · aplicația, cu veto Astra', D: 'D · elevul instruit, fără profesor', D_geaman: 'D · geamănul fără lecție' };
  function rezultate() {
    const r = S.rez;
    if (!r) return '<p class="muted">Se citesc rezultatele…</p>';
    if (r.stare === 'nemăsurat') return '<p><span class="astra-nm">nemăsurat</span> — comparația apare după prima oră închisă la termen.</p>';
    if (S.varianta) return cazuriVarianta();
    const f = r.ferestre[S.fereastra] || {}, ca = r.cost_api || {};
    const met = v => { const m = f[v]; return m ? '<td>' + m.pozitii_inchise + '</td><td>' + nr(m.pe_plus_pct, 1) + '%</td><td>' + usd(m.net_total) + '</td><td>' + nr(m.mediana) + '</td><td>' + nr(m.scadere_maxima) + '</td><td>' + m.peste_1usd + ' / ' + m.sub_minus_1usd + '</td>' : '<td colspan="6" class="muted">necalculabil (fără răspuns Astra)</td>'; };
    return '<div class="astra-ferestre">' + Object.keys(r.ferestre).map(k => '<button data-astra-fer="' + esc(k) + '" aria-pressed="' + (k === S.fereastra) + '">' + esc(k) + '</button>').join('') +
      '<span class="muted"> ' + nr(f.oportunitati) + ' oportunități · ' + (f.de_la ? new Date(f.de_la * 1000).toLocaleString('ro-RO') : '—') + ' → ' + (f.pana_la ? new Date(f.pana_la * 1000).toLocaleString('ro-RO') : '—') + '</span></div>' +
      '<div class="astra-doua astra-costuri"><div class="astra-cutie"><small>Rezultatul tranzacțiilor (după costurile pieței), A</small><b>' + usd((f.A || {}).net_total) + ' USD</b></div><div class="astra-cutie"><small>Costul API (o singură dată pe apel)</small><b>' + nr(ca.total_usd, 4) + ' USD</b><span class="muted">' + ca.esecuri_tehnice + ' eșecuri tehnice · acoperire ' + nr((r.acoperire_astra || {}).rata_pct) + '%</span></div></div>' +
      '<table class="astra-tab astra-click"><thead><tr><th>Varianta</th><th>Închise</th><th>Pe plus</th><th>Net USD</th><th>Mediana</th><th>Scădere max.</th><th>≥ +1 / ≤ −1 USD</th><th>USD / zi</th><th>Verdict</th></tr></thead><tbody>' +
      Object.keys(NUMEV).map(v => '<tr data-astra-var="' + v + '"><td>' + NUMEV[v] + '</td>' + met(v) + '<td>' + usd((r.variante[v] || {}).net_usd_pe_zi) + '</td><td>' + esc(r.verdict[v] || '') + '</td></tr>').join('') +
      '<tr><td>Martor: numerar</td><td>0</td><td>—</td><td>0</td><td>—</td><td>0</td><td>—</td><td>0</td><td></td></tr><tr><td>Martor: aleator (200 de semințe)</td><td colspan="2" class="muted">medie pe oportunitate</td><td>' + usd((f.aleator || {}).medie_pe_oportunitate) + '</td><td colspan="5"></td></tr></tbody></table>' +
      '<p>Refuzurile aplicației: <a href="#" data-astra-var="refuzuri">' + r.refuzuri.refuzuri_masurate + ' măsurate</a> — pierderi evitate ' + usd(r.refuzuri.pierderi_evitate_usd) + ' USD, câștiguri ratate ' + usd(r.refuzuri.castiguri_ratate_usd) + ' USD (separat, neadunate la profit).</p>' +
      '<p class="muted">Clic pe o variantă pentru cazurile din spatele totalului. „Avantaj dovedit” cere cel puțin 10 zile, prag statistic corectat (Holm), rezultat pozitiv fără cele mai bune 2 zile și la cost +5 pb. Protocol ' + esc(r.protocol) + ' (amprenta ' + esc(r.amprenta_protocol) + ').</p>';
  }
  function cazuriVarianta() {
    const r = S.rezCaz, v = S.varianta;
    const cap = '<button data-astra-var-inapoi>← înapoi la rezultate</button><h3>' + esc(NUMEV[v] || (v === 'refuzuri' ? 'Refuzurile aplicației (rezultat ipotetic)' : v)) + '</h3>';
    if (!r) return cap + '<p class="muted">Se citesc cazurile…</p>';
    const col = v === 'refuzuri' ? 'refuz' : v;
    return cap + '<table class="astra-tab astra-click"><thead><tr><th>Ora</th><th>Piața</th><th>Net USD</th><th>Aleator (medie)</th></tr></thead><tbody>' +
      r.randuri.map(x => '<tr data-astra-caz="' + esc(x.id) + '"><td>' + esc(x.ora) + '</td><td>' + esc(x.piata.split('/')[0]) + '</td><td>' + usd(x[col]) + '</td><td>' + usd(x.aleator_mediu) + '</td></tr>').join('') +
      '</tbody></table><p class="muted">' + r.total + ' cazuri. Clic pe un caz pentru cronologie.</p>';
  }

  // ---- Sistem -------------------------------------------------------------------------------------------------------------
  function sistem() {
    const d = S.d || {}, s = S.sis || {}, a = d.aprobare || {}, t = a.tarif || {}, rs = s.resurse || {}, c = s.coada || {}, l = s.latenta_astra_ms || {}, b = s.buget || {}, p = s.ultima_prognoza_m26;
    const cheie = '<div class="panel"><h3>Cheia OpenAI</h3>' + (d.cheie === 'ok' ? '<p><b>Cheia e pusă și protejată pe această stație.</b> Nu se afișează și nu poate fi citită din pagină.</p><button id="astraSterge">Șterge cheia</button>' :
      '<p>Lipește aici cheia creată de tine pe platform.openai.com. Se păstrează criptat pe acest calculator, legată de utilizatorul tău Windows.</p><div class="astra-rand"><input id="astraCamp" type="password" autocomplete="off" spellcheck="false" placeholder="sk-…" aria-label="Cheia OpenAI"><button id="astraSalveaza">Salvează cheia</button></div>') +
      '<p class="muted" id="astraMesaj" role="status">' + esc(S.mesaj || ((d.cheie || '').startsWith('indisponibilă') ? d.cheie : '')) + '</p><p class="muted">Cheia pusă nu pornește nimic: apelurile rămân oprite și plafonul e 0 USD până aprobi tu datele trimise și suma pe zi.</p></div>';
    const apr = '<div class="panel"><h3>Înainte de primul apel plătit</h3><p>Model <b>' + esc(a.model || '') + '</b>, store=false. Tarif verificat la ' + esc(t.verificat_la || '') + ': ' + t.intrare_usd_1m + ' USD / 1 mil. tokeni la intrare, ' + t.iesire_usd_1m + ' USD la ieșire.</p>' +
      '<p>Un apel: ' + (a.cazuri || 0) + ' cazuri, ' + (a.probe || 0) + ' probe, ~' + nr(a.tokeni_intrare_estimati) + ' tokeni. Cost maxim <b>' + nr(a.cost_maxim_pe_apel_usd, 3) + ' USD/apel</b>, <b>' + nr(a.cost_maxim_pe_zi_usd, 3) + ' USD/zi</b>.</p></div>';
    const grid = [['Coada: cohorte fără rezultat', c.cohorte_fara_rezultat], ['Poziții deschise', c.pozitii_deschise], ['Ultima cohortă', (s.ultima_cohorta || {}).ora || s.ultima_cohorta],
      ['Ultima prognoză M26', p && p.minut ? p.minut + ' (de acum ' + nr(p.intarziere_s, 0) + ' s)' : p], ['Întârzierea instantaneului (mediană / max)', s.intarziere_instantaneu_s ? nr(s.intarziere_instantaneu_s.mediana, 1) + ' / ' + nr(s.intarziere_instantaneu_s.max, 1) + ' s' : 'nemăsurat'],
      ['Rezultate mature, ultimele 24 h', typeof s.rezultate_mature_pe_ora === 'object' ? Object.values(s.rezultate_mature_pe_ora).reduce((x, y) => x + y, 0) + ' în ' + Object.keys(s.rezultate_mature_pe_ora).length + ' ore' : s.rezultate_mature_pe_ora],
      ['Exemple antrenate pe secundă', (s.antrenare || {}).exemple_pe_secunda], ['Latența Astra p50 / p95 / p99 (ms)', l.n ? l.p50 + ' / ' + l.p95 + ' / ' + l.p99 : 'nemăsurat'],
      ['Apeluri azi', Object.entries(s.apeluri_azi || {}).map(([k, v]) => k + ': ' + v).join(', ') || '0'], ['Erori', (s.erori || []).length], ['Tokeni (intrare / ieșire)', s.tokeni ? s.tokeni.intrare + ' / ' + s.tokeni.iesire : 'nemăsurat'],
      ['Buget rămas azi', b.plafon_usd_pe_zi != null ? nr(b.ramas_usd, 4) + ' USD din ' + nr(b.plafon_usd_pe_zi, 2) : 'nemăsurat'], ['Cotații capturate, 24 h', s.cotatii_capturate_24h],
      ['CPU proces / PC', NM(rs.cpu_proces_pct) + (typeof rs.cpu_proces_pct === 'number' ? '%' : '') + ' / ' + NM(rs.cpu_pc_pct) + (typeof rs.cpu_pc_pct === 'number' ? '%' : '')],
      ['RAM proces / PC', NM(rs.ram_proces_mb) + (typeof rs.ram_proces_mb === 'number' ? ' MB' : '') + ' / ' + NM(rs.ram_pc_pct) + (typeof rs.ram_pc_pct === 'number' ? '% din ' + nr(rs.ram_pc_total_mb, 0) + ' MB' : '')],
      ['GPU / VRAM locale', NM(rs.gpu) + ' / ' + NM(rs.vram)]];
    const g = '<div class="panel"><h3>Sistem</h3><div class="astra-grila">' + grid.map(([k, v]) => '<div><small>' + esc(k) + '</small><b>' + (typeof v === 'string' && v.includes('<span') ? v : NM(v)) + '</b></div>').join('') + '</div><p class="muted">' + esc(rs.nota_gpu || '') + '</p></div>';
    const drum = '<div class="panel"><h3>Drumul informației</h3><div class="astra-drum">' + (d.legatura || []).map((x, i) => '<div class="astra-pas ' + (x.stare === 'urmează' ? 'astra-urmeaza' : 'astra-exista') + '"><span class="astra-nr">' + (i + 1) + '</span><b>' + esc(x.pas) + '</b><p>' + esc(x.ce) + '</p><span class="astra-chip">' + esc(x.stare) + '</span></div>').join('') + '</div></div>';
    return '<div class="astra-doua">' + cheie + apr + '</div>' + g + drum;
  }

  function deseneaza() {
    if (!aici()) return;
    cadru(); bara();
    if (S.scriu && S.sect === 'sistem') return;
    const f = { decizii, birouri, rezultate, sistem }[S.sect] || decizii;
    const act = document.activeElement, k = act && act.dataset && act.dataset.astraF, poz = k && act.selectionStart;
    show('astraCorp', f());
    if (k) { const el = document.querySelector('[data-astra-f="' + k + '"]'); if (el) { el.focus(); if (poz != null && el.setSelectionRange) el.setSelectionRange(poz, poz); } }   // tastarea nu pierde cursorul
  }
  const q = o => Object.entries(o).filter(([, v]) => v !== '' && v != null).map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&');
  async function citeste(cale) { try { return await get(cale, 15000); } catch { return null; } }
  async function incarca() {
    const d = await citeste('monitor/astra');
    if (!aici()) return;
    if (d) { S.d = d; S.actualizat = Date.now(); }
    else if (!S.d) { show('vizCorp', '<p class="panel muted" role="status">Pagina Astra nu poate fi citită acum (aplicația tocmai repornește). Se reîncearcă.</p>'); return; }
    if (S.sect === 'decizii') { if (S.caz) S.cz = await citeste('monitor/astra/caz?id=' + encodeURIComponent(S.caz)); else S.dec = await citeste('monitor/astra/decizii?' + q(Object.assign({}, S.f, { marime: 25 }))); }
    if (S.sect === 'birouri') S.bir = await citeste('monitor/astra/birouri');
    if (S.sect === 'rezultate') { S.rez = await citeste('monitor/astra/rezultate'); if (S.varianta) S.rezCaz = await citeste('monitor/astra/rezultate_cazuri?' + q({ varianta: S.varianta, marime: 50 })); }
    if (S.sect === 'sistem') S.sis = await citeste('monitor/astra/sistem');
    deseneaza();
  }
  async function trimite(metoda, corp) {
    try {
      const r = await fetch('/api/astra/cheie', { method: metoda, headers: { 'Content-Type': 'application/json', 'X-Panou': 'monitor' }, body: corp ? JSON.stringify(corp) : undefined });
      const j = await r.json().catch(() => ({}));
      S.mesaj = r.ok ? (metoda === 'POST' ? 'Cheia a fost salvată și protejată.' : 'Cheia a fost ștearsă.') : (j.eroare || 'Nu a mers (cod ' + r.status + ').');
    } catch { S.mesaj = 'Aplicația nu a răspuns. Cheia nu a fost salvată.'; }
    S.scriu = false; await incarca();
  }
  let tasta = 0;
  document.addEventListener('change', e => { if (!aici()) return; const k = e.target.dataset && e.target.dataset.astraF; if (k && e.target.tagName === 'SELECT') { S.f[k] = e.target.value; S.f.pagina = 1; S.dec = null; pastreaza(); deseneaza(); incarca(); } });
  document.addEventListener('input', e => { if (!aici()) return; const k = e.target.dataset && e.target.dataset.astraF; if (k && e.target.tagName === 'INPUT') { S.f[k] = e.target.value; S.f.pagina = 1; pastreaza(); clearTimeout(tasta); tasta = setTimeout(incarca, 400); } });
  document.addEventListener('click', e => {
    if (!aici()) return;
    const t = e.target.closest('[data-astra-sect],[data-astra-caz],[data-astra-inapoi],[data-astra-pag],[data-astra-birou],[data-astra-fer],[data-astra-var],[data-astra-var-inapoi],#astraSalveaza,#astraSterge');
    if (!t) return;
    if (t.dataset.astraSect) { S.sect = t.dataset.astraSect; S.caz = null; pastreaza(); deseneaza(); incarca(); }
    else if (t.dataset.astraCaz) { S.sect = 'decizii'; S.caz = t.dataset.astraCaz; S.cz = null; deseneaza(); incarca(); }
    else if (t.hasAttribute('data-astra-inapoi')) { S.caz = null; deseneaza(); incarca(); }
    else if (t.dataset.astraPag) { S.f.pagina = Math.max(1, (S.f.pagina || 1) + Number(t.dataset.astraPag)); pastreaza(); incarca(); }
    else if (t.dataset.astraBirou) { S.birou = S.birou === t.dataset.astraBirou ? null : t.dataset.astraBirou; deseneaza(); }
    else if (t.dataset.astraFer) { S.fereastra = t.dataset.astraFer; pastreaza(); deseneaza(); }
    else if (t.dataset.astraVar) { e.preventDefault(); S.varianta = t.dataset.astraVar; S.rezCaz = null; deseneaza(); incarca(); }
    else if (t.hasAttribute('data-astra-var-inapoi')) { S.varianta = null; deseneaza(); }
    else if (t.id === 'astraSalveaza') { const c = document.getElementById('astraCamp'); const v = c.value; c.value = ''; if (!v.trim()) { S.mesaj = 'Câmpul e gol.'; S.scriu = false; deseneaza(); return; } trimite('POST', { cheie: v }); }
    else if (t.id === 'astraSterge') trimite('DELETE');
  });
  document.addEventListener('keydown', e => { if (aici() && e.key === 'Enter' && e.target.dataset && e.target.dataset.astraCaz) e.target.click(); });
  document.addEventListener('focusin', e => { if (e.target.id === 'astraCamp') S.scriu = true; });
  document.addEventListener('focusout', e => { if (e.target.id === 'astraCamp' && !e.target.value) S.scriu = false; });
  window.vizAstra = function () {
    clearInterval(S.timer); S.mesaj = ''; deseneaza(); incarca();
    S.timer = setInterval(() => { if (!aici()) { clearInterval(S.timer); return; } if (!document.hidden && !paused && !S.scriu) incarca(); }, 30000);   // ascunsă: nicio actualizare
  };
})();
