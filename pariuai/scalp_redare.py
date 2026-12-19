"""[TAI-SCALP-01 §4, §6] Convenția de cost și redarea cronologică pentru cercetarea de scalping.

Numai cercetare și simulare: modulul nu importă nimic din broker, bursă sau rețea și nu poate trimite ordine.
Biblioteca standard; zecimale exacte (Decimal) la bani, ca rotunjirea să se facă numai la raportare.

Convenții (secțiunea 4 a mandatului):
  s = +1 LONG, −1 SHORT; q > 0 în unități ale activului (după multiplicator); 1 pb = 0,0001 din noțional.
  N = q × P_intrare;  brut = s × q × (P_ieșire − P_intrare);  comisioane = Σ |q_i × p_i| × rata_i;
  net = brut − comisioane + finanțare_netă_încasată − alte costuri;  net_pb = 10.000 × net / N.
  Când se pornește de la prețurile EFECTIVE de execuție, spreadul și alunecarea sunt deja în preț: nu se mai scad o dată.
  Un spread LIPSĂ nu este un spread ZERO: lipsa se propagă ca „necunoscut” (None), nu se înlocuiește cu o valoare.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal as D

PB = D("0.0001")
MAKER_PB, TAKER_PB = D(2), D(5)          # reper Kraken Pro Futures, treapta 1 (19.12.2026) — nu dovada taxei contului


def _d(x):
    return x if isinstance(x, D) else D(str(x))


# ───────────────────────────── costuri ─────────────────────────────
def cost_aprox_pb(fee_in, fee_out, slip_in, slip_out, spread_in, spread_out):
    """Estimare din mijlocul cotației, două ordine agresive: comisioane + alunecări + jumătate din fiecare spread COMPLET.
    Întoarce None dacă vreun spread lipsește (necunoscut ≠ zero)."""
    if spread_in is None or spread_out is None:
        return None
    return _d(fee_in) + _d(fee_out) + _d(slip_in) + _d(slip_out) + (_d(spread_in) + _d(spread_out)) / 2


def e_net_pb(s, miscare_mid_pb, cost_pb, funding_pb=0, alte_pb=0):
    """E_net ≈ s × E[Δmid] − cost + finanțare − alte; None dacă nu se cunoaște costul."""
    if cost_pb is None:
        return None
    return int(s) * _d(miscare_mid_pb) - _d(cost_pb) + _d(funding_pb) - _d(alte_pb)


def miscare_necesara_pb(cost_pb, tinta_usd, notional_usd):
    """Mișcarea favorabilă care lasă `tinta_usd` net la noționalul dat."""
    return _d(cost_pb) + D(10000) * _d(tinta_usd) / _d(notional_usd)


def rezultat(s, executii_intrare, executii_iesire, funding_usd=0, alte_usd=0, multiplicator=1):
    """Rezultatul din prețuri efective. Execuții = listă de (cantitate, preț, rată_comision). Intrarea și ieșirea pot fi parțiale;
    cantitatea rămasă deschisă se întoarce separat și NU produce rezultat."""
    s = int(s)
    m = _d(multiplicator)
    qi = sum((_d(q) for q, _p, _r in executii_intrare), D(0)) * m
    qo = sum((_d(q) for q, _p, _r in executii_iesire), D(0)) * m
    if qi <= 0:
        return {"notional": D(0), "brut": D(0), "comisioane": D(0), "net": D(0), "net_pb": None, "cantitate_inchisa": D(0), "ramas": D(0)}
    if qo > qi:
        raise ValueError("ieșirea depășește intrarea: întoarcerea poziției se face ca tranzacție separată")
    p_in = sum((_d(q) * m * _d(p) for q, p, _r in executii_intrare), D(0)) / qi
    com_in = sum((abs(_d(q) * m * _d(p)) * _d(r) for q, p, r in executii_intrare), D(0))
    com_out = sum((abs(_d(q) * m * _d(p)) * _d(r) for q, p, r in executii_iesire), D(0))
    brut = sum((s * _d(q) * m * (_d(p) - p_in) for q, p, _r in executii_iesire), D(0))
    com = com_in * (qo / qi) + com_out            # comisionul de intrare al părții încă deschise rămâne în sarcina ei
    notional = qo * p_in
    net = brut - com + _d(funding_usd) - _d(alte_usd)
    return {"notional": notional, "pret_intrare": p_in, "brut": brut, "comisioane": com, "comisioane_intrare_total": com_in, "net": net,
            "net_pb": (D(10000) * net / notional) if notional > 0 else None, "cantitate_inchisa": qo, "ramas": qi - qo}


def finantare_usd(s, notional_usd, rate_pe_ora, ore):
    """Finanțarea NETĂ ÎNCASATĂ: la rată pozitivă LONG plătește (negativ), SHORT încasează (pozitiv). `rate_pe_ora` poate fi o listă
    de (rată, ore) când rata se schimbă în timpul poziției; orele pot fi fracționare (15 s = 15/3600 h)."""
    if isinstance(rate_pe_ora, (list, tuple)):
        return sum((-int(s) * _d(notional_usd) * _d(r) * _d(h) for r, h in rate_pe_ora), D(0))
    return -int(s) * _d(notional_usd) * _d(rate_pe_ora) * _d(ore)


def ore_din_secunde(secunde) -> D:
    """Fracțiunea de oră exactă: 15 s = 1/240 h. Fără int() (care ar tăia la zero)."""
    return _d(secunde) / D(3600)


# ───────────────────────────── ordine ─────────────────────────────
@dataclass
class Cotatie:
    ts: float
    bid: D | None
    ask: D | None
    bid_cant: D | None = None
    ask_cant: D | None = None
    niveluri_bid: list = field(default_factory=list)      # [(preț, cantitate)] dincolo de primul nivel, de la cel mai bun în jos
    niveluri_ask: list = field(default_factory=list)

    @property
    def valida(self) -> bool:
        return self.bid is not None and self.ask is not None and self.bid > 0 and self.ask > 0 and self.bid <= self.ask

    @property
    def mid(self):
        return (self.bid + self.ask) / 2 if self.valida else None

    @property
    def spread_pb(self):
        return (self.ask - self.bid) / self.mid / PB if self.valida else None      # None = necunoscut, nu zero


def executa_taker(s, q, cot: Cotatie, rata=TAKER_PB * PB, consumat: dict | None = None):
    """Ordin agresiv: LONG cumpără la ask, SHORT vinde la bid, coborând pe niveluri pentru cantitatea cerută.
    `consumat` ține minte ce au luat deja alte ordine simulate din aceeași cotație (același volum nu se dă de două ori).
    Întoarce (execuții, cantitate_neexecutată). Fără adâncime cunoscută nu se inventează lichiditate."""
    if not cot.valida:
        return [], _d(q)
    q = _d(q)
    parte = "ask" if int(s) > 0 else "bid"
    niv = [((cot.ask, cot.ask_cant) if parte == "ask" else (cot.bid, cot.bid_cant))] + list(cot.niveluri_ask if parte == "ask" else cot.niveluri_bid)
    ex, ramas = [], q
    for pret, cant in niv:
        if ramas <= 0:
            break
        if cant is None:
            break                                       # adâncime necunoscută: ne oprim aici
        cheie = (parte, _d(pret))
        liber = _d(cant) - (consumat.get(cheie, D(0)) if consumat is not None else D(0))
        if liber <= 0:
            continue
        iau = min(ramas, liber)
        ex.append((iau, _d(pret), _d(rata)))
        ramas -= iau
        if consumat is not None:
            consumat[cheie] = consumat.get(cheie, D(0)) + iau
    return ex, ramas


@dataclass
class OrdinLimita:
    s: int
    q: D
    pret: D
    pus_la: float
    post_only: bool = False
    expira_la: float | None = None
    anulat_la: float | None = None            # momentul la care anularea ajunge la bursă (cererea + întârzierea)
    in_fata: D = D(0)                         # cantitatea aflată înaintea noastră la coadă (scenariul de coadă)
    executat: list = field(default_factory=list)
    stare: str = "nou"                        # nou → activ → executat / parțial / anulat / expirat / respins

    @property
    def ramas(self) -> D:
        return self.q - sum((x[0] for x in self.executat), D(0))


def primeste_limita(o: OrdinLimita, cot: Cotatie, rata_taker=TAKER_PB * PB, consumat=None):
    """Sosirea la bursă. Un ordin limită care trece de cealaltă parte e AGRESIV (taker) până la prețul lui; post-only care ar
    executa imediat e RESPINS. Altfel intră în carte ca pasiv."""
    if not cot.valida:
        o.stare = "respins"
        return o
    trece = (o.s > 0 and o.pret >= cot.ask) or (o.s < 0 and o.pret <= cot.bid)
    if trece and o.post_only:
        o.stare = "respins"
        return o
    if trece:
        limitata = Cotatie(cot.ts, cot.bid, cot.ask, cot.bid_cant, cot.ask_cant,
                           [n for n in cot.niveluri_bid if _d(n[0]) >= o.pret], [n for n in cot.niveluri_ask if _d(n[0]) <= o.pret])
        ex, ramas = executa_taker(o.s, o.q, limitata, rata_taker, consumat)
        o.executat += [(q, p, r, "taker") for q, p, r in ex]
        o.stare = "executat" if ramas <= 0 else "activ"      # restul rămâne pasiv la prețul limită
        return o
    o.stare = "activ"
    return o


def tranzactie_in_piata(o: OrdinLimita, ts: float, pret, cantitate, rata_maker=MAKER_PB * PB):
    """O tranzacție observată în piață la `pret`. Ordinul pasiv se execută numai din volumul care a trecut efectiv la prețul lui
    sau dincolo de el, după ce s-a consumat coada din față. ATINGEREA limitei de către cotație, fără tranzacție, nu execută nimic.
    Un ordin anulat mai poate fi executat până când anularea ajunge la bursă."""
    if o.stare not in ("activ", "parțial"):
        return D(0)
    if o.anulat_la is not None and ts >= o.anulat_la:
        o.stare = "anulat" if not o.executat else "parțial"
        return D(0)
    if o.expira_la is not None and ts >= o.expira_la:
        o.stare = "expirat" if not o.executat else "parțial"
        return D(0)
    pret, cantitate = _d(pret), _d(cantitate)
    ajunge = (o.s > 0 and pret <= o.pret) or (o.s < 0 and pret >= o.pret)
    if not ajunge or cantitate <= 0:
        return D(0)
    trece_dincolo = (o.s > 0 and pret < o.pret) or (o.s < 0 and pret > o.pret)
    if trece_dincolo:
        o.in_fata = D(0)                        # prețul a trecut de noi: toată coada de la prețul nostru s-a executat
        disponibil = cantitate
    else:
        din_fata = min(o.in_fata, cantitate)
        o.in_fata -= din_fata
        disponibil = cantitate - din_fata
    iau = min(o.ramas, disponibil)
    if iau > 0:
        o.executat.append((iau, o.pret, _d(rata_maker), "maker"))
        o.stare = "executat" if o.ramas <= 0 else "parțial"
    return iau


# ───────────────────────────── stop și țintă pe bare ─────────────────────────────
def stop_tinta_pe_bara(s, intrare, stop, tinta, bara):
    """bara = (deschidere, maxim, minim, închidere). Întoarce ("stop"|"țintă"|"ambele"|None).
    „ambele” = în aceeași bară, ordine necunoscută: raportul principal socotește stopul, iar cazul se numără separat."""
    _o, h, l, _c = (_d(x) for x in bara)
    s = int(s)
    a_stop = (l <= _d(stop)) if s > 0 else (h >= _d(stop))
    a_tinta = (h >= _d(tinta)) if s > 0 else (l <= _d(tinta))
    if a_stop and a_tinta:
        return "ambele"
    return "stop" if a_stop else ("țintă" if a_tinta else None)


def redare_bare(bare, intentii, *, fee_in=TAKER_PB, fee_out=TAKER_PB, slip_pb=D(3), spread_pb=None, cantitate=D(1), ore_pe_bara=D(1) / 60,
                rata_finantare_pe_ora=0):
    """Redare pe bare, strict cronologică. `bare` = [(ts, o, h, l, c)]; `intentii` = {index_bară: (s, stop_rel, tinta_rel, max_bare)}
    hotărâte la ÎNCHIDEREA barei index (numai din ce se știa atunci); intrarea se face la deschiderea barei următoare.
    Costul: comisioane pe prețurile efective + alunecare; jumătate de spread la fiecare capăt numai dacă spreadul e cunoscut —
    cu spread necunoscut rezultatul se etichetează „fără spread” (nu se presupune zero pe ascuns).
    Întoarce tranzacțiile cu ambele limite la cazurile ambigue și jurnalul determinist."""
    tr, jurnal, poz, i_intrare, n_amb = [], [], None, None, 0
    jum = (_d(spread_pb) / 2 * PB) if spread_pb is not None else D(0)
    al = _d(slip_pb) * PB

    def inchide(i, pret_curat, cum, alt=None):
        nonlocal poz
        s, p_in, q, stop, tinta, i0, _mx = poz
        p_out = _d(pret_curat) * (1 - s * (al + jum))
        r = rezultat(s, [(q, p_in, _d(fee_in) * PB)], [(q, p_out, _d(fee_out) * PB)],
                     finantare_usd(s, q * p_in, rata_finantare_pe_ora, _d(i - i0 + 1) * _d(ore_pe_bara)))
        x = {"intrare_la": i0, "iesire_la": i, "s": s, "p_in": p_in, "p_out": p_out, "cum": cum, "brut": r["brut"], "comisioane": r["comisioane"],
             "net": r["net"], "net_pb": r["net_pb"], "spread": "inclus" if spread_pb is not None else "fără spread"}
        if alt is not None:                              # limita cealaltă a cazului ambiguu (ținta întâi)
            p2 = _d(alt) * (1 - s * (al + jum))
            x["net_daca_tinta_intai"] = rezultat(s, [(q, p_in, _d(fee_in) * PB)], [(q, p2, _d(fee_out) * PB)])["net"]
        tr.append(x); jurnal.append(("iesire", i, s, str(p_out), cum)); poz = None

    for i, (_ts, o, h, l, c) in enumerate(bare):
        if poz is not None:
            s, p_in, q, stop, tinta, i0, mx = poz
            ce = stop_tinta_pe_bara(s, p_in, stop, tinta, (o, h, l, c))
            if ce == "ambele":
                n_amb += 1
                inchide(i, stop, "stop (ambiguu)", alt=tinta)
            elif ce == "stop":
                inchide(i, stop, "stop")
            elif ce == "țintă":
                inchide(i, tinta, "țintă")
            elif i - i0 + 1 >= mx or i == len(bare) - 1:
                inchide(i, c, "timp" if i - i0 + 1 >= mx else "sfârșitul perioadei")
        if poz is None and (i - 1) in intentii and i_intrare != i:
            s, stop_rel, tinta_rel, mx = intentii[i - 1]
            s = int(s)
            p_in = _d(o) * (1 + s * (al + jum))
            poz = (s, p_in, _d(cantitate), _d(o) * (1 - s * _d(stop_rel)), _d(o) * (1 + s * _d(tinta_rel)), i, int(mx))
            i_intrare = i
            jurnal.append(("intrare", i, s, str(p_in)))
    amprenta = hashlib.sha256(json.dumps(jurnal, ensure_ascii=False).encode()).hexdigest()
    return {"tranzactii": tr, "ambigue": n_amb, "deschisa_la_sfarsit": poz is not None, "jurnal": jurnal, "amprenta": amprenta}


# ───────────────────────────── cele patru trasee pe aceeași intenție ─────────────────────────────
def patru_trasee(s, q, cot_intrare: Cotatie, cot_iesire: Cotatie, tranzactii_intre, *, asteptare_s=5.0, in_fata=D(0)):
    """Aceeași intenție, patru feluri de a o executa (§6). `tranzactii_intre` = [(ts, preț, cantitate)] observate între cele două
    cotații. Întoarce pentru fiecare traseu rezultatul din prețuri efective sau motivul pentru care nu există tranzacție."""
    s, q = int(s), _d(q)
    out = {"fără tranzacție": {"net": D(0), "executat": D(0)}}
    # taker / taker
    e_in, r_in = executa_taker(s, q, cot_intrare)
    e_out, r_out = executa_taker(-s, q - r_in, cot_iesire)
    out["taker/taker"] = dict(rezultat(s, e_in, [(x, p, r) for x, p, r in e_out]), neexecutat_intrare=r_in, reziduu=r_out) if e_in else {"motiv": "fără lichiditate cunoscută"}
    # maker la intrare (la cea mai bună cotație de pe partea noastră), ieșire agresivă
    pret = cot_intrare.bid if s > 0 else cot_intrare.ask
    def pasiv():
        o = OrdinLimita(s, q, pret, cot_intrare.ts, post_only=True, expira_la=cot_intrare.ts + asteptare_s, in_fata=_d(in_fata))
        primeste_limita(o, cot_intrare)
        for ts, p, cant in tranzactii_intre:
            tranzactie_in_piata(o, ts, p, cant)
        return o
    o = pasiv()
    exec_in = [(x, p, r) for x, p, r, _t in o.executat]
    if exec_in:
        qx = sum((x[0] for x in exec_in), D(0))
        e_out, rez = executa_taker(-s, qx, cot_iesire)
        out["maker/taker"] = dict(rezultat(s, exec_in, e_out), neexecutat_intrare=q - qx, reziduu=rez)
    else:
        out["maker/taker"] = {"motiv": "ordinul limită nu s-a executat", "net": D(0), "executat": D(0)}
    # maker pe ambele sensuri: ieșirea pasivă la cea mai bună cotație de pe partea opusă; ce nu se execută se închide agresiv
    o = pasiv()
    exec_in = [(x, p, r) for x, p, r, _t in o.executat]
    if exec_in:
        qx = sum((x[0] for x in exec_in), D(0))
        pret_out = cot_iesire.ask if s > 0 else cot_iesire.bid
        o2 = OrdinLimita(-s, qx, pret_out, cot_iesire.ts, post_only=True, expira_la=cot_iesire.ts + asteptare_s)
        primeste_limita(o2, cot_iesire)
        for ts, p, cant in tranzactii_intre:
            if ts >= cot_iesire.ts:
                tranzactie_in_piata(o2, ts, p, cant)
        e_out = [(x, p, r) for x, p, r, _t in o2.executat]
        if o2.ramas > 0:                              # reziduul se închide conservator, la piață
            e2, _ = executa_taker(-s, o2.ramas, cot_iesire)
            e_out += e2
        out["maker/maker"] = dict(rezultat(s, exec_in, e_out), neexecutat_intrare=q - qx, reziduu_inchis_agresiv=o2.ramas)
    else:
        out["maker/maker"] = {"motiv": "ordinul limită nu s-a executat", "net": D(0), "executat": D(0)}
    return out
