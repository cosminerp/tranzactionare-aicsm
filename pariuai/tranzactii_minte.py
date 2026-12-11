"""[AI] U8 (P-URGENT, Cosmin 8.12): tranzacții „în minte”, la scară, care intră în învățarea rapidă de la U2.

„Să găsim ce a dus la creșteri și la scăderi, să încercăm să intuim viitorul, iar dacă ne-am înșelat, să ne îmbunătățim.”

Fiecare predicție orară a fiecărei voci, pe fiecare piață, devine după 6 h o tranzacție virtuală: latura = semnul vocii
(|semnal| > 0,05, ca pozițiile de studiu), rezultatul = netul scenariului de laborator al aceleiași piețe și bare
(`lab_scenarii`, h = 6): pe mijlocul cotației Kraken, după comision, alunecare, jumătate de spread la intrare și la ieșire
și fundingul realizat. ~30.000 de tranzacții virtuale pe zi (toate vocile), față de ~24 de tranzacții reale.

Învățarea rapidă (U2, 48–72 h): scorul fiecărei voci = netul ei pe bară (o bară = un vot: o știre care mișcă 60 de piețe
nu contează de 60 de ori), mediat pe ultimele 72 h de rezultate cunoscute, cu jumătate din importanță după 24 de bare.
Ponderile U8 = exp(ETA × (scor − cel mai bun scor) / 100 pb), cu 10% egal (nimeni nu dispare); „istoric” nu votează orar.

Ponderile U8 intră în decizie NUMAI prin poartă (ca R2 și R8): pe ultimele 7 zile, bară cu bară, ansamblul refăcut cu
ponderile U8 cunoscute ATUNCI (doar scenarii încheiate înainte de bară) față de ansamblul care a decis, pe aceleași piețe
și aceleași rezultate. Poarta se deschide când: ≥ 48 de bare, diferența medie de net pe bară > 0 cu t ajustat pentru
suprapunerea de 6 h ≥ 2, și numărul de piețe cu |semnal| > 0,05 (deci pozițiile de studiu) nu scade. Se reverifică la
fiecare bară; altfel decizia rămâne exact cea de acum.

Pe copia reală (10.12 17:10 UTC, 80 de bare, 14.059 de perechi piață × bară): toate vocile pierd ~costul (net pe bară
−34,6 … −50,5 pb), ponderile U8 nu bat ansamblul (ETA 1: −43,1 = −43,1 pb, t 0,06; ETA 4: −2,8 pb, t −0,29, și cu 33 de
piețe de studiu mai puțin pe bară) → poarta rămâne închisă, cu cifra ei. Nu schimbă nicio tranzacție, mărime, limită sau
poziție de studiu cât timp e închisă."""
import math

import numpy as np
import pandas as pd

H_BAR = 3_600_000
ORIZONT = 6
PRAG = 0.05             # ca pozițiile de studiu și `brain.PRAG_DIRECTIE`
ORE = 72                # fereastra învățării rapide (U2: 48–72 h)
JUMATATE = 24           # bare: o zi
ETA = 1.0               # 100 pb diferență de net pe bară → pondere × e
PODEA = 0.10            # 10% din pondere împărțit egal
MIN_BARE = 12           # sub atâtea bare cu rezultat, fără ponderi U8
POARTA_ZILE = 7
POARTA_BARE = 48
POARTA_T = 2.0
ANSAMBLU = "ansamblu"


def _voci():
    from .brain import FARA_VOT_ORAR, VOCI
    return list(VOCI), tuple(FARA_VOT_ORAR)


def _tabel(store, nume) -> bool:
    try:
        return bool(store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))
    except Exception:
        return False


def incarca(store, de_la: int, pana_la: int, h: int = ORIZONT) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(predicțiile, scenariile) cu ts în [de_la, pana_la]. Predicțiile: prima copie salvată pe bară × piață × voce
    (cea pe care s-a decis). Scenariile: h = `h`."""
    gol = pd.DataFrame()
    if not (_tabel(store, "predictions") and _tabel(store, "lab_scenarii")):
        return gol, gol
    p = store.df("SELECT id, ts, symbol, voice, signal FROM predictions WHERE horizon = ? AND ts >= ? AND ts <= ? "
                 "ORDER BY id", (int(h), int(de_la), int(pana_la)))
    if p is None or p.empty:
        return gol, gol
    p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
    s = store.df("SELECT ts, symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? AND ts <= ?",
                 (int(h), int(de_la), int(pana_la)))
    if s is None or s.empty:
        return p, gol
    s = s[np.isfinite(s["net_long_pb"].astype(float)) & np.isfinite(s["net_short_pb"].astype(float))]
    return p, s.drop_duplicates(["ts", "symbol"], keep="first")


def tranzactii(p: pd.DataFrame, s: pd.DataFrame) -> pd.DataFrame:
    """O tranzacție virtuală pe fiecare (bară, piață, voce) cu |semnal| > PRAG și scenariu încheiat:
    ts, symbol, voice, side, net_pb."""
    if p is None or p.empty or s is None or s.empty:
        return pd.DataFrame(columns=["ts", "symbol", "voice", "side", "net_pb"])
    x = p[pd.to_numeric(p["signal"], errors="coerce").abs() > PRAG].merge(s, on=["ts", "symbol"], how="inner")
    side = np.sign(x["signal"].astype(float).to_numpy())
    net = np.where(side > 0, x["net_long_pb"].astype(float), x["net_short_pb"].astype(float))
    return pd.DataFrame({"ts": x["ts"].astype("int64").to_numpy(), "symbol": x["symbol"].to_numpy(),
                         "voice": x["voice"].to_numpy(), "side": side.astype(int), "net_pb": net})


def pe_bara(tr: pd.DataFrame) -> pd.DataFrame:
    """Netul mediu pe bară al fiecărei voci (o bară = un vot): index ts, coloane voci."""
    if tr is None or tr.empty:
        return pd.DataFrame()
    return tr.groupby(["ts", "voice"])["net_pb"].mean().unstack("voice").sort_index()


def scor(pb: pd.DataFrame, t_ms: int, bar: int = H_BAR, h: int = ORIZONT, ore: int = ORE,
         jumatate: int = JUMATATE) -> dict:
    """Scorul U8 al fiecărei voci la momentul `t_ms`: doar barele al căror rezultat se știa (ts + (h + 1) · bară ≤ t),
    din ultimele `ore` ore de rezultate; media ponderată cu 0,5^(vârstă / jumătate). {voce: (scor_pb, bare)}."""
    if pb is None or pb.empty:
        return {}
    ts = pb.index.to_numpy("int64")
    gata = ts + (int(h) + 1) * int(bar)
    m = (gata <= int(t_ms)) & (gata > int(t_ms) - int(ore) * int(bar))
    x = pb[m]
    if x.empty:
        return {}
    varsta = (int(t_ms) - (x.index.to_numpy("int64") + (int(h) + 1) * int(bar))) / float(bar)
    w = 0.5 ** (varsta / float(jumatate))
    out = {}
    for v in x.columns:
        y = x[v].to_numpy(float)
        ok = np.isfinite(y)
        if ok.any():
            out[str(v)] = (float(np.sum(y[ok] * w[ok]) / np.sum(w[ok])), int(ok.sum()))
    return out


def ponderi(sc: dict, eta: float = ETA, min_bare: int = MIN_BARE) -> dict | None:
    """Ponderile U8 din scoruri: exp(eta × (scor − max) / 100), 10% egal, „istoric” 0. Vocile fără scor (tac) primesc
    mediana scorurilor. None sub `min_bare` bare cu rezultat."""
    voci, fara = _voci()
    activ = [v for v in voci if v not in fara]
    cu = {v: sc[v][0] for v in activ if v in sc and sc[v][1] >= 1}
    if not cu or max(sc[v][1] for v in cu) < int(min_bare):
        return None
    med = float(np.median(list(cu.values())))
    s = {v: cu.get(v, med) for v in activ}
    mx = max(s.values())
    raw = {v: math.exp(float(eta) * (s[v] - mx) / 100.0) for v in activ}
    tot = sum(raw.values())
    w = {v: (1 - PODEA) * raw[v] / tot + PODEA / len(activ) for v in activ}
    w.update({v: 0.0 for v in voci if v not in activ})
    tot = sum(w.values())
    return {v: float(w[v] / tot) for v in voci}


def _t_ajustat(d: np.ndarray, h: int = ORIZONT) -> float:
    d = np.asarray(d, float)
    d = d[np.isfinite(d)]
    if len(d) < 3 or float(np.std(d, ddof=1)) == 0.0:
        return float("nan")
    return float(np.mean(d) / (np.std(d, ddof=1) / math.sqrt(max(len(d) / float(h), 1.0))))


def poarta(p: pd.DataFrame, s: pd.DataFrame, pb: pd.DataFrame, acum_ms: int, bar: int = H_BAR, h: int = ORIZONT,
           zile: int = POARTA_ZILE, eta: float = ETA) -> dict:
    """Walk-forward pe barele din ultimele `zile` cu rezultat cunoscut la `acum_ms`: ansamblul refăcut cu ponderile U8
    de ATUNCI față de ansamblul salvat (cel care a decis), pe aceleași piețe și rezultate."""
    from .brain import _combina
    voci, _ = _voci()
    rez = {"deschisa": False, "bare": 0, "zile": int(zile), "eta": float(eta), "prag_t": POARTA_T,
           "min_bare": POARTA_BARE}
    if p is None or p.empty or s is None or s.empty:
        rez["motiv"] = "fără predicții sau scenarii încheiate"
        return rez
    V = p.pivot_table(index=["ts", "symbol"], columns="voice", values="signal", aggfunc="first")
    if ANSAMBLU not in V.columns:
        rez["motiv"] = "fără ansamblul salvat"
        return rez
    M = V.join(s.set_index(["ts", "symbol"]), how="inner")
    t_ms = M.index.get_level_values(0).to_numpy("int64")
    M = M[(t_ms + (int(h) + 1) * int(bar) <= int(acum_ms)) & (t_ms >= int(acum_ms) - int(zile) * 86_400_000)]
    linii = []
    for b, X in M.groupby(level=0, sort=True):
        w = ponderi(scor(pb, int(b), bar, h), eta)
        if w is None:
            continue
        vv = X.droplevel(0).reindex(columns=voci).apply(pd.to_numeric, errors="coerce").fillna(0.0)
        _, _, comb, _ = _combina(vv, w)
        s_u8 = comb.clip(-1, 1).to_numpy(float)
        s_cur = pd.to_numeric(X[ANSAMBLU], errors="coerce").fillna(0.0).to_numpy(float)
        nl, ns = X["net_long_pb"].to_numpy(float), X["net_short_pb"].to_numpy(float)
        a = np.abs(s_u8) > PRAG
        c = np.abs(s_cur) > PRAG
        net_u8 = float(np.mean(np.where(s_u8 > 0, nl, ns)[a])) if a.any() else float("nan")
        net_cur = float(np.mean(np.where(s_cur > 0, nl, ns)[c])) if c.any() else float("nan")
        linii.append((int(b), net_u8, net_cur, int(a.sum()), int(c.sum())))
    if not linii:
        rez["motiv"] = "nicio bară cu ponderi U8 (prea puține rezultate)"
        return rez
    L = pd.DataFrame(linii, columns=["ts", "net_u8", "net_cur", "n_u8", "n_cur"])
    d = (L["net_u8"] - L["net_cur"]).to_numpy(float)
    d = d[np.isfinite(d)]
    t = _t_ajustat(d, h)
    rez.update({"bare": int(len(L)), "net_u8_pb": round(float(L["net_u8"].mean()), 1),
                "net_acum_pb": round(float(L["net_cur"].mean()), 1),
                "dif_pb": round(float(np.mean(d)), 2) if len(d) else None,
                "t_ajustat": round(t, 2) if t == t else None,
                "piete_u8": round(float(L["n_u8"].mean()), 1), "piete_acum": round(float(L["n_cur"].mean()), 1)})
    motive = []
    if len(L) < POARTA_BARE:
        motive.append(f"{len(L)} bare < {POARTA_BARE}")
    if not (len(d) and np.mean(d) > 0 and t == t and t >= POARTA_T):
        motive.append(f"diferența {rez['dif_pb']} pb, t {rez['t_ajustat']} (cere > 0 și t ≥ {POARTA_T})")
    if float(L["n_u8"].mean()) < float(L["n_cur"].mean()):
        motive.append("ar tăia piețe cu |semnal| > 0,05 (pozițiile de studiu)")
    rez["deschisa"] = not motive
    rez["motiv"] = "; ".join(motive) if motive else "ponderile U8 bat ansamblul pe date nevăzute"
    return rez


def raport(store, acum_ms: int, bar: int = H_BAR, h: int = ORIZONT) -> dict:
    """O dată pe bară, din `brain.learn_from_outcomes`: tranzacțiile virtuale pe voci (24 h și 72 h de rezultate),
    ponderile U8 de acum și poarta. Doar trecutul (rezultate încheiate până la `acum_ms`). Nu scrie nimic."""
    acum_ms = int(acum_ms)
    de_la = acum_ms - (POARTA_ZILE * 24 + ORE + 2 * (h + 1)) * int(bar)
    p, s = incarca(store, de_la, acum_ms, h)
    tr = tranzactii(p, s)
    if len(tr):
        tr = tr[tr["ts"].to_numpy("int64") + (int(h) + 1) * int(bar) <= acum_ms]
    pb = pe_bara(tr)
    out = {"orizont": int(h), "prag": PRAG, "ore": ORE, "jumatate_bare": JUMATATE, "voci": {}}
    for ore in (24, ORE):
        x = tr[tr["ts"].to_numpy("int64") + (int(h) + 1) * int(bar) > acum_ms - ore * int(bar)] if len(tr) else tr
        out[f"tranzactii_{ore}h"] = int(len(x))
        for v, g in (x.groupby("voice") if len(x) else []):
            gb = g.groupby("ts")["net_pb"].mean()
            out["voci"].setdefault(str(v), {})[f"{ore}h"] = {
                "n": int(len(g)), "bare": int(len(gb)), "net_pb": round(float(g["net_pb"].mean()), 1),
                "net_pe_bara_pb": round(float(gb.mean()), 1), "pe_plus_pct": round(100.0 * float((g["net_pb"] > 0).mean()), 1),
                "long_pct": round(100.0 * float((g["side"] > 0).mean()), 1)}
    sc = scor(pb, acum_ms, bar, h)
    out["scor_pb"] = {v: round(a, 1) for v, (a, _) in sc.items()}
    w = ponderi(sc)
    out["ponderi"] = {v: round(x, 4) for v, x in w.items()} if w else None
    out["poarta"] = poarta(p, s, pb, acum_ms, bar, h)
    out["ultima_bara"] = int(tr["ts"].max()) if len(tr) else None
    return out
