"""Celelalte burse: cine se grăbește pe Binance (pe contract și pe spot), ce fac BTC, ETH, suratele monedei și piața întreagă, și ce rămâne din mișcarea ei după ce scoți piața.

Suratele unei piețe = cele zece ale căror mișcări proprii (fără factor) au mers cel mai strâns cu ale ei în ultimele 28 de zile; se aleg o dată pe zi, la 00:00 UTC (`bare.Ziua`)."""
from __future__ import annotations

import sys

import numpy as np

from . import Lista, ceasul, media_clasei, obiceiul, pe_clase, pe_viu, raport_ln, semn_ln, suma_pe
from .bare import B_ZI, istoric_simt
from ..comun import PRIMITE

ID = "burse"
CE = "ce fac Binance, spotul, BTC, ETH, suratele monedei și piața întreagă"
BARE = 8640

_F = {"5": (1, "ultimele 5 minute"), "15": (3, "ultimele 15 minute"), "60": (12, "ultima oră"), "240": (48, "ultimele 4 ore"), "720": (144, "ultimele 12 ore"), "1z": (B_ZI, "ultima zi")}
_G = ("5", "15", "60", "240", "1z")                          # ferestrele grăbiților
_MIC = ("5", "15", "240", "720")                              # ferestrele la care mărimea pieței schimbă întoarcerea (văzut pe ianuarie–iunie 2026)
_CM = tuple((h, k) for h in (15, 60) for k in ("60", "240"))
MIJLOC = 6e6                                                 # USD pe zi pe contractul de pe Binance: o piață obișnuită de pe listă
PROPRIU = Lista(
    ("grăbiți pe contract", [(f"gr_{k}", f"cumpărătorii grăbiți pe contract în {_F[k][1]}, față de obicei") for k in _G]
     + [("gr_fata_5", "grăbiții ei din 5 minute, față de ai celorlalte"), ("gr_fata_60", "grăbiții ei dintr-o oră, față de ai celorlalte")]),
    ("grăbiți pe spot", [(f"gs_{k}", f"cumpărătorii grăbiți pe spot în {_F[k][1]}, față de obicei") for k in ("15", "60", "240")]),
    ("spot și contract", [("sp_prima", "contractul față de spot, față de obiceiul zilei"), ("sp_schimb", "cum s-a schimbat într-o oră contractul față de spot"), ("sp_schimb_240", "cum s-a schimbat în 4 ore contractul față de spot"), ("sp_volum", "volumul de pe spot față de contract, în ultima oră"),
                          ("sp_parte", "cât se tranzacționează de obicei pe spot")]),
    ("BTC", [("urm_5", "cât a rămas în urma BTC în ultimele 5 minute"), ("urm_15", "cât a rămas în urma BTC în ultimele 15 minute")]),
    ("surate", [(f"sur_{k}", f"ce au făcut suratele, fără piață, în {om}") for k, (_w, om) in _F.items()]),
    ("piața", [("urca_60", "câte piețe au urcat în ultima oră")]),
    ("ce rămâne", [(f"dep_{k}", f"cât s-a depărtat de surate în {om}") for k, (_w, om) in _F.items()] + [("ram_7z", "mișcarea ei, fără piață, în ultima săptămână"), ("ceas_ram_60", "ce a făcut, fără piață, în ora care vine, în ultimele 28 de zile"), ("ceas_ram_240", "ce a făcut, fără piață, în cele 4 ore care vin, în ultimele 28 de zile"),
                    ("beta", "cât de tare urmează piața"), ("legata", "cât de strâns merge cu piața")]),
    ("mărimea", [("marime", "cât se tranzacționează pe zi")] + [(f"dem_{k}", f"depărtarea de surate în {_F[k][1]}, mai grea la piețele mici") for k in _MIC]),
    ("ceasul de 4 ore", [("ceas4", "cât din întoarcerea de după 0, 4, 8, 12, 16, 20 UTC vine în ora următoare")]
     + [(f"cm{h}_{k}", f"depărtarea din {_F[k][1]}, cât o mai întoarce ceasul într-{'un sfert de oră' if h == 15 else 'o oră'}") for h, k in _CM]),
    ("clasa", [("are_spot", "are pereche spot pe Binance"), ("e_actiune", "e acțiune sau indice"), ("e_marfa", "e marfă")]))
FACTOR = Lista(
    ("grăbiți", [(f"f_gr_{k}", f"cumpărătorii grăbiți din toată clasa în {_F[k][1]}") for k in ("5", "15", "60", "240")] + [("f_gs_60", "cumpărătorii grăbiți de pe spot, toată clasa, în ultima oră"),
                 ("f_gs_240", "cumpărătorii grăbiți de pe spot, toată clasa, în 4 ore")]
     + [("btc_gr_5", "cumpărătorii grăbiți pe BTC în ultimele 5 minute"), ("btc_gr_60", "cumpărătorii grăbiți pe BTC în ultima oră"), ("btc_gs_60", "cumpărătorii grăbiți pe spotul BTC în ultima oră"), ("eth_gr_60", "cumpărătorii grăbiți pe ETH în ultima oră")]),
    ("cine pornește", [("f_btc_5", "mișcarea BTC în ultimele 5 minute"), ("f_btc_60", "mișcarea BTC în ultima oră"), ("btc_peste_15", "BTC față de restul în ultimele 15 minute"), ("btc_peste_60", "BTC față de restul în ultima oră"),
                       ("btc_peste_240", "BTC față de restul în 4 ore"), ("eth_peste_60", "ETH față de restul în ultima oră")]),
    ("împrăștiere", [("f_imp_60", "cât de diferit au mers piețele între ele în ultima oră"), ("f_imp_1z", "cât de diferit au mers piețele între ele în ultima zi"), ("f_legate", "cât de strâns merg piețele împreună")]),
    ("câte urcă", [("f_urca_5", "câte piețe au urcat în ultimele 5 minute"), ("f_urca_60", "câte piețe au urcat în ultima oră"), ("f_urca_1z", "câte piețe au urcat în ultima zi")]),
    ("spot și contract", [("f_sp_prima", "contractele față de spot, toată clasa"), ("f_sp_volum", "volumul de pe spot față de contracte, toată clasa")]))
INTRARI = {"propriu": PROPRIU.cod, "factor": FACTOR.cod}
LISTE = {"propriu": PROPRIU, "factor": FACTOR}
# rezerva: un copil le poate primi prin gena `cu`; propoziția e pentru pagină
REZERVA = Lista((PRIMITE, [
    ("intors_240", "depărtarea de surate din 4 ore × cât se întoarce ea de obicei"), ("urma_btc", "ce a făcut BTC în ultima oră × cât îl urmează ea de obicei cu o oră întârziere"),
    ("sur_vol_60", "cât se tranzacționează suratele în ultima oră, față de restul pieței"), ("sur_cate_60", "câte surate au urcat, fără piață, în ultima oră"),
    ("gr_1m", "banii grăbiților din ultimul minut, cumpărat minus vândut")]))
PROPOZITII = {
    "intors_240": "Unele monede se întorc după ce se depărtează de surate, altele mai puțin: depărtarea din ultimele 4 ore, înmulțită cu cât s-a întors ea de obicei în ultimele 28 de zile.",
    "urma_btc": "Pornește după BTC cu o oră întârziere? Mișcarea lui din ultima oră, înmulțită cu cât l-a urmat ea de obicei în ora de după, în ultimele 28 de zile.",
    "sur_vol_60": "Vine lumea la suratele ei: cât se tranzacționează ele în ultima oră, față de obiceiul lor și față de restul pieței.",
    "sur_cate_60": "Câte dintre suratele ei au urcat în ultima oră, nu cu cât: o singură surată care sare nu înseamnă că pleacă tot grupul.",
    "gr_1m": "Ce se întâmplă chiar acum: banii cumpărătorilor grăbiți minus ai vânzătorilor grăbiți în ultimul minut, față de un minut obișnuit al ei."}
# cum se scrie pe ecran fiecare intrare (formele, în VIU.md)
_OB, _ORA = ["lin", 1, "× cât de obicei"], ["lin", .25, "× mișcarea unei ore"]
VALORI = {"propriu": {**{c: _OB for c, g in zip(PROPRIU.cod, PROPRIU.grup) if g in ("grăbiți pe contract", "grăbiți pe spot", "BTC", "surate", "ce rămâne")}, "sp_prima": _ORA, "sp_schimb": _ORA, "sp_schimb_240": _ORA,
                      "sp_volum": ["exp", 1, "× cât de obicei"], "sp_parte": ["exp", 100, "% din volumul contractului"], "urca_60": ["lin", 100, "% mai multe urcă decât coboară"], "beta": ["lin", 1, "× piața"], "legata": ["lin", 100, "%"], "marime": ["exp", MIJLOC / 1e6, "mil. USD pe zi"], **{f"dem_{k}": _OB for k in _MIC}, "ceas4": ["lin", 100, "%"], **{f"cm{h}_{k}": _OB for h, k in _CM},
                      "ceas_ram_60": ["lin", 1, "(peste 2 = un obicei)"], "ceas_ram_240": ["lin", 1, "(peste 2 = un obicei)"], "are_spot": ["da_nu"], "e_actiune": ["da_nu"], "e_marfa": ["da_nu"],
                      "intors_240": _OB, "urma_btc": _OB, "sur_vol_60": ["exp", 1, "× cât restul pieței"], "sur_cate_60": ["lin", 100, "% mai multe urcă decât coboară"], "gr_1m": ["semn", 1, "minute obișnuite de volum"]},
          "factor": {**{c: _OB for c, g in zip(FACTOR.cod, FACTOR.grup) if g in ("grăbiți", "cine pornește")}, **{f"f_urca_{k}": ["lin", 100, "% mai multe urcă decât coboară"] for k in ("5", "60", "1z")}, "f_sp_prima": _ORA,
                     "f_sp_volum": ["exp", 1, "× cât de obicei"], "f_imp_60": ["exp", 1, "× cât de obicei"], "f_imp_1z": ["exp", 1, "× cât de obicei"], "f_legate": ["lin", 100, "%"]}}


def _obicei(q, qv, bq):
    """Partea obișnuită a cumpărătorilor grăbiți (−1…1) și cât oscilează ea de la o oră la alta, din ultima săptămână."""
    x = np.where(q.O[qv] > 0, (2 * q.O[bq] - q.O[qv]) / np.maximum(q.O[qv], 1e-9), 0).astype("f8")
    are = q.O[qv] > 0
    q._pune_o(f"_i{qv}", x)
    q._pune_o(f"_i2{qv}", x ** 2)
    q._pune_o(f"_n{qv}", are)
    n = np.maximum(q.suma_o(f"_n{qv}", 168), 1)
    m = q.suma_o(f"_i{qv}", 168) / n
    sd = np.sqrt(np.maximum(q.suma_o(f"_i2{qv}", 168) / n - m ** 2, 0))
    return np.where(n >= 24, m, 0.0), np.where(n >= 24, np.clip(sd, .02, 1), .15)


def _grabiti(q, v, b, ob):
    """{fereastra: (cumpărat grăbit − vândut grăbit) / volum, față de obicei, în oscilațiile lui de la o oră la alta}."""
    if f"_b{v}" not in q._c:
        q._pune(f"_b{v}", np.nan_to_num(q.B[v].astype("f8") * (2 * q.B[b] - 1)))
    o = {}
    for k in _G:
        w = _F[k][0]
        V = q.suma(v, w)
        o[k] = np.where(V > 0, q.suma(f"_b{v}", w) / np.maximum(V, 1e-9) - ob[0], np.nan) / ob[1]
    return o


def din_cadru(q) -> tuple:
    B, D, E, F = q.B, {}, {}, q.F
    g, zero = F["grup"], np.zeros((q.R, q.M))
    with np.errstate(all="ignore"):
        lat = {k: q.sigma(w) for k, (w, _om) in _F.items()}
        r = {k: q.miscare(w) for k, (w, _om) in _F.items()}
        v7 = np.where(np.isfinite(q.v7), q.v7, q.v1z)
        # grăbiții
        gr = _grabiti(q, "v", "b", _obicei(q, "qv", "bq"))
        gs = _grabiti(q, "sv", "sb", _obicei(q, "sv", "sq"))
        for k in _G:
            D[f"gr_{k}"] = gr[k]
        fata = {k: media_clasei(q, gr[k]) for k in ("5", "60")}
        for k in fata:
            D[f"gr_fata_{k}"] = gr[k] - fata[k][:, g]
        for k in ("15", "60", "240"):
            D[f"gs_{k}"] = gs[k]
        # contractul față de spot
        p = -B["sc"].astype("f8")
        q._pune("_sp", np.nan_to_num(p))
        q._pune("_spn", np.isfinite(p))
        med = lambda w, inapoi=0: q.suma("_sp", w, inapoi) / np.where(q.suma("_spn", w, inapoi) > 0, q.suma("_spn", w, inapoi), np.nan)
        acum = med(3)
        D["sp_prima"], D["sp_schimb"] = (acum - med(B_ZI)) / lat["60"] * 4, (acum - med(3, 12)) / lat["60"] * 4
        D["sp_schimb_240"] = (acum - med(3, 48)) / lat["60"] * 4
        s7, c7 = q.suma_o("sv", 168), q.suma_o("qv", 168)
        parte = raport_ln(s7, c7, 7)
        D["sp_volum"], D["sp_parte"] = raport_ln(q.suma("sv", 12), q.suma("v", 12), 9) - parte, parte
        # BTC și ETH
        ib, ie = F["btc"], F["eth"]
        x = {(n, k): (r[k][:, [i]] / lat[k][:, [i]] if i >= 0 else np.full((q.R, 1), np.nan)) for n, i in (("btc", ib), ("eth", ie)) for k in _F}
        bb = q.Z.beta[ib] if ib >= 0 else np.nan
        for k in ("5", "15"):
            D[f"urm_{k}"] = np.where(g == 0, (r[k] - q.Z.beta / bb * r[k][:, [ib]]) / lat[k], np.nan)
        # piața, ce rămâne și suratele
        f7 = np.where(q.f7 > 0, q.f7, q.f1z)
        Fz = {}
        for k, (w, _om) in _F.items():
            f = q.suma("f", w)
            Fz[k] = f / np.sqrt(.5 * (q.f1z + f7) * np.maximum(q.suma("fp", w), .02 * w))
            ram = (r[k] - q.Z.beta * f[:, g]) / lat[k]
            sur = np.where(np.isfinite(q.Z.sig) & (q.Z.W.sum(1) > 0), np.clip(np.nan_to_num(ram), -6, 6) @ q.Z.W.T, np.nan)
            D[f"sur_{k}"], D[f"dep_{k}"] = sur, ram - np.nan_to_num(sur)      # fără surate știute, depărtarea e chiar mișcarea ei fără piață
            if k in ("60", "1z"):
                E[f"f_imp_{k}"] = .5 * np.log(np.maximum(media_clasei(q, np.minimum(ram, 8) ** 2), 1e-3))
        urca = {k: media_clasei(q, np.where(np.isfinite(r[k]), np.sign(r[k]), np.nan)) for k in ("5", "60", "1z")}
        D["urca_60"] = urca["60"][:, g]
        E["f_legate"] = media_clasei(q, np.broadcast_to(q.Z.ro, (q.R, q.M)))
        k7 = ((q.tr - q.ot[q.uh][q.inv]) // 300).astype(int)
        f_s = q.suma_o("fr", 168) + q._c["f"][q.r + 1] - q._c["f"][q.r + 1 - k7]
        D["ram_7z"] = (q.miscare_o(168) - q.Z.beta * f_s[:, g]) / np.sqrt(v7 * 2016)
        drum = q.O["c"] - q.Z.beta * np.cumsum(q.fo, 0)[:, g]
        lat_o = np.where(np.isfinite(q.Z.sig), q.Z.sig, np.nan) * 12 ** .5
        D["ceas_ram_60"], D["ceas_ram_240"] = (q.ceas(drum, h, 28, lat_o) for h in (1, 4))
        D["beta"], D["legata"] = q.Z.beta + zero, q.Z.ro + zero
        # cu cât piața e mai mică, cu atât se întoarce mai mult ce s-a depărtat de surate
        D["marime"] = raport_ln(q.suma_o("qv", 168) / np.maximum(q.suma_o("nh", 168), 1) * 24, MIJLOC, 3)
        for k in _MIC:
            D[f"dem_{k}"] = D[f"dep_{k}"] * -np.nan_to_num(D["marime"]) / 1.5
        D["ceas4"] = ceasul(q.tr, 60)[:, None] + zero
        for h, k in _CM:
            D[f"cm{h}_{k}"] = D[f"dep_{k}"] * ceasul(q.tr, h)[:, None]
        D["are_spot"], D["e_actiune"], D["e_marfa"] = F["spot"] * 1.0 + zero, (g == 1) * 1.0 + zero, (g == 2) * 1.0 + zero
        # clasa întreagă
        for k in ("5", "15", "60", "240"):
            E[f"f_gr_{k}"] = media_clasei(q, gr[k])
        for k in ("60", "240"):
            E[f"f_gs_{k}"] = media_clasei(q, gs[k])
        una = lambda y, i: np.repeat(y[:, [i]], 3, 1) if i >= 0 else np.full((q.R, 3), np.nan)
        E["btc_gr_5"], E["btc_gr_60"], E["btc_gs_60"], E["eth_gr_60"] = una(gr["5"], ib), una(gr["60"], ib), una(gs["60"], ib), una(gr["60"], ie)
        E["f_btc_5"], E["f_btc_60"] = np.repeat(x["btc", "5"], 3, 1), np.repeat(x["btc", "60"], 3, 1)
        for k in ("15", "60", "240"):
            E[f"btc_peste_{k}"] = x["btc", k] - Fz[k]
        E["eth_peste_60"] = x["eth", "60"] - Fz["60"]
        for k in ("5", "60", "1z"):
            E[f"f_urca_{k}"] = urca[k]
        E["f_sp_prima"], E["f_sp_volum"] = media_clasei(q, D["sp_prima"]), media_clasei(q, D["sp_volum"])
        fara = ~np.array([((g == k) & (q.Z.w > 0)).any() for k in range(3)])
        E = {k: np.where(fara, np.nan, y) for k, y in E.items()}
    return PROPRIU.aduna(D, (q.R, q.M)), FACTOR.aduna({k: pe_clase(y) for k, y in E.items()}, (q.R, 4)), q.gata


LAT_INTORS, LAT_URMA = .03, .01                              # cam cât diferă piețele între ele la obiceiurile acestea (pante pe ore, 28 de zile; martie 2025 și aprilie 2026)


def _obiceiuri(Z, btc) -> tuple:
    """O dată pe zi, din orele ultimelor 28 de zile: cât se întoarce fiecare piață în 4 ore după ce s-a depărtat 4 ore de surate; cât merge, fără piață, în ora de după o mișcare a BTC."""
    if getattr(Z, "_burse", None) is None:
        e, M = Z.e, Z.e.shape[1]
        d = suma_pe(e - np.nan_to_num(e) @ Z.W.T, 4)
        intors = -obiceiul(d[:-4], d[4:])
        urma = obiceiul(np.repeat(Z.z[:-1, [btc]], M, 1), e[1:]) if btc >= 0 else np.full(M, np.nan)
        if btc >= 0:
            urma[btc] = 0.0
        Z._burse = intors, urma
    return Z._burse


def rezerva(q, X) -> np.ndarray:
    """Intrările de rezervă [R, M, …] pentru rândurile cadrului; X = ce a dat `din_cadru`."""
    B, D, g, ib = q.B, {}, q.F["grup"], q.F["btc"]
    ia = lambda n: X[..., PROPRIU.cod.index(n)].astype("f8")
    intors, urma = _obiceiuri(q.Z, ib)
    are = np.where(q.Z.W.sum(1) > 0, 1.0, np.nan)            # fără surate știute, nici ele nu spun nimic
    with np.errstate(all="ignore"):
        D["intors_240"] = ia("dep_240") * np.clip(intors / LAT_INTORS, -4, 4)
        r = q.miscare(12) / q.sigma(12)
        D["urma_btc"] = (r[:, [ib]] if ib >= 0 else np.full((q.R, 1), np.nan)) * np.clip(urma / LAT_URMA, -4, 4)
        ora = q.suma_o("qv", 168) / np.maximum(q.suma_o("nh", 168), 1)      # volumul obișnuit al unei ore
        v = raport_ln(q.suma("v", 12) + 1000, ora + 1000)
        D["sur_vol_60"] = np.nan_to_num(v) @ q.Z.W.T * are - media_clasei(q, v)[:, g]
        D["sur_cate_60"] = np.tanh(4 * np.nan_to_num(ia("dep_60") + np.nan_to_num(ia("sur_60")))) @ q.Z.W.T * are
        k = q.r
        D["gr_1m"] = semn_ln((2 * B["b1"][k] - 1) * B["v1"][k] * B["v"][k] / np.maximum(ora / 60, 1))
    return REZERVA.aduna(D, (q.R, q.M))


def intrari(c) -> dict:
    return pe_viu(sys.modules[__name__], c)


def istoric(dosar, de_la, pana_la, viu=False) -> tuple:
    """Pentru mașina de noapte: rândurile de învățat (propriu, factor)."""
    return istoric_simt(sys.modules[__name__], dosar, de_la, pana_la, viu)
