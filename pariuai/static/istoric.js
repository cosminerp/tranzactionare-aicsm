/* Navigarea de la cardurile de sus până la banii care le explică. Numai citire din /api/istoric*.
   Filtrarea și paginarea se fac pe server (SQL); pagina următoare se preîncarcă, deci «Înainte» răspunde imediat. */
(() => {
  const panel = document.getElementById('jDet');
  if (!panel) return;
  const buttons = [...document.querySelectorAll('[data-istoric]')];
  const el = id => document.getElementById(id);
  const detail = el('jExtras');
  const pageSize = 50;
  let generation = 0, detailGeneration = 0, filter = null, page = 0, data = null, next = null, selected = null, selKind = null;
  const usd = n => Number.isFinite(n) ? n.toLocaleString('ro-RO', {minimumFractionDigits: 2, maximumFractionDigits: 2}) : '—';
  const sgn = n => Number.isFinite(n) ? (n > 0 ? '+' : '') + usd(n) : 'necunoscut';
  const num = (n, d) => Number.isFinite(n) ? n.toLocaleString('ro-RO', {maximumFractionDigits: d}) : '—';
  const utc = ts => new Date(ts).toISOString().slice(0, 16).replace('T', ' ');
  const loc = ts => ts == null ? '—' : new Date(ts).toLocaleString('ro-RO', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'});
  const ora = ts => { const s = document.createElement('span'); s.textContent = loc(ts); if (ts != null) s.title = utc(ts) + ' UTC'; return s; };
  const cls = n => Number.isFinite(n) ? (n > 0 ? 'up' : n < 0 ? 'dn' : '') : 'mut';
  const cell = (tr, v, c) => { const td = tr.insertCell(); if (v instanceof Node) td.append(v); else td.textContent = v; if (c) td.className = c; return td; };
  const get = async u => { const r = await fetch(u, {cache: 'no-store'}); if (!r.ok) throw Error(String(r.status)); return r.json(); };
  const url = p => '/api/istoric?filtru=' + filter + '&pagina=' + p + '&pe_pagina=' + pageSize;
  const tipNume = t => String(t).replaceAll('_', ' ');

  function table(head, rows) {
    const t = document.createElement('table'); t.className = 'pt';
    const hr = t.createTHead().insertRow(); for (const h of head) { const th = document.createElement('th'); th.textContent = h; hr.append(th); }
    const b = t.createTBody(); for (const r of rows) { const tr = b.insertRow(); for (const c of r) cell(tr, c[0], c[1]); }
    return t;
  }

  /* ---- graficul poziției: lumânări orare, intrarea, stopul, ieșirea planificată sau reală ---- */
  function chart(f) {
    const g = f.grafic, wrap = document.createElement('div'); wrap.className = 'jgraf';
    if (!g || !g.lumanari.length) { wrap.textContent = 'Grafic indisponibil: ' + ((g && g.nota) || 'fără date de preț') + '.'; return wrap; }
    const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const W = 900, Hh = 250, pl = 6, pr = 62, pt = 16, pb = 20, L = g.lumanari, bar = g.bara_ms;
    const t0 = L[0][0], t1 = Math.max(L[L.length - 1][0] + bar, g.iesire_planificata.ts, g.iesire ? g.iesire.ts : 0, g.marcaj ? g.marcaj.ts : 0) + bar / 2;
    const ys = L.flatMap(c => [c[2], c[3]]).concat([g.intrare.pret, g.stop, g.iesire && g.iesire.pret, g.marcaj && g.marcaj.pret].filter(Number.isFinite));
    let y0 = Math.min(...ys), y1 = Math.max(...ys); const m = (y1 - y0) * 0.06 || y1 * 0.01; y0 -= m; y1 += m;
    const X = t => pl + (W - pl - pr) * (t - t0) / (t1 - t0), Y = v => pt + (Hh - pt - pb) * (y1 - v) / (y1 - y0);
    const up = css('--up'), dn = css('--dn'), acc = css('--acc'), mut = css('--mut'), line = css('--line2'), warn = css('--warn'), tx = css('--tx');
    const bw = Math.max(2, (W - pl - pr) * bar / (t1 - t0) * 0.62);
    let s = '';
    for (let i = 0; i <= 4; i++) { const v = y0 + (y1 - y0) * i / 4; s += `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${line}" stroke-width=".6"/><text x="${W - pr + 4}" y="${Y(v) + 3}" fill="${mut}">${num(v, 6)}</text>`; }
    for (const c of L) { const x = X(c[0] + bar / 2), col = c[4] >= c[1] ? up : dn;
      s += `<line x1="${x}" x2="${x}" y1="${Y(c[2])}" y2="${Y(c[3])}" stroke="${col}"/><rect x="${x - bw / 2}" y="${Y(Math.max(c[1], c[4]))}" width="${bw}" height="${Math.max(1, Math.abs(Y(c[1]) - Y(c[4])))}" fill="${col}"/>`; }
    const hline = (v, col, label, dash) => Number.isFinite(v) ? `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="${col}" stroke-width="1.2" ${dash ? 'stroke-dasharray="5 4"' : ''}/><text x="${pl + 4}" y="${Y(v) - 4}" fill="${col}" font-weight="600">${label} ${num(v, 6)}</text>` : '';
    const vline = (t, col, label, dash, row) => `<line x1="${X(t)}" x2="${X(t)}" y1="${pt}" y2="${Hh - pb}" stroke="${col}" stroke-width="1.2" ${dash ? 'stroke-dasharray="5 4"' : ''}/><text x="${Math.min(X(t) + 4, W - pr - 150)}" y="${pt + 10 + 12 * (row || 0)}" fill="${col}" font-weight="600">${label} ${loc(t)}</text>`;
    s += hline(g.intrare.pret, acc, 'intrare', false) + hline(g.stop, dn, 'stop (ieșire automată dacă prețul ajunge aici)', true);
    s += vline(g.intrare.ts, acc, 'intrare', false, 0);
    if (g.iesire) { s += vline(g.iesire.ts, tx, 'ieșire', false, 1) + `<circle cx="${X(g.iesire.ts)}" cy="${Y(g.iesire.pret)}" r="4" fill="${tx}"/>`; }
    else { s += vline(g.iesire_planificata.ts, warn, 'ieșire planificată', true, 1);
      if (g.marcaj) s += `<circle cx="${X(g.marcaj.ts)}" cy="${Y(g.marcaj.pret)}" r="4" fill="${f.pnl_latent >= 0 ? up : dn}"/><text x="${X(g.marcaj.ts) - 6}" y="${Y(g.marcaj.pret) - 7}" text-anchor="end" fill="${tx}" font-weight="600">acum ${num(g.marcaj.pret, 6)}</text>`; }
    s += `<circle cx="${X(g.intrare.ts)}" cy="${Y(g.intrare.pret)}" r="4" fill="${acc}"/>`;
    s += `<text x="${pl}" y="${Hh - 5}" fill="${mut}">${loc(t0)}</text><text x="${W - pr}" y="${Hh - 5}" text-anchor="end" fill="${mut}">${loc(t1)}</text>`;
    wrap.innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Graficul poziției">${s}</svg>`;
    const p = f.pozitie, e = document.createElement('p'); e.className = 'mut';
    e.textContent = g.iesire ? 'Poziția a intrat la ' + loc(g.intrare.ts) + ' și a ieșit la ' + loc(g.iesire.ts) + ' (' + (g.iesire.motiv || 'fără motiv scris') + ').'
      : 'Planul de ieșire: ' + (Number.isFinite(g.stop) ? 'imediat dacă prețul atinge stopul ' + num(g.stop, 6) + (p.side && String(p.side).toUpperCase() === 'LONG' ? ' (în jos)' : ' (în sus)') + '; altfel ' : '') + g.iesire_planificata.regula + ' — adică în jurul orei ' + loc(g.iesire_planificata.ts) + '. Lumânări de o oră; ora României.';
    wrap.append(e);
    return wrap;
  }

  /* ---- fișa unei poziții (clic pe ID) ---- */
  async function openTrade(id, quiet) {
    const version = ++detailGeneration; selected = id; selKind = 'pozitie'; markSel();
    if (!quiet) { detail.focus(); detail.textContent = 'Se încarcă extrasul…'; }
    try {
      const f = await get('/api/istoric/pozitie/' + id + '?mod=' + encodeURIComponent(data.mod));
      if (version !== detailGeneration) return;
      if (f.eroare) { detail.textContent = f.eroare; return; }
      const p = f.pozitie, box = document.createElement('div');
      const h = document.createElement('p');
      h.innerHTML = '<b>Fișa poziției #' + p.id + '</b> · ' + p.symbol + ' · ' + p.side + (f.legatura.birou ? ' · biroul ' + f.legatura.birou.desk + ' ' + f.legatura.birou.nume : '') + ' · modul ' + f.mod;
      box.append(h);
      const inf = document.createElement('p');
      inf.append('Intrare ' + num(p.entry, 6) + ' la ', ora(p.entry_ts), ' · mărime ' + num(p.size, 6) + (p.leverage ? ' · levier ' + num(p.leverage, 1) : '') +
        (p.exit_ts ? ' · ieșire ' + num(p.exit, 6) + ' la ' : ' · deschisă'), p.exit_ts ? ora(p.exit_ts) : '',
        p.exit_ts ? ' · rezultat net ' + sgn(p.pnl) + ' USD · motiv: ' + (p.reason || '—') : (f.marcaj != null ? ' · marcaj acum ' + num(f.marcaj, 6) + ' · P&L latent ' + sgn(f.pnl_latent) + ' USD' : ' · marcaj indisponibil'));
      box.append(inf);
      box.append(chart(f));
      if (f.jurnal === null) box.append(Object.assign(document.createElement('p'), {textContent: 'Registrul contabil lipsește: sumele acestei poziții nu pot fi arătate (sursa absentă: jurnal_contabil).'}));
      else if (!f.jurnal.length) box.append(Object.assign(document.createElement('p'), {textContent: 'Nicio înregistrare contabilă atribuită acestei poziții.'}));
      else {
        box.append(table(['Când', 'Înregistrare', 'USD', 'Notă'], f.jurnal.map(j => [[ora(j.ts)], [tipNume(j.tip)], [sgn(j.suma_usd) + ' USD', 'num ' + cls(j.suma_usd)], [j.nota || '']])));
        const s = document.createElement('p');
        s.textContent = 'Total din registru: ' + sgn(f.net_din_jurnal_usd) + ' USD (' + Object.entries(f.jurnal_pe_tip).map(([t, v]) => tipNume(t) + ' ' + sgn(v)).join(' · ') + ').' +
          (p.exit_ts && Number.isFinite(p.pnl) ? ' Rezultatul din lista de tranzacții: ' + sgn(p.pnl) + ' USD; diferența ' + sgn(f.net_din_jurnal_usd - p.pnl) + ' USD.' : '');
        box.append(s);
      }
      if (f.executii && f.executii.length)
        box.append(table(['Execuție', 'Când', 'Cantitate', 'Mijlocul cotației', 'Preț executat', 'Cost față de mijloc, USD'],
          f.executii.map(e => [[e.faza], [ora(e.ts)], [num(e.cantitate, 6), 'num'], [num(e.mijloc, 6), 'num'], [num(e.pret_executie, 6), 'num'], [usd(e.cost_usd), 'num']])));
      const lg = document.createElement('p'); lg.className = 'mut';
      lg.textContent = 'Decizia motorului: ' + (f.legatura.decizie_motor || 'nu e păstrată') + '. ' +
        (f.legatura.decizie_academie ? 'Coordonatorul biroului ' + f.legatura.decizie_academie.birou + ' (' + f.legatura.decizie_academie.versiune + ', în umbră) spunea la bara ' +
          loc(f.legatura.decizie_academie.bara) + ': ' + f.legatura.decizie_academie.decizie + (f.legatura.decizie_academie.aceeasi_piata ? ' pe aceeași piață' : ' (pe altă piață sau cash)') + '. ' : 'Nicio decizie a academiei legată verificabil de această poziție. ') +
        f.legatura.nota;
      box.append(lg);
      const dz = document.createElement('div'); dz.className = 'jdec'; dz.textContent = 'Se încarcă decizia motorului la bară…';
      box.append(dz);
      detail.replaceChildren(box);
      decizie(dz, id, version);
    } catch { if (version === detailGeneration) detail.textContent = 'Extras indisponibil.'; }
  }

  /* ---- [RADAR] N1 (d): decizia motorului la bară, legată prin ID stabil de predictions, lab_scenarii_decizie, lab_scenarii
     și ciclul care a deschis poziția (/api/radar/decizie/{id}); controlul pe toate pozițiile (/api/radar/decizie_control). ---- */
  const bifa = ok => ok === true ? '✓' : ok === false ? '✗' : '—';
  const pb = n => Number.isFinite(n) ? (n > 0 ? '+' : '') + num(n, 1) + ' pb' : '—';
  async function decizie(wrap, id, version) {
    try {
      const control = get('/api/radar/decizie_control').catch(() => null);   // trece prin toată baza (minute): fișa se arată fără să o aștepte
      const d = await get('/api/radar/decizie/' + id + '?mod=' + encodeURIComponent(data.mod));
      if (version !== detailGeneration) return;
      wrap.replaceChildren();
      if (d.eroare) { wrap.textContent = 'Decizia motorului la bară: ' + d.eroare; return; }
      const L = d.legat || {}, abateri = d.verificari_abateri || 0;
      const h = document.createElement('p');
      const b = document.createElement('b'); b.textContent = 'Decizia motorului la bară'; h.append(b, ' · ID ');
      const code = document.createElement('code'); code.className = 'jdecid'; code.textContent = d.id_decizie || '—'; h.append(code);
      h.append(' · bara ', ora(d.bara), ' (din ' + d.bara_sursa + (d.bara !== d.bara_conventie ? '; convenția ar fi dat ' + loc(d.bara_conventie) : '') + ') ');
      const ins = document.createElement('span'); ins.className = 'acver jdecins ' + (abateri ? 'av' : 'ok');
      ins.title = d.regula || '';
      h.append(ins); wrap.append(h);
      const cy = d.ciclu, pc = document.createElement('p'); pc.className = 'mut';
      if (cy) {
        const v = cy.valori || {};
        pc.append('Ciclul care a deschis poziția: „' + cy.cale + '”, creat la ', ora(cy.scris_la), ' (al ' + cy.al_catelea + '-lea al barei' + (cy.primul_al_barei ? ', primul' : '') +
          '; intrarea la ' + num(cy.intarziere_s, 1) + ' s după) · cauza „' + cy.cauza + '” · semnal ' + num(v.semnal, 4) + (v.consens != null ? ' · consens ' + num(v.consens, 0) : '') +
          (v.e_net_pb != null ? ' · E_net ' + pb(v.e_net_pb) : '') + (v.risc_usd != null ? ' · risc ' + usd(v.risc_usd) + ' USD' : '') + '.');
      } else pc.textContent = 'Ciclul care a deschis poziția: ' + ((d.lipsa || {}).ciclu || 'necunoscut') + '.';
      wrap.append(pc);
      const P = d.predictii || [], F = d.fotografie;
      if (P.length) {
        const fv = x => !F ? null : x === 'ansamblu' ? F.ansamblu : x === 'ansamblu_rang' ? F.rang : (F.voci || {})[x];
        const t = table(['Voce (prima copie la bară)', 'ID predicție', 'Semnal', 'Fotografia barei', 'Mișcarea așteptată', 'Realizat la termen'],
          P.map(p => { const f = fv(p.voce), eq = f == null ? null : Math.abs(f - p.semnal) <= 1e-9;
            return [[p.nume], ['#' + p.id, 'num'], [num(p.semnal, 4), 'num ' + cls(p.semnal)], [f == null ? (F ? 'nu e în fotografie' : '—') : num(f, 4) + ' ' + bifa(eq), 'num'],
              [p.asteptat == null ? '—' : pb(p.asteptat * 1e4), 'num'], [p.realizat == null ? (p.evaluat === 2 ? 'neevaluat' : 'încă nu') : pb(p.realizat * 1e4), 'num ' + cls(p.realizat)]]; }));
        t.classList.add('jdecv'); wrap.append(t);
      } else wrap.append(Object.assign(document.createElement('p'), {className: 'mut', textContent: 'Predicțiile barei: ' + ((d.lipsa || {}).predictii || 'lipsă') + '.'}));
      if (!F) wrap.append(Object.assign(document.createElement('p'), {className: 'mut', textContent: 'Fotografia deciziei (lab_scenarii_decizie): ' + ((d.lipsa || {}).fotografie || 'lipsă') + '.'}));
      const T = d.termen || {}, rows = [];
      rows.push([['Anticipat la bară (AI)'], ['semnal ' + num(T.semnal_ai, 4) + ' · mișcare ' + (T.anticipat_pb == null ? '—' : pb(T.anticipat_pb)), 'num'],
        [T.sens_ai_eq_latura == null ? '' : (T.sens_ai_eq_latura ? 'același sens cu poziția' : 'sens opus poziției') + (d.invatare ? ' (intrare de învățare)' : '')]]);
      rows.push([['Observat după ' + (T.orizont_bare || '—') + ' bare (închideri)'], [T.realizat_pb == null ? 'încă nu' : pb(T.realizat_pb) + ' · pe latură ' + pb(T.realizat_pe_latura_pb), 'num ' + cls(T.realizat_pe_latura_pb)],
        ['ln(închidere T + orizont / închidere T), din predictions']]);
      for (const s of d.scenarii || []) rows.push([['Scenariul pe mijloc, ' + s.h + ' h'], ['pe latură ' + pb(s.net_latura_pb) + ' · opus ' + pb(s.net_opus_pb), 'num ' + cls(s.net_latura_pb)],
        ['după comision, alunecare, spread (' + num((s.sp0 || 0) * 1e4, 1) + ' → ' + num((s.sp1 || 0) * 1e4, 1) + ' pb) și funding (lab_scenarii)']]);
      if (!(d.scenarii || []).length) rows.push([['Scenariile pe mijloc'], ['încă nu', 'num'], ['lab_scenarii se scriu după ce există cotația de la T + h']]);
      rows.push([['Tranzacția reală'], [T.tranzactie_pb == null ? 'deschisă' : pb(T.tranzactie_pb) + ' · ' + sgn(T.tranzactie_usd) + ' USD', 'num ' + cls(T.tranzactie_pb)],
        [T.tranzactie_ore == null ? '' : 'în ' + num(T.tranzactie_ore, 1) + ' h, intrare → ieșire']]);
      const tt = table(['Ce', 'Valoare', 'Sursa'], rows); tt.classList.add('jdect'); wrap.append(tt);
      const V = d.verificari || [], tv = table(['Verificare', '', 'Detaliu'], V.map(x => [[x.nume], [bifa(x.ok), x.ok === false ? 'dn' : x.ok ? 'up' : 'mut'], [x.detaliu || '']]));
      tv.classList.add('jdecc'); wrap.append(tv);
      const pf = document.createElement('p'); pf.className = 'mut jdecctl'; wrap.append(pf);
      const controlul = c => {
      if (c === undefined) pf.textContent = 'Controlul pe toate pozițiile se calculează…';
      else if (c && c.disponibil) pf.textContent = 'Pe toate cele ' + c.n + ' poziții ale modului: legate de predicții ' + c.legate.predictii + '/' + c.n + ', de fotografie ' + c.legate.fotografie + '/' + c.n +
        ', de ciclul care le-a deschis ' + c.legate.ciclu + '/' + c.n + ' · controlul pe alt drum (SQL): DB = API ' + c.n_ok + '/' + c.n_verificari +
        (c.abateri_pe_pozitii && c.abateri_pe_pozitii.length ? ' · ' + c.abateri_pe_pozitii.length + ' abateri pe poziții' : '') + '.';
      else pf.textContent = 'Controlul pe toate pozițiile: ' + ((c && c.motiv) || 'indisponibil') + '.';
      /* UI = API: ce s-a scris în fișă față de răspuns */
      const ui = [code.textContent === (d.id_decizie || '—'), (wrap.querySelector('table.jdecv') ? wrap.querySelector('table.jdecv').tBodies[0].rows.length : 0) === P.length,
        tv.tBodies[0].rows.length === V.length, !c || !c.disponibil || pf.textContent.includes('predicții ' + c.legate.predictii + '/' + c.n)];
      const uo = ui.filter(Boolean).length;
      ins.textContent = (abateri ? '✗' : '✓') + ' legată: predicții ' + bifa(L.predictii) + ' · fotografie ' + bifa(L.fotografie) + ' · ciclu ' + bifa(L.ciclu) +
        ' · verificări ' + d.verificari_ok + '/' + d.verificari_judecate + ' · UI = API ' + uo + '/' + ui.length;
      ins.dataset.ui = uo + '/' + ui.length;
      if (uo !== ui.length) ins.className = 'acver jdecins av';
      };
      controlul(undefined);
      control.then(c => { if (version === detailGeneration) controlul(c); });
    } catch { if (version === detailGeneration) wrap.textContent = 'Decizia motorului la bară: indisponibilă.'; }
  }

  /* ---- înregistrările-sursă ale unui agregat din punte ---- */
  async function openSource(key, label, from, quiet) {
    const version = ++detailGeneration; selected = key; selKind = 'sursa'; markSel();
    if (!quiet) { detail.focus(); detail.textContent = 'Se încarcă înregistrările…'; }
    try {
      const q = new URLSearchParams({cheie: key, filtru: filter, mod: data.mod}); if (from != null) q.set('de_la', from);
      const r = await get('/api/istoric/sursa?' + q);
      if (version !== detailGeneration) return;
      const box = document.createElement('div');
      box.append(Object.assign(document.createElement('p'), {innerHTML: '<b>' + label + '</b>: ' + r.total + ' înregistrări, total ' + sgn(r.suma_usd) + ' USD' + (r.total > r.randuri.length ? ' (primele ' + r.randuri.length + ')' : '')}));
      box.append(table(['Când', 'Înregistrare', 'Piață', 'Poziție', 'USD', 'Notă'], r.randuri.map(j => {
        let pz = '— (fără poziție)';
        if (j.trade_id != null) { pz = document.createElement('button'); pz.type = 'button'; pz.textContent = '#' + j.trade_id; pz.onclick = () => openTrade(j.trade_id); }
        return [[ora(j.ts)], [tipNume(j.tip)], [j.simbol ? j.simbol.split('/')[0] : '—'], [pz], [sgn(j.suma_usd), 'num ' + cls(j.suma_usd)], [j.nota || '']];
      })));
      detail.replaceChildren(box);
    } catch { if (version === detailGeneration) detail.textContent = 'Înregistrările sunt indisponibile.'; }
  }

  function markSel() { for (const tr of el('jRows').rows) tr.classList.toggle('sel', selKind === 'pozitie' && tr.dataset.id === String(selected)); }

  function bridge() {
    const host = el('jPunte'), ref = el('jReper'), src = el('jSurse'), P = data.punte, snapshot = (typeof S !== 'undefined') ? S : null;
    host.replaceChildren(); src.replaceChildren();
    ref.textContent = 'Modul ' + data.mod + ' · fotografie la ' + loc(data.ts) + ' (' + utc(data.ts) + ' UTC)' +
      (filter === 'azi' ? ' · ziua contabilă ' + data.zi_utc + ' UTC, începută la ' + loc(data.zi_de_la) + ' ora României (nu «ultimele 24 h»)' : '');
    if (filter !== 'azi' && filter !== 'start') return;
    if (P && P.disponibil) {
      ref.textContent += ' · reper ' + usd(P.reper_usd) + ' USD la ' + loc(P.reper_la) + ' — ' + P.reper_sursa + '.';
      const t = document.createElement('table'); t.className = 'pt'; const b = t.createTBody();
      const row = (name, v, key, c) => { const tr = b.insertRow(); if (c) tr.className = c;
        if (key) { const bt = document.createElement('button'); bt.type = 'button'; bt.textContent = name; bt.onclick = () => openSource(key, name, P.reper_la); cell(tr, bt); } else cell(tr, name);
        cell(tr, v == null ? 'necunoscut' : sgn(v) + ' USD', 'num ' + cls(v)); };
      row('Reper (' + (filter === 'azi' ? 'referința zilei' : 'capitalul de pornire') + ')', null); b.rows[0].cells[1].textContent = usd(P.reper_usd) + ' USD'; b.rows[0].cells[1].className = 'num';
      for (const c of P.componente) row(c.nume, c.suma_usd, c.grupa);
      row('Variația evaluării pozițiilor deschise (acum ' + sgn(P.evaluare_acum_usd + P.evaluare_acoperiri_acum_usd) + ', la reper ' + sgn(P.evaluare_la_reper_usd) + ')', P.variatie_evaluare_usd);
      row(P.reconciliat_la_cent ? 'Diferență neatribuită (reconciliat la cent)' : 'Diferență neatribuită', P.neatribuit_usd);
      row('Capital acum', null, null, 'tot'); b.rows[b.rows.length - 1].cells[1].textContent = usd(P.capital_acum_usd) + ' USD (' + sgn(P.diferenta_usd) + ' față de reper)'; b.rows[b.rows.length - 1].cells[1].className = 'num ' + cls(P.diferenta_usd);
      host.append(t);
      if (P.note && P.note.length) host.append(Object.assign(document.createElement('p'), {className: 'mut', textContent: 'De știut: ' + P.note.join(' · ') + '.'}));
      if (P.tipuri.length) { src.append('Pe tipuri de înregistrare (clic = rândurile din registru): ');
        P.tipuri.forEach((t2, i) => { const bt = document.createElement('button'); bt.type = 'button'; bt.textContent = tipNume(t2.tip) + ' ' + sgn(t2.suma_usd) + ' USD' + (t2.fara_pozitie ? ' (' + t2.fara_pozitie + ' fără poziție)' : '');
          bt.onclick = () => openSource(t2.tip, tipNume(t2.tip), P.reper_la); if (i) src.append(' · '); src.append(bt); }); }
      else src.textContent = 'Nicio înregistrare contabilă în interval.';
      return;
    }
    /* fără puntea serverului (motor indisponibil): explicația din cifrele cardului */
    const events = Object.entries(data.surse || {});
    const base = filter === 'azi' ? snapshot?.inceput_zi : snapshot?.setari?.capital_simulare;
    const comparable = snapshot?.setari?.mod === data.mod && Number.isFinite(snapshot?.capital) && base > 0 && (filter === 'azi' || data.mod !== 'real');
    const flows = events.filter(([t]) => t !== 'capital_initial' && t !== 'resetare').reduce((n, [, v]) => n + v, 0);
    if (comparable) { const delta = snapshot.capital - base;
      ref.textContent += ' · Capital ' + usd(snapshot.capital) + ' − reper ' + usd(base) + ' = ' + usd(delta) + ' USD.';
      if (events.length) ref.textContent += ' Diferență față de fluxurile perioadei, exclusiv capital inițial și resetări: ' + usd(delta - flows) + ' USD (evaluări și alte diferențe de reconciliat).'; }
    if (P && P.motiv) ref.textContent += ' Puntea completă e indisponibilă: ' + P.motiv + '.';
    src.textContent = events.length ? events.map(([t, v]) => tipNume(t) + ' ' + usd(v) + ' USD').join(' · ') : (data.are_jurnal ? 'Nicio înregistrare contabilă pentru interval.' : 'Registrul contabil lipsește (sursa absentă: jurnal_contabil).');
  }

  function render() {
    const body = el('jRows'); body.replaceChildren();
    for (const r of data.randuri) {
      const tr = body.insertRow(); tr.dataset.id = r.id;
      const link = document.createElement('button'); link.type = 'button'; link.textContent = '#' + r.id; link.onclick = () => openTrade(r.id);
      cell(tr, link);
      cell(tr, r.symbol.split('/')[0] + (r.birou ? ' · ' + r.birou.desk : ''));
      cell(tr, r.side || '—', String(r.side).toUpperCase() === 'LONG' ? 'up' : 'dn');
      cell(tr, num(r.size, 6), 'num');
      const i = cell(tr, num(r.entry, 6) + ' · '); i.append(ora(r.entry_ts));
      if (r.exit_ts) { const o = cell(tr, num(r.exit, 6) + ' · '); o.append(ora(r.exit_ts)); cell(tr, sgn(r.pnl), 'num ' + cls(r.pnl)); }
      else { cell(tr, r.marcaj != null ? 'Deschisă · marcaj ' + num(r.marcaj, 6) : 'Deschisă · marcaj indisponibil'); cell(tr, r.pnl_latent != null ? sgn(r.pnl_latent) + ' latent' : 'necunoscut', 'num ' + cls(r.pnl_latent)); }
      cell(tr, r.flux == null ? '—' : sgn(r.flux) + (r.comisioane ? ' (comisioane ' + usd(r.comisioane) + (r.finantare ? ', finanțare ' + usd(r.finantare) : '') + ')' : ''), 'num');
      cell(tr, r.reason || (r.exit_ts ? '—' : ''));
    }
    const pages = Math.max(1, Math.ceil(data.total / pageSize));
    el('jStatus').textContent = data.total + ' poziții · pagina ' + (page + 1) + ' din ' + pages + (data.total ? '' : ' · nicio poziție pe acest filtru');
    el('jPrev').disabled = page === 0;
    el('jNext').disabled = page + 1 >= pages || !next;         // activ abia după ce pagina următoare e preîncărcată
    const rb = data.reconciliere_broker, rec = el('jRec');
    rec.textContent = !rb ? '' : rb.egal ? 'Reconciliere cu brokerul activ: ' + rb.la_broker + ' poziții la broker = ' + rb.in_registru + ' deschise în registru.'
      : 'DIFERENȚĂ față de brokerul activ: ' + rb.la_broker + ' la broker, ' + rb.in_registru + ' în registru' +
        (rb.doar_in_registru.length ? ' · numai în registru: ' + rb.doar_in_registru.map(x => '#' + x.id + ' ' + x.symbol.split('/')[0]).join(', ') : '') +
        (rb.doar_la_broker.length ? ' · numai la broker: ' + rb.doar_la_broker.map(x => (x.id != null ? '#' + x.id + ' ' : '') + x.symbol.split('/')[0]).join(', ') : '');
    rec.className = rb && !rb.egal ? 'warn' : 'mut';
    bridge(); markSel();
  }

  async function prefetch(request) {
    next = null;
    if ((page + 1) * pageSize >= data.total) return;
    try { const d = await get(url(page + 1)); if (request === generation) { next = d; el('jNext').disabled = false; } } catch { /* rămâne dezactivat; reîncearcă la reîmprospătare */ }
  }

  async function load(p, quiet) {
    const request = ++generation;
    if (!quiet) el('jStatus').textContent = 'Se încarcă…';
    try {
      const d = await get(url(p));
      if (request !== generation) return;
      data = d; page = p; render(); prefetch(request);
      if (!quiet && filter === 'deschise' && d.randuri.length && selected == null) openTrade(d.randuri[0].id, true);
      if (quiet && selected != null) { if (selKind === 'pozitie') openTrade(selected, true); }
    } catch { if (request === generation && !quiet) el('jStatus').textContent = 'Istoricul este indisponibil. Apasă din nou cardul pentru reîncercare.'; }
  }

  el('jPrev').onclick = () => { if (page > 0) load(page - 1); };
  el('jNext').onclick = () => { if (!next) return; const request = ++generation; data = next; page += 1; render(); prefetch(request); };
  el('jInapoi').onclick = () => { const b = buttons.find(x => x.dataset.istoric === filter); if (b) { b.scrollIntoView({block: 'center'}); b.focus(); } };

  function open(button, quiet) {
    filter = button.dataset.istoric;
    for (const b of buttons) b.setAttribute('aria-pressed', String(b === button));
    try { sessionStorage.setItem('istoric_filtru', filter); } catch { /* fără stocare */ }
    panel.hidden = false;
    el('jTitlu').textContent = button.querySelector('small').textContent;
    el('jSub').textContent = {azi: '— din ce e făcută suma de azi', start: '— toate pozițiile, cele mai noi primele', deschise: '— pozițiile curente', inchise: '— tot istoricul închis'}[filter];
    if (!quiet) { panel.focus(); panel.scrollIntoView({block: 'start'}); selected = null; selKind = null; detailGeneration++; detail.replaceChildren();
      el('jRows').replaceChildren(); el('jReper').textContent = ''; el('jPunte').replaceChildren(); el('jSurse').textContent = ''; el('jRec').textContent = ''; }
    load(0, quiet);
  }
  for (const button of buttons) button.onclick = () => open(button);
  /* selecția rămâne la reîmprospătare: aceeași vedere, aceeași pagină, aceeași fișă deschisă */
  setInterval(() => { if (!panel.hidden && filter) load(page, true); }, 60000);
  try { const f = sessionStorage.getItem('istoric_filtru'); const b = f && buttons.find(x => x.dataset.istoric === f); if (b) open(b, true); } catch { /* fără stocare */ }
})();
