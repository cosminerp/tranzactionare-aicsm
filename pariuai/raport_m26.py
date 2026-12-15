"""[M26] Raportul ciclului 60 → 60 din partiții: calitatea probabilităților (pe cohorta 00 fără suprapunere și pe cohortele
decalate, ca robustețe), cele trei obiective separate (anticipare, reacție, captare), execuția virtuală cu martorii (numerar,
impuls, inversare, refuz aleator cu aceeași activitate, selecție aleatorie cu același număr pe sens), mișcările mari ratate și
lecțiile (fișele). Martorii aleatori se dau ca așteptare exactă (medie pe oportunitățile eligibile × numărul de alegeri), nu
ca o singură extragere norocoasă. Referința economică cere ≥ 90 de zile prospective și ≥ 620 de poziții mature: altfel
verdictul rămâne „nedovedit”.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

ZILE_REFERINTA = 90
POZITII_REFERINTA = 620


def _zile(dosar, n):
    return sorted((Path(dosar) / "zi").glob("*.db"))[-n:]


def calitate(dosar, zile=14) -> dict:
    pe_zi = {}
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for coh, n, br, ll, bu, bb, sal, af, rat, pr in c.execute(
                    "SELECT cohorta, SUM(n), SUM(brier), SUM(ll), SUM(bu), SUM(bu_baza), SUM(saltur), SUM(alarme_false), SUM(ratate), SUM(prinse) "
                    "FROM scor_minut GROUP BY cohorta"):
                if not n:
                    continue
                pe_zi.setdefault(f.stem, {})["00" if coh else "decalate"] = dict(
                    n=n, brier3=round(br / n, 5), logloss3=round(ll / n, 5), brier_crestere=round(bu / n, 5), brier_martor=round(bb / n, 5),
                    salturi=sal, alarme_false=af, salturi_ratate=rat, salturi_prinse=pr)
    return pe_zi


def _categorie_finantare(fin: str | None) -> str:
    f = str(fin or "")
    if f.startswith("orară") or "decontat" in f:
        return "decontată"
    if f.startswith("anunțată"):
        return "anunțată (provizorie)"
    return "lipsă"


def economic(dosar, zile=None) -> dict:
    """[audit §1] Registrul prospectiv COMPLET (registrul durabil ∪ partiții, ultima revizie pe forecast_id); `zile` = numai
    ultimele N zile UTC (raport scurt). Cazurile incerte sunt excluse din verdict, numărate pe cauze; finanțarea e separată în
    decontată / anunțată / lipsă. Martorii pe aceleași ore și piețe."""
    from . import registru_m26
    cols = ("forecast_id", "revizie", "emitted_at", "alegere", "net_long", "net_short", "net_ales", "r60", "finantare", "costs",
            "data_quality")
    toate = registru_m26.ultima_revizie(registru_m26.randuri(dosar, cols))
    rows = [r[0:1] + r[2:] for r in toate]          # (fid, E, alegere, nl, ns, na, r60, fin, costs, dq)
    if zile:
        lim = max((r[1] for r in rows), default=0) // 86400 - int(zile) + 1
        rows = [r for r in rows if r[1] // 86400 >= lim]
    ok = [r for r in rows if r[3] is not None and r[4] is not None]
    incerte = defaultdict(int)
    for r in rows:
        if not (r[3] is not None and r[4] is not None):
            incerte[str(r[9] or "fără motiv")] += 1
    fin = defaultdict(int)
    for r in ok:
        fin[_categorie_finantare(r[7])] += 1
    if not ok:
        return dict(stare="nicio execuție virtuală maturizată", incerte=sum(incerte.values()), incerte_pe_cauza=dict(incerte),
                    stare_evaluare="date insuficiente")
    ore = defaultdict(list)
    for r in ok:
        ore[r[1]].append(r)
    ales = imp = inv = sel_aleator = ref_aleator = 0.0
    nl = ns = 0
    zile_set = set()
    pe_zi = defaultdict(lambda: dict(model=0.0, selectie=0.0, refuz=0.0, cost=0.0, n=0))
    for E, L in ore.items():
        z = E // 86400
        zile_set.add(z)
        kl = sum(1 for r in L if r[2] == 1)
        ks = sum(1 for r in L if r[2] == -1)
        nl += kl
        ns += ks
        a_ = sum(r[5] for r in L)
        ales += a_
        imp += sum((r[3] if r[6] > 0 else r[4]) for r in L if r[6])
        inv += sum((r[4] if r[6] > 0 else r[3]) for r in L if r[6])
        ml = sum(r[3] for r in L) / len(L)
        ms = sum(r[4] for r in L) / len(L)
        sa = kl * ml + ks * ms
        sel_aleator += sa
        sm = [json.loads(r[8] or "{}").get("sens_model", 0) for r in L]
        mm = sum((r[3] if s > 0 else r[4]) for r, s in zip(L, sm) if s) / max(sum(1 for s in sm if s), 1)
        ra = (kl + ks) * mm
        ref_aleator += ra
        cost = 0.0
        for r in L:
            if r[2]:
                c = json.loads(r[8] or "{}")
                cost += 2 * float(c.get("comision_pb_latura") or 0) + float(c.get("spread_intrare_pb") or 0) / 2 + \
                    float(c.get("spread_iesire_pb") or 0) / 2
        d = pe_zi[z]
        d["model"] += a_
        d["selectie"] += sa
        d["refuz"] += ra
        d["cost"] += cost
        d["n"] += kl + ks
    n_poz = nl + ns
    suficiente = len(zile_set) >= ZILE_REFERINTA and n_poz >= POZITII_REFERINTA
    motiv = f"{len(zile_set)} zile și {n_poz} poziții mature (referința cere ≥ {ZILE_REFERINTA} zile și ≥ {POZITII_REFERINTA} poziții)"
    evaluare = evalueaza(pe_zi) if suficiente else None
    if not suficiente:
        stare_ev, verdict = "date insuficiente", "nedovedit"
    else:
        stare_ev = "evaluat"
        verdict = evaluare["verdict"]
    pb = lambda x: round(x, 1)
    zl = sorted(zile_set)
    return dict(ore=len(ore), oportunitati=len(ok), pozitii_long=nl, pozitii_short=ns, zile=len(zile_set),
                prima_zi=_zi_iso(zl[0]) if zl else None, ultima_zi=_zi_iso(zl[-1]) if zl else None,
                zile_lipsa=(zl[-1] - zl[0] + 1 - len(zl)) if zl else 0,
                net_pb=dict(model=pb(ales), numerar=0.0, impuls_toate=pb(imp), inversare_toate=pb(inv),
                            selectie_aleatoare_acelasi_numar_pe_sens=pb(sel_aleator), refuz_aleator_aceeasi_activitate=pb(ref_aleator)),
                usd_la_1000=dict(model=round(ales / 10, 2), selectie_aleatoare=round(sel_aleator / 10, 2)),
                finantare=dict(fin), finantare_provizorie=sum(v for k, v in fin.items() if k != "decontată"),
                incerte=sum(incerte.values()), incerte_pe_cauza=dict(incerte), stare_evaluare=stare_ev,
                date_suficiente=suficiente, evaluare=evaluare, verdict=verdict, motiv=motiv,
                nota="pb însumate pe poziții (1.000 USD/poziție ⇒ 1 pb = 0,10 USD); intrare la prima cotație după emitere + 2 s, "
                     "ieșire la prima cotație după sfârșitul orei; comision 8 pb/latură, spread real, finanțare anunțată → decontată. "
                     "Incertele sunt excluse din verdict. Trecerea pragului de date nu dovedește un avantaj.")


def _zi_iso(z: int) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(z * 86400, _dt.timezone.utc).strftime("%Y-%m-%d")


def evalueaza(pe_zi: dict) -> dict:
    """Protocolul fix: diferența zilnică model − martor (selecție aleatoare pe același număr și sens; refuz aleator cu aceeași
    activitate; numerar), test unilateral pe zile (o observație independentă = o zi UTC), corecția Holm pe cele trei
    comparații; robustețe: costuri +50% și fără cele mai bune 5 zile ale modelului. Avantaj = toate trei trec după Holm ȘI
    robustețea păstrează semnul. Nicio autorizare de execuție."""
    import math
    zile = sorted(pe_zi)
    M = [pe_zi[z]["model"] for z in zile]
    comp = {"selectie_aleatoare": [pe_zi[z]["selectie"] for z in zile], "refuz_aleator": [pe_zi[z]["refuz"] for z in zile],
            "numerar": [0.0] * len(zile)}

    def t_unilateral(x):
        n = len(x)
        if n < 2:
            return None, None
        m = sum(x) / n
        v = sum((a - m) ** 2 for a in x) / (n - 1)
        if v <= 0:
            return m, (0.0 if m > 0 else 1.0)
        t = m / math.sqrt(v / n)
        try:
            from scipy import stats
            p = float(stats.t.sf(t, n - 1))
        except Exception:  # noqa: BLE001
            p = 0.5 * math.erfc(t / math.sqrt(2))
        return m, p

    rez = {}
    for k, ref in comp.items():
        d = [a - b for a, b in zip(M, ref)]
        m, p = t_unilateral(d)
        rez[k] = {"dif_medie_pb_pe_zi": None if m is None else round(m, 3), "p": p}
    ps = holm({k: v["p"] for k, v in rez.items()})
    for k in rez:
        rez[k]["p_holm"] = ps[k]
    dif_c = [a - 0.5 * pe_zi[z]["cost"] - b for a, b, z in zip(M, comp["selectie_aleatoare"], zile)]
    m_c, p_c = t_unilateral(dif_c)
    ord_ = sorted(range(len(zile)), key=lambda i: M[i], reverse=True)[5:]
    dif_f5 = [M[i] - comp["selectie_aleatoare"][i] for i in sorted(ord_)]
    m_f, p_f = t_unilateral(dif_f5)
    trece = all(v["p_holm"] is not None and v["p_holm"] < 0.05 for v in rez.values())
    robust = (m_c is not None and m_c > 0) and (m_f is not None and m_f > 0)
    return {"comparatii": rez, "cost_plus_50": {"dif_medie_pb_pe_zi": None if m_c is None else round(m_c, 3), "p": p_c},
            "fara_top5_zile": {"dif_medie_pb_pe_zi": None if m_f is None else round(m_f, 3), "p": p_f},
            "zile": len(zile), "verdict": "avantaj confirmat statistic (cercetare; nu autorizează execuția)" if trece and robust
            else "avantaj nedovedit"}


def holm(p: dict) -> dict:
    """Corecția Holm–Bonferroni (valori ajustate monotone, plafonate la 1); None rămâne None."""
    ch = sorted([(v, k) for k, v in p.items() if v is not None])
    m = len(ch)
    out, prec = {k: None for k in p}, 0.0
    for i, (v, k) in enumerate(ch):
        adj = min(1.0, max(prec, (m - i) * v))
        out[k] = adj
        prec = adj
    return out


def episoade(dosar, zile=14) -> dict:
    tipuri, cauze, ipot = defaultdict(int), defaultdict(int), defaultdict(int)
    ratate = []
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for minut, s, tip, cauza, ip, corp in c.execute("SELECT minut, simbol, tip, cauza, ipoteze, corp FROM episod ORDER BY minut"):
                tipuri[tip] += 1
                if cauza:
                    cauze[cauza.split(":")[0]] += 1
                for h in json.loads(ip or "[]"):
                    ipot[h.split(":")[0]] += 1
                if tip in ("salt_ratat", "sens_invers", "semnal_tardiv"):
                    x = json.loads(corp)
                    ratate.append(dict(minut=minut, simbol=s, tip=tip, miscare_pb=x["miscare_pb"], prag_pb=x["prag_pb"], p_salt=x["p_salt"],
                                       prima_alerta=x["prima_informatie"].get("prima_alerta"), prima_atingere=x["prima_informatie"].get("prima_atingere"),
                                       cauza=cauza, ipoteze=json.loads(ip or "[]")))
    return dict(tipuri=dict(tipuri), cauze_verificabile=dict(cauze), ipoteze=dict(sorted(ipot.items(), key=lambda kv: -kv[1])),
                ratate=ratate[-25:][::-1])


def reactie(dosar, zile=14) -> dict:
    n = k = 0
    s = 0.0
    for f in _zile(dosar, zile):
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            for mv, cont in c.execute("SELECT miscare_pb, continua FROM alerta_eval WHERE miscare_pb IS NOT NULL"):
                n += 1
                k += cont or 0
                s += mv
    return dict(alerte_evaluate=n, continua=k, rata=round(k / n, 4) if n else None, medie_ramasa_pb=round(s / n, 2) if n else None,
                nota="Reacția: numai porțiunea rămasă după alertă (de la mijlocul alertei la +60 min, în sensul alertei).")


def complet(dosar) -> dict:
    """Raportul complet: registrul economic prospectiv integral (nu ultimele 30 de partiții) + raportul scurt pe 30 de zile."""
    return dict(calitate=calitate(dosar), economic=economic(dosar), economic_30z=economic(dosar, zile=30), episoade=episoade(dosar),
                reactie=reactie(dosar))
