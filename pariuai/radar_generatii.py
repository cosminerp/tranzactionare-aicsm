"""[RADAR] M11 (mandatul „Generația următoare”): generațiile care concurează, pe aceleași bare și cu aceleași costuri.

Fiecare sursă de preziceri e pusă în aceleași condiții, numai din memorie (nu schimbă nicio decizie, tranzacție, poziție
de studiu sau limită):
    existenta   = „ansamblu”, semnalul care decide azi;
    candidati   = umbrele care cer să-l înlocuiască: rangul AI (D2, „ansamblu_rang”), ponderile pe context (R8,
                  „ansamblu_context”), rețeaua orară care crește singură (`neuronal_pred`); rețeaua la minut are alt
                  orizont (60 min), deci apare doar cu cifrele ei, fără comparație pe 6 h;
    experti     = fiecare voce singură (trend, revenire, maeștri, model complet, relații, știri, 15 ani);
    comparatori = simpli (toate LONG; impuls 6 h; întoarcere 6 h) și aleatori (aceleași bare, același număr de
                  tranzacții pe latură, alese la întâmplare).

Regula, aceeași pentru toți: pe fiecare bară verificată, dintre piețele tranzacționabile (spread < 1%, volum 24 h ≥
250k USD, ca U1), LONG pe primele K după scor (numai peste mediana scorului pe bară) și SHORT pe ultimele K (numai sub
mediană); intrare pe mark-ul înregistrat la decizie, ieșire pe mark-ul de la +6 h (fără mark, închiderea); net = mișcarea
în sensul ales − costul real (comision 2×5 pb + alunecare 2×3 pb + jumătate din spreadul la intrare și la ieșire) +
fundingul pe 6 h.

Cifrele cerute de mandat, pe fiecare rând: profit net pe tranzacție (±95% grupat pe blocuri de 6 h), diferența față de
generația existentă pe barele comune (pereche, bară cu bară), percentila față de aleator, IC (Spearman pe bară, față de
restul pieței), precizia LONG / SHORT, frecvența (tranzacții pe zi), costul mediu, câștigul cumulat și scăderea maximă
(capitalul împărțit pe 6 cohorte care se suprapun), robustețea (t, % bare pe plus), timpul de antrenare și datele
independente (prezicerile sunt salvate înainte de rezultat, deci toate sunt pe date nevăzute).
Fără informații din viitor: o bară intră numai după ce există bara de la +6 h; impulsul folosește doar prețurile de până
la decizie."""
import math
import time

import json
import numpy as np
import pandas as pd

from .radar_laborator import statistica, _semn

H = 3_600_000
ORIZONT = 6
FEE_PB, SLIP_PB = 5.0, 3.0          # pe sens, ca în cost.py / broker.py / radar_retea.py
SPREAD_MAX = 0.01
VOLUM_MIN = 250_000.0
K = 5
ORE = 168                           # o săptămână de bare verificate
REPETARI = 400                      # extrageri aleatoare pentru comparatorul aleator
SEED = 20261209
FEREASTRA = 24                      # generațiile în timp: ferestre de 24 h ...
PAS = 6                             # ... mutate cu 6 h, aliniate la ultima bară verificată
FERESTRE_MAX = 16                   # cele mai noi 16 ferestre (4 zile de pași), ca tabelul să încapă în ecran
BARE_MIN = 12                       # o fereastră cu mai puțin de 12 bare verificate (aplicația oprită) nu se arată
N_MIN_LIDER = 20                    # liderul unei ferestre: cel puțin 20 de tranzacții, pe cel puțin jumătate din bare

EXISTENTA = ("ansamblu", "Generația existentă: ansamblul care decide")
CANDIDATI = (("ansamblu_rang", "Rangul AI (D2, umbră)"),
             ("ansamblu_context", "Ponderi pe context (R8, umbră)"),
             ("retea", "Rețeaua orară care crește singură (umbră)"))
EXPERTI = (("trend", "Trend"), ("revenire", "Revenire"), ("maestri", "Maeștri"), ("ml", "Model complet"),
           ("relatii", "Relații"), ("stiri", "Știri"), ("istoric", "15 ani"))
SIMPLI = (("toate_long", "Toate LONG (direcția pieței)"), ("impuls6", "Impuls 6 h (simplu)"),
          ("intoarcere6", "Întoarcere 6 h (simplu)"))


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _exista(store, tabel: str) -> bool:
    try:
        return not store.df("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tabel,)).empty
    except Exception:
        return False


def _baza(store, t0: int):
    """Piața × bara: cotația la decizie și la +6 h, costul real, fundingul, mișcarea față de restul pieței, impulsul 6 h."""
    ir = store.df("SELECT ts, symbol, mark, spread, funding, vol24 FROM inregistrari WHERE ts >= ? ORDER BY ts",
                  (int(t0 - (ORIZONT + 1) * H),)).drop_duplicates(["ts", "symbol"], keep="first")
    cd = store.df("SELECT ts, symbol, c FROM candles WHERE ts >= ?", (int(t0 - (ORIZONT + 1) * H),))
    u = store.df("SELECT MAX(ts) AS m FROM candles")
    ultima = int(u["m"].iloc[0]) if not u.empty and u["m"].iloc[0] is not None else 0
    if ir.empty:
        return pd.DataFrame(), ultima
    for k in ("mark", "spread", "funding", "vol24"):
        ir[k] = pd.to_numeric(ir[k], errors="coerce")
    cd["c"] = pd.to_numeric(cd["c"], errors="coerce")
    d = ir.merge(cd, on=["ts", "symbol"], how="left")
    # ieșirea: mark-ul înregistrat la +6 h; fără el (aplicația oprită), închiderea lumânării de la +6 h, ca în radar_retea
    px = ir[["ts", "symbol", "mark", "spread"]]
    d = d.merge(px.rename(columns={"mark": "mark_out", "spread": "s_out"}).assign(ts=lambda x: x["ts"] - ORIZONT * H),
                on=["ts", "symbol"], how="left")
    d = d.merge(cd.rename(columns={"c": "c_out"}).assign(ts=lambda x: x["ts"] - ORIZONT * H), on=["ts", "symbol"], how="left")
    d = d.merge(px[["ts", "symbol", "mark"]].rename(columns={"mark": "mark_ant"}).assign(ts=lambda x: x["ts"] + ORIZONT * H),
                on=["ts", "symbol"], how="left")
    d = d.merge(cd.rename(columns={"c": "c_ant"}).assign(ts=lambda x: x["ts"] + ORIZONT * H), on=["ts", "symbol"], how="left")
    d = d[d["ts"] >= t0].copy()
    are_mark = (d["mark"] > 0) & (d["mark_out"] > 0)
    are_c = (d["c"] > 0) & (d["c_out"] > 0)
    d["pe_mark"] = are_mark
    d["brut_pb"] = np.where(are_mark, (d["mark_out"] / d["mark"].where(d["mark"] > 0, 1.0) - 1.0) * 1e4,
                            np.where(are_c, (d["c_out"] / d["c"].where(d["c"] > 0, 1.0) - 1.0) * 1e4, np.nan))
    # [M23 §4.1] universul se fixează numai din ce se știa la decizie (bară maturizată după timp, lichiditate, cost);
    # un randament viitor zero rămâne zero, iar un rezultat absent rămâne în univers marcat, nu elimină candidatul
    d["matur"] = d["ts"] + ORIZONT * H <= ultima
    # impulsul: numai prețuri de până la decizie (mark-ul barei și cel de acum 6 h; fără mark, închiderile)
    ant_m = (d["mark"] > 0) & (d["mark_ant"] > 0)
    ant_c = (d["c"] > 0) & (d["c_ant"] > 0)
    d["impuls6"] = np.where(ant_m, d["mark"] / d["mark_ant"].where(d["mark_ant"] > 0, 1.0) - 1.0,
                            np.where(ant_c, d["c"] / d["c_ant"].where(d["c_ant"] > 0, 1.0) - 1.0, np.nan))
    d["lichid"] = (d["spread"] >= 0) & (d["spread"] < SPREAD_MAX) & (d["vol24"] >= VOLUM_MIN) & (d["mark"] > 0)
    s_in = d["spread"].where(d["spread"] >= 0)
    s_out = d["s_out"].where(d["s_out"] >= 0).fillna(s_in)
    d["cost_pb"] = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
    d["fund_long_pb"] = -d["funding"].fillna(0.0) * ORIZONT * 1e4
    d = d[d["matur"] & d["lichid"] & d["cost_pb"].notna()].copy()
    d["rezultat_lipsa"] = d["brut_pb"].isna()
    med = d.groupby("ts")["brut_pb"].median()
    d["rel_pb"] = d["brut_pb"] - d["ts"].map(med)
    d["net_long"] = d["brut_pb"] - d["cost_pb"] + d["fund_long_pb"]
    d["net_short"] = -d["brut_pb"] - d["cost_pb"] - d["fund_long_pb"]
    d["ts"] = d["ts"].astype("int64")
    return d[["ts", "symbol", "pe_mark", "brut_pb", "rel_pb", "cost_pb", "net_long", "net_short", "impuls6", "rezultat_lipsa"]], ultima


def sha_selectie(numar_sau_chei) -> str:
    """Amprenta selecției (chei fixe ts, simbol, sens), calculată înainte de a atașa rezultatele."""
    import hashlib
    return hashlib.sha256(json.dumps(sorted(numar_sau_chei), separators=(",", ":")).encode()).hexdigest()[:16]


def _scoruri(store, t0: int, baza: pd.DataFrame) -> dict:
    """{cheie: DataFrame(ts, symbol, scor)} pentru toate sursele care au preziceri în fereastră."""
    out = {}
    p = store.df("SELECT id, ts, symbol, voice, signal FROM predictions WHERE ts >= ? AND horizon = ?", (int(t0), ORIZONT))
    if not p.empty:
        p = p.sort_values("id").drop_duplicates(["ts", "symbol", "voice"], keep="first")   # prima copie a barei
        p["signal"] = pd.to_numeric(p["signal"], errors="coerce")
        p["ts"] = p["ts"].astype("int64")
        for v, g in p.groupby("voice"):
            out[str(v)] = g[["ts", "symbol"]].assign(scor=g["signal"].to_numpy())
    if _exista(store, "neuronal_pred"):
        q = store.df("SELECT ts, symbol, pred FROM neuronal_pred WHERE ts >= ?", (int(t0),))
        if not q.empty:
            q = q.drop_duplicates(["ts", "symbol"], keep="first")
            q["ts"] = q["ts"].astype("int64")
            out["retea"] = q[["ts", "symbol"]].assign(scor=pd.to_numeric(q["pred"], errors="coerce").to_numpy())
    if not baza.empty:
        out["impuls6"] = baza[["ts", "symbol"]].assign(scor=baza["impuls6"].to_numpy())
        out["intoarcere6"] = baza[["ts", "symbol"]].assign(scor=-baza["impuls6"].to_numpy())
    return out


def _alege(g: pd.DataFrame, k: int):
    """Primele K peste mediana scorului (LONG) și ultimele K sub mediană (SHORT): o voce care tace (scor egal) nu alege."""
    g = g[np.isfinite(g["scor"])]
    if len(g) < 2:
        return g.iloc[0:0], g.iloc[0:0]
    m = float(g["scor"].median())
    return g[g["scor"] > m].nlargest(k, "scor"), g[g["scor"] < m].nsmallest(k, "scor")


class _Aleator:
    """Tranzacții alese la întâmplare pe aceleași bare, cu același număr pe latură (numere aleatoare comune)."""

    def __init__(self, baza: pd.DataFrame, rep: int = REPETARI, seed: int = SEED):
        self.rep = int(rep)
        self.rng = np.random.default_rng(seed)
        # [M23] un rezultat absent contează 0 (la fel ca la sursa comparată), ca tragerile să nu depindă de rezultat
        self.bare = {int(ts): (g["net_long"].fillna(0.0).to_numpy(float), g["net_short"].fillna(0.0).to_numpy(float),
                               g["brut_pb"].fillna(0.0).to_numpy(float)) for ts, g in baza.groupby("ts")}
        self._chei = {}

    def _ordine(self, ts: int, latura: int):
        c = (ts, latura)
        if c not in self._chei:
            m = len(self.bare[ts][0])
            self._chei[c] = np.argsort(self.rng.random((self.rep, m)), axis=1)
        return self._chei[c]

    def sume(self, numar: dict):
        """numar = {ts: (nL, nS)} → pe fiecare repetare: suma netului, numărul, LONG urcate, SHORT coborâte."""
        tot = np.zeros(self.rep)
        n = 0
        lu = np.zeros(self.rep)
        sd = np.zeros(self.rep)
        nl = ns = 0
        for ts, (a, b) in numar.items():
            if ts not in self.bare:
                continue
            netL, netS, brut = self.bare[ts]
            m = len(netL)
            a, b = min(int(a), m), min(int(b), m)
            if a:
                o = self._ordine(ts, 1)[:, :a]
                tot += netL[o].sum(axis=1)
                lu += (brut[o] > 0).sum(axis=1)
                nl += a
            if b:
                o = self._ordine(ts, -1)[:, :b]
                tot += netS[o].sum(axis=1)
                sd += (brut[o] < 0).sum(axis=1)
                ns += b
            n += a + b
        return tot, n, lu, nl, sd, ns


def _drawdown(pe_bara: pd.Series, bare: list):
    """Capitalul împărțit pe 6 cohorte (o bară nouă la fiecare oră, ținută 6 h), fiecare cohortă egal pe tranzacțiile ei:
    randamentul barei = netul mediu / 6. Întoarce câștigul cumulat și scăderea maximă, în % din capital."""
    r = pd.Series(0.0, index=sorted(bare))
    r.loc[pe_bara.index] = pe_bara.to_numpy() / ORIZONT
    eq = r.cumsum() / 100.0
    if eq.empty:
        return None, None
    dd = float((eq.cummax().clip(lower=0.0) - eq).max())
    return _r(float(eq.iloc[-1]), 2), _r(dd, 2)


def _evalueaza(baza: pd.DataFrame, sc: pd.DataFrame, k: int, toate_long: bool = False) -> dict:
    """Tranzacțiile virtuale ale unei surse pe barele verificate, cu cifrele mandatului."""
    if toate_long:
        d = baza.assign(scor=1.0)
    else:
        d = baza.merge(sc, on=["ts", "symbol"], how="inner")
    tr, ics, numar, chei = [], [], {}, []
    for ts, g in d.groupby("ts"):
        if toate_long:
            L, S = g, g.iloc[0:0]
        else:
            L, S = _alege(g, k)
            gi = g[np.isfinite(g["scor"])]
            if len(gi) >= 10 and gi["scor"].nunique() > 1:
                ics.append(float(gi["scor"].rank().corr(gi["rel_pb"].rank())))
        if len(L) + len(S) == 0:
            continue
        numar[int(ts)] = (len(L), len(S))
        for sens, part in ((1, L), (-1, S)):
            chei += [(int(ts), str(x), sens) for x in part["symbol"]]
            if len(part):
                net = (part["net_long"] if sens > 0 else part["net_short"]).fillna(0.0)
                tr.append(pd.DataFrame({"ts": int(ts), "sens": sens, "net": net.to_numpy(float),
                                        "nimerit": (sens * part["brut_pb"] > 0).to_numpy(),
                                        "cost": part["cost_pb"].to_numpy(float)}))
    T = pd.concat(tr, ignore_index=True) if tr else pd.DataFrame(columns=["ts", "sens", "net", "nimerit", "cost"])
    st = statistica(T["net"].to_numpy(float), (T["ts"].to_numpy("int64") + ORIZONT * H))
    se = st.pop("_se", None)
    bare_src = sorted(int(x) for x in d["ts"].unique())
    pe_bara = T.groupby("ts")["net"].mean() if len(T) else pd.Series(dtype=float)
    cum, dd = _drawdown(pe_bara, bare_src) if len(bare_src) else (None, None)
    L, S = T[T["sens"] == 1], T[T["sens"] == -1]
    zile = len(bare_src) / 24.0 if bare_src else 0.0
    ics_f = [x for x in ics if np.isfinite(x)]
    return {"n": st["n"], "bare": len(bare_src), "bare_cu_tranzactii": int(len(numar)),
            "pb": st["pb"], "ic95": st["ic95"], "mediana": st["mediana"], "plus_pct": st["plus_pct"],
            "blocuri": st["blocuri"], "semn": _semn(st),
            "t": _r(st["pb"] / se, 2) if (se and st["pb"] is not None) else None,
            "bare_plus_pct": _r(100.0 * float((pe_bara > 0).mean()), 0) if len(pe_bara) else None,
            "ic": _r(float(np.mean(ics_f)), 4) if ics_f else None,
            "ic_plus_pct": _r(100.0 * float(np.mean([x > 0 for x in ics_f])), 0) if ics_f else None,
            "long_n": int(len(L)), "long_nimerit_pct": _r(100.0 * float(L["nimerit"].mean())) if len(L) else None,
            "long_pb": _r(float(L["net"].mean())) if len(L) else None,
            "short_n": int(len(S)), "short_nimerit_pct": _r(100.0 * float(S["nimerit"].mean())) if len(S) else None,
            "short_pb": _r(float(S["net"].mean())) if len(S) else None,
            "pe_zi": _r(st["n"] / zile, 0) if zile else None,
            "cost_pb": _r(float(T["cost"].mean())) if len(T) else None,
            "cumulat_pct": cum, "scadere_max_pct": dd,
            "sha_selectie": sha_selectie(chei),
            "fara_rezultat": int(d.loc[d["ts"].isin(list(numar)), "rezultat_lipsa"].sum()) if "rezultat_lipsa" in d else 0,
            "_pe_bara": pe_bara, "_numar": numar}


def _fata_de(a: pd.Series, b: pd.Series) -> dict:
    """Diferența pe barele comune, bară cu bară (netul mediu al barei), ±95% grupat pe blocuri de 6 h."""
    comune = a.index.intersection(b.index)
    if not len(comune):
        return {"bare": 0, "pb": None, "ic95": None, "semn": 0}
    dif = (a.loc[comune] - b.loc[comune]).to_numpy(float)
    st = statistica(dif, np.asarray(comune, dtype="int64") + ORIZONT * H)
    st.pop("_se", None)
    return {"bare": int(len(comune)), "pb": st["pb"], "ic95": st["ic95"], "semn": _semn(st)}


def _in_timp(rez: dict, randuri: list, baza: pd.DataFrame, al: "_Aleator", k: int,
             fereastra: int = FEREASTRA, pas: int = PAS, max_ferestre: int = FERESTRE_MAX) -> dict:
    """Generațiile în timp: aceeași regulă și aceleași costuri, pe ferestre glisante de `fereastra` ore (pas `pas` ore),
    ca să se vadă când se schimbă clasamentul. Pe fiecare fereastră și sursă: netul pe tranzacție, percentila față de
    aleator (aceleași bare, același număr pe latură, numai barele ferestrei) și diferența față de generația existentă
    (bară cu bară, pe barele comune). Fereastra se termină la o bară de decizie deja verificată (bara de la +6 h există),
    deci nu folosește nimic din viitor. Adaugă pe fiecare rând `in_timp` (o celulă pe fereastră) și `stabilitate`."""
    bare = sorted(int(x) for x in baza["ts"].unique())
    out = {"fereastra_ore": int(fereastra), "pas_ore": int(pas), "bare_min": BARE_MIN, "ferestre": [], "schimbari_lider": 0}
    if not bare:
        return out
    setb = np.asarray(bare, dtype="int64")
    ends = []
    e = bare[-1]
    while e - (fereastra - 1) * H >= bare[0]:
        lo = e - (fereastra - 1) * H
        nb = int(((setb >= lo) & (setb <= e)).sum())
        if nb >= BARE_MIN:
            ends.append((lo, e, nb))
        e -= pas * H
    ends = ends[:max_ferestre][::-1]                     # cele mai noi, apoi în ordinea timpului
    ex = rez.get(EXISTENTA[0])
    numar_k = {int(ts): (min(k, len(g)), min(k, len(g))) for ts, g in baza.groupby("ts")}
    for lo, e, nb in ends:
        nm = {t: v for t, v in numar_k.items() if lo <= t <= e}
        tot, n, *_ = al.sume(nm)
        f = {"de_la": int(lo), "pana_la": int(e), "bare": nb}
        if n:
            medii = tot / n
            f["aleator_pb"] = _r(float(medii.mean()))
            f["aleator_lo"] = _r(float(np.percentile(medii, 2.5)))
            f["aleator_hi"] = _r(float(np.percentile(medii, 97.5)))
        out["ferestre"].append(f)
    lideri = [None] * len(ends)
    for r in randuri:
        ev = rez.get(r["cheie"])
        if ev is None or r["rol"] == "aleator":
            continue
        pe_bara, numar = ev["_pe_bara"], ev["_numar"]
        celule = []
        st = {"ferestre": 0, "plus": 0, "peste_aleator": 0, "sub_aleator": 0, "bate_existenta": 0, "cu_existenta": 0}
        for i, (lo, e, nb) in enumerate(ends):
            nm = {t: v for t, v in numar.items() if lo <= t <= e}
            ntr = int(sum(a + b for a, b in nm.values()))
            if not ntr:
                celule.append(None)
                continue
            idx = [t for t in pe_bara.index if lo <= int(t) <= e and int(t) in nm]
            suma = float(sum(float(pe_bara.loc[t]) * (nm[int(t)][0] + nm[int(t)][1]) for t in idx))
            pb = suma / ntr
            c = {"pb": _r(pb), "n": ntr}
            if r["cheie"] != "toate_long":           # toate LONG = exact extragerea aleatoare
                tot, n, *_ = al.sume(nm)
                if n:
                    c["percentila"] = _r(100.0 * float((tot / n < pb).mean()), 0)
            if ex is not None and r["cheie"] != EXISTENTA[0]:
                a = pe_bara[(pe_bara.index >= lo) & (pe_bara.index <= e)]
                b = ex["_pe_bara"][(ex["_pe_bara"].index >= lo) & (ex["_pe_bara"].index <= e)]
                com = a.index.intersection(b.index)
                if len(com):
                    c["fata_de_existenta"] = _r(float((a.loc[com] - b.loc[com]).mean()))
            celule.append(c)
            st["ferestre"] += 1
            st["plus"] += int(pb > 0)
            p = c.get("percentila")
            st["peste_aleator"] += int(p is not None and p >= 97.5)
            st["sub_aleator"] += int(p is not None and p <= 2.5)
            if c.get("fata_de_existenta") is not None:
                st["cu_existenta"] += 1
                st["bate_existenta"] += int(c["fata_de_existenta"] > 0)
            if r["rol"] in ("candidat", "expert", "simplu") and ntr >= N_MIN_LIDER and 2 * len(nm) >= nb:
                if lideri[i] is None or pb > lideri[i][1]:
                    lideri[i] = (r["cheie"], pb, r["nume"])
        ult = next((c for c in reversed(celule) if c), None)
        st["ultima_pb"] = ult["pb"] if ult else None
        st["ultima_percentila"] = ult.get("percentila") if ult else None
        r["in_timp"] = celule
        r["stabilitate"] = st
    for f, l in zip(out["ferestre"], lideri):
        f["lider"] = l[0] if l else None
        f["lider_nume"] = l[2] if l else None
        f["lider_pb"] = _r(l[1]) if l else None
    lz = [f["lider"] for f in out["ferestre"] if f.get("lider")]
    out["schimbari_lider"] = int(sum(1 for a, b in zip(lz, lz[1:]) if a != b))
    return out


def _antrenare(store) -> dict:
    """Ultima antrenare a creierului (vocile și ansamblul): de la „Antrenez creierul” până la modelul salvat."""
    out = {"creier_s": None, "creier_randuri": None, "creier_ts": None}
    try:
        m = store.df("SELECT ts, n_rows FROM models ORDER BY version DESC LIMIT 1")
        if m.empty:
            return out
        tm = int(m["ts"].iloc[0])
        lg = store.df("SELECT MAX(ts) AS t FROM log WHERE ts <= ? AND msg LIKE 'Antrenez creierul%'", (tm,))
        t0 = lg["t"].iloc[0] if not lg.empty else None
        out["creier_ts"] = tm * 1000
        out["creier_randuri"] = int(m["n_rows"].iloc[0] or 0)
        if t0 is not None and 0 <= tm - int(t0) < 6 * 3600:
            out["creier_s"] = int(tm - int(t0))
    except Exception:
        pass
    return out


def _retea_info(store, tabel: str) -> dict:
    if not _exista(store, tabel):
        return {}
    h = store.df(f"SELECT * FROM {tabel} ORDER BY ts DESC LIMIT 1")
    if h.empty:
        return {}
    u = h.iloc[0]
    return {"ts": int(u["ts"]), "neuroni": int(u["neuroni"] or 0), "secunde": _r(u["secunde"], 1),
            "randuri": int(u["randuri"] or 0), "ic_validare": _r(u["ic_validare"], 4),
            "ic_live_24h": _r(u["ic_live_24h"], 4), "n_live_24h": int(u["n_live_24h"] or 0)}


def raport(store, now_ms: int = None, k: int = K, ore: int = ORE, repetari: int = REPETARI) -> dict:
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0 = now_ms - (int(ore) + ORIZONT) * H
    out = {"exista": False, "k": int(k), "ore": int(ore), "repetari": int(repetari), "spread_max_pct": SPREAD_MAX * 100,
           "volum_min": VOLUM_MIN, "randuri": [], "existenta": EXISTENTA[0], "minut": None, "antrenare": None}
    baza, ultima = _baza(store, t0)
    out["ultima_bara"] = ultima or None
    out["antrenare"] = _antrenare(store)
    rt = _retea_info(store, "neuronal_istoric")
    m1 = _retea_info(store, "neuronal_istoric_1m")
    if m1:
        npred = 0
        if _exista(store, "neuronal_pred_1m"):
            q = store.df("SELECT COUNT(*) AS n FROM neuronal_pred_1m WHERE ts >= ?", (int(now_ms - 24 * H),))
            npred = int(q["n"].iloc[0]) if not q.empty else 0
        m1["preziceri_24h"] = npred
        out["minut"] = m1
    if baza.empty:
        return out
    out["exista"] = True
    out["bare"] = int(baza["ts"].nunique())
    out["de_la"], out["pana_la"] = int(baza["ts"].min()), int(baza["ts"].max())
    out["pe_mark_pct"] = _r(100.0 * float(baza["pe_mark"].mean()), 0)
    out["piete_pe_bara"] = _r(float(baza.groupby("ts").size().mean()), 0)
    sc = _scoruri(store, t0, baza)
    al = _Aleator(baza, repetari)
    ant = out["antrenare"] or {}

    lista = [("existenta", EXISTENTA[0], EXISTENTA[1])]
    lista += [("candidat", c, n) for c, n in CANDIDATI]
    lista += [("expert", c, n) for c, n in EXPERTI]
    lista += [("simplu", c, n) for c, n in SIMPLI]
    rez = {}
    for rol, cheie, nume in lista:
        if cheie == "toate_long":
            e = _evalueaza(baza, None, k, toate_long=True)
        elif cheie in sc:
            e = _evalueaza(baza, sc[cheie], k)
        else:
            rez[cheie] = None
            out["randuri"].append({"rol": rol, "cheie": cheie, "nume": nume, "n": 0, "bare": 0,
                                   "stare": "încă fără preziceri verificate"})
            continue
        rez[cheie] = e
        r = {"rol": rol, "cheie": cheie, "nume": nume, **{a: b for a, b in e.items() if not a.startswith("_")}}
        # față de aleator: aceleași bare, același număr pe latură
        if e["_numar"]:
            tot, n, lu, nl, sd, ns = al.sume(e["_numar"])
            if n:
                medii = tot / n
                r["aleator_pb"] = _r(float(medii.mean()))
                r["aleator_lo"] = _r(float(np.percentile(medii, 2.5)))
                r["aleator_hi"] = _r(float(np.percentile(medii, 97.5)))
                if e["pb"] is not None and cheie != "toate_long":     # toate LONG = exact extragerea aleatoare
                    r["percentila"] = _r(100.0 * float((medii < e["pb"]).mean()), 0)
        # antrenarea și datele independente
        if cheie == "retea" and rt:
            r["antrenare_s"], r["antrenare_randuri"] = rt.get("secunde"), rt.get("randuri")
            r["ic_validare"] = rt.get("ic_validare")
            r["neuroni"] = rt.get("neuroni")
        elif cheie in ("ansamblu", "ansamblu_rang", "ansamblu_context", "ml", "trend", "revenire", "relatii", "stiri",
                       "maestri"):
            r["antrenare_s"], r["antrenare_randuri"] = ant.get("creier_s"), ant.get("creier_randuri")
        out["randuri"].append(r)
    # față de generația existentă, pe barele comune
    ex = rez.get(EXISTENTA[0])
    for r in out["randuri"]:
        e = rez.get(r["cheie"])
        if ex is None or e is None or r["cheie"] == EXISTENTA[0]:
            continue
        f = _fata_de(e["_pe_bara"], ex["_pe_bara"])
        r["fata_de_existenta"] = f
        if r["rol"] in ("candidat", "expert", "simplu"):
            if f["semn"] > 0 and (r.get("percentila") or 0) >= 97.5:
                r["verdict"] = "mai bun"
            elif f["semn"] < 0:
                r["verdict"] = "mai slab"
            else:
                r["verdict"] = "nedovedit"
    # aleatorul ca rând propriu: K pe latură pe fiecare bară verificată
    numar = {int(ts): (min(k, len(g)), min(k, len(g))) for ts, g in baza.groupby("ts")}
    tot, n, lu, nl, sd, ns = al.sume(numar)
    if n:
        medii = tot / n
        out["randuri"].append({"rol": "aleator", "cheie": "aleator", "nume": f"Aleator ({repetari} extrageri, {k}+{k} pe bară)",
                               "n": int(n), "bare": len(numar), "bare_cu_tranzactii": len(numar),
                               "pb": _r(float(medii.mean())), "aleator_lo": _r(float(np.percentile(medii, 2.5))),
                               "aleator_hi": _r(float(np.percentile(medii, 97.5))),
                               "long_nimerit_pct": _r(100.0 * float(lu.mean()) / nl) if nl else None,
                               "short_nimerit_pct": _r(100.0 * float(sd.mean()) / ns) if ns else None,
                               "pe_zi": _r(n / (len(numar) / 24.0), 0),
                               "cost_pb": _r(float(baza["cost_pb"].mean()))})
    # generațiile în timp: ferestre glisante de 24 h, ca să se vadă când se schimbă clasamentul
    try:
        out["in_timp"] = _in_timp(rez, out["randuri"], baza, al, k)
    except Exception as e:                                  # panoul rămâne întreg chiar dacă fereastra nu se poate face
        out["in_timp"] = {"eroare": str(e)[:200], "ferestre": []}
    # clasamentul după net (doar candidații și experții cu ≥ 30 de tranzacții)
    cand = [r for r in out["randuri"] if r["rol"] in ("candidat", "expert") and (r.get("n") or 0) >= 30 and r.get("pb") is not None]
    if cand:
        b = max(cand, key=lambda r: r["pb"])
        out["cel_mai_bun"] = {"cheie": b["cheie"], "nume": b["nume"], "pb": b["pb"], "ic95": b.get("ic95"),
                              "percentila": b.get("percentila"), "verdict": b.get("verdict")}
    if ex is not None:
        out["existenta_pb"] = ex["pb"]
        out["existenta_ic95"] = ex["ic95"]
    return out
