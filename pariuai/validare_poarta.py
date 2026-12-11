"""[LAB] U7: poarta pentru bani reali, statistică, nu calendar (Cosmin, 8.12.2026; protocol C, „Validarea statistică
și testul înainte de bani reali” și „Deflated Sharpe, putere și criteriul final”).

Condițiile statistice, toate obligatorii, pe randamentele zilnice nete ale contului (R_d = E_d / E_(d-1) − 1, zile UTC
încheiate; ziua în curs nu intră):
  P1  minimum 30 de zile observate;
  P2  limita inferioară 95% a câștigului zilnic mediu > 0: bootstrap staționar, bloc mediu 5 zile, 10.000 de replici
      (`validare.lcb_bootstrap`);
  P3  aceeași limită, valabilă și când poarta se verifică în fiecare zi: secvența de încredere asimptotică unilaterală
      (Waudby-Smith, Arbour, Sinha, Kennedy, Ramdas, „Time-uniform central limit theory and asymptotic confidence
      sequences”, Prop. C.1), cu varianța pe termen lung HAC (Bartlett, L = 5) pentru zile dependente (Ge și Liu,
      „Time-uniform dependent central limit theory”, 2026). O limită fixă de 95% verificată zilnic, fără dată finală,
      deschide poarta din noroc mult mai des decât 5% (protocolul: „verificarea periodică la nesfârșit mărește riscul de
      fals succes”); secvența nu;
  P4  Deflated Sharpe ≥ 0,95 cu toate încercările din registrul comun al aplicației (M9: `validare_registru`);
  P5  piața a trecut prin cel puțin o perioadă de creștere și una de scădere (blocuri de 7 zile, BTC ≥ +2% / ≤ −2%),
      contul a fost pe profit în cel puțin una din fiecare, iar câștigul însumat pe fiecare tip e peste zero.
Raportul spune zilnic cât mai lipsește: pe fiecare condiție, cifra de acum, pragul și zilele estimate dacă media și
deviația zilnică observate rămân aceleași (un avantaj mare deschide poarta mai repede, unul mic mai târziu, unul ≤ 0
niciodată). Numai calcul pe trecut, numai citire din baza de date; nimic din viitor.
Cerințele protocolului (90 de zile, 620 de tranzacții primare, MDD < 7%) rămân în `engine._gate_real`, lângă acestea."""
import math

import numpy as np
import pandas as pd

from . import validare

ZILE_MIN = 30
ALFA = 0.05
DSR_MIN = validare.DSR_MIN
T_TINTA = 90            # ziua la care secvența de încredere e cea mai strânsă (data finală a protocolului)
HAC_L = 5
PERIOADA_ZILE = 7
PRAG_PIATA = 0.02       # BTC ≥ +2% într-un bloc de 7 zile = creștere; ≤ −2% = scădere; altfel lateral
ORIZONT_MAX = 3650      # dincolo de 10 ani estimarea nu mai înseamnă nimic


# ---------- serii ----------
def randamente_cont(eq: pd.DataFrame, start: float = validare.START_EQ) -> pd.Series:
    """Randamentele zilnice nete din `equity` (ts în secunde, equity): închiderea fiecărei zile UTC încheiate.
    Prima zi se raportează la capitalul de pornire; ziua în curs (ultima din serie) nu intră."""
    if eq is None or eq.empty:
        return pd.Series(dtype=float)
    d = eq.assign(zi=pd.to_datetime(eq["ts"], unit="s", utc=True).dt.strftime("%Y-%m-%d"))
    e = d.groupby("zi")["equity"].last().astype(float).sort_index()
    if len(e) < 2:
        return pd.Series(dtype=float)
    e = e.iloc[:-1]  # ziua în curs nu e încheiată
    return validare.randamente_zilnice(e, start)


def btc_zilnic(c: pd.DataFrame) -> pd.Series:
    """Închiderea zilnică UTC a BTC din lumânările orare (ts în ms, c)."""
    if c is None or c.empty:
        return pd.Series(dtype=float)
    z = c.assign(zi=pd.to_datetime(c["ts"], unit="ms", utc=True).dt.strftime("%Y-%m-%d"))
    return z.sort_values("ts").groupby("zi")["c"].last().astype(float)


# ---------- P3: secvența de încredere (valabilă la orice zi de verificare) ----------
def sigma_lunga(x) -> float:
    """Deviația pe termen lung (HAC Bartlett, L = 5), niciodată sub deviația simplă (prudent la autocorelație negativă)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    if T < 2:
        return float("nan")
    u = x - x.mean()
    g0 = float(u @ u) / T
    om = g0
    for k in range(1, min(HAC_L, T - 1) + 1):
        om += 2 * (1 - k / (HAC_L + 1)) * float(u[k:] @ u[:-k]) / T
    return math.sqrt(max(om, g0))


def rho_optim(t_tinta: float = T_TINTA, alfa: float = ALFA) -> float:
    """ρ care face secvența cea mai strânsă la ziua t* (Waudby-Smith et al., ec. 76, cu α → 2α pentru o singură latură)."""
    a = 2 * alfa
    return math.sqrt((-2 * math.log(a) + math.log(-2 * math.log(a) + 1)) / t_tinta)


def latime_cs(t: int, alfa: float = ALFA, t_tinta: float = T_TINTA) -> float:
    """Lățimea unilaterală, în unități de deviație: √(2(tρ²+1)/(t²ρ²) · log(1 + √(tρ²+1)/(2α)))."""
    if t < 1:
        return float("inf")
    r2 = rho_optim(t_tinta, alfa) ** 2
    return math.sqrt(2 * (t * r2 + 1) / (t * t * r2) * math.log(1 + math.sqrt(t * r2 + 1) / (2 * alfa)))


def lcb_secventa(x, alfa: float = ALFA, t_tinta: float = T_TINTA) -> float:
    """Limita inferioară (1 − α) valabilă simultan pentru toate zilele: media − σ_lungă · lățimea(t)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan")
    return float(x.mean() - sigma_lunga(x) * latime_cs(len(x), alfa, t_tinta))


# ---------- estimările „cât mai lipsește” (avantajul de acum, presupus neschimbat) ----------
def zile_pentru_secventa(mu: float, sig: float, t0: int) -> int:
    if not (np.isfinite(mu) and np.isfinite(sig)) or mu <= 0:
        return None
    if sig <= 0:
        return max(t0, 1)
    for t in range(max(t0, 2), ORIZONT_MAX + 1):
        if mu > sig * latime_cs(t):
            return t
    return None


def zile_pentru_lcb(mu: float, sig: float) -> int:
    """Limita fixă de 95% (normală, cu σ pe termen lung): T = (1,645·σ/μ)²."""
    if not (np.isfinite(mu) and np.isfinite(sig)) or mu <= 0:
        return None
    t = int(math.ceil((1.645 * sig / mu) ** 2)) if sig > 0 else 2
    return t if t <= ORIZONT_MAX else None


def zile_pentru_dsr(x, n: int) -> int:
    """Ziua de la care PSR(SR; SR*(N, 1/√T)) ≥ 0,95, cu Sharpe-ul, asimetria și kurtosis de acum."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return None
    sr = validare.sharpe_zi(x)
    if not np.isfinite(sr) or sr <= 0:
        return None
    u = x - x.mean()
    m2 = float((u ** 2).mean())
    g3 = float((u ** 3).mean()) / m2 ** 1.5 if m2 > 0 else 0.0
    g4 = float((u ** 4).mean()) / m2 ** 2 if m2 > 0 else 3.0
    den = 1.0 - g3 * sr + (g4 - 1.0) * sr * sr / 4.0
    if den <= 0:
        return None
    z = validare._phi_inv(DSR_MIN)
    for t in range(max(len(x), 3), ORIZONT_MAX + 1):
        ref = validare.sr_prag(int(n), 1.0 / math.sqrt(t))
        if (sr - ref) * math.sqrt(t - 1) / math.sqrt(den) >= z:
            return t
    return None


# ---------- P5: perioadele de piață ----------
def perioade_piata(r: pd.Series, btc: pd.Series, zile: int = PERIOADA_ZILE, prag: float = PRAG_PIATA) -> list:
    """Blocuri consecutive de `zile` zile încheiate, de la prima zi a contului. Mișcarea pieței: BTC de la închiderea
    zilei dinaintea blocului la închiderea ultimei zile; câștigul contului: produsul randamentelor din bloc."""
    out = []
    if r is None or r.empty or btc is None or btc.empty:
        return out
    zi = list(r.index)
    for k in range(len(zi) // zile):
        bloc = zi[k * zile:(k + 1) * zile]
        ante = btc[btc.index < bloc[0]]
        fin = btc[btc.index <= bloc[-1]]
        if ante.empty or fin.empty or fin.index[-1] < bloc[0]:
            continue
        b = float(fin.iloc[-1]) / float(ante.iloc[-1]) - 1.0
        c = float(np.prod(1.0 + r.loc[bloc].to_numpy(float))) - 1.0
        tip = "creștere" if b >= prag else ("scădere" if b <= -prag else "lateral")
        out.append({"de_la": bloc[0], "pana_la": bloc[-1], "btc_pct": round(b * 100, 2), "cont_pct": round(c * 100, 3),
                    "tip": tip})
    return out


def _verifica_perioade(per: list) -> dict:
    sus = [p for p in per if p["tip"] == "creștere"]
    jos = [p for p in per if p["tip"] == "scădere"]
    ok_sus = bool(sus) and any(p["cont_pct"] > 0 for p in sus) and sum(p["cont_pct"] for p in sus) > 0
    ok_jos = bool(jos) and any(p["cont_pct"] > 0 for p in jos) and sum(p["cont_pct"] for p in jos) > 0
    return {"cresteri": len(sus), "scaderi": len(jos), "cresteri_profit": sum(p["cont_pct"] > 0 for p in sus),
            "scaderi_profit": sum(p["cont_pct"] > 0 for p in jos),
            "cresteri_pct": round(sum(p["cont_pct"] for p in sus), 3), "scaderi_pct": round(sum(p["cont_pct"] for p in jos), 3),
            "ok": ok_sus and ok_jos, "ok_cresteri": ok_sus, "ok_scaderi": ok_jos}


# ---------- verdictul ----------
def _lipsa(t, T):
    """Textul „cât mai lipsește” pentru o condiție neîndeplinită: zilele estimate sau motivul."""
    return "; nu se deschide la avantajul de acum" if t is None else f"; mai lipsesc ~{max(int(t) - int(T), 0)} zile"


def evalueaza(r: pd.Series, btc: pd.Series, n_incercari: int, reps: int = validare.REPLICI) -> dict:
    """Condițiile U7 pe randamentele zilnice `r` (index = zi „AAAA-LL-ZZ”), cu N încercări pentru DSR."""
    r = (r if r is not None else pd.Series(dtype=float)).dropna()
    x = r.to_numpy(float)
    T = int(len(x))
    n = max(int(n_incercari or 1), 1)
    mu = float(x.mean()) if T else float("nan")
    sig = sigma_lunga(x) if T >= 2 else float("nan")
    lb = validare.lcb_bootstrap(x, validare.BLOC, reps) if T >= 2 else float("nan")
    lcs = lcb_secventa(x) if T >= 2 else float("nan")
    d = validare.dsr(x, n) if T >= 3 else {"dsr": float("nan"), "sr_zi": float("nan"), "sr_prag": float("nan")}
    per = perioade_piata(r, btc)
    vp = _verifica_perioade(per)
    t_lcb, t_cs, t_dsr = zile_pentru_lcb(mu, sig), zile_pentru_secventa(mu, sig, T), zile_pentru_dsr(x, n)
    ok_lb = bool(np.isfinite(lb) and lb > 0)
    ok_cs = bool(np.isfinite(lcs) and lcs > 0)
    ok_dsr = bool(np.isfinite(d["dsr"]) and d["dsr"] >= DSR_MIN)

    def pct(v):
        return "—" if not np.isfinite(v) else f"{v * 100:+.3f}%/zi"

    cond = [
        {"cod": "P1", "cerinta": f"Minimum {ZILE_MIN} de zile observate",
         "valoare": f"{T} zile" + ("" if T >= ZILE_MIN else f"; mai lipsesc {ZILE_MIN - T} zile"),
         "ok": T >= ZILE_MIN, "zile_estimate": max(ZILE_MIN, T)},
        {"cod": "P2", "cerinta": "Câștig zilnic peste zero cu 95% încredere (bootstrap pe blocuri de 5 zile)",
         "valoare": pct(lb) + ("" if ok_lb else _lipsa(t_lcb, T)),
         "ok": ok_lb, "zile_estimate": t_lcb},
        {"cod": "P3", "cerinta": "Aceeași limită, valabilă și la verificarea zilnică (secvență de încredere)",
         "valoare": pct(lcs) + ("" if ok_cs else _lipsa(t_cs, T)),
         "ok": ok_cs, "zile_estimate": t_cs},
        {"cod": "P4", "cerinta": f"Nu e noroc ≥ 95% (Deflated Sharpe, {n} încercări în registru)",
         "valoare": ("—" if not np.isfinite(d["dsr"]) else f"{d['dsr'] * 100:.0f}%")
                    + ("" if ok_dsr else _lipsa(t_dsr, T)),
         "ok": ok_dsr, "zile_estimate": t_dsr},
        {"cod": "P5", "cerinta": "O perioadă de creștere și una de scădere a pieței trecute cu profit",
         "valoare": f"creșteri {vp['cresteri_profit']}/{vp['cresteri']} pe profit ({vp['cresteri_pct']:+.2f}%), "
                    f"scăderi {vp['scaderi_profit']}/{vp['scaderi']} ({vp['scaderi_pct']:+.2f}%)",
         "ok": vp["ok"], "zile_estimate": None},
    ]
    trecut = all(c["ok"] for c in cond)
    zl = [c["zile_estimate"] for c in cond if c["cod"] in ("P1", "P2", "P3", "P4")]
    est = None if any(z is None for z in zl) else int(max(zl))
    lipsa = [c["cod"] for c in cond if not c["ok"]]
    if trecut:
        rez = "Poarta statistică (U7) e îndeplinită."
    elif est is None:
        rez = (f"Poarta statistică: lipsesc {', '.join(lipsa)}. La avantajul de acum ({pct(mu)}, {T} zile) nu se "
               f"deschide: câștigul zilnic mediu trebuie să fie peste zero.")
    else:
        rez = (f"Poarta statistică: lipsesc {', '.join(lipsa)}. Dacă avantajul de acum ({pct(mu)}) se păstrează, "
               f"se deschide în ~{max(est - T, 0)} zile (ziua {est})"
               + ("; plus o perioadă de creștere și una de scădere trecute cu profit." if not vp["ok"] else "."))
    return {"trecut": trecut, "zile": T, "medie_zi_pct": None if not np.isfinite(mu) else round(mu * 100, 4),
            "sigma_lunga_zi_pct": None if not np.isfinite(sig) else round(sig * 100, 4),
            "lcb95_bootstrap_pct": None if not np.isfinite(lb) else round(lb * 100, 4),
            "lcb95_secventa_pct": None if not np.isfinite(lcs) else round(lcs * 100, 4),
            "dsr": None if not np.isfinite(d["dsr"]) else round(float(d["dsr"]), 4), "n_incercari": n,
            "conditii": cond, "perioade": per, "zile_estimate_deschidere": est, "cat_mai_lipseste": rez}


def n_incercari_citire(store) -> int:
    """N pentru DSR, numai citire: registrul laboratorului; dacă nu există încă, încercările de dinainte.
    M9 (rularea 25): cel puțin registrul comun al tuturor încercărilor aplicației (`validare_registru.n_comun`)."""
    try:
        n = max(int(store.query("SELECT COUNT(*) FROM lab_incercari")[0][0]), len(validare.INCERCARI_ISTORICE))
    except Exception:
        n = len(validare.INCERCARI_ISTORICE)
    try:
        from . import validare_registru
        n = max(n, int(validare_registru.n_comun(store)["n"]))
    except Exception:
        pass
    return n


def btc_din_store(store) -> pd.Series:
    try:
        c = store.df("SELECT ts, c FROM candles WHERE symbol='BTC/USD:USD' ORDER BY ts")
    except Exception:
        return pd.Series(dtype=float)
    return btc_zilnic(c)


def din_store(store, mod: str = "simulare", start: float = validare.START_EQ, reps: int = validare.REPLICI) -> dict:
    """Poarta U7 pentru contul principal, citită din baza aplicației."""
    eq = store.df("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts", (mod,))
    return evalueaza(randamente_cont(eq, start), btc_din_store(store), n_incercari_citire(store), reps)


def pe_brat(x: pd.Series, btc: pd.Series, n: int, reps: int = 2000) -> dict:
    """Varianta compactă pentru un braț al laboratorului (raportul orar): ce lipsește și în câte zile."""
    v = evalueaza(x, btc, n, reps)
    return {"trecut": v["trecut"], "lipsesc": [c["cod"] for c in v["conditii"] if not c["ok"]],
            "lcb95_secventa_pct": v["lcb95_secventa_pct"], "zile_estimate_deschidere": v["zile_estimate_deschidere"]}
