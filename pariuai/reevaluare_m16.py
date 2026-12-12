"""Mandatul 16: alocarea diferențiată și reevaluarea continuă a pozițiilor deschise (numai simulare, profilul M15).

Pentru fiecare poziție, la fiecare reevaluare (bară, știre, ieșire în tick), două întrebări SEPARATE, în USD, pe același orizont:
  1. valoarea CONTINUĂRII: păstrez ce dețin vs lichidez acum;
  2. valoarea SUPLIMENTĂRII: următorul lot la prețul de acum vs alocarea în altă parte / rezervă.

    P(a, s) = capital_net_final(a, s) − capital_lichidabil_acum
    U(a)    = media[P(a)] − λ · media pierderilor din cele mai rele 5% scenarii(a) − κ · incertitudinea estimării(a)
    ΔU(a)   = U(a) − U(PĂSTREAZĂ)

Costurile deja plătite nu se scad din nou; ieșirea cantității deținute costă la fel acum sau mai târziu, deci nu intră în
diferența dintre păstrare și lichidare; un lot NOU plătește intrarea acum și ieșirea mai târziu; o reducere nu plătește nimic
în plus (partea vândută iese acum în loc de mai târziu). Scenariile: randamentele istorice ale pieței pe același orizont
(blocuri de bare închise, fără suprapunere adunată), rescalate la volatilitatea de acum, centrate pe deriva estimată din E_net-ul
deciziei curente pe latura poziției. Coeficienții λ, κ și pragurile zonei de inacțiune sunt fixați în această versiune.

Reguli dure (au prioritate, nu trec prin ΔU): stopul, riscul critic, suspendarea, invalidarea puternică (semnal opus ≥ 0,6 ×
prag cu consens) — pentru ORICE poziție, inclusiv cele de învățare. MĂREȘTE numai cu: dovadă nouă (alt identificator de
eveniment / bară decât la mărirea anterioară), poziție protejată net, fără pierdere curentă (nicio mărire de recuperare),
limita inferioară a ΔU peste prag, iar portofoliul rezultat după execuție în plafoane (verificat de motor)."""
from __future__ import annotations

import json
import math
import time

import numpy as np

VERSIUNE = "reevaluare-m17-sens-1"
LAMBDA = 0.10           # aversiunea la coada adversă (CVaR 5%) — ipoteză inițială, fixată în această versiune
KAPPA = 1.0             # penalizarea incertitudinii estimării (eroarea standard a mediei)
PRAG_MARIRE_USD = 0.50  # zona de inacțiune: limita inferioară a ΔU trebuie să depășească pragul
PRAG_REDUCERE_PB = 5.0     # reducere: continuarea așteptată sub −5 pb din noțional (deteriorare, nu doar risc)
PRAG_INCHIDERE_PB = 20.0   # închidere discreționară: chiar și limita SUPERIOARĂ a continuării sub −20 pb din noțional
Z = 1.0                 # limita inferioară = ΔU − Z × eroarea standard a diferenței
PAS_MARIRE = 0.5        # o mărire = cel mult jumătate din cantitatea curentă (un singur pas confirmat, apoi recalcul)
PAS_REDUCERE = 0.5
FEE, SLIP = 0.0005, 0.0003

SCHEMA = """
CREATE TABLE IF NOT EXISTS m16_episoade (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, trade_id INTEGER, simbol TEXT, versiune_pozitie INTEGER,
  dovada TEXT, actiune TEXT, cantitate REAL, cantitate_tinta REAL, pret REAL, delta_u TEXT, motiv TEXT, versiune TEXT, agent TEXT);
CREATE TABLE IF NOT EXISTS m16_intentii (cheie TEXT PRIMARY KEY, ts INTEGER, trade_id INTEGER, cantitate_inainte REAL, cantitate_tinta REAL, stare TEXT, motiv TEXT);
CREATE TABLE IF NOT EXISTS m16_efecte (episod_id INTEGER PRIMARY KEY, trade_id INTEGER, actiune TEXT, efect_usd REAL, net_tranzactie REAL, scris INTEGER);
"""


def migreaza(con):
    con.executescript(SCHEMA)


def aloca_risc(total: float, ponderi: list, fractii: list) -> list:
    """Alocarea diferențiată: riscul total împărțit după ponderile calculate din date; valoarea poziției = risc / fracția de risc
    (stop + costuri + rezerve). 12 USD cu 3/2/1 și 2,4% / 3,2% / 4% → 250 / 125 / 50 USD (înainte de rotunjire)."""
    s = float(sum(ponderi))
    if s <= 0:
        return [0.0] * len(ponderi)
    return [total * w / s / f for w, f in zip(ponderi, fractii)]


def pondere_din_date(e_net_pb: float, incertitudine: float, cvar_pb: float) -> float:
    """Ponderea de risc dintr-o oportunitate: avantajul net pe unitatea de risc de coadă, redus de incertitudine; zero sub cost."""
    if e_net_pb <= 0:
        return 0.0
    return float(e_net_pb / max(1.0, cvar_pb) * (1.0 - min(0.9, max(0.0, incertitudine))))


def scenarii(randamente: np.ndarray, vol_acum: float | None, deriva: float) -> np.ndarray:
    r = np.asarray(randamente, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 30:
        return np.array([])
    r = r - r.mean()
    sd = r.std()
    if vol_acum and sd > 0:
        r = r * (vol_acum / sd)
    return r + deriva


def scenarii_din_scor(rets, vol, sens, e_net_pb, cost_pb, rata_scor, ore):
    """E_s = s * (mu - rata * ore) - cost. Recuperează mu la nivel de piață.
    evalueaza aplică ulterior sensul și finanțarea curentă o singură dată.
    Scenariile sunt logaritmice, prognoza este randament simplu.
    """
    try:
        e, c, f = float(e_net_pb), float(cost_pb), float(rata_scor)
    except (TypeError, ValueError):
        return np.array([])
    if sens not in (-1, 1) or not np.isfinite([e, c, f, ore]).all() or c < 0:
        return np.array([])
    mu = sens * (e + c) / 1e4 + f * ore
    if mu <= -1 or not np.isfinite(mu):
        return np.array([])
    z = scenarii(rets, vol, 0.0)
    if not z.size or not np.isfinite(z).all():
        return np.array([])
    # Ajustarea mediei după exponentiere previne o asimetrie artificială LONG/SHORT.
    return z + np.log1p(mu) - (np.logaddexp.reduce(z) - np.log(z.size))


def utilitate(P: np.ndarray) -> tuple[float, float]:
    """U = media − λ · CVaR5%(pierderi) − κ · eroarea standard; întoarce (U, eroarea standard)."""
    n = P.size
    if n == 0:
        return float("nan"), float("nan")
    se = float(P.std(ddof=1) / math.sqrt(n)) if n > 1 else float("inf")
    k = max(1, int(math.ceil(0.05 * n)))
    coada = np.sort(P)[:k]
    cvar = float(np.mean(np.maximum(-coada, 0.0)))
    return float(P.mean() - LAMBDA * cvar - KAPPA * se), se


def evalueaza(sens: int, q0: float, pret: float, r_scen: np.ndarray, cost_lat: float, finantare_ora: float = 0.0, ore: float = 6.0,
              pas_marire: float | None = None, pas_reducere: float | None = None) -> dict:
    """ΔU pentru PĂSTREAZĂ / MĂREȘTE / REDU / ÎNCHIDE pe aceleași scenarii; `cost_lat` = costul unei laturi (comision + ½ spread +
    alunecare) ca fracție; finanțarea pe oră, ca fracție, plătită de latura pozitivă (semnul ca la broker)."""
    if r_scen.size == 0:
        return {"valid": False, "motiv": "scenarii insuficiente (sub 30 de randamente pe orizont)"}
    mis = np.expm1(r_scen)
    fin = -sens * finantare_ora * ore

    def P(q, lot_nou):
        return sens * q * pret * mis + q * pret * fin - abs(lot_nou) * pret * 2 * cost_lat
    dm = q0 * (PAS_MARIRE if pas_marire is None else pas_marire)
    dr = q0 * (PAS_REDUCERE if pas_reducere is None else pas_reducere)
    alt = {"pastreaza": P(q0, 0.0), "mareste": P(q0 + dm, dm), "reduce": P(q0 - dr, 0.0), "inchide": np.zeros_like(mis)}
    u = {k: utilitate(v) for k, v in alt.items()}
    out = {"valid": True, "U": {k: round(v[0], 6) for k, v in u.items()}, "pasi": {"mareste": dm, "reduce": dr}}
    for k in ("mareste", "reduce", "inchide"):
        d = alt[k] - alt["pastreaza"]
        se = float(d.std(ddof=1) / math.sqrt(d.size)) if d.size > 1 else 0.0
        du = u[k][0] - u["pastreaza"][0]
        out[k] = {"delta_u": round(du, 6), "limita_inf": round(du - Z * se, 6)}
    pk = alt["pastreaza"]
    se_k = float(pk.std(ddof=1) / math.sqrt(pk.size)) if pk.size > 1 else 0.0
    notional = max(1e-9, q0 * pret)
    out["continuare_vs_lichidare"] = {"medie_usd": round(float(pk.mean()), 6), "eroare_std": round(se_k, 6),
                                      "medie_pb": round(float(pk.mean()) / notional * 1e4, 3),
                                      "limita_sup_pb": round((float(pk.mean()) + Z * se_k) / notional * 1e4, 3)}
    out["suplimentare_lot"] = out["mareste"]["delta_u"]
    return out


def decide(ev: dict, *, protejata_net: bool, pe_pierdere: bool, dovada_noua: bool, date_valide: bool,
           invalidare: bool = False, plafon_ok: bool = True, ultima_reducere_pb: float | None = None) -> tuple[str, str]:
    """O singură acțiune pe reevaluare, apoi recalcul pe noua stare (un pas confirmat)."""
    if invalidare:
        return "inchide", "ipoteza infirmată (semnal opus puternic, cu consens): ieșire imediată, fără a aștepta a doua confirmare"
    if not ev.get("valid") or not date_valide:
        return "pastreaza", "date absente sau nevalide: nicio mărire, poziția rămâne cu protecțiile ei"
    cv = ev["continuare_vs_lichidare"]
    if cv["limita_sup_pb"] < -PRAG_INCHIDERE_PB:
        return "inchide", f"continuarea valorează clar mai puțin decât lichidarea ({cv['medie_pb']:+.1f} pb așteptat, chiar și limita superioară sub −{PRAG_INCHIDERE_PB:.0f} pb)"
    if cv["medie_pb"] < -PRAG_REDUCERE_PB:
        # incertitudinea contează și la reducere: media sub prag, dar limita superioară nu e sub zero → zona de inacțiune
        if cv["limita_sup_pb"] >= 0:
            return "pastreaza", f"deteriorare ({cv['medie_pb']:+.1f} pb) în limita zgomotului: limita superioară {cv['limita_sup_pb']:+.1f} pb nu e negativă"
        # histerezis: o nouă reducere a aceleiași poziții cere o deteriorare suplimentară de cel puțin pragul de reducere
        if ultima_reducere_pb is not None and cv["medie_pb"] > ultima_reducere_pb - PRAG_REDUCERE_PB:
            return "pastreaza", f"deja redusă la {ultima_reducere_pb:+.1f} pb; acum {cv['medie_pb']:+.1f} pb, fără deteriorare nouă peste prag"
        return "reduce", f"continuarea s-a deteriorat ({cv['medie_pb']:+.1f} pb așteptat), dar fără dovadă de invalidare: reducere parțială"
    if ev["mareste"]["limita_inf"] > PRAG_MARIRE_USD:
        if pe_pierdere:
            return "pastreaza", "mărirea ar fi pe o poziție în pierdere: nicio suplimentare de recuperare"
        if not protejata_net:
            return "pastreaza", "poziția nu e protejată net: mărirea așteaptă protecția"
        if not dovada_noua:
            return "pastreaza", "aceeași dovadă a justificat deja o mărire: cere informație independentă"
        if not plafon_ok:
            return "pastreaza", "portofoliul după execuție ar depăși un plafon"
        return "mareste", f"lotul suplimentar aduce {ev['mareste']['delta_u']:+.2f} USD după costuri (limita inferioară peste prag)"
    return "pastreaza", "zona de inacțiune: nicio alternativă nu bate păstrarea după costuri și incertitudine"


def efect_ajustare(sens: int, delta_q: float, pret_ajustare: float, pret_final: float, cost_lat: float) -> float:
    """Efectul net al unei ajustări față de aceeași poziție lăsată în pace până la aceeași ieșire: + = intervenția a câștigat.
    delta_q > 0 = mărire (lot nou: intrare acum, ieșire la final, ambele laturi plătite); < 0 = reducere (partea vândută iese acum
    în loc de final; costul ieșirii e același, deci nu intră)."""
    if delta_q > 0:
        return sens * delta_q * (pret_final - pret_ajustare) - delta_q * (pret_ajustare + pret_final) * cost_lat
    return sens * delta_q * (pret_final - pret_ajustare)


def inregistreaza(con, trade_id, simbol, ver, dovada, actiune, q0, qt, pret, ev, motiv, agent="reevaluare") -> int:
    migreaza(con)
    cur = con.execute("INSERT INTO m16_episoade (ts, trade_id, simbol, versiune_pozitie, dovada, actiune, cantitate, cantitate_tinta, pret, delta_u, "
                      "motiv, versiune, agent) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (int(time.time() * 1000), trade_id, simbol, ver, dovada, actiune, q0, qt, pret, json.dumps(ev, default=float), motiv, VERSIUNE, agent))
    con.commit()
    return cur.lastrowid


def masoara_efecte(con) -> dict:
    """După închidere: efectul fiecărei ajustări EXECUTATE față de poziția lăsată în pace până la aceeași ieșire (comparație
    pereche pe aceeași tranzacție; nu se însumează diferențe suprapuse între tranzacții). Verdictul tranzacției rămâne separat.
    [M17 §4.7] Efectul se calculează din cantitatea și prețul EFECTIV executate (tabelul `executii`, faza reducere / adăugare,
    în cele 2 minute dinaintea episodului), cu comisionul pe lotul executat; o intenție micșorată se măsoară pe partea executată,
    o intenție refuzată sau neexecutată produce efect zero și e marcată „neexecutat”."""
    migreaza(con)
    rows = con.execute("SELECT e.id, e.trade_id, e.actiune, e.cantitate, e.cantitate_tinta, e.pret, t.side, t.exit, e.ts FROM m16_episoade e JOIN trades t "
                       "ON t.id = e.trade_id WHERE t.exit_ts IS NOT NULL AND e.actiune IN ('mareste', 'reduce') AND e.id NOT IN (SELECT episod_id FROM m16_efecte)").fetchall()
    are_executii = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'executii'").fetchone() is not None
    n = 0
    for eid, tid, act, q0, qt, px, side, ex, ts in rows:
        if ex is None or px is None:
            continue
        sens = 1 if str(side).startswith("l") else -1
        faza = "adaugare" if act == "mareste" else "reducere"
        ex_rows = con.execute("SELECT cantitate, pret_executie FROM executii WHERE trade_id = ? AND faza = ? AND ts BETWEEN ? AND ?",
                              (tid, faza, int(ts or 0) - 120_000, int(ts or 0) + 1_000)).fetchall() if are_executii else []
        q_exec = float(sum(float(q) for q, _ in ex_rows))
        eticheta = act
        if q_exec <= 0:
            ef = 0.0
            eticheta = f"{act}:neexecutat"
        else:
            p_exec = float(sum(float(q) * float(p) for q, p in ex_rows) / q_exec)
            dq = q_exec if act == "mareste" else -q_exec
            # prețul executat include deja spreadul și alunecarea: rămâne comisionul (o latură pentru reducere: ieșirea plătea
            # oricum; două laturi pentru mărire: lotul nou intră și iese)
            ef = efect_ajustare(sens, dq, p_exec, float(ex), FEE)
        net = None
        try:
            from .net_complet import net_tranzactie
            net = float(net_tranzactie(con, tid)["net"])
        except Exception:  # noqa: BLE001
            pass
        con.execute("INSERT OR IGNORE INTO m16_efecte VALUES (?,?,?,?,?,?)", (eid, tid, eticheta, ef, net, int(time.time() * 1000)))
        n += 1
    con.commit()
    agg = {a: {"n": c, "efect_usd": round(s or 0, 2)} for a, c, s in con.execute("SELECT actiune, COUNT(*), SUM(efect_usd) FROM m16_efecte GROUP BY actiune")}
    return {"noi": n, "pe_actiune": agg}
