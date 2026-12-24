/* Graficul unei piețe: figurile trasate cu procentul lor real de reușită și nivelurile calculate pentru ziua în curs. Numai citire; nu schimbă poziții. */
(() => {
  const G = { per: '', int: '1d', d: null, er: '', ales: 0, cere: 0 };
  const aici = () => page === 'vizual' && tab === 'grafic' && document.getElementById('vizCorp');
  const e = x => esc(String(x ?? '')), n = (v, z = 2) => typeof v === 'number' ? v.toLocaleString('ro-RO', { minimumFractionDigits: z, maximumFractionDigits: z }) : '—';
  const pret = v => typeof v !== 'number' ? '—' : v.toLocaleString('ro-RO', { maximumSignificantDigits: v >= 1000 ? 7 : 5 });
  const zi = (t, ora) => new Date(t).toLocaleString('ro-RO', ora ? { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' } : { day: '2-digit', month: '2-digit' });
  const proc = p => n(100 * p, 0) + '%';

  async function citeste() {
    if (!aici()) return; const c = ++G.cere;
    try {
      const r = await fetch('/api/decizii/grafic?interval=' + G.int + '&pereche=' + encodeURIComponent(G.per), { headers: { 'X-Panou': 'monitor' } }), d = await r.json();
      if (c !== G.cere) return; if (r.status === 404) throw Error('pagina e nouă și pornește după testele automate, în cel mult o oră și jumătate.'); if (!r.ok || d.eroare) throw Error(d.eroare || 'cod ' + r.status); G.d = d; G.per = d.pereche; G.er = '';
    } catch (x) { if (c !== G.cere) return; G.er = 'Graficul nu s-a putut citi: ' + x.message; }
    deseneaza();
  }
  function svg(d) {
    const el = document.getElementById('vizCorp'), W = Math.max(320, Math.min(1500, el.clientWidth || 900)), H = W < 650 ? 340 : 460, D = 66, J = 22, B = d.bare, F = d.figuri[G.ales], N = d.niveluri && d.niveluri.ok ? d.niveluri.interval80_1z.ramane_intre : null;
    const t0 = B[0][0], pas = B.length > 1 ? B[1][0] - B[0][0] : 1, T = B[B.length - 1][0] + pas * (N ? 4 : 1);
    let jos = Math.min(...B.map(b => b[3])), sus = Math.max(...B.map(b => b[2])); if (N) { jos = Math.min(jos, N[0]); sus = Math.max(sus, N[1]); } const m = (sus - jos) * .05 || sus * .01; jos -= m; sus += m;
    const X = t => (t - t0 + pas / 2) / (T - t0) * (W - D), Y = p => 6 + (sus - p) / (sus - jos) * (H - J - 6), w = Math.max(1.5, (W - D) * pas / (T - t0) * .65);
    let h = '';
    for (let i = 0; i <= 4; i++) { const p = jos + m + (sus - jos - 2 * m) * i / 4; h += '<line x1="0" x2="' + (W - D) + '" y1="' + Y(p) + '" y2="' + Y(p) + '" class="gf-grila"/><text x="' + (W - D + 5) + '" y="' + (Y(p) + 4) + '">' + pret(p) + '</text>'; }
    for (let i = 0; i < 4; i++) { const b = B[Math.floor(i * B.length / 4)]; h += '<text x="' + (X(b[0]) + 2) + '" y="' + (H - 5) + '">' + zi(b[0]) + '</text>'; }
    if (N) { const x = X(B[B.length - 1][0]) + w; h += '<rect x="' + x + '" width="' + (W - D - x) + '" y="' + Y(N[1]) + '" height="' + (Y(N[0]) - Y(N[1])) + '" class="gf-zona"/>'; }
    for (const b of B) { const c = b[4] >= b[1] ? 'gf-sus' : 'gf-jos', x = X(b[0]); h += '<g class="' + c + '"><line x1="' + x + '" x2="' + x + '" y1="' + Y(b[2]) + '" y2="' + Y(b[3]) + '"/><rect x="' + (x - w / 2) + '" width="' + w + '" y="' + Y(Math.max(b[1], b[4])) + '" height="' + Math.max(1, Math.abs(Y(b[1]) - Y(b[4]))) + '"/></g>'; }
    d.figuri.forEach((f, i) => { const b = B.find(b => b[0] === f.ts_confirmare); if (b) { const L = f.sens === 'LONG', x = X(b[0]), y = L ? Y(b[3]) + 9 : Y(b[2]) - 9; h += '<path data-gf="' + i + '" class="gf-semn ' + (L ? 'gf-sus' : 'gf-jos') + (i === G.ales ? ' ales' : '') + '" d="M' + (x - 6) + ' ' + (y + (L ? 6 : -6)) + 'L' + (x + 6) + ' ' + (y + (L ? 6 : -6)) + 'L' + x + ' ' + (y + (L ? -5 : 5)) + 'Z"><title>' + e(f.nume) + '</title></path>'; } });
    if (F) {
      h += '<g clip-path="url(#gfT)">';
      const P = F.puncte, linie = q => '<polyline class="gf-linie" points="' + q.map(p => X(p[0]) + ',' + Y(p[1])).join(' ') + '"/>';
      if (/^triunghi/.test(F.tip) && P.length >= 4) h += linie(P.slice(0, 2)) + linie(P.slice(2, 4)); else if (/^coada/.test(F.tip)) h += '<circle class="gf-linie" r="11" cx="' + X(P[0][0]) + '" cy="' + Y(P[0][1]) + '"/>';
      else if (/suport|rezistenta/.test(F.tip)) h += '<line class="gf-linie" x1="' + Math.max(0, X(P[0][0])) + '" x2="' + X(F.ts_confirmare) + '" y1="' + Y(F.nivel) + '" y2="' + Y(F.nivel) + '"/>' + P.slice(0, -1).map(p => '<circle class="gf-punct" r="3.5" cx="' + X(p[0]) + '" cy="' + Y(p[1]) + '"/>').join('');
      else h += linie(P);
      h += '</g>';
    }
    return '<svg class="gf-svg" viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H + '" role="img" aria-label="Graficul ' + e(d.moneda) + '">' + '<defs><clipPath id="gfT"><rect width="' + (W - D) + '" height="' + (H - J) + '"/></clipPath></defs>' + h + '</svg>';
  }
  function niveluri(d) {
    const v = d.niveluri; if (d.interval !== '1d') return '<p class="muted">Nivelurile se calculează pe graficul zilnic.</p>';
    if (!v || !v.ok) return '<p class="muted">Niveluri indisponibile: ' + e(v && v.motiv || 'fără date') + '.</p>';
    const I = v.interval80_1z, r = (s, k, x) => '<div><span>' + s + ' ' + e(k.slice(1)) + '</span><b>' + pret(x.nivel) + '</b><span>' + proc(x.p) + '</span></div>', L = (o, s) => Object.entries(o).filter(([k]) => /%$/.test(k) && !/20%/.test(k)).map(([k, x]) => r(s, k, x)).join('');
    return '<h3>Ce nivel poate fi atins azi</h3><p>Calculat de la ultima închidere zilnică: <b>' + pret(v.pret_referinta) + '</b>. Valabil până la ' + zi(v.zi_ultima_bara + 2 * 864e5, 1) + '.</p><div class="gf-niv"><div><small>ATINGE ÎN SUS</small>' + L(v.prob_sus['1z'], '+') + '</div><div><small>ATINGE ÎN JOS</small>' + L(v.prob_jos['1z'], '−') + '</div></div>' +
      '<p>Rămâne toată ziua între <b>' + pret(I.ramane_intre[0]) + '</b> și <b>' + pret(I.ramane_intre[1]) + '</b> în circa 3–4 zile din 5 (zona colorată din dreapta graficului).</p><p class="muted">Probabilitățile au trecut testul pe 2020–2026. Spun cât de departe poate merge prețul, nu încotro: pentru direcție nu am găsit un avantaj dovedit. Nu este un semnal de cumpărare.</p>';
  }
  function deseneaza() {
    if (!aici()) return; const d = G.d;
    if (!d) return show('vizCorp', '<p class="' + (G.er ? 'down' : 'muted') + '" role="status">' + e(G.er || 'Se citește graficul…') + '</p>');
    G.ales = Math.min(G.ales, Math.max(0, d.figuri.length - 1));
    show('vizCorp', '<section class="gf"><div class="gf-bara"><select id="gfPiata" aria-label="Piața">' + d.piete.map(p => '<option value="' + e(p.pereche) + '"' + (p.pereche === G.per ? ' selected' : '') + '>' + e(p.moneda) + '/USD</option>').join('') + '</select><button data-gf-int="1d" aria-pressed="' + (G.int === '1d') + '">Zilnic</button><button data-gf-int="1h" aria-pressed="' + (G.int === '1h') + '">Orar</button><span class="muted">citit la ' + zi(d.as_of * 1000, 1) + '</span></div>' +
      (G.er ? '<p class="down" role="status">' + e(G.er) + '</p>' : '') + svg(d) + '<div class="gf-doua"><article class="card31"><h3>Figuri găsite</h3>' + (d.figuri.length ? '<div class="gf-lista">' + d.figuri.map((f, i) => '<button data-gf="' + i + '" aria-pressed="' + (i === G.ales) + '"><b>' + e(f.nume) + '</b><span class="' + (f.sens === 'LONG' ? 'up' : 'down') + '">' + e(f.sens) + '</span><span>' + zi(f.ts_confirmare, d.interval === '1h') + '</span><span>' + (typeof f.procent === 'number' ? 'a mers în ' + n(f.procent, 0) + '%; la întâmplare ' + n(f.procent_martor, 0) + '%' : 'fără istoric') + '</span></button>').join('') + '</div>' : '<p>Nicio figură în perioada afișată.</p>') +
      '<p class="muted">Procentele sunt pe trecut, după ' + e(d.tine) + ' de la figură. Niciuna nu a trecut testul după costuri, de aceea sunt informative: AI-ul nu deschide poziții după ele.' + (d.istoric_scurt ? ' Istoricul acestei piețe e scurt, unele figuri pot lipsi.' : '') + '</p></article><article class="card31">' + niveluri(d) + '</article></div></section>');
  }
  document.addEventListener('click', x => { const t = x.target.closest && x.target.closest('[data-gf],[data-gf-int]'); if (!t || !aici()) return; if (t.dataset.gfInt) { G.int = t.dataset.gfInt; G.ales = 0; G.d = null; deseneaza(); citeste(); } else { G.ales = +t.dataset.gf; deseneaza(); } });
  document.addEventListener('change', x => { if (x.target.id === 'gfPiata' && aici()) { G.per = x.target.value; G.ales = 0; G.d = null; deseneaza(); citeste(); } });
  let latime = 0; window.addEventListener('resize', () => { const w = aici() && document.getElementById('vizCorp').clientWidth; if (w && w !== latime) { latime = w; if (G.d) deseneaza(); } });
  setInterval(() => { if (aici() && !paused && !document.hidden && document.activeElement?.id !== 'gfPiata') citeste(); }, 300000);
  window.vizGrafic = () => { deseneaza(); if (!G.d || Date.now() / 1000 - G.d.as_of > 300) citeste(); };
})();
