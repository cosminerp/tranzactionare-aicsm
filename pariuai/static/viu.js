// [M40] „Rețeaua vie”: cum circulă informația, în timp real — piețe → intrări → neuroni → voci → decizie → poziții.
// Nimic decorativ: FIECARE punct este un lucru real din /api/monitor/viu și spune ce este când pui cursorul pe el.
//   · un punct din sfera „Piețele” / dintr-o voce / din „Decizia” = o piață, colorată după semnalul de acolo (verde în sus, roșu în jos)
//   · un punct dintr-o sferă de intrări = o intrare a rețelei, mare cât contează
//   · un punct dintr-o rețea = un neuron, mare cât greutatea lui spre ieșire; gri = neuron fără efect
//   · un punct din LONG / SHORT = o poziție deschisă, mare cât valoarea ei, luminoasă dacă e pe plus
//   · un punct care circulă = o legătură anume (intrare→neuron, cu greutatea ei) sau un semnal anume (voce→piață→decizie→poziție)
(() => {
  const TAU = Math.PI * 2;
  const num = (v, d = 0) => Number.isFinite(v) ? v.toLocaleString('ro-RO', {maximumFractionDigits: d, minimumFractionDigits: d}) : '—';   // aceeași formă ca în monitor.js, care e închis într-o funcție
  // [Contul AI] pagina care refolosește desenul poate da, în window.VIU_STIL, culorile ei, scrisul cel mai mic (px) și dacă se scriu etichetele; fără el, desenul e cel de mai jos
  const ST = window.VIU_STIL || {};
  const C = Object.assign({alb: '#e9f1ff', rosu: '#ff4d3d', verde: '#35e08a', albastru: '#58a6ff', roz: '#ff6fa3', gri: '#5b6a84', mov: '#b388ff', fundal: '#060a14', inel: '#ff4d3d'}, ST.culori);
  const rgba = (hex, a) => 'rgba(' + [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)).join(',') + ',' + a + ')';
  const scris = (gros, px) => gros + Math.max(px, ST.text || 0) + 'px system-ui,Segoe UI,sans-serif';
  const V = {d: null, raf: 0, nodes: [], fluxuri: [], parts: [], fire: null, w: 0, h: 0, dpr: 1, t0: 0, hover: null, hoverPt: null, timer: 0, sprite: {}, cv: null, semn: '', mx: -1, my: -1};
  const usd = (x, z = 2) => x == null ? '—' : (x > 0 ? '+' : x < 0 ? '−' : '') + num(Math.abs(x), z) + ' $';
  const scurt = s => String(s || '').split('/')[0];
  const rnd = (a => () => (a = (a * 1664525 + 1013904223) >>> 0) / 4294967296)(20261219);
  const semnCul = s => s == null ? C.gri : s > 0 ? C.verde : s < 0 ? C.rosu : C.alb;
  const spune = s => s == null ? 'fără semnal' : s > 0 ? 'în sus, tăria ' + num(Math.abs(s), 2) : s < 0 ? 'în jos, tăria ' + num(Math.abs(s), 2) : 'neutru';

  function sfera(n) {   // n locuri pe sferă (spirală Fibonacci)
    const p = [];
    for (let i = 0; i < n; i++) { const y = n === 1 ? 0 : 1 - 2 * (i + .5) / n, r = Math.sqrt(1 - y * y), a = i * 2.399963; p.push([Math.cos(a) * r, y, Math.sin(a) * r]); }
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
  // alegere după greutate (pentru „pe ce legătură pleacă următorul punct”)
  function roata(greutati) { let s = 0; const c = greutati.map(w => s += Math.max(0, w)); return {tot: s, ia: () => { const x = rnd() * s; let a = 0, b = c.length - 1; while (a < b) { const m = (a + b) >> 1; if (c[m] < x) a = m + 1; else b = m; } return a; }}; }

  // ————— scena: fiecare punct = un element din date —————
  function scena(d) {
    const W = V.w, H = V.h, R = Math.min(W, H), nodes = [], fluxuri = [];
    const nod = (o, x, y, r, items) => { const q = Object.assign({x: x * W, y: y * H, r, items, loc: sfera(items.length), rot: rnd() * TAU, vit: (.07 + rnd() * .08) * (rnd() < .5 ? -1 : 1), px: new Float32Array(items.length), py: new Float32Array(items.length), pz: new Float32Array(items.length)}, o); nodes.push(q); return q; };
    const voci = (d.voci || {}).lista || [], simb = (d.voci || {}).simboluri || [], ans = (d.voci || {}).ansamblu, retele = (d.retele || []).filter(r => !r.eroare);
    const poz = (d.pozitii || {}).lista || [], idx = Object.fromEntries(simb.map((s, i) => [s, i]));
    const sAns = ans ? ans.semnale || [] : [];
    // 1. piețele: un punct pe piață, colorat după decizia de acum
    const piete = nod({id: 'piete', tip: 'piete', nume: 'Piețele', info: num(simb.length) + ' piețe urmărite la ultima prognoză', link: 'piete', contur: true}, .07, .47, R * .105,
      simb.map((s, i) => ({cul: semnCul(sAns[i]), m: 2.6, a: 1, txt: scurt(s) + ' · decizia: ' + spune(sAns[i])})));
    // 2. intrările, pe familii: un punct pe intrare (ale tuturor rețelelor), mare cât contează
    const fam = d.familii || [], nf = {};
    fam.forEach((f, i) => {
      const it = []; retele.forEach((r, ri) => (r.intrari || []).forEach((x, ii) => { if (x.familie === f.id) it.push({cul: x.importanta < .01 ? C.gri : C.alb, m: 3.2 + 13 * Math.sqrt(x.importanta), a: 1, imp: x.importanta, retea: ri, intrare: ii, txt: x.nume + ' · rețeaua „' + r.id + '” · ' + num(100 * x.importanta, 1) + '% din greutatea intrărilor' + (x.importanta < .01 ? ' · aproape nefolosită' : '')}); }));
      if (it.length) nf[f.id] = nod({id: 'f_' + f.id, tip: 'intrari', nume: f.nume, info: num(it.length) + ' intrări · ' + num(100 * it.reduce((s, x) => s + x.imp, 0) / Math.max(1, retele.length), 0) + '% din greutate (media pe rețele)', contur: true}, .21, .09 + i * .185, R * (.034 + .012 * Math.sqrt(it.length)), it);
    });
    // 3. rețelele: un punct pe neuron, mare cât greutatea lui spre ieșire
    const yr = retele.length > 1 ? [.27, .73] : [.5];
    const nr = retele.map((r, i) => {
      const a = r.a || [], amax = Math.max(1e-9, ...a.map(Math.abs));
      const it = a.length ? a.map((x, j) => { const mort = Math.abs(x) < .02 * amax; return {cul: mort ? C.gri : x > 0 ? C.albastru : C.roz, m: 3 + 6.5 * Math.abs(x) / amax, a: mort ? .7 : 1, mort, tare: Math.abs(x) > .6 * amax, txt: 'Neuronul ' + (j + 1) + ' din ' + a.length + ' · greutate spre ieșire ' + (x > 0 ? '+' : '') + num(x, 3) + (mort ? ' · fără efect' : x > 0 ? ' · împinge prognoza în sus' : ' · împinge prognoza în jos')}; })
        : Array.from({length: r.neuroni}, (_, j) => ({cul: C.albastru, m: 3.5, a: .8, txt: 'Neuronul ' + (j + 1) + ' · legăturile nu pot fi citite acum'}));
      return nod({id: 'r_' + r.id, tip: 'retea', nume: 'Rețeaua „' + r.id + '” · prezice ' + (r.orizont || ''), eticheta: 'Rețeaua „' + r.id + '” · ' + num(r.neuroni) + ' neuroni', inel: true, contur: true, link: 'vizual/retea', glow: C.albastru,
        info: num(r.neuroni) + ' neuroni (' + num(it.filter(x => x.mort).length) + ' fără efect) · ' + num(r.incercari) + ' încercări · ultima ' + (r.acceptata ? 'păstrată' : 'respinsă') + (r.ic_validare != null ? ' · legătura cu realitatea ' + num(r.ic_validare, 3) : '')}, .39, yr[i] ?? .5, R * (.085 + (ST.text ? .0004 : .0008) * Math.min(256, r.neuroni)), it);
    });
    // 4. vocile: un punct pe piață, colorat după semnalul vocii pe piața aceea
    const nv = voci.length, vv = voci.map((v, i) => nod({id: 'v_' + v.id, tip: 'voce', nume: 'Vocea „' + v.nume + '”', eticheta: v.nume, link: 'modele/voci',
      info: num(v.piete) + ' piețe · ' + num(v.sus) + ' în sus, ' + num(v.jos) + ' în jos · tăria medie ' + num(v.putere, 2)}, ST.text ? .6 : .585, nv > 1 ? (ST.text ? .06 + i * (.84 / (nv - 1)) : .07 + i * (.86 / (nv - 1))) : .5, R * .036,
      simb.map((s, k) => { const x = (v.semnale || [])[k]; return {cul: semnCul(x), m: x == null ? 1 : 1.2 + 2.2 * Math.min(1, Math.abs(x) * 2), a: x == null ? .35 : .9, semnal: x, txt: scurt(s) + ' · ' + v.nume + ': ' + spune(x)}; })));
    // 5. decizia: un punct pe piață, colorat după ansamblu
    const dec = nod({id: 'decizie', tip: 'decizie', nume: 'Decizia (ansamblul vocilor)', eticheta: 'Decizia', inel: true, contur: true, link: 'panou/decizii', glow: C.mov,
      info: ans ? num(ans.piete) + ' piețe cântărite · ' + num(ans.sus) + ' în sus, ' + num(ans.jos) + ' în jos' : 'ansamblul nu a scris încă nicio prognoză'}, .77, .5, R * .12,
      simb.map((s, k) => ({cul: semnCul(sAns[k]), m: sAns[k] == null ? 1.2 : 2 + 3.4 * Math.min(1, Math.abs(sAns[k]) * 2.5), a: sAns[k] == null ? .35 : .95, txt: scurt(s) + ' · decizia: ' + spune(sAns[k])})));
    // 6. pozițiile: un punct pe poziție deschisă
    const umax = Math.max(1, ...poz.map(p => p.usd));
    const parte = (s, cul, y, nume) => { const ale = poz.filter(p => p.sens === s), it = ale.map(p => ({cul, m: 3 + 6 * Math.sqrt(p.usd / umax), a: p.pnl_usd == null ? .45 : p.pnl_usd >= 0 ? 1 : .6, simbol: p.simbol,
      txt: scurt(p.simbol) + ' · ' + (s > 0 ? 'LONG' : 'SHORT') + ' ' + num(p.usd, 0) + ' $ · ' + (p.pnl_usd == null ? 'fără preț recent' : 'rezultat ' + usd(p.pnl_usd)) + (p.stop == null ? ' · fără stop' : '')}));
      return nod({id: s > 0 ? 'long' : 'short', tip: 'pozitii', nume, cifra: it.length, culoare: cul, inel: true, link: 'portofoliu', glow: cul, info: num(it.length) + ' deschise · ' + num(ale.reduce((a, p) => a + p.usd, 0), 0) + ' $'},
        .935, y, R * (.045 + .05 * Math.sqrt(it.length / Math.max(1, poz.length))), it); };
    const np = ST.pozitii || 'Poziții', lg = parte(1, C.verde, .27, np + ' LONG'), sh = parte(-1, C.rosu, .73, np + ' SHORT');

    // ————— fluxurile: fiecare punct care pleacă este o legătură sau un semnal anume —————
    const flux = (a, b, rata, alege, grosime) => { if (a && b && a.items.length && b.items.length && rata > 0) fluxuri.push({a, b, rata, alege, grosime: grosime ?? rata}); };
    // piețe → intrări: datele fiecărei piețe ajung la fiecare intrare
    Object.values(nf).forEach(n => flux(piete, n, .9 + .5 * n.items.length, () => ({i: (rnd() * piete.items.length) | 0, j: (rnd() * n.items.length) | 0, cul: C.alb}), .25 + .08 * n.items.length));
    // intrare → neuron: legătura W[intrare][neuron] × greutatea neuronului; culoarea = în ce parte împinge prognoza
    retele.forEach((r, ri) => { if (!r.W || !r.a) return; const total = r.W.reduce((s, w) => s + w.reduce((q, x, j) => q + Math.abs(x * r.a[j]), 0), 0) || 1;
      Object.values(nf).forEach(n => {
        const leg = []; n.items.forEach((it, k) => { if (it.retea !== ri) return; const w = r.W[it.intrare] || []; for (let j = 0; j < r.a.length; j++) { const f = w[j] * r.a[j]; if (f) leg.push([k, j, f]); } });
        if (!leg.length) return; const ro = roata(leg.map(l => Math.abs(l[2]))), mediu = ro.tot / leg.length;
        flux(n, nr[ri], 30 * ro.tot / total, () => { const l = leg[ro.ia()]; return {i: l[0], j: l[1], cul: l[2] > 0 ? C.albastru : C.roz, mare: Math.abs(l[2]) > 5 * mediu}; }, ro.tot / total); }); });
    // neuron → prognoza rețelei (un punct pe piață). Dacă rețeaua nu are voce în ansamblu, drumul se oprește aici: „în umbră”.
    const vr = vv.find(v => v.id === 'v_retea'), rupturi = [];
    retele.forEach((r, ri) => { const a = r.a || [], u = ((d.voci || {}).umbra || []).find(x => x.id === r.id && !x.eroare); if (!u) return;
      const sc = u.scala || 1, nu = nod({id: 'u_' + r.id, tip: 'umbra', nume: u.nume, eticheta: 'Prognoza „' + r.id + '”' + (u.intra_in_decizie || ST.text ? '' : ' · în umbră'), sub: ST.text && !u.intra_in_decizie ? 'nu intră în decizie' : '', contur: true,
        info: num(u.piete) + ' piețe · ' + num(u.sus) + ' în sus, ' + num(u.jos) + ' în jos · scrisă ' + when(u.ts) + (u.intra_in_decizie ? '' : ' · NU intră în decizie')}, .49, nr[ri].y / H, R * .042,
        simb.map((sy, k) => { const x = u.semnale[k]; return {cul: semnCul(x), m: x == null ? 1 : 1.3 + 2.4 * Math.min(1, Math.abs(x) / sc), a: x == null ? .3 : .9, txt: scurt(sy) + ' · rețeaua „' + r.id + '”: ' + (x == null ? 'fără prognoză' : (x > 0 ? 'în sus' : x < 0 ? 'în jos' : 'neutru') + ', ' + num(100 * x, 3) + '%')}; }));
      if (a.length) { const ro = roata(a.map(Math.abs)); flux(nr[ri], nu, 9, () => { const j = ro.ia(); return {i: j, j: (rnd() * nu.items.length) | 0, cul: a[j] > 0 ? C.albastru : C.roz}; }, .45); }
      if (u.intra_in_decizie && vr) flux(nu, vr, 5, () => { const k = (rnd() * simb.length) | 0; return {i: k, j: k, cul: semnCul(u.semnale[k])}; }, .3); else rupturi.push(nu); });
    // piață → voce (celelalte voci își iau datele direct din piață): același punct-piață la plecare și la sosire
    vv.forEach(v => { if (v !== vr && simb.length) flux(piete, v, 1.6, () => { const k = (rnd() * simb.length) | 0; return {i: k, j: k, cul: C.alb}; }, .1); });
    // voce → decizie: semnalul vocii pe o piață anume ajunge la punctul aceleiași piețe din decizie
    voci.forEach((v, i) => { const s = v.semnale || [], ro = roata(s.map(x => x == null ? 0 : .05 + Math.abs(x))); if (ro.tot > 0) flux(vv[i], dec, 3 + 22 * Math.min(1, v.putere * 2), () => { const k = ro.ia(); return {i: k, j: k, cul: semnCul(s[k]), mare: Math.abs(s[k]) > .45}; }, .12 + .5 * Math.min(1, v.putere * 2)); });
    // decizie → poziție: de la punctul pieței din decizie la poziția deschisă pe piața aceea
    [lg, sh].forEach(n => { const leg = n.items.map((it, k) => [idx[it.simbol], k]).filter(l => l[0] != null); if (leg.length) flux(dec, n, 2 + .6 * leg.length, () => { const l = leg[(rnd() * leg.length) | 0]; return {i: l[0], j: l[1], cul: n.culoare, mare: rnd() < .25}; }, .15 + .6 * n.items.length / Math.max(1, poz.length)); });
    // firele fine dintre sfere: grosimea mănunchiului = cât de multă informație trece pe acolo (desenate o singură dată)
    fluxuri.forEach(e => { e.fire = []; const k = Math.max(4, Math.round(70 * Math.sqrt(Math.min(1, e.grosime)))); for (let i = 0; i < k; i++) { const u = rnd() * TAU, v = rnd() * TAU, ra = e.a.r * (.2 + .8 * rnd()), rb = e.b.r * (.2 + .8 * rnd());
      const x0 = e.a.x + Math.cos(u) * ra, y0 = e.a.y + Math.sin(u) * ra, x3 = e.b.x + Math.cos(v) * rb, y3 = e.b.y + Math.sin(v) * rb, dx = x3 - x0, cb = (rnd() - .5) * H * .2;
      e.fire.push([x0, y0, x0 + dx * (.3 + rnd() * .15), y0 + cb, x0 + dx * (.6 + rnd() * .15), y3 - cb * .6, x3, y3]); } });
    V.nodes = nodes; V.fluxuri = fluxuri; V.parts = []; V.fire = null; V.hover = V.hoverPt = null; V.rupturi = rupturi.map(n => ({n, x: n.x + n.r + 8, y: n.y}));
    proiecteaza(0);
    fluxuri.forEach(e => { const n = Math.round(e.rata * 3); for (let i = 0; i < n && V.parts.length < 1500; i++) lanseaza(e, rnd()); });
  }
  function lanseaza(e, t) { const o = e.alege(); V.parts.push({e, i: o.i, j: o.j, cul: o.cul, mare: !!o.mare, t, v: .17 + rnd() * .2, c1: .3 + rnd() * .15, c2: .6 + rnd() * .15, cb: (rnd() - .5) * V.h * .2}); }

  function proiecteaza(dt) {
    const ci = Math.cos(.42), si = Math.sin(.42);
    V.nodes.forEach(n => { n.rot += dt * n.vit; n.puls = Math.max(0, (n.puls || 0) - dt * 2.2); const cs = Math.cos(n.rot), sn = Math.sin(n.rot), r = n.r * (1 + .04 * n.puls);
      for (let i = 0; i < n.loc.length; i++) { const p = n.loc[i], x = p[0] * cs + p[2] * sn, z0 = -p[0] * sn + p[2] * cs; n.px[i] = n.x + x * r; n.py[i] = n.y + (p[1] * ci - z0 * si) * r; n.pz[i] = p[1] * si + z0 * ci; } });
  }
  function stratFire() {
    const c = document.createElement('canvas'); c.width = V.w * V.dpr; c.height = V.h * V.dpr; const g = c.getContext('2d'); g.scale(V.dpr, V.dpr); g.lineWidth = .6;
    V.fluxuri.forEach(e => { g.strokeStyle = e.b.tip === 'pozitii' ? (e.b.culoare === C.verde ? rgba(C.verde, .2) : rgba(C.rosu, .22)) : e.b.tip === 'retea' || e.a.tip === 'retea' ? rgba(C.albastru, .17) : e.b.tip === 'decizie' ? rgba(C.mov, .16) : rgba(C.alb, .14);
      e.fire.forEach(f => { g.beginPath(); g.moveTo(f[0], f[1]); g.bezierCurveTo(f[2], f[3], f[4], f[5], f[6], f[7]); g.stroke(); }); });
    // legătura care lipsește: prognoza rețelei nu ajunge la decizie
    (V.rupturi || []).forEach(q => { const l = ST.text ? Math.max(4, Math.min(34, V.w * .11 - 110)) : 34; g.strokeStyle = 'rgba(255,184,107,.75)'; g.lineWidth = 1.4; g.setLineDash([3, 5]); g.beginPath(); g.moveTo(q.x, q.y); g.lineTo(q.x + l, q.y); g.stroke(); g.setLineDash([]);
      g.beginPath(); g.moveTo(q.x + l + 6, q.y - 6); g.lineTo(q.x + l + 18, q.y + 6); g.moveTo(q.x + l + 18, q.y - 6); g.lineTo(q.x + l + 6, q.y + 6); g.lineWidth = 2.2; g.strokeStyle = '#ffb86b'; g.stroke();
      if (!ST.text) { g.font = '600 11px system-ui,Segoe UI,sans-serif'; g.fillStyle = '#ffb86b'; g.textAlign = 'left'; g.fillText('nu intră în decizie', q.x - 6, q.y - 12); } });
    V.fire = c;
  }

  function cadru(ts) {
    V.raf = 0;
    const cv = V.cv; if (!cv || !cv.isConnected || page !== 'vizual' || tab !== 'viu') return;
    const g = cv.getContext('2d'), t = (ts - V.t0) / 1000, dt = Math.min(.05, Math.max(0, t - (V.tp ?? t))); V.tp = t;
    const miscare = !matchMedia('(prefers-reduced-motion: reduce)').matches;
    g.setTransform(V.dpr, 0, 0, V.dpr, 0, 0); g.fillStyle = C.fundal; g.fillRect(0, 0, V.w, V.h);
    V.nodes.forEach(n => { if (n.glow) { const s = sprite(n.glow, 64); g.globalAlpha = n.tip === 'pozitii' ? .26 : .15; g.drawImage(s, n.x - n.r * 2.4, n.y - n.r * 2.4, n.r * 4.8, n.r * 4.8); g.globalAlpha = 1; } });
    if (!V.fire) stratFire();
    g.drawImage(V.fire, 0, 0, V.w, V.h);
    proiecteaza(miscare ? dt : 0);
    // punctele care circulă: fiecare pleacă de la un punct anume și ajunge la un punct anume
    if (miscare) V.fluxuri.forEach(e => { e.acc = (e.acc || 0) + dt * e.rata; while (e.acc >= 1) { e.acc -= 1; if (V.parts.length < 1500) lanseaza(e, 0); } });
    g.globalCompositeOperation = 'lighter';
    for (let k = V.parts.length - 1; k >= 0; k--) {
      const p = V.parts[k]; p.t += dt * p.v;
      const a = p.e.a, b = p.e.b;
      if (p.t >= 1 || p.i >= a.items.length || p.j >= b.items.length) { if (p.t >= 1 && p.j < b.items.length) { b.puls = 1; b.items[p.j].puls = 1; } V.parts.splice(k, 1); continue; }
      const x0 = a.px[p.i], y0 = a.py[p.i], x3 = b.px[p.j], y3 = b.py[p.j], dx = x3 - x0, u = 1 - p.t, q = p.t;
      const x = u * u * u * x0 + 3 * u * u * q * (x0 + dx * p.c1) + 3 * u * q * q * (x0 + dx * p.c2) + q * q * q * x3;
      const y = u * u * u * y0 + 3 * u * u * q * (y0 + p.cb) + 3 * u * q * q * (y3 - p.cb * .6) + q * q * q * y3;
      const stins = Math.min(1, q * 9, u * 9);
      if (p.mare) { const s = sprite(p.cul === C.alb ? '#ffffff' : p.cul, 12), m = p.cul === C.alb ? 9 : 15; g.globalAlpha = (p.cul === C.alb ? .7 : .95) * stins; g.drawImage(s, x - m / 2, y - m / 2, m, m); }
      else { g.globalAlpha = (p.cul === C.alb ? .75 : .9) * stins; g.fillStyle = p.cul; g.fillRect(x - 1, y - 1, 2, 2); }
    }
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
    // sferele: fiecare punct e un element real; se aprinde când primește informație
    let aproape = null, dmin = 9;
    V.nodes.forEach(n => {
      if (n.contur) { g.strokeStyle = 'rgba(140,165,210,.16)'; g.lineWidth = 1; g.beginPath(); g.arc(n.x, n.y, n.r, 0, TAU); g.stroke();
        g.beginPath(); g.ellipse(n.x, n.y, n.r, n.r * .4, 0, 0, TAU); g.stroke(); g.beginPath(); g.ellipse(n.x, n.y, n.r * .45, n.r, n.rot * .5, 0, TAU); g.stroke(); }
      for (let i = 0; i < n.items.length; i++) { const it = n.items[i], z = n.pz[i], ad = .35 + .65 * (z + 1) / 2; it.puls = Math.max(0, (it.puls || 0) - dt * 2.5);
        const m = it.m * (.75 + .25 * (z + 1) / 2) * (1 + .9 * it.puls);
        g.globalAlpha = Math.min(1, it.a * ad + .5 * it.puls); g.fillStyle = it.puls > .5 && it.cul === C.gri ? C.alb : it.cul;
        if (it.tare || it.puls > .3) { const sp = sprite(it.cul === C.gri ? '#ffffff' : it.cul, 12), q = m * 2.6; g.globalAlpha *= .55; g.drawImage(sp, n.px[i] - q / 2, n.py[i] - q / 2, q, q); g.globalAlpha = Math.min(1, it.a * ad + .5 * it.puls); }
        if (m > 3.2) { g.beginPath(); g.arc(n.px[i], n.py[i], m / 2, 0, TAU); g.fill(); } else g.fillRect(n.px[i] - m / 2, n.py[i] - m / 2, m, m);
        if (z > -.25) { const dd = Math.hypot(n.px[i] - V.mx, n.py[i] - V.my); if (dd < dmin) { dmin = dd; aproape = {n, i}; } } }
      g.globalAlpha = 1;
      if (n.inel) { g.save(); g.translate(n.x, n.y); g.rotate(-.3); g.scale(1, .42); g.strokeStyle = n.tip === 'pozitii' ? n.culoare : C.inel; g.globalAlpha = .8; g.lineWidth = 2.2; g.lineCap = 'round';
        g.setLineDash([2, 10]); g.lineDashOffset = -t * 18 * Math.sign(n.vit); g.beginPath(); g.arc(0, 0, n.r * 1.3, 0, TAU); g.stroke(); g.restore(); }
      if (ST.etichete === false || ST.text && n.tip === 'umbra' && V.w < 1000) return;   // pe desen îngust, scrisul mare ar călca vocile
      g.font = n.tip === 'voce' || n.tip === 'intrari' || n.tip === 'umbra' ? scris('500 ', 11) : scris('600 ', 12.5); g.textAlign = 'center'; g.fillStyle = V.hover === n ? '#fff' : 'rgba(214,226,246,.88)';
      g.fillText(n.eticheta || n.nume, n.x, n.y + n.r * (n.inel ? 1.08 : 1) + 15);
      if (n.sub) { g.fillStyle = '#ffb86b'; g.fillText(n.sub, n.x, n.y + n.r + 33); }
      if (n.tip === 'pozitii') { g.font = '700 17px system-ui,Segoe UI,sans-serif'; g.fillStyle = '#fff'; g.globalAlpha = .9; g.fillText(num(n.cifra), n.x, n.y - n.r * 1.2); g.globalAlpha = 1; }
    });
    V.hoverPt = V.mx >= 0 ? aproape : null;
    // ce este punctul de sub cursor
    const hp = V.hoverPt, hn = hp ? hp.n : V.hover;
    if (hn) {
      if (hp) { g.strokeStyle = '#fff'; g.lineWidth = 1.4; g.beginPath(); g.arc(hp.n.px[hp.i], hp.n.py[hp.i], 6, 0, TAU); g.stroke(); }
      const l1 = hp ? hp.n.items[hp.i].txt : hn.nume, l2 = hp ? (hn.eticheta || hn.nume) + ' — un punct = ' + ({piete: 'o piață', intrari: 'o intrare a rețelei', retea: 'un neuron', voce: 'o piață, văzută de această voce', umbra: 'o piață, după prognoza rețelei', decizie: 'o piață, după ansamblu', pozitii: 'o poziție deschisă'})[hn.tip] : (hn.info || '');
      g.font = scris('600 ', 12.5); const w1 = g.measureText(l1).width; g.font = scris('', 12);
      const w = Math.max(w1, g.measureText(l2).width) + 22, ax = hp ? hp.n.px[hp.i] : hn.x, ay = hp ? hp.n.py[hp.i] : hn.y - hn.r;
      const x = Math.max(8, Math.min(V.w - w - 8, ax - w / 2)), y = ay - 60 < 8 ? ay + 14 : ay - 60;
      g.fillStyle = 'rgba(10,16,30,.95)'; g.strokeStyle = 'rgba(120,150,200,.55)'; g.lineWidth = 1; g.beginPath(); g.roundRect(x, y, w, 46, 7); g.fill(); g.stroke();
      g.textAlign = 'left'; g.fillStyle = '#fff'; g.font = scris('600 ', 12.5); g.fillText(l1, x + 11, y + 19); g.fillStyle = 'rgba(200,214,238,.9)'; g.font = scris('', 12); g.fillText(l2, x + 11, y + 36);
    }
    if (miscare || !V.desenat) V.raf = requestAnimationFrame(cadru);
    V.desenat = true;
  }

  function masoara() {
    const cv = V.cv; if (!cv) return false;
    const w = Math.round(cv.clientWidth), h = Math.round(cv.clientHeight), dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!w || !h || (w === V.w && h === V.h && dpr === V.dpr)) return false;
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
    b.forEach((x, i) => { const cul = x[4] >= x[1] ? '#35e08a' : '#ff5a4d';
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
    return '<div class="viu-carduri">' + des.map(p => { const r = risc(p), cl = p.pnl_usd > 0 ? 'plus' : p.pnl_usd < 0 ? 'minus' : '';
      return '<article class="viu-card"><header><b>' + esc(scurt(p.simbol)) + '</b><span class="viu-sens ' + (p.sens > 0 ? 'l' : 's') + '">' + (p.sens > 0 ? 'LONG' : 'SHORT') + '</span>' +
        '<span class="viu-mic">' + num(p.usd, 0) + ' $ · ' + num(p.levier || 1) + '×</span><strong class="viu-pnl ' + cl + '">' + usd(p.pnl_usd) + '</strong></header>' + grafic(p) +
        '<footer><span>mișcare ' + (p.pnl_pct == null ? '—' : (p.pnl_pct > 0 ? '+' : '') + num(p.pnl_pct, 2) + '%') + '</span><span>risc la stop ' + (r == null ? '—' : num(r, 2) + ' $') + '</span><span>din ' + (p.de_la ? when(p.de_la) : '—') + ' · bare de ' + esc(p.bara || '—') + '</span></footer></article>'; }).join('') +
      '</div><p class="viu-nota">Cele mai mari ' + num(des.length) + ' poziții din ' + num(tot.pozitii) + ' deschise' + (tot.fara_pret ? ' · ' + num(tot.fara_pret) + ' fără preț recent (nu intră în total)' : '') + '. Simulare: rezultatul e înainte de comisionul de ieșire.</p>';
  }
  function cap(d) {
    const tot = (d.pozitii || {}).total || {}, re = (d.retele || []).filter(r => !r.eroare), voci = (d.voci || {}).lista || [], pr = d.probleme || [];
    const k = (t, v, cl) => '<div class="viu-k"><small>' + t + '</small><b class="' + (cl || '') + '">' + v + '</b></div>';
    return '<div class="viu-cap">' + k('Neuroni', re.length ? re.map(r => num(r.neuroni)).join(' + ') : '—') + k('Încercări de creștere', re.length ? num(re.reduce((s, r) => s + r.incercari, 0)) : '—') +
      k('Voci · piețe', num(voci.length) + ' · ' + num(((d.voci || {}).simboluri || []).length)) + k('Poziții LONG / SHORT', '<span class="plus">' + num(tot.long || 0) + '</span> / <span class="minus">' + num(tot.short || 0) + '</span>') +
      k('Expunere', num(tot.expunere_usd || 0, 0) + ' $') + k('Rezultat deschis', usd(tot.pnl_usd), tot.pnl_usd > 0 ? 'plus' : tot.pnl_usd < 0 ? 'minus' : '') +
      k('Probleme văzute', pr.length ? num(pr.filter(x => x.grav === 'rosu').length) + ' grave · ' + num(pr.length) + ' în total' : 'niciuna', pr.some(x => x.grav === 'rosu') ? 'minus' : '') + '</div>';
  }
  // lista de probleme: aceleași date ca desenul, scrise ca rânduri care pot fi copiate într-o sarcină
  function textProbleme(d) { const pr = d.probleme || []; return 'Electric Wall TAI · Rețeaua vie · ' + new Date((d.calculat_la || 0) * 1000).toLocaleString('ro-RO') + '\n' + (pr.length ? pr.map((x, i) => (i + 1) + '. [' + (x.grav === 'rosu' ? 'GRAV' : 'atenție') + '] ' + x.unde + ': ' + x.text).join('\n') : 'Nicio problemă văzută în datele de acum.'); }
  function probleme(d) {
    const pr = d.probleme || [];
    return '<div class="viu-pb-cap"><h2 class="viu-titlu">Ce nu merge acum</h2><button type="button" id="viuCopiaza" class="viu-buton">Copiază lista</button><span id="viuCopiat" class="viu-mic" role="status"></span></div>' +
      (pr.length ? '<ol class="viu-pb">' + pr.map(x => '<li class="' + esc(x.grav) + '"><b>' + esc(x.unde) + '</b> — ' + esc(x.text) + '</li>').join('') + '</ol>' : '<p class="viu-gol">Nicio problemă văzută în datele de acum.</p>') +
      '<p class="viu-nota">Lista se citește din aceleași date ca desenul. Pragurile sunt fixe: neuron fără efect = sub 2% din cel mai puternic; intrare nefolosită = sub 1%; voce „pe o singură parte” = cel puțin 90% din piețe cu același semn.</p>';
  }

  async function incarca() {
    let d; try { d = await get('monitor/viu', 12000); } catch { d = null; }
    if (page !== 'vizual' || tab !== 'viu') return;
    if (d && d.se_calculeaza) { if (!V.d) show('vizCorp', '<p class="panel muted" role="status">Rețeaua vie se calculează pentru prima dată' + (d.eroare ? ' (ultima încercare: ' + esc(d.eroare) + ')' : '') + '…</p>'); setTimeout(() => { if (page === 'vizual' && tab === 'viu') incarca(); }, 2500); return; }
    if (!d) { if (!V.d) show('vizCorp', '<p class="panel muted" role="status">Rețeaua vie nu poate fi citită acum. Se reîncearcă.</p>'); return; }
    V.d = d;
    if (!document.getElementById('viuCanvas')) {
      show('vizCorp', '<section class="viu"><div id="viuCap"></div><div class="viu-scena"><canvas id="viuCanvas" role="img" aria-label="Circulația informației prin rețea"></canvas>' +
        '<div class="viu-legenda"><span><b>Fiecare punct este un lucru real</b> — pune cursorul pe el</span><span><i style="background:#35e08a"></i>piață / semnal în sus · LONG</span><span><i style="background:#ff4d3d"></i>în jos · SHORT</span><span><i style="background:#58a6ff"></i>neuron care împinge în sus</span><span><i style="background:#ff6fa3"></i>în jos</span><span><i style="background:#5b6a84"></i>fără efect / fără semnal</span></div>' +
        '<div id="viuLipsa" class="viu-lipsa"></div></div><div id="viuProbleme"></div><h2 class="viu-titlu">Pozițiile, văzute pe grafic</h2><div id="viuCarduri"></div></section>');
      V.cv = document.getElementById('viuCanvas'); V.w = V.h = 0; V.t0 = performance.now(); V.tp = undefined; V.semn = '';
      V.cv.addEventListener('pointermove', e => { const r = V.cv.getBoundingClientRect(); V.mx = e.clientX - r.left; V.my = e.clientY - r.top;
        V.hover = V.nodes.find(n => Math.hypot(n.x - V.mx, n.y - V.my) < n.r * 1.3) || null; V.cv.style.cursor = V.hover && V.hover.link ? 'pointer' : 'default'; if (!V.raf) V.raf = requestAnimationFrame(cadru); });
      V.cv.addEventListener('pointerleave', () => { V.hover = null; V.mx = V.my = -1; });
      V.cv.addEventListener('click', () => { if (V.hover && V.hover.link) location.hash = V.hover.link; });
      document.getElementById('viuProbleme').addEventListener('click', async e => { if (!e.target.closest('#viuCopiaza')) return; const el = document.getElementById('viuCopiat');
        try { await navigator.clipboard.writeText(textProbleme(V.d)); el.textContent = 'Copiat.'; } catch { el.textContent = 'Nu s-a putut copia; selectează lista cu mouse-ul.'; } setTimeout(() => { el.textContent = ''; }, 4000); });
    }
    show('viuCap', cap(d)); show('viuCarduri', carduri(d));
    const hp = probleme(d), cutie = document.getElementById('viuProbleme'); if (cutie.dataset.h !== hp) { cutie.dataset.h = hp; cutie.innerHTML = hp; }
    show('viuLipsa', (d.lipsuri || []).length ? 'Lipsesc acum: ' + d.lipsuri.map(esc).join(' · ') : '');
    // scena se reface numai când se schimbă datele desenate (altfel animația curge neîntrerupt)
    const semn = JSON.stringify([d.retele, d.voci, ((d.pozitii || {}).lista || []).map(p => [p.simbol, p.sens, p.usd, p.pnl_usd >= 0, p.stop == null])]);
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
