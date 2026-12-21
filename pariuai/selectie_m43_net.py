"""M43-net — raport paralel versionat al selecției, pe NETUL CONTABIL al episodului (mandatul R07/Net 21.12 §1). SIMULARE, numai citire.

De ce: `trades.pnl` e numai ultima închidere după comisionul de ieșire (fără comisionul de intrare, fără finanțare, fără
reducerile parțiale), iar `size × entry` poate fi cantitatea RĂMASĂ după o reducere sau media după o suplimentare. M43 (v1) a
evaluat selecția pe această țintă. Aici, pe aceleași ID-uri și la aceeași oră de observație, trei coloane:
  A  rezultatul vechi: trades.pnl / (size × entry), cu toate limitele lui;
  B  netul contabil (net_episod, M34: pnl_realizat + ambele comisioane + finanțarea semnată, până la ora observației) pe
     aceeași bază size × entry — izolează efectul contabilității;
  C  netul contabil pe noționalul INIȚIAL: prima execuție de intrare × cantitatea ei, confruntată cu m15_intentii; plus USD pe
     unitatea de risc inițial (risc_usd din intenție), când e documentat. Fără noțional / risc verificabil → lipsă, nu zero.
Suplimentările și reducerile rămân în fluxul episodului (jurnalul) și se raportează separat. Spreadul și alunecarea sunt deja în
prețul de execuție (executii.cost_usd le explică o singură dată, separat). Jurnalul și execuțiile se agregă separat pe mod +
trade_id, se verifică simbolul, apoi se asociază. Episoadele cu jurnal incomplet, comisioane fără execuții, nepotriviri, date
refăcute, revizii tardive sau ore de finanțare fără rată NU dau lecții (nici pozitive, nici negative) și nu intră în calibrare.

v2 (22.12, mandatul revizia 2): orele de finanțare cerute sunt cele din contabilitate_finantare.segmente pe [intrare, ieșire) —
v1 începea la ora următoare intrării și includea ora ieșirii chiar la fix (lecții acceptate sau respinse greșit). Calibrarea v1
(selectie_m43_net_calibrare.json) rămâne neatinsă, ca martor; v2 are fișier și T0 proprii.

Calibrarea C veche (selectie_m43_calibrare.json) NU se atinge: rămâne martor, cu regula B veche. C-net are fișier, T0 și amprentă
proprii, calibrat numai pe episoade mature și eligibile până la T0, cu estimarea dinaintea plafonului M35 verificabilă (m43 sau
m23 cu descompunere); semnalele fără ea sunt neeligibile pentru candidatul selectiv. Nicio decizie, mărime, stop sau ordin nu se
schimbă; cercetarea nu se numără la pragul de poziții al porții."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import contabilitate_finantare as CF
from . import net_episod as N
from . import selectie_m43 as S

VERSIUNE = "m43-net-3"
FISIER, CALIBRARE = "selectie_m43_net.json", "selectie_m43_net2_calibrare.json"
CALIBRARE_V1 = "selectie_m43_net_calibrare.json"    # v1 (capetele greșite ale orelor de finanțare): neatinsă, martor
H = 3_600_000
ZI = 86_400_000
TOL_TARDIV_MS = 60_000          # un rând de jurnal scris la peste 60 s după ieșire = revizie tardivă
TOL_CANT = 1e-9
TOL_SUMA = 1e-6
_RE_ETI = re.compile(r"\[([^\]]+)\]")


_RE_SCADENTA = re.compile(r"-\d{6}$")


def finantare_aplicabila(simbol: str) -> bool:
    """Numai perpetuele plătesc finanțare: spotul (fără „:”) și contractele cu scadență („…-261226”) nu au ore de acoperit."""
    s = str(simbol or "")
    return ":" in s and not _RE_SCADENTA.search(s)


def acoperire_finantare(rate: dict, ets: int, xts: int, simbol: str, receptie: dict | None = None, acum: int | None = None) -> dict:
    """Etichetele cerute = cele din contabilitate_finantare.segmente pe [intrare, ieșire) — aceeași împărțire ca brokerul.
    10:15–10:45 → 10:00; 10:15–11:00 → 10:00; 10:15–11:15 → 10:00 și 11:00. `rate` = {eticheta: rata} cunoscute la ora
    observației; zero confirmat ≠ rată lipsă. Ora la care rata a ajuns în tabel nu e stocată: disponibilitatea la acea oră
    rămâne nedovedită (tabelul e scris live la eticheta lui; o completare ulterioară nu se poate distinge).
    v3 (sugestia TAI-10H H01): `receptie` = {eticheta: ora recepției} dintr-un registru separat (funding_receptie), dacă există.
    O rată recepționată DUPĂ ora observației contează ca lipsă la acea oră; fără dovada recepției disponibilitatea e „necunoscută”
    (raportată separat, nu inventată)."""
    if xts <= ets:
        return {"aplicabila": None, "etichete": 0, "cu_rata": 0, "zero_confirmat": 0, "lipsa": None, "motiv": "interval nevalid"}
    if not finantare_aplicabila(simbol):
        return {"aplicabila": False, "etichete": 0, "cu_rata": 0, "zero_confirmat": 0, "lipsa": 0, "motiv": "fără finanțare aplicabilă"}
    et = [L for L, _ in CF.segmente(int(ets), int(xts))]
    disp = {"dovedita": 0, "necunoscuta": 0, "dupa_observatie": 0}
    cu = []
    for L in et:
        if rate.get(L) is None: continue
        if receptie is None or L not in receptie: disp["necunoscuta"] += 1; cu.append(L)
        elif acum is not None and receptie[L] > int(acum): disp["dupa_observatie"] += 1          # sosită după ora observației: lipsă la acea oră
        else: disp["dovedita"] += 1; cu.append(L)
    return {"aplicabila": True, "etichete": len(et), "cu_rata": len(cu), "zero_confirmat": sum(1 for L in cu if rate[L] == 0),
            "lipsa": len(et) - len(cu), "motiv": None, "disponibilitate": disp}


def _semn(x):
    return 0 if x is None or x == 0 else (1 if x > 0 else -1)


def clasa(why: str, exercitiu_m35: bool) -> str:
    """Eticheta EXPLICITĂ a intrării; „avantaj” numai dacă scrie „[avantaj]”, niciodată dedus din lipsa altei etichete."""
    w = (why or "").lstrip(); et = set(_RE_ETI.findall(w))
    if exercitiu_m35: return "exercițiu M35"
    if "învățare impusă" in et: return "impusă"
    if "explorare" in et: return "explorare"
    if "avantaj" in et: return "avantaj explicit"
    if w.startswith("[învățare]"): return "învățare U1"
    return "neclasificat"


def colecteaza(c, acum_ms: int, ids=None) -> list[dict]:
    """Episoadele închise până la `acum_ms`, cu cele trei coloane și verificările. Numai date cu ora ≤ acum_ms.
    `ids` (opțional): numai aceste trade_id (laboratorul-oglindă evaluează pe fiecare trade_id, la ora evaluării)."""
    acum = int(acum_ms)
    filtru = "" if ids is None else " AND trade_id IN (%s)" % ",".join(str(int(i)) for i in ids) if ids else " AND 0"
    ex = lambda t: S._exista(c, t)
    ep = {e["id"]: e for e in N.episoade(c.execute, "simulare", 0, acum, acum)}
    J = defaultdict(list)
    for tid, sym, tip, suma, ts, nota in c.execute("SELECT trade_id, simbol, tip, suma_usd, ts, nota FROM jurnal_contabil "
                                                   "WHERE mod = 'simulare' AND trade_id IS NOT NULL AND ts <= ?" + filtru + " ORDER BY id", (acum,)):
        J[int(tid)].append((sym, tip, suma, int(ts), nota or ""))
    X = defaultdict(list)
    if ex("executii"):
        for tid, sym, faza, sens, q, px, cost, ts in c.execute("SELECT trade_id, simbol, faza, sens, cantitate, pret_executie, cost_usd, ts FROM executii "
                                                               "WHERE mod = 'simulare' AND trade_id IS NOT NULL AND ts <= ?" + filtru + " ORDER BY ts, rowid", (acum,)):
            X[int(tid)].append((sym, faza, sens, q, px, cost, int(ts)))
    I = defaultdict(list)
    if ex("m15_intentii"):
        for tid, sym, sens, q, risc, notional, tip in c.execute("SELECT trade_id, simbol, sens, cantitate, risc_usd, notional, tip FROM m15_intentii "
                                                                "WHERE trade_id IS NOT NULL AND ts <= ?" + filtru, (acum,)):
            I[int(tid)].append((sym, sens, q, risc, notional, tip))
    L43 = defaultdict(list)
    if ex("m43_legatura"):
        for r in c.execute("SELECT trade_id, simbol, sens_folosit, e_long_pb, e_short_pb, e_net_inainte_plafon, e_net_dupa_reguli, tip, exercitiu_m35 "
                           "FROM m43_legatura WHERE trade_id IS NOT NULL AND ts <= ?" + filtru, (acum,)):
            L43[int(r[0])].append(r[1:])
    M23 = defaultdict(list)
    if ex("m23_enet"):
        for tid, sym, e, mis, tip in c.execute("SELECT trade_id, simbol, e_net, miscare_pb, tip FROM m23_enet WHERE trade_id IS NOT NULL AND ts <= ?" + filtru, (acum,)):
            M23[int(tid)].append((sym, e, mis, tip))
    fin_ok = ex("funding"); rec_ok = ex("funding_receptie")
    out = []
    for tid, sym, side, size, entry, ets, xts, pnl, why in c.execute(
            "SELECT id, symbol, side, size, entry, entry_ts, exit_ts, pnl, why FROM trades WHERE mode = 'simulare' AND exit_ts IS NOT NULL "
            "AND exit_ts <= ?" + filtru.replace("trade_id", "id") + " ORDER BY exit_ts, id", (acum,)):
        tid = int(tid); sens = 1 if side == "long" else -1; probleme = []
        e = ep.get(tid) or {"net": None, "complet": False, "motiv": "episod lipsă", "brut": None, "comisioane": None, "finantare": 0.0, "inchideri": 0}
        if not e["complet"]: probleme.append("jurnal incomplet: " + str(e["motiv"]))
        # jurnalul, agregat separat
        jr = J.get(tid, [])
        if any(s != sym for s, *_ in jr): probleme.append("simbol necorelat în jurnal")
        suma_proprie = math.fsum(float(v) for _, t, v, _, _ in jr if t in N.TIPURI and isinstance(v, (int, float)) and math.isfinite(v)) if jr else None
        if e["complet"] and suma_proprie is not None and abs(suma_proprie - e["net"]) > TOL_SUMA: probleme.append("nepotrivire cu suma registrului")
        if any(ts > int(xts) + TOL_TARDIV_MS for *_, ts, _ in jr): probleme.append("revizie tardivă (rând de jurnal după ieșire)")
        if any("reconstitu" in n.lower() for *_, n in jr): probleme.append("date refăcute")
        cnt = Counter(t for _, t, *_ in jr)
        # execuțiile, agregate separat
        xr = X.get(tid, [])
        if any(s != sym for s, *_ in xr): probleme.append("simbol necorelat în execuții")
        fz = Counter(f for _, f, *_ in xr)
        if xr or jr:
            if cnt["comision_intrare"] != fz["intrare"] + fz["adaugare"]: probleme.append("comisioane de intrare fără execuții (sau invers)")
            if cnt["comision_iesire"] != fz["iesire"] + fz["reducere"]: probleme.append("comisioane de ieșire fără execuții (sau invers)")
        intr = [x for x in xr if x[1] == "intrare"]
        notional_c = risc_c = None; motiv_c = None; verif = None
        if len(intr) != 1:
            motiv_c = "fără execuție de intrare" if not intr else "mai multe execuții de intrare"
        else:
            _, _, xs, q0, px0, _, _ = intr[0]
            if not (q0 and px0 and q0 > 0 and px0 > 0): motiv_c = "execuție de intrare nevalidă"
            elif int(xs) != sens: motiv_c = "sensul execuției ≠ sensul tranzacției"
            else:
                it = I.get(tid, [])
                if len(it) > 1: motiv_c = "intenție ambiguă (mai multe)"
                elif it:
                    isym, isens, iq, irisc, _, _ = it[0]
                    if isym != sym or int(isens) != sens: motiv_c = "intenția are alt simbol sau sens"
                    elif not iq or abs(float(iq) - float(q0)) > TOL_CANT * max(1.0, abs(float(q0))): motiv_c = "cantitatea inițială ≠ intenția"
                    else:
                        verif = True; notional_c = float(px0) * float(q0)
                        risc_c = float(irisc) if irisc is not None and math.isfinite(float(irisc)) and float(irisc) > 0 else None
                else:
                    verif = False; notional_c = float(px0) * float(q0)        # nu e intrare M15: noțional din execuție, risc nedocumentat
        if motiv_c: probleme.append("noțional inițial: " + motiv_c)
        adaug = [x for x in xr if x[1] == "adaugare"]; red = [x for x in xr if x[1] == "reducere"]
        # acoperirea orelor de finanțare: zero confirmat ≠ rată lipsă
        if ets is None or int(xts) <= int(ets):
            ore = acoperire_finantare({}, int(ets or 0), int(xts), sym); probleme.append("interval nevalid (ieșire ≤ intrare)")
        elif not finantare_aplicabila(sym):
            ore = acoperire_finantare({}, int(ets), int(xts), sym)
        elif fin_ok:
            a, b = CF.ora(int(ets)), CF.ora(int(xts) - 1)
            rates = dict(c.execute("SELECT ts, rate FROM funding WHERE symbol = ? AND ts BETWEEN ? AND ? AND ts <= ?", (sym, a, b, acum)).fetchall())
            rec = dict(c.execute("SELECT ts, MIN(primit_la) FROM funding_receptie WHERE symbol = ? AND ts BETWEEN ? AND ? GROUP BY ts", (sym, a, b)).fetchall()) if rec_ok else None
            ore = acoperire_finantare(rates, int(ets), int(xts), sym, rec, acum)
            if ore["lipsa"]: probleme.append("finanțare: ore fără rată")
        else:
            ore = {"aplicabila": True, "etichete": None, "cu_rata": None, "zero_confirmat": None, "lipsa": None, "motiv": "fără tabelul funding"}
            probleme.append("finanțare: acoperire necunoscută")
        # estimările: brută pe sens, înainte de plafon, după plafon, textul de rezervă, lipsa
        l43 = L43.get(tid, []); m23 = M23.get(tid, [])
        g = _RE_TXT.search(why or "")
        est = {"text": float(g.group(1)) if g else None, "brut_sens": None, "inainte_plafon": None, "dupa_plafon": None, "sursa": None}
        ex_m35 = False
        if len(l43) == 1 and l43[0][0] == sym:
            _, sf, el, es, inainte, dupa, _, em = l43[0]
            est["brut_sens"] = el if sens > 0 else es; est["inainte_plafon"] = inainte; est["dupa_plafon"] = dupa; est["sursa"] = "m43"
            ex_m35 = bool(em)
        elif len(m23) == 1 and m23[0][0] == sym and m23[0][2] is not None and m23[0][1] is not None:
            est["inainte_plafon"] = float(m23[0][1]); est["sursa"] = "m23 (cu descompunere)"
        elif len(l43) > 1 or len(m23) > 1:
            est["sursa"] = "ambiguă"
        vechi = (float(l43[0][4]) if len(l43) == 1 and l43[0][4] is not None else
                 float(m23[0][1]) if len(m23) == 1 and m23[0][1] is not None else est["text"])    # ordinea M43 v1 (martor)
        notional_a = float(size) * float(entry) if size and entry else None
        net = e["net"]
        r = {"id": tid, "simbol": sym, "sens": sens, "clasa": clasa(why, ex_m35), "primara": not (why or "").lstrip().startswith("[învățare]"),
             "t_intrare": int(ets), "t_iesire": int(xts), "pnl_A": float(pnl) if pnl is not None else None, "notional_A": notional_a,
             "net": net, "brut": e["brut"], "comisioane": e["comisioane"], "finantare": e["finantare"], "inchideri": e["inchideri"],
             "notional_C": notional_c, "intentie_verificata": verif, "risc_C": risc_c,
             "adaugari": len(adaug), "notional_adaugat": math.fsum(float(x[3]) * float(x[4]) for x in adaug) if adaug else 0.0,
             "reduceri": len(red), "cost_executie_in_pret": math.fsum(float(x[5]) for x in xr if x[5] is not None) if xr else None,
             "ore_finantare": ore, "estimari": est, "est_vechi": vechi, "probleme": probleme}
        r["eligibil_lectie"] = not probleme and net is not None
        r["eligibil_selectiv"] = r["eligibil_lectie"] and notional_c is not None and est["inainte_plafon"] is not None and est["sursa"] in ("m43", "m23 (cu descompunere)")
        r["pb_A"] = r["pnl_A"] / notional_a * 1e4 if r["pnl_A"] is not None and notional_a else None
        r["pb_B"] = net / notional_a * 1e4 if net is not None and notional_a else None
        r["pb_C"] = net / notional_c * 1e4 if net is not None and notional_c else None
        r["R_C"] = net / risc_c if net is not None and risc_c else None
        out.append(r)
    return out


_RE_TXT = re.compile(r"E_net ([+-]?[\d.]+) pb")


def schimbari_semn(eps) -> dict:
    """Matricea semnelor: ultima închidere (A) → netul episodului, pe episoadele cu net complet. Plus, minus și zero, ambele direcții."""
    m = Counter()
    for e in eps:
        if e["net"] is None or e["pnl_A"] is None: continue
        m[f"{'+0-'[1 - _semn(e['pnl_A'])]}→{'+0-'[1 - _semn(e['net'])]}"] += 1
    tot = sum(m.values())
    return {"episoade": tot, "matrice": dict(sorted(m.items())), "schimbate": sum(v for k, v in m.items() if k[0] != k[-1]),
            "plus_devenit_minus": m["+→-"], "minus_devenit_plus": m["-→+"], "spre_zero": m["+→0"] + m["-→0"], "din_zero": m["0→+"] + m["0→-"]}


def _sum(v):
    return round(math.fsum(v), 4)


def trei_coloane(eps) -> dict:
    """A / B / C pe ACELEAȘI ID-uri (cele cu net complet și noțional A); C și R numai unde există."""
    x = [e for e in eps if e["net"] is not None and e["pb_A"] is not None]
    if not x: return {"episoade": 0}
    med = lambda v: round(math.fsum(v) / len(v), 3) if v else None
    xc = [e for e in x if e["pb_C"] is not None]; xr = [e for e in x if e["R_C"] is not None]
    dif = [e for e in xc if abs(e["notional_C"] / e["notional_A"] - 1) > 0.01]
    return {"episoade": len(x), "excluse_fara_net": sum(1 for e in eps if e["net"] is None),
            "A": {"usd": _sum(e["pnl_A"] for e in x), "pb_mediu": med([e["pb_A"] for e in x]), "pe_plus_pct": round(100 * sum(e["pnl_A"] > 0 for e in x) / len(x), 1)},
            "B": {"usd": _sum(e["net"] for e in x), "pb_mediu": med([e["pb_B"] for e in x]), "pe_plus_pct": round(100 * sum(e["net"] > 0 for e in x) / len(x), 1)},
            "C": {"episoade": len(xc), "usd": _sum(e["net"] for e in xc), "pb_mediu": med([e["pb_C"] for e in xc]),
                  "R_mediu": med([e["R_C"] for e in xr]), "cu_risc_documentat": len(xr), "noțional_C_diferit_de_A_peste_1pct": len(dif)},
            "componente_net": {"brut": _sum(e["brut"] or 0 for e in x), "comisioane": _sum(e["comisioane"] or 0 for e in x), "finantare": _sum(e["finantare"] or 0 for e in x)},
            "cost_executie_deja_in_pret": _sum(e["cost_executie_in_pret"] or 0 for e in x),
            "suplimentari": {"episoade": sum(e["adaugari"] > 0 for e in x), "net_usd": _sum(e["net"] for e in x if e["adaugari"])},
            "reduceri": {"episoade": sum(e["reduceri"] > 0 for e in x), "net_usd": _sum(e["net"] for e in x if e["reduceri"])}}


def calibrare_net(data_dir, eps, acum_ms) -> dict:
    """Versiune NOUĂ: fișier, T0 și amprentă proprii; scrisă o dată, numai citită apoi. Pe episoade mature și eligibile până la T0."""
    f = Path(data_dir) / CALIBRARE
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    T0 = int(acum_ms)
    baza = [{"est_pb": e["estimari"]["inainte_plafon"], "net_pb": e["pb_C"], "t_iesire": e["t_iesire"]} for e in eps if e["eligibil_selectiv"] and e["t_iesire"] <= T0]
    cal = S.calibreaza(baza, T0)
    corp = {"versiune": VERSIUNE, "T0_ms": T0, "tinta": "net contabil / noțional inițial (pb)", "scor": "estimarea dinaintea plafonului M35",
            "regula": f"limita inferioară 95% − {S.STRES_C_PB} pb > 0, grupă ≥ {S.MIN_GRUPA}", **cal}
    corp["amprenta"] = hashlib.sha256(json.dumps(corp, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(corp, ensure_ascii=False, indent=1), encoding="utf-8"); tmp.replace(f)
    return corp


def _calibrare_v1(data_dir):
    f = Path(data_dir) / CALIBRARE_V1
    try:
        if not f.exists(): return None
        v = json.loads(f.read_text(encoding="utf-8"))
        r = {k: v.get(k) for k in ("versiune", "T0_ms", "amprenta", "cazuri")}
        r["grupe_acceptate"] = sum(bool(g.get("accepta")) for g in v.get("grupe", []))
        return r
    except (OSError, ValueError):
        return {"stare": "fișier v1 ilizibil"}


def _calibrare_veche(data_dir):
    f = Path(data_dir) / S.CALIBRARE
    try: return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, ValueError): return None


def variante(eps, cal_net, cal_vechi) -> dict:
    """Pe ținta netă (USD): A, B vechi (martor), C vechi (martor, fișierul neatins), C-net. Refuzurile se decontează cu netul lor."""
    x = [e for e in eps if e["eligibil_lectie"]]
    out = {"A": {"tranzactii": len(x), "net_usd": _sum(e["net"] for e in x)}, "excluse_din_lectii": sum(1 for e in eps if not e["eligibil_lectie"])}
    def cu(nume, acc):
        ok = [e for e in x if acc(e)]; nu = [e for e in x if not acc(e)]
        pbm = lambda v: round(math.fsum(e["pb_C"] for e in v if e["pb_C"] is not None) / max(1, sum(e["pb_C"] is not None for e in v)), 2) if v else None
        out[nume] = {"tranzactii": len(ok), "net_usd": _sum(e["net"] for e in ok), "refuzate": len(nu), "pierderi_evitate_usd": round(-math.fsum(e["net"] for e in nu if e["net"] < 0), 2),
                     "castiguri_ratate_usd": round(math.fsum(e["net"] for e in nu if e["net"] > 0), 2), "fata_de_A_usd": round(-math.fsum(e["net"] for e in nu), 2),
                     "pb_C_pastrate": pbm(ok), "pb_C_refuzate": pbm(nu)}
    cu("B_vechi_martor", lambda e: e["est_vechi"] is None or e["est_vechi"] >= S.PRAG_B_PB)
    if cal_vechi and cal_vechi.get("margini"):
        cu("C_vechi_martor", lambda e: (lambda j: j is not None and cal_vechi["grupe"][j]["accepta"])(S.grupa(cal_vechi, e["est_vechi"])))
    else:
        out["C_vechi_martor"] = {"stare": "martor indisponibil: fișierul C vechi lipsește sau nu are grupe (numerar)"}
    def acc_net(e):
        if not e["eligibil_selectiv"] or not cal_net.get("margini"): return False
        j = S.grupa(cal_net, e["estimari"]["inainte_plafon"])
        return j is not None and cal_net["grupe"][j]["accepta"]
    cu("C_net", acc_net)
    out["C_net"]["neeligibile_fara_estimare_inainte_de_plafon"] = sum(1 for e in x if not e["eligibil_selectiv"])
    return out


def pe_clase(eps) -> dict:
    out = {}
    for k in sorted({e["clasa"] for e in eps}):
        v = [e for e in eps if e["clasa"] == k and e["net"] is not None]
        out[k] = {"inchise": sum(e["clasa"] == k for e in eps), "cu_net": len(v), "net_usd": _sum(e["net"] for e in v), "pnl_A_usd": _sum(e["pnl_A"] or 0 for e in v),
                  "pe_plus_pct": round(100 * sum(e["net"] > 0 for e in v) / len(v), 1) if v else None}
    out["_primare_poarta"] = {"inchise": sum(e["primara"] for e in eps), "net_usd": _sum(e["net"] for e in eps if e["primara"] and e["net"] is not None)}
    return out


def fluxuri(c, de_la, pana_la) -> dict:
    """Fluxurile jurnalului cu ora în interval (inclusiv poziții încă deschise și acoperirea BTC), pe tip; altceva decât cohorta închisă."""
    r = c.execute("SELECT tip, SUM(suma_usd), COUNT(*) FROM jurnal_contabil WHERE mod = 'simulare' AND tip != 'capital_initial' AND ts > ? AND ts <= ? GROUP BY tip",
                  (int(de_la), int(pana_la))).fetchall()
    return {"pe_tip": {t: round(float(s or 0), 4) for t, s, _ in r}, "total_usd": round(math.fsum(float(s or 0) for _, s, _ in r), 4), "randuri": sum(n for *_, n in r)}


def capital(c, de_la, pana_la) -> dict:
    """Capitalul marcat la piață (tabela equity) la capetele intervalului și scăderea maximă în interval."""
    if not S._exista(c, "equity"): return {"stare": "necunoscut: fără tabela equity"}
    u = c.execute("SELECT MAX(ts) FROM equity WHERE mode = 'simulare'").fetchone()[0]
    k = 1000 if u is not None and u < 1e11 else 1                               # equity.ts e în secunde în aplicație
    v = c.execute("SELECT ts, equity FROM equity WHERE mode = 'simulare' AND ts > ? AND ts <= ? ORDER BY ts", (int(de_la) // k, int(pana_la) // k)).fetchall()
    p0 = c.execute("SELECT equity FROM equity WHERE mode = 'simulare' AND ts <= ? ORDER BY ts DESC LIMIT 1", (int(de_la) // k,)).fetchone()
    if not v: return {"stare": "necunoscut: fără puncte în interval"}
    varf, dd = (p0[0] if p0 else v[0][1]), 0.0
    for _, q in v:
        varf = max(varf, q); dd = min(dd, (q - varf) / varf if varf else 0.0)
    return {"inceput": round(p0[0], 2) if p0 else None, "sfarsit": round(v[-1][1], 2), "scadere_maxima_pct": round(100 * dd, 3), "puncte": len(v)}


def calculeaza(cale_memorie, data_dir, acum_ms: int | None = None, conexiune=None) -> dict:
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    c = conexiune or S._ro(cale_memorie)
    try:
        eps = colecteaza(c, acum)
        cal = calibrare_net(data_dir, eps, acum); T0 = int(cal["T0_ms"])
        cv = _calibrare_veche(data_dir)
        def fereastra(de_la, pana_la, pe="iesire"):
            k = "t_iesire" if pe == "iesire" else "t_intrare"
            sel = [e for e in eps if (de_la is None or e[k] >= de_la) and (pana_la is None or e[k] < pana_la)]
            return {"inchise": len(sel), "trei_coloane": trei_coloane(sel), "variante": variante(sel, cal, cv), "schimbari_semn": schimbari_semn(sel),
                    "excluse": dict(Counter(p.split(":")[0] for e in sel for p in e["probleme"]))}
        out = {"versiune": VERSIUNE, "calculat_la": acum, "T0_net": T0,
               "calibrare_net": {k: cal.get(k) for k in ("T0_ms", "grupe", "margini", "cazuri", "motiv", "amprenta", "regula", "tinta", "scor")},
               "calibrare_veche_martor": {k: cv.get(k) for k in ("inghetat_la_ms", "amprenta")} if cv else None,
               "calibrare_net_v1_martor": _calibrare_v1(data_dir),
               "limitari": ["ora sosirii ratelor de finanțare e dovedită numai dacă există registrul funding_receptie; altfel disponibilitatea la momentul evaluat e „necunoscută”"],
               "disponibilitate_finantare": {k: sum((e["ore_finantare"].get("disponibilitate") or {}).get(k, 0) for e in eps) for k in ("dovedita", "necunoscuta", "dupa_observatie")},
               "toate": fereastra(None, None), "pe_clase": pe_clase(eps), "ferestre_inchidere": {}, "ferestre_intrare": {}, "fluxuri": {}, "capital": {},
               "nota": "Cohorta închisă (după ora ieșirii) ≠ fluxurile din interval ≠ capitalul marcat. A = măsura veche; B = netul contabil pe aceeași bază; "
                       "C = netul pe noționalul inițial. Datele incomplete nu dau lecții. Retrospectiv înainte de T0_net; prospectiv după."}
        for nume, (a, b) in {"ISTORIC": (None, T0), "PROSPECTIV": (T0, None), "24 h": (acum - ZI, None), "72 h": (acum - 3 * ZI, None), "14 zile": (acum - 14 * ZI, None)}.items():
            out["ferestre_inchidere"][nume] = fereastra(a, b)
            if nume in ("24 h", "72 h", "14 zile"):
                out["ferestre_intrare"][nume] = {"intrate_si_inchise": fereastra(a, b, "intrare")["trei_coloane"],
                                                 "inca_deschise": c.execute("SELECT COUNT(*) FROM trades WHERE mode='simulare' AND entry_ts >= ? AND (exit_ts IS NULL OR exit_ts > ?)",
                                                                            (a, acum)).fetchone()[0]}
                out["fluxuri"][nume] = fluxuri(c, a, acum); out["capital"][nume] = capital(c, a, acum)
        return out
    finally:
        if conexiune is None: c.close()


def scrie(cale_memorie, data_dir, acum_ms=None) -> dict:
    r = calculeaza(cale_memorie, data_dir, acum_ms)
    f = Path(data_dir) / FISIER; tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False, default=float), encoding="utf-8"); tmp.replace(f)
    return r


def raspuns(data_dir) -> dict:
    """Pentru pagină: numai citește ultimul rezultat scris de fir."""
    f = Path(data_dir) / FISIER
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: primul calcul rulează în firul motorului"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: int = 900, oprire: threading.Event | None = None):
    """Pornit de motor (steagul SELECTIE_M43_NET): recalcul la 15 minute; o eroare se notează local, firul continuă."""
    vazute = {}
    while not (oprire and oprire.is_set()):
        try:
            scrie(engine.store.path, data_dir)
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"selectie_m43_net: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
