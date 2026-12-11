"""[RADAR] Pagina CEO (MANDAT_COMPANIE §11): „dovada operațională, nu decor”, numai din registre.

Pe un singur rând de ecran, ce cere §11 pentru pagina CEO și nu era încă în panou:
- scăderea de la vârf (acum și maximă), din `equity`;
- costurile de la start (comisioane, spread + alunecare, finanțare) față de brut, din `jurnal_contabil` și `executii`;
- tranzacții executate (primare / învățare / acoperire / studiu) față de scenarii și prognoze evaluate;
- expunerea brută și netă (inclusiv acoperirea BTC) și riscul deschis față de cel disponibil;
- poarta pentru bani reali pe cohorta primară (aceeași funcție ca poarta: `contabilitate_poarta.cohorta`);
- contribuția birourilor companiei (din `radar_companie.raport`, dat de apelant);
- problemele (avertismente 24 h, controale cu deficiență, reconcilierea) și experimentele (laborator, academie);
- starea sistemului: vârsta fiecărui registru față de ritmul lui așteptat (proaspăt / întârziat / oprit / lipsă).
Fiecare cifră are sursa (tabelul) și momentul ei (`ts`). Conexiune read-only: nu creează tabele, nu scrie nimic,
nu schimbă decizii, mărimi, limite sau setări. Nu citește chei."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

import pandas as pd

ORA = 3_600_000
MIN = 60_000
CAMPURI_SETARI = ("mod", "capital_simulare", "risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct")  # doar citite

# (cheie, eticheta, sql, decalaj_ms (de la eticheta rândului până când e complet), prag_ms (ritmul așteptat), nota)
SURSE = [
    ("capital", "Capitalul (la minut)", "SELECT MAX(ts) FROM equity WHERE mode=?", 0, 10 * MIN,
     "scris la fiecare minut de motor"),
    ("pret_1m", "Prețuri la minut", "SELECT MAX(ts) FROM candles_1m", MIN, 15 * MIN, "bara de 1 minut"),
    ("lumanari", "Lumânări orare", "SELECT MAX(ts) FROM candles", ORA, 90 * MIN, "bara orară, completă la ts + 1 h"),
    ("decizia", "Decizia AI", "SELECT MAX(ts) FROM jurnal_ai", ORA, 90 * MIN, "o decizie pe bară"),
    ("stiri", "Știri", "SELECT MAX(received_ts) FROM news", 0, 60 * MIN, "ora primirii"),
    ("funding", "Funding", "SELECT MAX(ts) FROM funding", 0, 4 * ORA, "rata orară Kraken"),
    ("cotatii", "Cotații bid / ask", "SELECT MAX(ts) FROM spread_istoric", 0, 4 * ORA, "descărcarea istoricului de cotații"),
    ("scenarii_h1", "Etichete scenarii h 1", "SELECT MAX(ts) FROM lab_scenarii WHERE h=1", ORA, 3 * ORA,
     "maturizate la ts + 1 h"),
    ("scenarii_h6", "Etichete scenarii h 6", "SELECT MAX(ts) FROM lab_scenarii WHERE h=6", 6 * ORA, 3 * ORA,
     "maturizate la ts + 6 h"),
    ("compania", "Ciclul companiei", "SELECT MAX(scris_la) FROM comp_cicluri", 0, 90 * MIN, "ceasul scrierii"),
    ("compania_bara", "Ultima bară a companiei", "SELECT MAX(ts) FROM comp_cicluri", ORA, 2 * ORA,
     "bara deciziei companiei"),
    ("academia", "Academia", "SELECT MAX(scris_la) FROM acad_bare", 0, 90 * MIN, "ceasul scrierii"),
    ("retea", "Rețeaua orară", "SELECT MAX(ts) FROM neuronal_pred", ORA, 90 * MIN, "o prezicere pe bară"),
    ("levier", "Rețeaua de levier", "SELECT MAX(ts) FROM levier_umbra", ORA, 90 * MIN, "un multiplicator pe bară"),
    ("reconciliere", "Reconcilierea", "SELECT MAX(ts) FROM reconciliere WHERE mod=?", 0, 2 * ORA, "orară"),
]


def _con(db):
    return sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)


def _ms(v):
    """ts în ms (unele registre scriu secunde)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return int(v if v > 1e11 else v * 1000)


def _f(x, implicit=0.0) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return implicit
    return v if math.isfinite(v) else implicit


def _r(x, n=2):
    return None if x is None else round(float(x), n)


class _Ro:
    """Adaptor read-only cu `.df()` (aceeași interfață ca `Store`, pentru `contabilitate_poarta.cohorta`)."""

    def __init__(self, con):
        self.con = con

    def df(self, sql, params=()):
        return pd.read_sql_query(sql, self.con, params=params)


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _unu(con, sql, params=()):
    try:
        r = con.execute(sql, params).fetchone()
        return None if r is None else r[0]
    except sqlite3.Error:
        return None


def stare_sistem(con, mod: str, acum: int) -> list:
    T = _tabele(con)
    out = []
    for cheie, et, sql, dec, prag, nota in SURSE:
        tab = sql.split(" FROM ")[1].split()[0]
        if tab not in T:
            out.append({"cheie": cheie, "eticheta": et, "sursa": tab, "ts": None, "varsta_min": None,
                        "prag_min": prag // MIN, "stare": "lipsă", "nota": "tabelul nu există"})
            continue
        v = _ms(_unu(con, sql, (mod,) if "?" in sql else ()))
        if v is None:
            out.append({"cheie": cheie, "eticheta": et, "sursa": tab, "ts": None, "varsta_min": None,
                        "prag_min": prag // MIN, "stare": "lipsă", "nota": "niciun rând"})
            continue
        varsta = max(0, acum - (v + dec))
        st = "proaspăt" if varsta <= prag else ("întârziat" if varsta <= 3 * prag else "oprit")
        out.append({"cheie": cheie, "eticheta": et, "sursa": tab, "ts": v, "complet_la": v + dec,
                    "varsta_min": round(varsta / MIN, 1), "prag_min": prag // MIN, "stare": st, "nota": nota})
    return out


def _capital(con, mod: str) -> dict:
    eq = pd.read_sql_query("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts", con, params=(mod,)) \
        if "equity" in _tabele(con) else pd.DataFrame()
    if eq.empty:
        return {"exista": False}
    e = eq["equity"].astype(float)
    varf = e.cummax()
    dd = (varf - e) / varf
    i = int(dd.values.argmax())
    j = int(e.values[: i + 1].argmax())
    return {"exista": True, "ts": _ms(eq["ts"].iloc[-1]), "capital": _r(e.iloc[-1]), "start": _r(e.iloc[0]),
            "varf": _r(varf.iloc[-1]), "varf_ts": _ms(eq["ts"].iloc[int(e.values.argmax())]),
            "scadere_acum_pct": _r(100 * dd.iloc[-1], 2), "scadere_max_pct": _r(100 * dd.iloc[i], 2),
            "scadere_max_de_la": _ms(eq["ts"].iloc[j]), "scadere_max_la": _ms(eq["ts"].iloc[i]),
            "puncte": int(len(e))}


def _costuri(con, mod: str) -> dict:
    T = _tabele(con)
    if "jurnal_contabil" not in T:
        return {"exista": False}
    j = dict(con.execute("SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? GROUP BY tip", (mod,)).fetchall())
    j = {k: _f(v) for k, v in j.items()}
    com = j.get("comision_intrare", 0) + j.get("comision_iesire", 0) + j.get("acoperire_comision", 0)
    fin = j.get("finantare", 0) + j.get("acoperire_finantare", 0)
    brut = j.get("pnl_realizat", 0) + j.get("acoperire_pnl", 0)
    spread = _f(_unu(con, "SELECT SUM(cost_usd) FROM executii WHERE mod=?", (mod,))) if "executii" in T else None
    n_ex = int(_f(_unu(con, "SELECT COUNT(*) FROM executii WHERE mod=?", (mod,)))) if "executii" in T else 0
    net = sum(v for k, v in j.items() if k != "capital_initial")
    return {"exista": True, "ts": _ms(_unu(con, "SELECT MAX(ts) FROM jurnal_contabil WHERE mod=?", (mod,))),
            "comisioane": _r(com), "finantare": _r(fin), "brut_realizat": _r(brut), "net_realizat": _r(net),
            "spread_alunecare": _r(spread), "executii": n_ex,
            "nota": "brutul (pnl_realizat + acoperire_pnl) e la prețul de execuție, deci conține deja spreadul; "
                    "spread + alunecare din `executii.cost_usd` e arătat separat, nu se scade a doua oară"}


def _expunere(pozitii, acoperire, preturi, capital) -> dict:
    lg = sh = risc = 0.0
    n = 0
    for p in pozitii or []:
        sym = p.get("simbol") or p.get("symbol")
        side = _f(p.get("side"), 0.0)
        px = _f((preturi or {}).get(sym), _f(p.get("entry")))
        val = abs(_f(p.get("size"))) * px
        n += 1
        if side > 0:
            lg += val
        else:
            sh += val
        stop = p.get("stop")
        if stop is not None:  # riscul deschis: pierderea până la stopul curent (0 dacă stopul e deja pe profit)
            risc += max(0.0, side * (px - _f(stop)) * abs(_f(p.get("size"))))
    acl = acs = 0.0
    for sym, h in (acoperire or {}).items():
        px = _f((preturi or {}).get(sym), _f(h.get("entry")))
        u = _f(h.get("units"))
        if u > 0:
            acl += u * px
        else:
            acs += -u * px
    cap = _f(capital) or None
    pct = (lambda x: _r(100 * x / cap, 1)) if cap else (lambda x: None)
    bruta, neta = lg + sh + acl + acs, lg - sh + acl - acs
    return {"pozitii": n, "long_usd": _r(lg), "short_usd": _r(sh), "acoperire_long_usd": _r(acl),
            "acoperire_short_usd": _r(acs), "bruta_usd": _r(bruta), "neta_usd": _r(neta),
            "bruta_pct": pct(bruta), "neta_pct": pct(neta), "risc_deschis_usd": _r(risc)}


def _risc(setari, stare, capital, risc_deschis) -> dict:
    s, st = setari or {}, stare or {}
    cap = _f(capital)
    sz, stt = _f(s.get("stop_zilnic_pct"), 3.0), _f(s.get("stop_total_pct"), 10.0)
    inceput = _f(st.get("capital_inceput_zi"), cap) or cap
    varf = _f(st.get(f"maxim_{s.get('mod', 'simulare')}"), _f(s.get("capital_simulare"), cap)) or cap
    prag_zi, prag_tot = inceput * (1 - sz / 100), varf * (1 - stt / 100)  # aceleași praguri ca `Engine.snapshot`
    rpt = _f(s.get("risc_pe_tranzactie_pct"), 1.0)
    return {"stop_zilnic_pct": sz, "stop_total_pct": stt, "inceput_zi": _r(inceput), "varf": _r(varf),
            "prag_zi": _r(prag_zi), "prag_total": _r(prag_tot),
            "ramas_zi_usd": _r(cap - prag_zi), "ramas_total_usd": _r(cap - prag_tot),
            "risc_pe_tranzactie_usd": _r(cap * rpt / 100), "risc_deschis_usd": _r(risc_deschis),
            "limite_active": sz <= 3.0 and stt <= 10.0}


def _executate(con, mod: str, ro) -> dict:
    from . import contabilitate_poarta
    T = _tabele(con)
    coh = contabilitate_poarta.cohorta(ro, mod) if "trades" in T else {}
    ult_primara = None
    if "trades" in T:
        for ts, why in con.execute("SELECT entry_ts, why FROM trades WHERE mode=? ORDER BY entry_ts DESC", (mod,)):
            if not contabilitate_poarta.este_invatare(why):
                ult_primara = _ms(ts)
                break
    n = lambda tab, sql: int(_f(_unu(con, sql))) if tab in T else 0  # noqa: E731
    ev = {"scenarii": n("lab_scenarii", "SELECT COUNT(*) FROM lab_scenarii"),
          "prognoze_scorate": n("acad_scor", "SELECT COUNT(*) FROM acad_scor"),
          "idei_companie": n("comp_oportunitati", "SELECT COUNT(*) FROM comp_oportunitati"),
          "predictii_verificate": n("predictions", "SELECT COUNT(*) FROM predictions WHERE evaluated=1"),
          "tranzactii_laborator": n("lab_tranzactii", "SELECT COUNT(*) FROM lab_tranzactii")}
    ex = {"primare": coh.get("primare", 0), "primare_deschise": coh.get("primare_deschise", 0),
          "primare_long": coh.get("primare_long", 0), "primare_short": coh.get("primare_short", 0),
          "invatare": coh.get("invatare", 0), "invatare_deschise": coh.get("invatare_deschise", 0),
          "acoperire": coh.get("acoperire_ajustari", 0), "studiu": coh.get("studiu_pozitii", 0)}
    tot_ex = ex["primare"] + ex["primare_deschise"] + ex["invatare"] + ex["invatare_deschise"]
    tot_ev = ev["scenarii"] + ev["prognoze_scorate"] + ev["idei_companie"]
    return {"executate": ex, "evaluate": ev, "tranzactii_total": tot_ex, "evaluate_total": tot_ev,
            "evaluate_pe_tranzactie": _r(tot_ev / tot_ex, 0) if tot_ex else None,
            "poarta": {"primare": coh.get("primare", 0), "minim": coh.get("minim_primare", 620),
                       "lipsesc": coh.get("lipsesc"), "long": coh.get("primare_long", 0),
                       "short": coh.get("primare_short", 0), "pnl_long": coh.get("pnl_primare_long"),
                       "pnl_short": coh.get("pnl_primare_short"), "ultima_primara_ts": ult_primara}}


def _probleme(con, mod: str, acum: int) -> dict:
    T = _tabele(con)
    out = {"avertismente_24h": 0, "erori_24h": 0, "ultimele": [], "controale": [], "controale_zi": None,
           "reconciliere": None}
    if "log" in T:
        de_la = (acum - 24 * ORA) // 1000
        for lvl, k in con.execute("SELECT level, COUNT(*) FROM log WHERE ts>=? AND level IN ('warn','error') "
                                  "GROUP BY level", (de_la,)):
            out["avertismente_24h" if lvl == "warn" else "erori_24h"] = int(k)
        vazute = {}
        for ts, lvl, msg in con.execute("SELECT ts, level, msg FROM log WHERE ts>=? AND level IN ('warn','error') "
                                        "ORDER BY ts DESC", (de_la,)):
            cheie = str(msg)[:60]
            if cheie in vazute:
                vazute[cheie]["n"] += 1
                continue
            vazute[cheie] = {"ts": _ms(ts), "nivel": lvl, "mesaj": str(msg)[:160], "n": 1}
        out["ultimele"] = list(vazute.values())[:4]
    if "controale_test" in T:
        zi = _unu(con, "SELECT MAX(zi) FROM controale_test")
        out["controale_zi"] = zi
        for c, nume, rez, exc in con.execute("SELECT control, nume, rezultat, exceptii FROM controale_test WHERE zi=?",
                                             (zi,)):
            if str(rez).startswith("deficien"):
                out["controale"].append({"control": c, "nume": nume, "rezultat": rez, "exceptii": int(_f(exc))})
        out["controale_total"] = int(_f(_unu(con, "SELECT COUNT(*) FROM controale_test WHERE zi=?", (zi,))))
        out["controale"].sort(key=lambda d: int("".join(ch for ch in d["control"] if ch.isdigit()) or 0))
    if "reconciliere" in T:
        r = con.execute("SELECT ts, ok, abatere FROM reconciliere WHERE mod=? ORDER BY ts DESC LIMIT 1", (mod,)).fetchone()
        if r:
            out["reconciliere"] = {"ts": _ms(r[0]), "ok": bool(r[1]), "abatere": _r(r[2], 4)}
    return out


def _experimente(con) -> dict:
    T = _tabele(con)
    out = {"laborator": None, "academie": None}
    if "lab_incercari" in T:
        v = dict(con.execute("SELECT COALESCE(verdict,'—'), COUNT(*) FROM lab_incercari GROUP BY 1").fetchall())
        out["laborator"] = {"total": int(sum(v.values())), "verdicte": v,
                            "ultima_ts": _ms(_unu(con, "SELECT MAX(ts) FROM lab_incercari"))}
    if "acad_trials" in T:
        v = dict(con.execute("SELECT COALESCE(stare,'—'), COUNT(*) FROM acad_trials GROUP BY 1").fetchall())
        out["academie"] = {"total": int(sum(v.values())), "stari": v,
                           "ultima_ts": _ms(_unu(con, "SELECT MAX(COALESCE(decizie_ts, creat_ts)) FROM acad_trials"))}
    return out


def _birouri(companie) -> dict:
    B = [b for b in ((companie or {}).get("birouri") or []) if b.get("contributie_pb") is not None]
    if not B:
        return {"exista": False}
    B = sorted(B, key=lambda b: _f(b.get("contributie_pb")), reverse=True)
    scurt = lambda b: {"desk": b.get("desk"), "nume": b.get("nume"), "contributie_pb": _r(b.get("contributie_pb"), 1),  # noqa: E731
                       "pozitii": b.get("pozitii_evaluate")}
    tot = (companie or {}).get("total") or {}
    return {"exista": True, "sus": [scurt(b) for b in B[:3]], "jos": [scurt(b) for b in B[-3:][::-1]],
            "suma_pb": _r(sum(_f(b.get("contributie_pb")) for b in B), 1),
            "total_companie": tot, "ultimul_ciclu": (companie or {}).get("ultimul_ciclu")}


def _cfo_scurt(con, acum: int):
    """Equity-ul consolidat al companiei (K2, `company.finance.situatie` pe `comp_registru`); lipsă cât registrul nu există."""
    if "comp_registru" not in _tabele(con):
        return None, [{"ce": "equity-ul companiei (cont virtual consolidat)", "de_ce": "K2 (`comp_registru`) nu există încă"},
                      {"ce": "P&L net pe birou în bani", "de_ce": "K2; până atunci, contribuția birourilor în pb din capital"}]
    from .company import finance
    s = finance.situatie(con, acum)
    return ({"equity": s.get("equity"), "net_usd": s.get("net_usd"), "net_pct": s.get("net_pct"),
             "dd_max_pct": s.get("dd_max_pct"), "pozitii": s.get("pozitii_inregistrate"),
             "ts": _ms(_unu(con, "SELECT MAX(scris_la) FROM comp_registru"))}, [])


def pagina(db, mod: str = "simulare", setari: dict = None, stare: dict = None, pozitii=None, acoperire=None,
           preturi: dict = None, companie: dict = None, acum_ms: int = None) -> dict:
    """Pagina CEO. `pozitii`: listă de dict-uri cu simbol, side (+1/−1), size, entry, stop; `acoperire`: {simbol:
    {units, entry}}; `preturi`: {simbol: preț}; `companie`: `radar_companie.raport` (opțional)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum}
    con = _con(db)
    try:
        ro = _Ro(con)
        cap = _capital(con, mod)
        capital = cap.get("capital") if cap.get("exista") else _f((setari or {}).get("capital_simulare"), 0.0)
        exp = _expunere(pozitii, acoperire, preturi, capital)
        out = {"exista": True, "as_of": acum, "mod": mod,
               "capital": cap, "costuri": _costuri(con, mod), "expunere": exp,
               "risc": _risc(setari, stare, capital, exp["risc_deschis_usd"]),
               "executie": _executate(con, mod, ro), "probleme": _probleme(con, mod, acum),
               "experimente": _experimente(con), "birouri": _birouri(companie),
               "sistem": stare_sistem(con, mod, acum)}
        out["cfo"], out["lipsa"] = _cfo_scurt(con, acum)
    finally:
        con.close()
    S = out["sistem"]
    out["sistem_rezumat"] = {k: sum(1 for s in S if s["stare"] == k) for k in ("proaspăt", "întârziat", "oprit", "lipsă")}
    return out


def citeste_supraveghetor(path) -> dict:
    """Ultimul eveniment al supraveghetorului (date/supraveghetor.json), doar citit."""
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        ev = sorted(d.get("evenimente") or [], key=lambda e: e.get("ts", 0))
        u = ev[-1] if ev else {}
        return {"versiune_buna": d.get("versiune_buna"), "cod": d.get("cod"),
                "ultimul": {"ts": _ms(u.get("ts")), "mesaj": str(u.get("msg", ""))[:200]} if u else None,
                "in_proba_pana_la": _ms(d.get("proba_pana_la"))}
    except Exception:
        return {}
