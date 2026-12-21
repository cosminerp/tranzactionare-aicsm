/* [ASTRA 02] Pagina „Astra”: starea legăturii cu GPT-6.3 Astra, câmpul mascat pentru cheie, drumul informației.
   Nicio cerere plătită nu pleacă de aici: pagina vorbește numai cu aplicația locală. Cheia nu se afișează niciodată. */
(function () {
  const S = { d: null, timer: 0, mesaj: '', scriu: false };
  const aici = () => page === 'vizual' && tab === 'astra';
  const culoare = s => ({ 'OPRIT': 'astra-gri', 'TEST SINTETIC': 'astra-gri', 'CONFIGURAT FĂRĂ APEL': 'astra-galben', 'API ACTIV ÎN SIMULARE': 'astra-verde', 'INDISPONIBIL': 'astra-rosu' }[s] || 'astra-gri');

  function deseneaza() {
    const d = S.d;
    if (!document.getElementById('astraSus')) show('vizCorp', '<section class="astra"><div id="astraSus"></div><div class="astra-doua"><div id="astraCheie" class="panel"></div><div id="astraDate" class="panel"></div></div><div class="astra-doua"><div id="astraOra" class="panel"></div><div id="astraAprobare" class="panel"></div></div><div id="astraComparatie" class="panel"></div><div id="astraElevi" class="panel"></div><div id="astraDrum" class="panel"></div></section>');
    show('astraSus', '<div class="astra-cap"><span class="astra-sim">SIMULARE</span><div><b>Astra — legătura cu GPT-6.3 Astra (OpenAI)</b>' +
      '<div class="muted">Model: ' + esc(d.model) + ' · sursa datelor: aplicația locală · actualizat ' + new Date(d.acum * 1000).toLocaleTimeString('ro-RO') + ' · apeluri azi: ' + d.apeluri_azi + ' · cost azi: ' + Number(d.cost_azi_usd).toLocaleString('ro-RO', { minimumFractionDigits: 2 }) + ' USD</div></div>' +
      '<span class="astra-stare ' + culoare(d.stare) + '">' + esc(d.stare) + '</span></div><p class="astra-deceu">' + esc(d.de_ce) + '</p>');
    if (!S.scriu) show('astraCheie', '<h3>Cheia OpenAI</h3>' +
      (d.cheie === 'ok' ? '<p><b>Cheia e pusă și protejată pe această stație.</b> Nu se afișează și nu poate fi citită din pagină.</p><button id="astraSterge">Șterge cheia</button>' :
        '<p>Lipește aici cheia creată de tine pe platform.openai.com. Se păstrează criptat pe acest calculator, legată de utilizatorul tău Windows.</p>' +
        '<div class="astra-rand"><input id="astraCamp" type="password" autocomplete="off" spellcheck="false" placeholder="sk-…" aria-label="Cheia OpenAI"><button id="astraSalveaza">Salvează cheia</button></div>') +
      '<p class="muted" id="astraMesaj" role="status">' + esc(S.mesaj || (d.cheie.startsWith('indisponibilă') ? d.cheie : '')) + '</p>' +
      '<p class="muted">Cheia pusă nu pornește nimic: apelurile rămân oprite și plafonul e 0 USD până aprobi tu datele trimise și suma pe zi.</p>');
    show('astraDate', '<h3>Ce pleacă spre Astra și ce nu</h3><div class="astra-doua"><div><b>Pleacă</b><ul>' + d.ce_pleaca.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul></div><div><b>Nu pleacă niciodată</b><ul>' + d.ce_nu_pleaca.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul></div></div>' +
      '<p class="muted">Stări posibile: ' + d.stari_posibile.map(esc).join(' · ') + '</p>');
    const r = d.real || {}, u = r.ultimul, cer = u && u.cerere;
    const nume = { LONG_SIM: 'LONG', SHORT_SIM: 'SHORT', ASTEAPTA: 'așteaptă', REFUZA: 'refuză', INDISPONIBIL: 'indisponibil' };
    show('astraOra', '<h3>Ultima oră trecută prin biroul Astra</h3>' + (!u ? '<p class="muted">' + (d.fir_pornit ? 'Firul e pornit; primul instantaneu se scrie la următoarea oră exactă.' : 'Firul biroului nu e pornit pe această stație.') + '</p>' :
      '<p>Cohorta de la <b>' + esc(u.ora) + '</b>: ' + u.univers + ' piețe, ' + u.eligibile + ' eligibile, ' + u.excluse + ' excluse (cu motiv), ' + u.cazuri.length + ' alese pentru Astra, ' + u.neselectate + ' neselectate. Instantanee până acum: ' + r.instantanee + '.</p>' +
      '<table class="astra-tab"><thead><tr><th>Caz</th><th>Piața</th><th>Aplicația (înghețat înainte)</th><th>Astra</th></tr></thead><tbody>' +
      u.cazuri.map(c => '<tr><td>' + esc(c.case_id) + '</td><td>' + esc(c.piata.split('/')[0]) + '</td><td>' + esc(nume[c.locala] || c.locala) + '</td><td>' + esc(nume[c.astra] || c.astra) + '</td></tr>').join('') + '</tbody></table>' +
      (function () { const rz = r.rezultate || {}, f = (k, n) => { const x = rz[k]; return !x ? n + ': încă nimic la termen' : n + ': ' + x.pozitii + ' poziții (' + x.realizate + ' închise la termen, ' + x.deschise + ' deschise' + (x.necunoscute ? ', ' + x.necunoscute + ' fără cotații' : '') + ')' + (x.realizate ? ', net mediu ' + x.net_pb_mediu.toLocaleString('ro-RO') + ' pb, total ' + x.net_usd_total.toLocaleString('ro-RO', { maximumFractionDigits: 2 }) + ' USD la 1.000 USD pe poziție' : ''); };
        return '<p>' + esc(f('local', 'Aplicația')) + '<br>' + esc(f('astra', 'Astra')) + '<br><span class="muted">Cotații capturate pentru aceste cazuri: ' + (r.cotatii_capturate || 0).toLocaleString('ro-RO') + '. Intrarea: prima cotație după decizie + 1 s; ieșirea la o oră de la cohortă; cost 16 pb + spread.</span></p>'; })() +
      '<p class="muted">Astra: ' + (cer ? esc(cer.stare === 'fara_apel' ? 'neîntrebat — ' + (cer.cod || '') : cer.stare + (cer.cod ? ' (' + cer.cod + ')' : '')) : '—') + '</p>'));
    const a = d.aprobare || {}, t = a.tarif || {}, usd = x => Number(x).toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 3 });
    show('astraAprobare', '<h3>Înainte de primul apel plătit</h3><p>Model <b>' + esc(a.model || '') + '</b>, fără păstrare la OpenAI (store=false). Tarif verificat la ' + esc(t.verificat_la || '') + ': ' + t.intrare_usd_1m + ' USD / 1 mil. tokeni la intrare, ' + t.iesire_usd_1m + ' USD la ieșire.</p>' +
      '<p>Un apel trimite ' + (a.cazuri || 0) + ' cazuri și ' + (a.probe || 0) + ' probe (~' + (a.tokeni_intrare_estimati || 0).toLocaleString('ro-RO') + ' tokeni). Cost maxim: <b>' + usd(a.cost_maxim_pe_apel_usd || 0) + ' USD pe apel</b>, <b>' + usd(a.cost_maxim_pe_zi_usd || 0) + ' USD pe zi</b> la un apel pe oră.</p>' +
      '<p class="muted">Pleacă: ' + (a.campuri_trimise || []).map(esc).join('; ') + '. Până nu aprobi tu datele și plafonul în USD, plafonul e 0 și nu pleacă nimic.</p>');
    const cp = d.comparatie, nrr = x => x == null ? '—' : Number(x).toLocaleString('ro-RO', { maximumFractionDigits: 2 });
    const NUMEV = { A: 'A · decizia aplicației', A2: 'A2 · aplicația, cu întârzierea Astrei', B: 'B · deciziile Astrei', C: 'C · aplicația, cu veto Astra', D: 'D · elevul instruit (fără profesor)', D_geaman: 'D · geamănul fără lecție' };
    show('astraComparatie', '<h3>Merită Astra costul? (aceleași oportunități, reguli înghețate dinainte)</h3>' + (!cp ? '<p class="muted">Comparația apare după prima oră închisă la termen.</p>' :
      '<p>' + cp.zile_acoperite + ' zile acoperite, ' + (cp.ferestre['14 zile'] || {}).oportunitati + ' oportunități; Astra a răspuns la ' + nrr((cp.acoperire_astra || {}).rata_pct) + '% din ele. Cost API: ' + nrr((cp.cost_api || {}).total_usd) + ' USD (o singură dată pe apel).</p>' +
      '<table class="astra-tab"><thead><tr><th>Varianta</th><th>Zile</th><th>USD net / zi</th><th>USD / oportunitate</th><th>Verdict</th></tr></thead><tbody>' +
      Object.keys(NUMEV).map(v => { const x = cp.variante[v] || {}; return '<tr><td>' + NUMEV[v] + '</td><td>' + (x.zile || 0) + '</td><td>' + nrr(x.net_usd_pe_zi) + '</td><td>' + nrr(x.net_usd_pe_oportunitate) + '</td><td>' + esc(cp.verdict[v] || '') + '</td></tr>'; }).join('') +
      '<tr><td>Martor: numerar</td><td></td><td>0</td><td>0</td><td></td></tr><tr><td>Martor: aleator (200 de semințe)</td><td></td><td></td><td>' + nrr(((cp.ferestre['14 zile'] || {}).aleator || {}).medie_pe_oportunitate) + '</td><td></td></tr></tbody></table>' +
      '<p class="muted">Refuzuri măsurate: ' + cp.refuzuri.refuzuri_masurate + ' — pierderi evitate ' + nrr(cp.refuzuri.pierderi_evitate_usd) + ' USD, câștiguri ratate ' + nrr(cp.refuzuri.castiguri_ratate_usd) + ' USD (separat, neadunate la profit). „Avantaj dovedit” cere cel puțin 10 zile, prag statistic corectat, rezultat pozitiv fără cele mai bune 2 zile și la cost +5 pb.</p>'));
    const cl = d.elevi, nr = x => x == null ? '—' : Number(x).toLocaleString('ro-RO', { maximumFractionDigits: 2 });
    show('astraElevi', '<h3>Cei 10 elevi locali (decid singuri, fără Astra)</h3>' + (!cl || !(cl.elevi || []).length ? '<p class="muted">Clasamentul apare după prima antrenare (o dată la 6 ore, pe rezultatele mature ale aplicației).</p>' :
      '<p>Antrenați pe ' + nr(cl.cazuri) + ' cazuri mature (' + cl.ore + ' ore), testați pe orele de după tăietură. Scor: USD net după cost, la 1.000 USD pe poziție. Referință: numerar = 0 USD.</p>' +
      '<table class="astra-tab"><thead><tr><th>Loc</th><th>Elev</th><th>Poziții</th><th>Câștigătoare</th><th>Net mediu (pb)</th><th>Net (USD)</th></tr></thead><tbody>' +
      cl.elevi.map(x => '<tr><td>' + x.loc + '</td><td>' + esc(x.nume) + '</td><td>' + nr(x.pozitii) + '</td><td>' + nr(x.castigatoare) + '</td><td>' + nr(x.net_pb_mediu) + '</td><td>' + nr(x.net_usd_total) + '</td></tr>').join('') + '</tbody></table>' +
      (cl.martor_vs_instruit ? '<p class="muted">Lecția Știri (surse independente în loc de numărul brut): martorul și instruitul au decis diferit în ' + cl.martor_vs_instruit.decizii_diferite + ' cazuri — ' + cl.martor_vs_instruit.din_care_ajuta + ' au ajutat, ' + cl.martor_vs_instruit.din_care_dauneaza + ' au dăunat (' + nr(cl.martor_vs_instruit.efect_usd) + ' USD). ' + esc(cl.martor_vs_instruit.nota) + '</p>' : '')));
    show('astraDrum', '<h3>Drumul informației — de la date la un elev care se descurcă fără Astra</h3><div class="astra-drum">' +
      d.legatura.map((x, i) => '<div class="astra-pas ' + (x.stare === 'urmează' ? 'astra-urmeaza' : 'astra-exista') + '"><span class="astra-nr">' + (i + 1) + '</span><b>' + esc(x.pas) + '</b><p>' + esc(x.ce) + '</p><span class="astra-chip">' + esc(x.stare) + '</span></div>').join('<span class="astra-sageata" aria-hidden="true">→</span>') +
      '</div><p class="muted">„Urmează” = încă neconstruit. Pașii se aprind pe măsură ce sunt instalați; nimic de aici nu trimite ordine și nu intră în decizia aplicației.</p>');
  }
  async function incarca() {
    let d; try { d = await get('monitor/astra', 12000); } catch { d = null; }
    if (!aici()) return;
    if (!d) { if (!S.d) show('vizCorp', '<p class="panel muted" role="status">Pagina Astra nu poate fi citită acum (aplicația tocmai repornește sau versiunea nouă nu e încă instalată). Se reîncearcă.</p>'); return; }
    S.d = d; deseneaza();
  }
  async function trimite(metoda, corp) {
    try {
      const r = await fetch('/api/astra/cheie', { method: metoda, headers: { 'Content-Type': 'application/json', 'X-Panou': 'monitor' }, body: corp ? JSON.stringify(corp) : undefined });
      const j = await r.json().catch(() => ({}));
      S.mesaj = r.ok ? (metoda === 'POST' ? 'Cheia a fost salvată și protejată.' : 'Cheia a fost ștearsă.') : (j.eroare || 'Nu a mers (cod ' + r.status + ').');
    } catch { S.mesaj = 'Aplicația nu a răspuns. Cheia nu a fost salvată.'; }
    S.scriu = false; await incarca();
  }
  document.addEventListener('click', e => {
    if (!aici()) return;
    if (e.target.id === 'astraSalveaza') { const c = document.getElementById('astraCamp'); const v = c.value; c.value = ''; if (!v.trim()) { S.mesaj = 'Câmpul e gol.'; deseneaza(); return; } trimite('POST', { cheie: v }); }
    if (e.target.id === 'astraSterge') trimite('DELETE');
  });
  document.addEventListener('focusin', e => { if (e.target.id === 'astraCamp') S.scriu = true; });
  document.addEventListener('focusout', e => { if (e.target.id === 'astraCamp' && !e.target.value) S.scriu = false; });
  window.vizAstra = function () {
    clearInterval(S.timer); S.mesaj = ''; incarca();
    S.timer = setInterval(() => { if (!aici()) { clearInterval(S.timer); return; } if (!document.hidden && !paused && !S.scriu) incarca(); }, 30000);
  };
})();
