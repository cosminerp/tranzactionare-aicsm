# Inventarul trunchierilor (mandatul 11 §2) — sesiunea principală, 11.12.2026

Pentru fiecare: **scop · beneficiar · ce populație exclude · starea după mandatul 11**.

## Trunchierile care decid ce se cercetează sau ce se poate tranzacționa
| Loc | Înainte | Scop | Beneficiar | Exclude | Acum |
|---|---|---|---|---|---|
| `engine.decide_bar`: selecția Kronos | `head(30)` după lichiditate | timpul de calcul pe procesor | vocea `kronos` | toate piețele de după locul 30 (≈150 din 180) | **ridicată**: lista completă merge la serviciul de pe placa video (`kronos_serviciu.py`, loturi de 16, rotație + pozițiile vii întâi); calea veche, fără placă, rămâne la 30, cu amânarea vizibilă în ciclu |
| `engine.trade`: matricea de corelații | primii 60 de candidați, înainte de filtrare și sortare | timp | `RiskGate.size` (grupul corelat) | candidații de pe locul 61+ (treceau de controlul grupului) | **ridicată**: toți candidații care pot ajunge la dimensionare + toată cartea (aplicație, externe, acoperiri); corelația lipsă → regula conservatoare (test `test_corelatie_61.py`) |
| `engine.snapshot`: oportunitățile din panou | `decisions.head(30)` | lungimea paginii | afișajul | piețele de după 30 (numai din afișaj; motorul le parcurge pe toate) | **decuplată**: `oportunitati_total` + lista completă, paginată, cu prima cauză (`/api/ciclu/lista`) |
| `engine._intrare_invatare` | `d.head(5)` | încearcă următoarea piață dacă riscul o refuză | intrarea de învățare | piețele 6+ pe latura aleasă în acea bară | păstrată (o singură intrare pe bară); refuzurile pe simbol sunt acum în ciclu |
| `urmeaza.REGULI.birouri_pilot` | birourile C01–C04 (crypto lichide) | pilot de cercetare „Cine urmează?” | relațiile, generația gen-1, politica inv-1 | acțiunile tokenizate și restul familiilor | **păstrat deliberat**: extinderea la altă familie cere dovezi suplimentare (sesiuni de tranzacționare verificate, calitatea datelor); vezi §2 din mandat |
| `coordinator.pas`: `urmeaza.pas(max_bare=48)` | 48 de bare pe pas | durata pasului | recuperarea istoricului | nimic (restanța se recuperează în pașii următori) | păstrat |
| `generatia.REGULI.max_evenimente_pas` / `invatare.REGULI.max_oportunitati_pas` | 40 de evenimente / 8.000 de oportunități pe pas | durata pasului (la 5 minute) | recuperarea istoricului | nimic (evenimentele proaspete întâi, apoi restanța) | păstrat |
| `leadlag.TOP_K` | 5 lideri pe piață | zgomot | vocea `relatii` | liderii mai slabi | păstrat (alegere de model, nu limită de cercetare) |
| `brain.TOP_K_MIJLOC` | top 3 + ultimele 3 pe bară | regula de mijloc a rețelei | poarta R2 | restul piețelor din clasament | păstrat (definiția regulii) |
| `INVATARE_VOLUM_MIN` / `INVATARE_SPREAD_MAX` | volum ≥ 250k USD, spread < 1% | costul de execuție | intrarea de învățare | piețele ilichide (~95 din ~180) | păstrat (cost real, nu limită artificială) |

## Lista completă, generată automat (`head(N)`, `[:N]`, `LIMIT N`, `nlargest`), pentru verificare
- `pariuai/radar_dominanta.py:237:            {"pas": "recomandare", "text": parti[0][:200] if parti else "—", "detaliu": " · ".join(parti[1:3])[:300]},`
- `pariuai/radar_dominanta.py:315:         "detaliu": " · ".join(f"{i['desk']} {i['sens']} {_n(i['usd'])} USD ({i['soarta']})" for i in idei)[:300]},`
- `pariuai/radar_dominanta.py:322:         "detaliu": " · ".join(f"{o['fel']} {'+' if o['cantitate'] > 0 else ''}{_g(o['cantitate'])} ({o['stare']})" for o in ordine)[:300]},`
- `pariuai/universe.py:112:                                   (sym, src, name, int(time.time()), str(e)[:200]))`
- `pariuai/radar_ceo_vedere.py:377:            "eroare": ({"mesaj": str(d.get("eroare"))[:160], "ts": er_ts} if d.get("eroare") and er_ts and acum - er_ts <= ZI else None)}`
- `pariuai/radar_retea.py:127:    return g.nlargest(k, "pred"), g.nsmallest(k, "pred")`
- `pariuai/stiri_burse.py:146:    return {"title": titlu[:300], "source": sursa, "url": str(url or ""), "ts": ts,`
- `pariuai/stiri_burse.py:147:            "summary": re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", str(desc or ""))).strip()[:300],`
- `pariuai/stiri_burse.py:149:            "tip_anunt": ",".join(str(x) for x in (tipuri or ()) if x)[:120]}`
- `pariuai/stiri_burse.py:162:        raise ValueError(f"{sursa}: nu e JSON: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:150])`
- `pariuai/stiri_burse.py:166:            raise ValueError(f"KuCoin: cod {js.get('code')}: {str(js.get('msg', ''))[:100]}")`
- `pariuai/stiri_burse.py:172:            raise ValueError(f"Bitget: cod {js.get('code')}: {str(js.get('msg', ''))[:100]}")`
- `pariuai/stiri_burse.py:178:            raise ValueError(f"Bybit: retCode {js.get('retCode')}: {str(js.get('retMsg', ''))[:100]}")`
- `pariuai/radar_ceo_instrument.py:390:                    "motiv_iesire": t.reason, "motiv": str(t.why or "").split("|")[0].strip()[:220],`
- `pariuai/radar_ceo_instrument.py:391:                    "voci": (str(t.why or "").split("|")[1].strip()[:160] if "|" in str(t.why or "") else ""),`
- `pariuai/radar_ceo_instrument.py:420:                              "AND h=6 AND ts<=? AND (pozitii LIKE ? OR refuzat LIKE ?) ORDER BY ts DESC LIMIT 200", con,`
- `pariuai/validare_examen.py:66:AMPRENTA = hashlib.sha1(json.dumps(REGULI_2, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_n3c.py:60:AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_n3c.py:232:                                                 int(P["ts"].max()) if len(P) else 0, creat_la]).encode()).hexdigest()[:12]`
- `pariuai/stiri_surse.py:160:                      "summary": re.sub("<[^>]+>", "", e.get("summary", "") or "")[:300], "sentiment": None})`
- `pariuai/stiri_surse.py:254:            rec["eroare"] = f"{type(e).__name__}: {str(e)[:150]}"`
- `pariuai/laborator.py:506:        self._insert(_new_id("s"), nume[:120], p, "variantă")`
- `pariuai/laborator.py:1327:                    univ = list(med.sort_values(ascending=False, kind="mergesort").index[:40])`
- `pariuai/laborator.py:1863:                    x["u3"] = {"eroare": str(e)[:120]}`
- `pariuai/laborator.py:1881:                return {"eroare": str(e)[:200], "triere": self._triere, "scenarii": self._scen.get("raport"),`
- `pariuai/laborator.py:1991:                v = {"trece": False, "motive": [f"validarea nu a putut rula: {str(e)[:120]}"]}`
- `pariuai/radar_lant.py:308:            "analisti": _analisti(I, rc, cheie, L, ts, prec), "candidati": cand[:10], "n_candidati": len(cand),`
- `pariuai/panou.py:76:    return (1 if d > 0 else -1), cine[:70]`
- `pariuai/panou.py:483:              "WHERE symbols LIKE ? ORDER BY avail_ts DESC LIMIT 80", (like,))`
- `pariuai/panou.py:519:    sp = st.df("SELECT side, t0, t1, ret, motiv, semnal FROM studiu_pozitii WHERE symbol=? ORDER BY t1 DESC LIMIT 40", (sym,))`
- `pariuai/radar_familii.py:325:                       f"{u['categorie']}): {str(u['titlu'])[:110]}"`
- `pariuai/radar_familii.py:377:        R["familii_eroare"] = str(e)[:200]`
- `pariuai/radar_familii.py:404:        P["istoric"] = {"eroare": str(e)[:200], "bare": [], "voci": []}`
- `pariuai/radar_ceo.py:247:            cheie = str(msg)[:60]`
- `pariuai/radar_ceo.py:251:            vazute[cheie] = {"ts": _ms(ts), "nivel": lvl, "mesaj": str(msg)[:160], "n": 1}`
- `pariuai/radar_ceo.py:342:                "ultimul": {"ts": _ms(u.get("ts")), "mesaj": str(u.get("msg", ""))[:200]} if u else None,`
- `pariuai/stiri_miscari.py:268:        "fara_stire_pe_piata": [{"simbol": s, "n": k} for s, k in sorted(fara.items(), key=lambda x: (-x[1], x[0]))[:12]],`
- `pariuai/contabilitate_schema.py:687:        [("trial_id", "text", "sha1(analist|model)[:12]"), ("analyst_id", "text", "analistul"), ("desk", "text", "biroul"),`
- `pariuai/radar_marime.py:125:    out["retea"] = r.group(1).strip()[:200] if r else None`
- `pariuai/kronos_voice.py:37:            self.error = str(e)[:200]`
- `pariuai/kronos_voice.py:61:                self.error = str(e)[:200]`
- `pariuai/radar_control.py:152:            x = str(x)[:80]`
- `pariuai/radar_control.py:195:                       "rezultat": rez, "clasa": clasa_control(rez), "detalii": [str(x)[:220] for x in (dl or [])[:3]],`
- `pariuai/radar_control.py:217:                             "reguli": r[2], "cod_sha": r[3], "date_sha": r[4], "raport_sha": (r[5] or "")[:16],`
- `pariuai/radar_control.py:228:    return re.sub(r"\s+", " ", s).strip()[:90]`
- `pariuai/radar_control.py:244:            g[k] = {"nivel": lvl, "mesaj": str(msg)[:200], "n": 1, "prima": t, "ultima": t}`
- `pariuai/radar_control.py:248:            x["mesaj"] = str(msg)[:200]`
- `pariuai/radar_control.py:279:        lista.append({"ts": _ms(e.get("ts")), "tip": k, "mesaj": str(e.get("msg", ""))[:200]})`
- `pariuai/web.py:52:            return JSONResponse({"eroare": str(e)[:300]}, 500)`
- `pariuai/web.py:133:                M = {"eroare": str(e)[:200], "n": 0}`
- `pariuai/web.py:157:                D = {"eroare": str(e)[:200], "n": 0, "voci": []}`
- `pariuai/web.py:467:                d["performanta_24h"] = {"eroare": repr(e)[:200]}`
- `pariuai/contabilitate_stop_firma.py:29:            limite_proprietar, meta = {}, {"sursa_citire": "certificate (eroare la citire)", "eroare": repr(e)[:200]}`
- `pariuai/brain.py:174:TOP_K_MIJLOC = 3`
- `pariuai/brain.py:548:            titlu = best[1][:90]`
- `pariuai/brain.py:613:        sel = (r_sus <= TOP_K_MIJLOC) | (r_jos <= TOP_K_MIJLOC)`
- `pariuai/brain.py:615:        sd = np.where(r_sus[sel] <= TOP_K_MIJLOC, 1.0, -1.0)`
- `pariuai/brain.py:618:        reguli.append({"regula": f"top {TOP_K_MIJLOC} + ultimele {TOP_K_MIJLOC} pe bară", "episoade": int(len(x)),`
- `pariuai/brain.py:1761:                            "AND expected IS NOT NULL AND expected != 0 AND realized != 0 ORDER BY id DESC LIMIT 20000")`
- `pariuai/brain.py:1766:            last = ens.head(300)`
- `pariuai/news.py:59:    return hashlib.sha1(f"{day}|{norm}".encode()).hexdigest()[:16]`
- `pariuai/news.py:412:                        "ts": ts, "summary": (a.get("summary") or "")[:300],`
- `pariuai/news.py:418:        todo = [i for i in items if i.get("sentiment") is None][:40]`
- `pariuai/news.py:457:                vazute.append((_id(it["title"], pub), str(it.get("source", ""))[:80], pub, now, it["title"][:300],`
- `pariuai/news.py:458:                               ",".join(syms), int(bool(syms)), str(it.get("summary", "") or "")[:300]))`
- `pariuai/news.py:478:                                                                 str(it.get("source", ""))[:80]):`
- `pariuai/news.py:482:            rows.append((_id(it["title"], pub), pub, it["title"][:300], it["source"], it.get("url", ""),`
- `pariuai/radar_generatii.py:149:    return g[g["scor"] > m].nlargest(k, "scor"), g[g["scor"] < m].nsmallest(k, "scor")`
- `pariuai/radar_generatii.py:483:        out["in_timp"] = {"eroare": str(e)[:200], "ferestre": []}`
- `pariuai/engine.py:132:        self.messages = ([{"ts": int(time.time()), "msg": msg, "nivel": level}] + self.messages)[:80]`
- `pariuai/engine.py:699:                                 + a["ultimele"])[:20]`
- `pariuai/engine.py:873:            self._kronos_meta = {"eroare": str(e)[:200]}`
- `pariuai/engine.py:901:            def job(c=candles.copy(), t=list(top)[:30]):`
- `pariuai/engine.py:1131:                cy.marcheaza([sym], "eroare de execuție", {"eroare": str(e)[:200]})`
- `pariuai/engine.py:1590:            st = {"trecut": False, "conditii": [{"cerinta": "Poarta statistică (U7)", "valoare": f"eroare: {str(e)[:80]}",`
- `pariuai/engine.py:1630:            for _, r in self.decisions.head(30).iterrows():  # numai afișajul; lista completă, paginată: /api/ciclu/lista`
- `pariuai/engine.py:1641:                               "WHERE exit_ts IS NOT NULL AND mode=? ORDER BY exit_ts DESC LIMIT 30", (b.mode,))`
- `pariuai/engine.py:1643:        curve = self.store.df("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts DESC LIMIT 1500", (b.mode,)).iloc[::-1]`
- `pariuai/engine.py:1668:            "mesaje": self.messages[:40], "piete": len(self.markets), "ultima_bara": self.last_bar_ts,`
- `pariuai/engine.py:1671:            "harta": [{**h, "urmator": h["urmator"].split("/")[0], "lider": h["lider"].split("/")[0]} for h in self.harta[:15]],`
- `pariuai/engine.py:1676:            "laborator": self._lab_view(), "piete_studiu": self.universe.listing()[:60],`
- `pariuai/engine.py:1687:            v = {"validare": self.lab.validare_raport(), "strategii": self.lab.ranking(self.s)[:40],`
- `pariuai/engine.py:1690:            v = {"eroare": str(e)[:200]}`
- `pariuai/validare_companie.py:73:AMPRENTA_K3_1 = hashlib.sha1(json.dumps(REGULI_K3_1, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_companie.py:94:AMPRENTA = hashlib.sha1(json.dumps(REGULI_K3, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_companie.py:150:    cod = _sha(_sursa(_V1 if v1 else _V2))[:16]`
- `pariuai/validare_companie.py:152:                          default=str))[:16]`
- `pariuai/validare_companie.py:161:    tid = _sha(f"{model}|{desk}|{int(h)}|{cod}|{cfg}")[:16]`
- `pariuai/validare_companie.py:499:    date_sha = _sha(h1.tobytes() + h2.tobytes())[:16]`
- `pariuai/validare_companie.py:533:    return _sha(_sursa(_V1 + _V2) + "\n" + inspect.getsource(inspect.getmodule(evalueaza)))[:16]`
- `pariuai/leadlag.py:9:TOP_K = 5`
- `pariuai/leadlag.py:24:    if C.shape[1] > TOP_K:`
- `pariuai/leadlag.py:25:        idx = np.argpartition(-np.abs(C), TOP_K, axis=1)[:, TOP_K:]`
- `pariuai/leadlag.py:72:    return out, harta[:60]`
- `pariuai/stiri_bing.py:166:    return f"{NUME_SURSA} ({q[:200]})"`
- `pariuai/stiri_bing.py:375:    if "<rss" not in text[:2000].lower():`
- `pariuai/stiri_bing.py:376:        raise ValueError("Bing: nu e RSS: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:150])`
- `pariuai/stiri_bing.py:394:        items.append({"title": titlu, "source": f"{NUME_SURSA} {dom or 'bing.com'}"[:80], "url": url, "ts": ts,`
- `pariuai/wsfeed.py:68:                self.last_error = f"{type(e).__name__}: {e}"[:200]`
- `pariuai/wsfeed.py:77:        self.last_error = f"{type(e).__name__}: {e}"[:200]`
- `pariuai/validare.py:467:        out["registru_comun"] = {"eroare": str(e)[:120]}`
- `pariuai/validare.py:495:            b.setdefault("poarta", {"eroare": str(e)[:120]})`
- `pariuai/validare_urmeaza.py:65:AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_urmeaza.py:480:    rez["date_sha"] = hashlib.sha256(f"{len(D0)}|{int(D0['t_emitere'].max())}|{int(D0['clasa'].sum())}".encode()).hexdigest()[:12]`
- `pariuai/radar_tranzactii.py:167:                           "ORDER BY COALESCE(importance, 0) DESC, ts DESC LIMIT 60",`
- `pariuai/radar_tranzactii.py:172:    return len(rows), [{"titlu": str(r[0])[:160], "ts": int(r[2]), "ton": _f(r[4], 2)} for r in rows[:n]]`
- `pariuai/radar_tranzactii.py:211:                  "FROM trades WHERE mode=? AND entry_ts <= ? ORDER BY entry_ts DESC LIMIT 200", (mod, now_ms))`
- `pariuai/radar_tranzactii.py:266:              "iesire_motiv": None if is_open else str(r.reason or ""), "motiv": motiv[:400],`
- `pariuai/radar_tranzactii.py:296:        out["marime"] = {"eroare": str(e)[:200], "n": 0}`
- `pariuai/stiri_gdelt.py:108:    return f"{NUME_SURSA} {q[:200]}" if q.startswith("(") else f"{NUME_SURSA} ({q[:200]})"`
- `pariuai/stiri_gdelt.py:195:        raise ValueError("GDELT: " + re.sub(r"\s+", " ", text)[:150])`
- `pariuai/stiri_gdelt.py:206:        items.append({"title": titlu, "source": f"{NUME_SURSA} {dom}"[:80], "url": a.get("url", ""),`
- `pariuai/contabilitate_lab.py:59:    return s if len(s) <= 34 else s[:33].rstrip() + "…"`
- `pariuai/contabilitate_pnl.py:423:                "tranzactii": [{k: (_r(v, 4) if isinstance(v, float) else v) for k, v in t.items()} for t in tr[:30]],`
- `pariuai/stiri_eveniment.py:292:        for r in E.sort_values("b0", ascending=False).head(40).itertuples(index=False):`
- `pariuai/istoric15.py:109:                rows = [(sid, str(d)[:10], float(v)) for d, v in zip(df[dcol], vals) if v == v]`
- `pariuai/istoric15.py:116:                failed[sid] = str(e)[:120]`
- `pariuai/validare_registru.py:141:    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:16]`
- `pariuai/validare_registru.py:151:    rows = [(f"{s}:{r[0]}", s, SURSE[s][0], r[1], r[2], r[3], acum, None if r[4] is None else str(r[4])[:120],`
- `pariuai/validare_registru.py:163:        lant = hashlib.sha256(((prev[0][0] if prev else "") + sha).encode()).hexdigest()[:16]`
- `pariuai/validare_registru.py:180:        if hashlib.sha256((prev + sha).encode()).hexdigest()[:16] != lant:`
- `pariuai/validare_atributie.py:74:AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True).encode()).hexdigest()[:12]`
- `pariuai/validare_atributie.py:421:                                                 if len(P) else 0]).encode()).hexdigest()[:12]`
- `pariuai/company/academy_read.py:181:                "ORDER BY p.model, p.sens DESC LIMIT 60", (ex, analyst_id, H_PRINCIPAL))]`
- `pariuai/company/academy_read.py:190:                "(tip IN ('idee','abtinere') OR ales = 1 OR symbol = '*') ORDER BY h, model, sens DESC LIMIT 80", (ub, analyst_id))]}`
- `pariuai/company/academy_read.py:191:        mod = [dict(x) for x in con.execute("SELECT model, h, antrenat_ts, n, bare FROM acad_modele WHERE analyst_id = ? ORDER BY antrenat_ts DESC LIMIT 12", (f"*-{rol}",))]`
- `pariuai/company/academy_read.py:192:        ev = [dict(x) for x in con.execute("SELECT ts, tip, text FROM acad_evenimente WHERE analyst_id = ? ORDER BY id DESC LIMIT 30", (analyst_id,))]`
- `pariuai/exchange.py:199:                self._journal(chunk, "rezultat necunoscut", str(e)[:200])  # se verifică pe bursă înainte de orice retrimitere`
- `pariuai/company/experiment_c01.py:50:AMPRENTA = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()[:12]`
- `pariuai/company/risk_control.py:42:    return hashlib.sha1(json.dumps(baza, sort_keys=True).encode()).hexdigest()[:10]`
- `pariuai/company/risk_control.py:275:                     "citit_la": acum, "setari_mtime": u.get("setari_mtime"), "eroare": repr(e)[:200]})`
- `pariuai/company/risk_control.py:277:                     "setari_mtime": None, "eroare": repr(e)[:200]})`
- `pariuai/radar_pozitii.py:131:                           "ORDER BY COALESCE(avail_ts, ts) DESC LIMIT 80", ("%" + sym + "%", int(t0), int(t1)))`
- `pariuai/radar_pozitii.py:135:    return len(rows), [{"titlu": str(r[0])[:140], "ts": int(r[2]), "ton": _f(r[3], 2)} for r in rows[:n]]`
- `pariuai/radar_pozitii.py:287:        "motiv": (why[len(INVATARE):].strip() if invat else why)[:400],`
- `pariuai/radar_pozitii.py:320:        return {"n": 0, "explicate": 0, "eroare": str(e)[:200], "pe_motiv": {}, "exceptii": []}`
- `pariuai/company/generatia.py:95:    return hashlib.sha256(s.encode()).hexdigest()[:16]`
- `pariuai/company/generatia.py:117:        return ok, (f"model {d.get('depozit')}@{str(d.get('revizie'))[:12]} {d.get('fisier')}; JSON {d['json_valid']}, referință "`
- `pariuai/company/generatia.py:120:        return False, f"rezultatul Qwen nu se poate citi: {repr(e)[:120]}"`
- `pariuai/company/generatia.py:498:                         json.dumps({"titlu": str(x.title)[:200]}, ensure_ascii=False), None))`
- `pariuai/company/generatia.py:513:                cun = {"titlu": str(x.title)[:200], "entitate": s, "entitate_validata": "simbol numit de sursa știrii și prezent în universul-pilot",`
- `pariuai/company/generatia.py:531:                        "AND x.symbol = g.symbol AND x.h = g.h) LIMIT 20000", con, params=(cid,))`
- `pariuai/company/generatia.py:569:                    "LIMIT 3000", con, params=(H, int(acum)))`
- `pariuai/company/generatia.py:711:            dpl = {"zi": zi_curenta, "eroare": repr(e)[:300], "identic": False, "scris_la": int(emis)}`
- `pariuai/company/generatia.py:793:                "WHERE g.cand_id = 'G1-ACT' AND g.h > 0 GROUP BY g.cheie ORDER BY g.ts_bara DESC LIMIT 40")]`
- `pariuai/company/generatia.py:876:                    con.execute("INSERT OR REPLACE INTO acad_puls VALUES (?, ?, ?)", (f"eroare_{nume}", repr(e)[:500], acum))`
- `pariuai/company/generatia.py:878:                out[nume] = {"eroare": repr(e)[:300]}`
- `pariuai/validare_n3.py:85:AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]`
- `pariuai/validare_n3.py:321:                                                 int(P["ts"].max()) if len(P) else 0, creat_la]).encode()).hexdigest()[:12]`
- `pariuai/company/orchestration.py:318:            rez["cfo"] = {"eroare": repr(e)[:300]}`
- `pariuai/company/orchestration.py:322:            rez["candidat_v2"] = {"eroare": repr(e)[:300]}`
- `pariuai/company/orchestration.py:607:            cont[model] = {"eroare": repr(e)[:200]}`
- `pariuai/company/registru_erori.py:81:                        (titlu[:140].replace("%", "") + "%", lim)).fetchone()`
- `pariuai/company/coordinator.py:327:        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_pozitii', ?, ?)", (repr(e)[:500], int(emis)))`
- `pariuai/company/coordinator.py:331:        urmeaza.pas(con, acum, emis, max_bare=48)`
- `pariuai/company/coordinator.py:334:        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_urmeaza', ?, ?)", (repr(e)[:500], int(emis)))`
- `pariuai/company/coordinator.py:341:        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_registru_erori', ?, ?)", (repr(e)[:500], int(emis)))`
- `pariuai/company/coordinator.py:348:        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_generatia', ?, ?)", (repr(e)[:500], int(emis)))`
- `pariuai/company/coordinator.py:355:        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_invatare', ?, ?)", (repr(e)[:500], int(emis)))`
- `pariuai/company/academy.py:444:        tid = hashlib.sha1(f"{a}|{model}".encode()).hexdigest()[:12]`
- `pariuai/company/academy.py:897:        self.con, self.eu, self.gen = con, hashlib.sha1(f"{time.time_ns()}|{id(con)}".encode()).hexdigest()[:12], None`
- `pariuai/company/academy.py:1008:                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_coordonator', ?, ?)", (repr(e)[:500], real))`
- `pariuai/company/academy.py:1015:                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_e1', ?, ?)", (repr(e)[:500], real))`
- `pariuai/company/academy.py:1022:                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_c01', ?, ?)", (repr(e)[:500], real))`
- `pariuai/company/academy.py:1037:            con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare', ?, ?)", (repr(e)[:500], real))`
- `pariuai/company/urmeaza.py:37:          "prospectiv_ms": 30 * 60_000, "birouri_pilot": ["C01", "C02", "C03", "C04"], "min_lumanari": 1000}`
- `pariuai/company/urmeaza.py:73:            simboluri = sorted(s for s in nr.index if registry.birou(s) in R["birouri_pilot"] and nr[s] >= min(R["min_lumanari"], 0.6 * (t1 - t0) / H))`
- `pariuai/company/urmeaza.py:195:        vazut[p] = {"id": r[0], "primit_la": r[1], "titlu": (r[2] or "")[:140], "preluari": 1}`
- `pariuai/company/urmeaza.py:428:                                            "ORDER BY v.antrenat_pana DESC LIMIT 30", (sursa, int(sens), tinta, int(h)))]`
- `pariuai/company/urmeaza.py:432:            "WHERE e.sursa = ? AND e.sens = ? ORDER BY e.ts DESC LIMIT 200", (tinta, int(h), sursa, int(sens)))]`
- `pariuai/company/statie.py:49:        return -1, "", repr(e)[:300]`
- `pariuai/company/statie.py:120:            o["eroare_kernel_gpu"] = repr(e)[:300]`
- `pariuai/company/statie.py:125:    o["torch"] = None; o["motiv"] = repr(e)[:200]`
- `pariuai/company/statie.py:127:    o["eroare"] = repr(e)[:300]`
- `pariuai/company/statie.py:191:        ins, out["eroare_instrumente"] = {}, repr(e)[:200]`
- `pariuai/company/statie.py:198:                ts = calendar.timegm(time.strptime(r["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) * 1000`
- `pariuai/company/statie.py:212:            d = {"eroare": repr(e)[:200]}`
- `pariuai/company/statie.py:232:            cu_baza(lambda con: _pune(con, "eroare_hardware", repr(e)[:300], acum()))`
- `pariuai/company/statie.py:260:                d = sorted(((100 * (v[0] - p0[k][0]) / ((pt1 - pt0) * n), k[0], k[1], v[1]) for k, v in p1.items() if k in p0), reverse=True)[:10]`
- `pariuai/company/statie.py:269:                cu_baza(lambda con: _pune(con, "eroare", repr(e)[:300], acum()))`
- `pariuai/company/invatare.py:72:        return "fisier:" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]`
- `pariuai/company/invatare.py:76:    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]`
- `pariuai/company/invatare.py:197:                    "LIMIT 30000", con)`
- `pariuai/company/invatare.py:279:        out.append({"lectie_id": "L-" + hashlib.sha256(f"{cel}|{t // ZI}".encode()).hexdigest()[:10], "creat_la": int(t), "conditie": cel,`
- `pariuai/company/invatare.py:318:    amp = hashlib.sha256(f"{len(D)}|{int(D['ts_bara'].max())}|{int(D['y_miscare'].fillna(0).sum())}".encode()).hexdigest()[:12]`
- `pariuai/company/invatare.py:448:            _incident(con, "cod:" + cheie, "cod", f"{nume}: {r[0][:300]}", t, numai_dezvoltare=1)`
- `pariuai/company/invatare.py:462:                          + (f" ({str(err)[:120]})" if err else ""), t)`
- `pariuai/company/invatare.py:520:        soft = [{"ts": int(e["ts"]) * 1000, "eveniment": e["msg"][:300]} for e in sv.get("evenimente", []) if int(e["ts"]) * 1000 >= t0 - ZI]`
- `pariuai/company/invatare.py:609:                       "FROM pol_versiuni ORDER BY creat_la DESC LIMIT 12", con).to_dict("records")`
- `pariuai/company/invatare.py:677:            d = pd.read_sql("SELECT * FROM pol_incidente ORDER BY deschis_la DESC LIMIT 100", con)`
- `pariuai/company/positions.py:181:        stop = {"atins": False, "eroare": repr(e)[:200]}`
- `pariuai/company/positions.py:422:                out[-1]["stop_cont"] = {"eroare": repr(e)[:200]}`

## Mandatul 12 §2 — clasificarea fiecărui plafon din 05–12
Clase: **P** = limită de prezentare (afișaj) · **T** = capacitate tehnică măsurată · **S** = condiție statistică · **R** = regulă de risc.

| Loc | Valoare | Clasă | Motiv / măsurătoare | Stare |
|---|---|---|---|---|
| Kronos `head(30)` (motor) | 30 | — | era arbitrar | **înlocuit** (M11): serviciul de pe placă ia toate piețele eligibile, rotație + poziții vii întâi; calea pe procesor rămâne la 30 numai ca alternativă |
| Serviciul Kronos: lot / buget | 16 / 45 min | T | 0,115 s / piață pe placă (lot 8), VRAM ≤ 238 MB; deficitul se publică | păstrat |
| Matricea de corelații | primii 60 | — | era arbitrar | **înlocuit** (M11 §3) |
| `snapshot` oportunități | 30 | P | numai afișajul; lista completă e paginată | păstrat |
| `max_pozitii` | 30 | R | limita proprietarului; plafonul nominal mai mare se testează în contul virtual C cu același risc agregat (M11 §4B) | neschimbat (proprietarul) |
| Executant: `MAX_PARALEL` / o lucrare pe resursă | 3 / 1 | T | 4 nuclee, o placă video; rezerva de disc 20 GB | păstrat |
| gen-1: locuri | 4 | T | durata pasului la 5 minute (58,9 s în restanță, 24,5 s după) | păstrat |
| Academia: candidați activi pe analist | 2 | S | corecția Bonferroni pe numărul de încercări al analistului; mai mulți = prag mai sever | păstrat |
| Academia: `min_zile_promovare` / examenul firmei | 14 zile | S | zile calendaristice independente, nu evaluări | păstrat |
| Pilot „Cine urmează?” | birourile C01–C04 | S | calitatea datelor și sesiunile celorlalte familii încă neverificate | păstrat deliberat |
| `influenta.MAX_BARE_PAS` / restanța | 48 bare / 7 zile | T | tranzacții scurte, motorul nu așteaptă după cercetare | păstrat |
| `influenta.REGULI` (pas 0,25, ≥ 14 zile, Holm, regresie 7 zile) | — | S | criteriile prospective existente | păstrat |
| `organizare.REGULI` (corelație 0,5 / 0,9, ≥ 24 bare utile, ≤ 6 membri) | — | S (6 membri = P) | complementaritate / duplicat | păstrat |
| `recensamant` | fără plafon | — | toți cei 200 + catalogul extins; indicatorul de bază = cei 200 inițiali | — |
| `INVATARE_VOLUM_MIN` / `SPREAD_MAX` | 250k USD / 1% | R | cost real de execuție | păstrat |
| `influenta`/`receptie` liste în pagină | 400 / 40 / 20 | P | numai afișajul; API-ul are filtrul complet | păstrat |
