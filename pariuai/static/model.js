/* Modelul antrenat (varianta A), în probă cu bani virtuali: cartonașul de pe „Ansamblu” și pagina #vizual/model. Numai citire: /api/decizii/model. */
(function () {
  let D = null, er = '', lucru = 0;
  const nr = (x, z = 2) => typeof x === 'number' && isFinite(x) ? x.toLocaleString('ro-RO', { maximumFractionDigits: z }) : '—';
  const sm = (v, z) => typeof v !== 'number' ? '—' : '<span class="' + (v > 0 ? 'plus' : v < 0 ? 'minus' : '') + '">' + (v > 0 ? '+' : '') + nr(v, z) + '</span>';
  const ora = s => s ? new Date(s * 1000).toLocaleString('ro-RO', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—';
  const zi = z => new Date(z * 864e5).toLocaleDateString('ro-RO', { day: '2-digit', month: '2-digit', timeZone: 'UTC' });
  const inchise = C => nr(C.n, 0) + ' închise' + (C.n ? ', ' + nr(100 * C.plus / C.n, 0) + '% pe plus' : '');
  const PROBA = '<p class="m34-proba"><b>În probă, nedovedit pe Kraken.</b> Bani virtuali, niciun ordin.</p>';

  function corp(x) {
    const as = x.as_of || 0; let h = '';
    if (er || (as && Date.now() / 1000 - as > (x.alege_acum ? 3000 : 1200))) h += '<p class="minus">' + esc(er || 'Ultima evaluare e din ' + ora(as) + '. Nu arată starea de acum.') + '</p>';
    if (!as) return h + '<p><b>Modelul este ' + esc(x.stare || 'oprit') + '.</b></p>';
    if (!x.scris_la) return h + (x.alege_acum ? '<p><b>Modelul calculează acum prima alegere.</b> Citește istoricul fiecărei piețe; durează cam 10 minute.</p>' : '<p><b>Prima alegere: ' + ora(x.urmatoarea) + '.</b> Până atunci nu există nicio poziție. Modelul alege o dată pe zi și ține fiecare poziție 7 zile.</p>');
    const m = x.model, r = x.martor, P = m.pozitii || [], dif = m.capital - r.capital;
    h += '<div class="t33-cifre"><div><b>' + nr(m.deschise, 0) + '</b>poziții deschise</div><div><b>' + nr(m.capital) + '</b>USD virtuali, din ' + nr(x.capital_initial, 0) + '</div><div><b>' + sm(m.deschise_net_usd) + '</b>USD net acum</div><div><b>' + nr(m.inchise.n, 0) + '</b>închise' + (m.inchise.n ? ', ' + nr(100 * m.inchise.plus / m.inchise.n, 0) + '% pe plus' : '') + '</div></div>';
    h += '<p>Model <b>' + nr(m.capital) + '</b> USD, martor <b>' + nr(r.capital) + '</b> USD. ' + (Math.abs(dif) < .005 ? 'Sunt la egalitate.' : 'Modelul este ' + (dif > 0 ? 'înainte' : 'în urmă') + ' cu ' + nr(Math.abs(dif)) + ' USD.') + ' <span class="muted">Martorul alege simplu: LONG pe monedele liniștite, SHORT pe cele agitate.</span></p>';
    h += '<div class="t33-lista">' + P.map(p => '<div><b>' + esc(p.moneda) + '</b><span class="muted">' + esc(p.sens) + ' ' + nr(p.valoare_usd, 0) + ' USD' + (p.fara_pret ? ', fără preț acum' : '') + '</span>' + sm(p.net_usd) + '</div>').join('') + '</div>';
    if (P.length && P.length < m.deschise) h += '<p class="muted">O monedă aleasă în mai multe zile apare o singură dată pe sens.</p>';
    return h + '<p class="muted">' + (x.alege_acum ? 'Modelul calculează acum alegerea de azi. ' : '') + 'Ultima alegere: ' + ora(x.scris_la) + ', evaluat la ' + ora(as) + '. Următoarea alegere: ' + ora(x.urmatoarea) + '.</p>';
  }
  function pagina(x) {
    let h = '<section class="card31 trend33 m34"><small>PORTOFOLIU VIRTUAL · MODEL ANTRENAT</small><h2>Model antrenat pe tot istoricul</h2>' + PROBA + corp(x) + '</section>';
    if (x.scris_la) {
      const e = x.evaluare || {}, v = (e.la_52 || e.la_26 || {}).verdict, rand = (n, c) => '<div><b>' + n + '</b><span>' + nr(c.capital) + ' USD</span><span>' + sm(c.deschise_net_usd) + ' USD net acum</span><span>' + inchise(c.inchise) + '</span><span>finanțare ' + sm(c.finantare_usd) + ' USD' + (c.ore_lipsa_pct ? ' (rata lipsește la ' + nr(c.ore_lipsa_pct, 1) + '% din ore)' : '') + '</span></div>';
      h += '<section class="card31 trend33 m34"><h3>Model față de martor</h3><div class="m34-rand">' + rand('Model', x.model) + rand('Martor', x.martor) + '</div><p>' + (v ? 'Verdictul fixat dinainte: <b>' + esc(v) + '</b>.' : 'Săptămâni încheiate: ' + nr(e.saptamani, 0) + '. Primul verdict vine la 26 de săptămâni, al doilea la 52.') + '</p></section>';
      h += '<section class="card31 trend33 m34"><h3>Ultimele zile</h3><div class="m34-zile">' + (x.zile || []).map(z => '<div><b>' + zi(z.zi) + '</b><span>' + esc(z.stare) + '</span><span class="muted">' + (z.eligibile ? nr(z.eligibile, 0) + ' piețe potrivite' : '') + (z.motiv ? (z.eligibile ? '; ' : '') + esc(z.motiv) : '') + '</span></div>').join('') + '</div></section>';
    }
    return h + '<section class="card31 trend33 m34"><h3>Cum lucrează</h3><p>Modelul a învățat din toate monedele tranzacționate pe Binance din 2017 până în decembrie 2026. În fiecare zi calculează care piețe au șanse să meargă mai bine decât celelalte în următoarele 7 zile. Pune LONG pe primele 20% și SHORT pe ultimele 20%, cu câte o șeptime din capital pe zi.</p><p>Fiecare poziție plătește costurile: diferența dintre prețul de cumpărare și cel de vânzare, comision, alunecare și finanțarea Kraken înregistrată în fiecare oră. Pe istoric, pe piețele Kraken, câștigul a fost pozitiv, dar nu destul de sigur. De aceea rulează întâi în probă, neschimbat, lângă martor.</p></section>';
  }
  function deseneaza() {
    const el = document.getElementById('model34'), x = D;
    if (el && page === 'monitor') {
      const h = '<div class="linie31"><div><small>PORTOFOLIU VIRTUAL · MODEL ANTRENAT</small><h2>Model antrenat</h2></div><a class="right" href="#vizual/model">Vezi detaliile →</a></div>' + PROBA + (x ? corp(x) : '<p class="muted">' + esc(er || 'Se citește…') + '</p>');
      if (el.innerHTML !== h) el.innerHTML = h;
    }
    if (page === 'vizual' && tab === 'model') show('vizCorp', x ? pagina(x) : '<section class="card31 trend33 m34">' + PROBA + '<p class="muted">' + esc(er || 'Se citește…') + '</p></section>');
  }
  async function citeste() {
    if (lucru || document.hidden || paused || !(page === 'monitor' || (page === 'vizual' && tab === 'model'))) return;
    lucru = 1;
    try { const d = await get('decizii/model', 45000); if (!d || typeof d !== 'object' || d.eroare) throw Error((d && d.eroare) || 'răspuns gol'); D = d; er = ''; }
    catch (e) { er = /404/.test(e.message) ? 'Motorul pornit este dintr-o versiune fără această pagină.' : 'Sursa nu răspunde (' + e.message + ').'; }
    lucru = 0; deseneaza();
  }
  window.vizModel = () => { deseneaza(); citeste(); };
  window.addEventListener('hashchange', () => setTimeout(() => { if (page === 'monitor') { deseneaza(); citeste(); } }, 0)); document.addEventListener('visibilitychange', citeste); setInterval(citeste, 60000); setTimeout(citeste, 400);
})();
