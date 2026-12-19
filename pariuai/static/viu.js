// [M40] „Rețeaua vie”: cum circulă informația, în timp real — surse → rețele neuronale → voci → decizie → poziții.
// Tot ce se vede vine din /api/monitor/viu (valori măsurate). Mărimea unei sfere, grosimea unui șuvoi și culoarea punctelor
// care circulă au fiecare un înțeles, scris în legendă. Fără date: se spune ce lipsește.
(() => {
  const TAU = Math.PI * 2;
  const C = {alb: '#e9f1ff', rosu: '#ff4d3d', verde: '#35e08a', albastru: '#58a6ff', mov: '#b388ff', fundal: '#060a14'};
  const V = {d: null, raf: 0, nodes: [], edges: [], parts: [], fire: null, w: 0, h: 0, dpr: 1, t0: 0, hover: null, timer: 0, sprite: {}, cv: null, semn: ''};
  const usd = (x, z = 2) => x == null ? '—' : (x > 0 ? '+' : x < 0 ? '−' : '') + num(Math.abs(x), z) + ' $';
  const scurt = s => String(s || '').split('/')[0];
  const rnd = (a => () => (a = (a * 1664525 + 1013904223) >>> 0) / 4294967296)(20261219);

  // ————— sfera de puncte (nor Fibonacci), rotită —————
  function nor(n) {
    const p = [];
    for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), a = i * 2.399963; p.push([Math.cos(a) * r, y, Math.sin(a) * r]); }
    return p;
  }
  function sprite(culoare, r) {
    const k = culoare + r; if (V.sprite[k]) return V.sprite[k];
    const c = document.createElement('canvas'); c.width = c.height = r * 2; const g = c.getContext('2d');
    const gr = g.createRadialGradient(r, r, 0, r, r, r);
    gr.addColorStop(0, culoare); gr.addColorStop(.25, culoare); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(0, 0, r * 2, r * 2);
    return V.sprite[k] = c;
  }

  // ————— scena, din date —————
  function scena(d) {
    const W = V.w, H = V.h, nodes = [], edges = [];
    const nod = (id, x, y, r, n, o) => { const q = Object.assign({id, x: x * W, y: y * H, r, pts: nor(n), rot: rnd() * TAU, vit: (.08 + rnd() * .1) * (rnd() < .5 ? -1 : 1)}, o); nodes.push(q); return q; };
    const retele = (d.retele || []).filter(r => !r.eroare), voci = (d.voci || {}).lista || [], tot = (d.pozitii || {}).total || {};
    const R = Math.min(W, H);
    // sursele: cele cinci familii de intrări + știrile; mărimea = cât contează familia (media pe rețele)
    const fam = d.familii || [];
    const imp = id => retele.length ? retele.reduce((s, r) => s + ((r.familii || {})[id] || 0), 0) / retele.length : 0;
    const surse = fam.map((f, i) => nod('f_' + f.id, .075, .12 + i * .15, R * (.03 + .075 * Math.sqrt(imp(f.id))), 110 + Math.round(420 * imp(f.id)),
      {tip: 'sursa', nume: f.nume, culoare: C.alb, info: retele.length ? num(100 * imp(f.id), 0) + '% din greutatea intrărilor' : 'rețelele nu pot fi citite acum', fam: f.id}));
    const stiri = nod('f_stiri', .075, .12 + fam.length * .15, R * .034, 90, {tip: 'sursa', nume: 'Știri', culoare: C.alb, info: 'alimentează vocea „Știri”'});
    // rețelele neuronale: un punct luminos pentru fiecare neuron
    const yr = retele.length > 1 ? [.27, .73] : [.5];
    const nr = retele.map((r, i) => nod('r_' + r.id, .30, yr[i] ?? .5, R * (.095 + .0009 * Math.min(256, r.neuroni)), 760,
      {tip: 'retea', nume: 'Rețeaua „' + r.id + '” · prezice ' + (r.orizont || ''), culoare: C.albastru, neuroni: r.neuroni, inel: true, link: 'vizual/retea',
       info: num(r.neuroni) + ' neuroni · ' + num(r.incercari) + ' încercări · ultima ' + (r.acceptata ? 'păstrată' : 'respinsă') + (r.ic_validare != null ? ' · legătura cu realitatea ' + num(r.ic_validare, 3) : '')}));
    // vocile
    const nv = voci.length, vv = voci.map((v, i) => {
      const inclin = v.piete ? (v.sus - v.jos) / v.piete : 0;
      return nod('v_' + v.id, .54, nv > 1 ? .08 + i * (.84 / (nv - 1)) : .5, R * (.026 + .032 * Math.min(1, v.putere * 2)), 130,
        {tip: 'voce', nume: v.nume, culoare: inclin > .15 ? C.verde : inclin < -.15 ? C.rosu : C.alb, inclin, link: 'modele/voci',
         info: num(v.piete) + ' piețe · ' + num(v.sus) + ' în sus, ' + num(v.jos) + ' în jos · tăria medie ' + num(v.putere, 2)});
    });
    const ans = (d.voci || {}).ansamblu;
    const dec = nod('decizie', .74, .5, R * .125, 820, {tip: 'decizie', nume: 'Decizia (ansamblul vocilor)', culoare: C.mov, inel: true, link: 'panou/decizii',
      info: ans ? num(ans.piete) + ' piețe cântărite · ' + num(ans.sus) + ' în sus, ' + num(ans.jos) + ' în jos' : 'ansamblul nu a scris încă nicio prognoză'});
    const lg = nod('long', .925, .27, R * (.04 + .06 * Math.sqrt((tot.long || 0) / Math.max(1, tot.pozitii || 1))), 60 + 4 * (tot.long || 0),
      {tip: 'pozitii', nume: 'Poziții LONG', culoare: C.verde, inel: true, link: 'portofoliu', info: num(tot.long || 0) + ' deschise', glow: C.verde});
    const sh = nod('short', .925, .73, R * (.04 + .06 * Math.sqrt((tot.short || 0) / Math.max(1, tot.pozitii || 1))), 60 + 4 * (tot.short || 0),
      {tip: 'pozitii', nume: 'Poziții SHORT', culoare: C.rosu, inel: true, link: 'portofoliu', info: num(tot.short || 0) + ' deschise', glow: C.rosu});
    // șuvoaiele: grosimea = cât de multă informație trece pe acolo
    const leg = (a, b, w, culoare, rata) => { if (a && b && w > 0) edges.push({a, b, w, culoare, rata: rata ?? w}); };
    retele.forEach((r, i) => surse.forEach(s => leg(s, nr[i], (r.familii || {})[s.fam] || 0, C.alb)));
    const vr = vv.find(v => v.id === 'v_retea'), vs = vv.find(v => v.id === 'v_stiri');
    nr.forEach(n => leg(n, vr || dec, .5, C.albastru));
    leg(stiri, vs || dec, .25, C.alb);
    const pret = surse.find(s => s.fam === 'pret'), piata = surse.find(s => s.fam === 'piata');
    vv.forEach(v => { if (v !== vr && v !== vs) { leg(pret, v, .12, C.alb, .08); if (v.id === 'v_relatii' || v.id === 'v_trend') leg(piata, v, .08, C.alb, .05); } });
    voci.forEach((v, i) => leg(vv[i], dec, .15 + .5 * Math.min(1, v.putere * 2), vv[i].culoare));
    const np = Math.max(1, tot.pozitii || 0);
    leg(dec, lg, (tot.long || 0) / np, C.verde); leg(dec, sh, (tot.short || 0) / np, C.rosu);
    // firele fine ale fiecărui șuvoi (desenate o singură dată) și drumurile pe care merg punctele
    edges.forEach(e => {
      const k = Math.max(4, Math.round(78 * Math.sqrt(e.w)));
      e.fire = [];
      for (let i = 0; i < k; i++) {
        const u = rnd() * TAU, v = rnd() * TAU, ra = e.a.r * (.25 + .75 * rnd()), rb = e.b.r * (.25 + .75 * rnd());
        const x0 = e.a.x + Math.cos(u) * ra, y0 = e.a.y + Math.sin(u) * ra * .9, x3 = e.b.x + Math.cos(v) * rb, y3 = e.b.y + Math.sin(v) * rb * .9;
        const dx = x3 - x0, curba = (rnd() - .5) * H * .22;
        e.fire.push([x0, y0, x0 + dx * (.3 + rnd() * .15), y0 + curba, x0 + dx * (.6 + rnd() * .15), y3 - curba * .6, x3, y3]);
      }
    });
    V.nodes = nodes; V.edges = edges; V.parts = []; V.fire = null;
    // rețeaua pornește deja „în mers”: punctele sunt răspândite pe drum, nu pleacă toate de la început
    edges.forEach(e => { const n = Math.round((5 + 45 * e.rata) * 3.2); for (let i = 0; i < n && V.parts.length < 1400; i++) V.parts.push({e, f: e.fire[(rnd() * e.fire.length) | 0], t: rnd(), v: .16 + rnd() * .22, mare: rnd() < .24}); });
  }
  const bez = (f, t) => { const u = 1 - t, a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t; return [a * f[0] + b * f[2] + c * f[4] + d * f[6], a * f[1] + b * f[3] + c * f[5] + d * f[7]]; };

  function stratFire() {
    const c = document.createElement('canvas'); c.width = V.w * V.dpr; c.height = V.h * V.dpr; const g = c.getContext('2d'); g.scale(V.dpr, V.dpr);
    g.lineWidth = .6;
    V.edges.forEach(e => {
      g.strokeStyle = e.culoare === C.alb ? 'rgba(233,241,255,.17)' : e.culoare === C.rosu ? 'rgba(255,77,61,.22)' : e.culoare === C.verde ? 'rgba(53,224,138,.2)' : e.culoare === C.albastru ? 'rgba(88,166,255,.2)' : 'rgba(179,136,255,.2)';
      e.fire.forEach(f => { g.beginPath(); g.moveTo(f[0], f[1]); g.bezierCurveTo(f[2], f[3], f[4], f[5], f[6], f[7]); g.stroke(); });
      // puncte mărunte presărate pe fire, ca în norii de date
      g.fillStyle = 'rgba(233,241,255,.35)';
      e.fire.forEach(f => { for (let i = 0; i < 5; i++) { const p = bez(f, rnd()); g.fillRect(p[0], p[1], 1, 1); } });
    });
    V.fire = c;
  }

  function cadru(ts) {
    V.raf = 0;
    const cv = V.cv; if (!cv || !cv.isConnected || page !== 'vizual' || tab !== 'viu') return;
    const g = cv.getContext('2d'), t = (ts - V.t0) / 1000, dt = Math.min(.05, t - (V.tp ?? t)); V.tp = t;
    g.setTransform(V.dpr, 0, 0, V.dpr, 0, 0);
    g.fillStyle = C.fundal; g.fillRect(0, 0, V.w, V.h);
    // grila de puncte din fundal
    g.fillStyle = 'rgba(120,150,200,.10)';
    for (let x = 14; x < V.w; x += 22) for (let y = V.h * .80; y < V.h; y += 22) g.fillRect(x, y, 1.2, 1.2);
    // luminile moi
    V.nodes.forEach(n => { if (n.glow || n.tip === 'retea') { const s = sprite(n.glow || C.albastru, 64); g.globalAlpha = n.tip === 'retea' ? .16 : .26; g.drawImage(s, n.x - n.r * 2.4, n.y - n.r * 2.4, n.r * 4.8, n.r * 4.8); g.globalAlpha = 1; } });
    if (!V.fire) stratFire();
    g.drawImage(V.fire, 0, 0, V.w, V.h);
    // punctele care circulă: fiecare șuvoi trimite după cât de multă informație duce
    const miscare = !matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (miscare) V.edges.forEach(e => { e.acc = (e.acc || 0) + dt * (5 + 45 * e.rata); while (e.acc >= 1 && V.parts.length < 1400) { e.acc -= 1; V.parts.push({e, f: e.fire[(rnd() * e.fire.length) | 0], t: 0, v: .16 + rnd() * .22, mare: rnd() < .24}); } });
    g.globalCompositeOperation = 'lighter';
    for (let i = V.parts.length - 1; i >= 0; i--) {
      const p = V.parts[i]; p.t += dt * p.v;
      if (p.t >= 1) { V.parts.splice(i, 1); p.e.b.puls = 1; continue; }
      const [x, y] = bez(p.f, p.t), col = p.e.culoare;
      const stins = Math.min(1, p.t * 8, (1 - p.t) * 8);
      if (p.mare) { const s = sprite(col === C.alb ? '#ffffff' : col, 12), m = col === C.alb ? 9 : 15; g.globalAlpha = (col === C.alb ? .7 : .95) * stins; g.drawImage(s, x - m / 2, y - m / 2, m, m); }
      else { g.globalAlpha = (col === C.alb ? .8 : .9) * stins; g.fillStyle = col; g.fillRect(x - 1, y - 1, 2, 2); }
    }
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    // sferele
    V.nodes.forEach(n => {
      n.rot += dt * n.vit; n.puls = Math.max(0, (n.puls || 0) - dt * 2.2);
      const cs = Math.cos(n.rot), sn = Math.sin(n.rot), inclin = .42, ci = Math.cos(inclin), si = Math.sin(inclin), r = n.r * (1 + .05 * n.puls);
      const neuroni = n.tip === 'retea' ? n.neuroni : 0, pas = neuroni ? Math.max(1, Math.floor(n.pts.length / neuroni)) : 0;
      for (let i = 0; i < n.pts.length; i++) {
        const p = n.pts[i], x = p[0] * cs + p[2] * sn, z0 = -p[0] * sn + p[2] * cs, y = p[1] * ci - z0 * si, z = p[1] * si + z0 * ci;
        const a = .25 + .65 * (z + 1) / 2, e = neuroni && i % pas === 0 && i / pas < neuroni;
        if (e) { g.globalAlpha = .55 + .45 * (z + 1) / 2; g.fillStyle = C.albastru; g.fillRect(n.x + x * r - 1.5, n.y + y * r - 1.5, 3, 3); }
        else { g.globalAlpha = a * (n.culoare === C.alb || n.tip === 'retea' || n.tip === 'decizie' ? .8 : 1); g.fillStyle = n.tip === 'retea' || n.tip === 'decizie' ? C.alb : n.culoare; g.fillRect(n.x + x * r - .85, n.y + y * r - .85, 1.7, 1.7); }
      }
      g.globalAlpha = 1;
      if (n.inel) {   // inelul punctat care se rotește în jurul sferei
        g.save(); g.translate(n.x, n.y); g.rotate(-.3); g.scale(1, .42); g.strokeStyle = n.tip === 'pozitii' ? n.culoare : C.rosu; g.globalAlpha = .85; g.lineWidth = 2.2; g.lineCap = 'round';
        g.setLineDash([2, 10]); g.lineDashOffset = -t * 18 * Math.sign(n.vit); g.beginPath(); g.arc(0, 0, n.r * 1.28, 0, TAU); g.stroke(); g.restore();
        if (n.tip === 'retea' || n.tip === 'decizie') { g.save(); g.translate(n.x, n.y); g.rotate(.9); g.scale(1, .3); g.strokeStyle = C.rosu; g.globalAlpha = .55; g.lineWidth = 2; g.lineCap = 'round';
          g.setLineDash([2, 13]); g.lineDashOffset = t * 14; g.beginPath(); g.arc(0, 0, n.r * 1.42, 0, TAU); g.stroke(); g.restore(); }
      }
      // eticheta
      const sus = n.tip === 'voce' || n.tip === 'sursa';
      g.font = (sus ? '500 11px' : '600 12.5px') + ' system-ui,Segoe UI,sans-serif'; g.textAlign = 'center'; g.fillStyle = V.hover === n ? '#ffffff' : 'rgba(214,226,246,.86)';
      g.fillText(n.tip === 'retea' ? 'Rețeaua „' + n.id.slice(2) + '” · ' + num(n.neuroni) + ' neuroni' : n.tip === 'decizie' ? 'Decizia' : n.nume, n.x, n.y + n.r * (n.inel ? 1.05 : 1) + 15);
      if (n.tip === 'pozitii') { g.font = '700 17px system-ui,Segoe UI,sans-serif'; g.fillStyle = n.culoare; g.fillText(n.info.split(' ')[0], n.x, n.y + 6); }
    });
    // detaliul sub cursor
    if (V.hover) {
      const n = V.hover, l1 = n.nume, l2 = n.info || ''; g.font = '600 12.5px system-ui,Segoe UI,sans-serif'; const w1 = g.measureText(l1).width; g.font = '12px system-ui,Segoe UI,sans-serif';
      const w = Math.max(w1, g.measureText(l2).width) + 22, x = Math.max(8, Math.min(V.w - w - 8, n.x - w / 2)), y = Math.max(8, n.y - n.r - 58);
      g.fillStyle = 'rgba(10,16,30,.94)'; g.strokeStyle = 'rgba(120,150,200,.5)'; g.lineWidth = 1; g.beginPath(); g.roundRect(x, y, w, 46, 7); g.fill(); g.stroke();
      g.textAlign = 'left'; g.fillStyle = '#fff'; g.font = '600 12.5px system-ui,Segoe UI,sans-serif'; g.fillText(l1, x + 11, y + 19); g.fillStyle = 'rgba(200,214,238,.9)'; g.font = '12px system-ui,Segoe UI,sans-serif'; g.fillText(l2, x + 11, y + 36);
    }
    if (miscare || !V.desenat) V.raf = requestAnimationFrame(cadru);
    V.desenat = true;
  }

  function masoara() {
    const cv = V.cv; if (!cv) return false;
    const w = Math.round(cv.clientWidth), h = Math.round(cv.clientHeight), dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!w || !h) return false;
    if (w === V.w && h === V.h && dpr === V.dpr) return false;
    V.w = w; V.h = h; V.dpr = dpr; cv.width = w * dpr; cv.height = h * dpr; return true;
  }

  // ————— graficele pozițiilor: intrare, stop, țintă, rezultat în USD —————
  function grafic(p) {
    const b = p.bare || [], W = 420, H = 190, L = 6, Rr = 62, T = 8, B = 18;
    if (b.length < 5) return '<div class="viu-gol">Fără lumânări pentru această piață în ultimele ore.</div>';
    const niv = [p.intrare, p.stop, p.tinta, p.pret].filter(x => x != null);
    let lo = Math.min(...b.map(x => x[3]), ...niv), hi = Math.max(...b.map(x => x[2]), ...niv); const m = (hi - lo) * .06 || hi * .001; lo -= m; hi += m;
    const X = i => L + (i + .5) * (W - L - Rr) / b.length, Y = v => T + (hi - v) * (H - T - B) / (hi - lo), cw = Math.max(1, (W - L - Rr) / b.length * .62);
    const zec = p.intrare >= 1000 ? 1 : p.intrare >= 10 ? 2 : p.intrare >= 1 ? 4 : 6;
    let s = '';
    const zona = (a, c, cul) => { if (a == null || c == null) return; s += '<rect x="' + L + '" y="' + Math.min(Y(a), Y(c)).toFixed(1) + '" width="' + (W - L - Rr) + '" height="' + Math.abs(Y(a) - Y(c)).toFixed(1) + '" fill="' + cul + '"/>'; };
    zona(p.intrare, p.stop, 'rgba(255,77,61,.16)'); zona(p.intrare, p.tinta, 'rgba(53,224,138,.16)');
    const i0 = p.de_la ? b.findIndex(x => x[0] >= p.de_la) : -1;
    if (i0 > 0) s += '<line x1="' + X(i0).toFixed(1) + '" x2="' + X(i0).toFixed(1) + '" y1="' + T + '" y2="' + (H - B) + '" stroke="rgba(200,214,238,.35)" stroke-dasharray="2 4"/><text x="' + (X(i0) + 4).toFixed(1) + '" y="' + (H - 5) + '" class="viu-ax">intrarea</text>';
    b.forEach((x, i) => { const sus = x[4] >= x[1], cul = sus ? '#35e08a' : '#ff5a4d';
      s += '<line x1="' + X(i).toFixed(1) + '" x2="' + X(i).toFixed(1) + '" y1="' + Y(x[2]).toFixed(1) + '" y2="' + Y(x[3]).toFixed(1) + '" stroke="' + cul + '" stroke-width="1"/>' +
        '<rect x="' + (X(i) - cw / 2).toFixed(1) + '" y="' + Math.min(Y(x[1]), Y(x[4])).toFixed(1) + '" width="' + cw.toFixed(1) + '" height="' + Math.max(1, Math.abs(Y(x[1]) - Y(x[4]))).toFixed(1) + '" fill="' + cul + '"/>'; });
    const linie = (v, cul, text, plin) => { if (v == null) return; const y = Y(v).toFixed(1);
      s += '<line x1="' + L + '" x2="' + (W - Rr) + '" y1="' + y + '" y2="' + y + '" stroke="' + cul + '" stroke-width="1.2"' + (plin ? '' : ' stroke-dasharray="5 4"') + '/>' +
        '<rect x="' + (W - Rr + 2) + '" y="' + (y - 8) + '" width="' + (Rr - 4) + '" height="16" rx="3" fill="' + cul + '"/><text x="' + (W - Rr / 2) + '" y="' + (+y + 4) + '" text-anchor="middle" class="viu-pret">' + esc(num(v, zec)) + '</text>' +
        '<text x="' + (L + 4) + '" y="' + (y - 4) + '" class="viu-ax" fill="' + cul + '">' + text + '</text>'; };
    linie(p.tinta, '#35e08a', 'țintă', true); linie(p.stop, '#ff4d3d', 'stop', true); linie(p.intrare, '#c8d6ee', 'intrare', false); linie(p.pret, '#58a6ff', 'acum', false);
    return '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Graficul poziției ' + esc(scurt(p.simbol)) + '">' + s + '</svg>';
  }
  function carduri(d) {
    const des = (d.pozitii || {}).desenate || [], tot = (d.pozitii || {}).total || {};
    if (!des.length) return '<p class="viu-gol">Nicio poziție deschisă acum în registrul de simulare.</p>';
    const risc = p => p.stop != null ? Math.abs(p.intrare - p.stop) / p.intrare * p.usd : null;
    return '<div class="viu-carduri">' + des.map(p => {
      const r = risc(p), cl = p.pnl_usd > 0 ? 'plus' : p.pnl_usd < 0 ? 'minus' : '';
      return '<article class="viu-card"><header><b>' + esc(scurt(p.simbol)) + '</b><span class="viu-sens ' + (p.sens > 0 ? 'l' : 's') + '">' + (p.sens > 0 ? 'LONG' : 'SHORT') + '</span>' +
        '<span class="viu-mic">' + num(p.usd, 0) + ' $ · ' + num(p.levier || 1) + '×</span><strong class="viu-pnl ' + cl + '">' + usd(p.pnl_usd) + '</strong></header>' + grafic(p) +
        '<footer><span>mișcare ' + (p.pnl_pct == null ? '—' : (p.pnl_pct > 0 ? '+' : '') + num(p.pnl_pct, 2) + '%') + '</span><span>risc la stop ' + (r == null ? '—' : num(r, 2) + ' $') + '</span><span>din ' + (p.de_la ? when(p.de_la) : '—') + ' · bare de ' + esc(p.bara || '—') + '</span></footer></article>';
    }).join('') + '</div><p class="viu-nota">Cele mai mari ' + num(des.length) + ' poziții din ' + num(tot.pozitii) + ' deschise' + (tot.fara_pret ? ' · ' + num(tot.fara_pret) + ' fără preț recent (nu intră în total)' : '') + '. Simulare: rezultatul e înainte de comisionul de ieșire.</p>';
  }

  function cap(d) {
    const tot = (d.pozitii || {}).total || {}, re = (d.retele || []).filter(r => !r.eroare), voci = (d.voci || {}).lista || [];
    const k = (t, v, cl) => '<div class="viu-k"><small>' + t + '</small><b class="' + (cl || '') + '">' + v + '</b></div>';
    return '<div class="viu-cap">' + k('Neuroni', re.length ? re.map(r => num(r.neuroni)).join(' + ') : '—') + k('Încercări de creștere', re.length ? num(re.reduce((s, r) => s + r.incercari, 0)) : '—') +
      k('Voci active', num(voci.length)) + k('Poziții LONG / SHORT', '<span class="plus">' + num(tot.long || 0) + '</span> / <span class="minus">' + num(tot.short || 0) + '</span>') +
      k('Expunere', num(tot.expunere_usd || 0, 0) + ' $') + k('Rezultat deschis', usd(tot.pnl_usd), tot.pnl_usd > 0 ? 'plus' : tot.pnl_usd < 0 ? 'minus' : '') +
      k('Ultima prognoză', (d.voci || {}).ts ? when((d.voci || {}).ts) : '—') + '</div>';
  }

  async function incarca() {
    let d; try { d = await get('monitor/viu', 12000); } catch { d = null; }
    if (page !== 'vizual' || tab !== 'viu') return;
    if (!d) { if (!V.d) show('vizCorp', '<p class="panel muted" role="status">Rețeaua vie nu poate fi citită acum. Se reîncearcă.</p>'); return; }
    V.d = d;
    if (!document.getElementById('viuCanvas')) {
      show('vizCorp', '<section class="viu"><div id="viuCap"></div><div class="viu-scena"><canvas id="viuCanvas" aria-label="Circulația informației prin rețea"></canvas>' +
        '<div class="viu-legenda"><span><i style="background:#e9f1ff"></i>informație</span><span><i style="background:#58a6ff"></i>neuron</span><span><i style="background:#35e08a"></i>în sus / LONG</span><span><i style="background:#ff4d3d"></i>în jos / SHORT</span><span>mărimea sferei și grosimea șuvoiului = cât contează</span></div>' +
        '<div id="viuLipsa" class="viu-lipsa"></div></div><h2 class="viu-titlu">Pozițiile, văzute pe grafic</h2><div id="viuCarduri"></div></section>');
      V.cv = document.getElementById('viuCanvas'); V.w = V.h = 0; V.t0 = performance.now(); V.tp = undefined; V.semn = '';
      V.cv.addEventListener('pointermove', e => { const r = V.cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
        V.hover = V.nodes.find(n => Math.hypot(n.x - x, n.y - y) < n.r * 1.25) || null; V.cv.style.cursor = V.hover && V.hover.link ? 'pointer' : 'default'; if (!V.raf) V.raf = requestAnimationFrame(cadru); });
      V.cv.addEventListener('pointerleave', () => { V.hover = null; });
      V.cv.addEventListener('click', () => { if (V.hover && V.hover.link) location.hash = V.hover.link; });
    }
    show('viuCap', cap(d)); show('viuCarduri', carduri(d));
    show('viuLipsa', (d.lipsuri || []).length ? 'Lipsesc acum: ' + d.lipsuri.map(esc).join(' · ') : (d.retele || []).filter(r => r.eroare).map(r => 'Rețeaua „' + esc(r.id) + '”: ' + esc(r.eroare)).join(' · '));
    // scena se reface numai când se schimbă ceva care se vede (altfel animația curge neîntrerupt)
    const t = (d.pozitii || {}).total || {}, semn = JSON.stringify([(d.retele || []).map(r => [r.id, r.neuroni, r.familii, r.eroare]), ((d.voci || {}).lista || []).map(v => [v.id, v.sus, v.jos, v.putere]), t.long, t.short]);
    const redim = masoara();
    if (redim || semn !== V.semn) { V.semn = semn; scena(d); V.desenat = false; }
    if (!V.raf) V.raf = requestAnimationFrame(cadru);
  }

  window.vizViu = function () {
    clearInterval(V.timer);
    incarca();
    V.timer = setInterval(() => { if (page !== 'vizual' || tab !== 'viu') { clearInterval(V.timer); return; } if (!document.hidden && !paused) incarca(); }, 20000);
  };
  addEventListener('resize', () => { if (page === 'vizual' && tab === 'viu' && V.d && masoara()) { scena(V.d); V.desenat = false; if (!V.raf) V.raf = requestAnimationFrame(cadru); } });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && page === 'vizual' && tab === 'viu' && !V.raf) { V.tp = undefined; V.raf = requestAnimationFrame(cadru); } });
})();
