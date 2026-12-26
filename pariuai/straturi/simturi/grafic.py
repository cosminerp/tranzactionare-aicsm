"""Graficul: ce se vede numai din prețul și volumul propriu, de la un minut la o lună. Mișcările sunt socotite în abateri obișnuite ale pieței la ora aceea, deci „1” înseamnă la fel de mult la BTC și la
o monedă mică. Partea „factor” privește la fel drumul clasei întregi (media monedelor, a acțiunilor, a mărfurilor)."""
from __future__ import annotations

import sys

import numpy as np

from . import Lista, obiceiul, pe_clase, pe_viu, raport_ln, suma_pe
from .bare import B_ZI, H_ZI, LUNA_H, istoric_simt
from ..comun import PRIMITE

ID = "grafic"
CE = "forma prețului propriu, de la 5 minute la 30 de zile"
BARE = 8640

FERESTRE = (("5", 1, "ultimele 5 minute"), ("15", 3, "ultimele 15 minute"), ("60", 12, "ultima oră"), ("240", 48, "ultimele 4 ore"), ("720", 144, "ultimele 12 ore"), ("1z", B_ZI, "ultima zi"))
ORE = (("3z", 72, "ultimele 3 zile"), ("7z", 168, "ultima săptămână"), ("28z", LUNA_H, "ultima lună"))
PROPRIU = Lista(
    ("mișcări", [("misc_1m", "mișcarea din ultimul minut")] + [(f"misc_{k}", f"mișcarea din {om}") for k, _w, om in FERESTRE + ORE]),
    ("zbucium", [("zb_60", "zbuciumul ultimei ore, față de ultima zi"), ("zb_1z", "zbuciumul ultimei zile, față de săptămână"),
                 ("zb_7z", "zbuciumul săptămânii, față de lună"), ("zb_nivel", "cât de agitată e piața de obicei"), ("zb_zgomot", "cât din zbucium rămâne mișcare la scara orei"),
                 ("urcus_240", "cât din zbuciumul ultimelor 4 ore a fost în sus"), ("urcus_720", "cât din zbuciumul ultimelor 12 ore a fost în sus")]),
    ("loc", [("loc_60", "locul în intervalul ultimei ore"), ("loc_1z", "locul în intervalul ultimei zile"), ("loc_7z", "locul în intervalul săptămânii"), ("loc_28z", "locul în intervalul lunii"),
             ("sub_varf", "cât a căzut de la vârful lunii"), ("platit_240", "prețul față de cel mediu plătit în ultimele 4 ore"), ("platit_1z", "prețul față de cel mediu plătit în ultima zi")]),
    ("drum", [("drum_60", "cât de drept a mers în ultima oră"), ("drum_1z", "cât de drept a mers în ultima zi"), ("drum_7z", "cât de drept a mers în săptămână")]),
    ("cozi", [("coada_sus_60", "cât a fost respins de sus în ultima oră"), ("coada_jos_60", "cât a fost respins de jos în ultima oră"), ("coada_sus_240", "cât a fost respins de sus în 4 ore")]),
    ("volum", [("vol_5", "volumul ultimelor 5 minute, față de zi"), ("vol_60", "volumul ultimei ore, față de săptămână"), ("vol_1z", "volumul ultimei zile, față de lună"), ("vol_nivel", "cât de mult se tranzacționează de obicei"),
               ("vol_marime", "mărimea tranzacțiilor din ultima oră, față de săptămână"), ("vol_misc_5", "mișcarea din 5 minute, cântărită cu volumul"),
               ("vol_misc_60", "mișcarea ultimei ore, cântărită cu volumul")]),
    ("trepte", [("rez_departe", "distanța până la rezistența de deasupra"), ("rez_tare", "de câte ori a ținut rezistența"), ("spr_departe", "distanța până la sprijinul de dedesubt"), ("spr_tare", "de câte ori a ținut sprijinul")]),
    ("ceas", [("ceas_60", "ce a făcut în ora care vine, în ultimele 28 de zile"), ("ceas_240", "ce a făcut în cele 4 ore care vin, în ultimele 28 de zile")]),
    ("vechime", [("vechime", "de cât timp e listată")]),
    ("clasa", [("e_actiune", "e acțiune sau indice"), ("e_marfa", "e marfă")]))
FACTOR = Lista(
    ("mișcări", [(f"f_misc_{k}", f"mișcarea clasei în {om}") for k, _w, om in FERESTRE + ORE]),
    ("zbucium", [("f_zb_60", "zbuciumul clasei în ultima oră, față de zi"), ("f_zb_1z", "zbuciumul clasei în ultima zi, față de săptămână"), ("f_zb_7z", "zbuciumul săptămânii, față de lună"), ("f_zb_nivel", "cât de agitată e clasa")]),
    ("loc", [("f_loc_1z", "locul clasei în intervalul zilei"), ("f_loc_7z", "locul clasei în intervalul săptămânii"), ("f_loc_28z", "locul clasei în intervalul lunii")]),
    ("drum", [("f_drum_60", "cât de drept a mers clasa în ultima oră"), ("f_drum_1z", "cât de drept a mers clasa în ultima zi")]),
    ("ceas", [("f_ceas_60", "ce a făcut clasa în ora care vine, în ultimele 28 de zile"), ("f_ceas_240", "ce a făcut clasa în cele 4 ore care vin, în ultimele 28 de zile")]),
    ("volum", [("f_vol_60", "volumul clasei în ultima oră, față de săptămână"), ("f_vol_1z", "volumul clasei în ultima zi, față de săptămână")]))
INTRARI = {"propriu": PROPRIU.cod, "factor": FACTOR.cod}
LISTE = {"propriu": PROPRIU, "factor": FACTOR}
# rezerva: un copil le poate primi prin gena `cu`; propoziția e pentru pagină
REZERVA = Lista((PRIMITE, [
    ("obicei_240", "mișcarea din 4 ore × cât și-o continuă ea de obicei"), ("salt_1z", "cel mai mare salt de 5 minute din ultima zi"), ("vol_parte_1z", "cât din volumul zilei s-a făcut pe urcare, minus pe coborâre"),
    ("varf_cand", "ce e mai proaspăt: vârful (+) sau groapa lunii (−)"), ("rotund", "cât de aproape e de un preț rotund, deasupra (+) sau dedesubt (−)"), ("ora_ei", "cât se tranzacționează de obicei în ora care vine")]))
PROPOZITII = {
    "obicei_240": "Își continuă mișcările sau le dă înapoi? Mișcarea din ultimele 4 ore, înmulțită cu ce a făcut ea de obicei după așa ceva, în ultimele 28 de zile.",
    "salt_1z": "Cel mai mare salt de 5 minute din ultima zi, cu semnul lui: ca să se deosebească o mișcare făcută dintr-o dată de una făcută încet.",
    "vol_parte_1z": "Pe ce parte a fost volumul: banii tranzacționați în ultima zi cât prețul urca, minus cei tranzacționați cât cobora.",
    "varf_cand": "Ce e mai proaspăt, vârful sau groapa lunii: plus = vârful a fost atins mai de curând, minus = groapa.",
    "rotund": "Mulți își pun ordinele la prețuri rotunde, ca 0,50 sau 88.000: plus = e chiar deasupra unuia, minus = chiar dedesubt, 0 = departe.",
    "ora_ei": "E ora ei? Cât se tranzacționează de obicei în ora care vine, față de o oră oarecare a ei, în ultimele 28 de zile."}
# cum se scrie pe ecran fiecare intrare (formele, în VIU.md)
_OB, _LOC, _DREPT, _TREPTE = ["lin", 1, "× cât de obicei"], ["lin", 200, "(−100 = jos, 100 = sus)"], ["lin", 100, "% (100 = drept în sus)"], ["lin", 1, "× mișcarea unei zile"]
VALORI = {"propriu": {**{c: _OB for c, g in zip(PROPRIU.cod, PROPRIU.grup) if g in ("mișcări", "cozi")}, "zb_60": ["exp", 1, "× față de zi"], "zb_1z": ["exp", 1, "× față de săptămână"], "zb_7z": ["exp", 1, "× față de lună"],
                      "zb_nivel": ["exp", 5.09, "% pe zi"], "zb_zgomot": ["exp", 100, "%"], "urcus_240": ["lin", 100, "% mai mult în sus decât în jos"], "urcus_720": ["lin", 100, "% mai mult în sus decât în jos"],
                      **{f"loc_{k}": _LOC for k in ("60", "1z", "7z", "28z")}, "sub_varf": ["lin", 1, "× mișcarea unei luni"], "platit_240": _OB, "platit_1z": _OB, **{f"drum_{k}": _DREPT for k in ("60", "1z", "7z")},
                      **{f"vol_{k}": ["exp", 1, "× cât de obicei"] for k in ("5", "60", "1z", "marime")}, "vol_nivel": ["exp", 30, "mil. USD pe zi"], "vol_misc_5": ["lin", 1, "× cât de obicei, cântărit cu volumul"], "vol_misc_60": ["lin", 1, "× cât de obicei, cântărit cu volumul"], "rez_departe": _TREPTE, "spr_departe": _TREPTE, "rez_tare": ["exp", 1, "atingeri"],
                      "spr_tare": ["exp", 1, "atingeri"], "ceas_60": ["lin", 1, "(peste 2 = un obicei)"], "ceas_240": ["lin", 1, "(peste 2 = un obicei)"], "vechime": ["exp", 60, "zile"], "e_actiune": ["da_nu"], "e_marfa": ["da_nu"],
                      "obicei_240": _OB, "salt_1z": ["lin", 1, "× mișcarea unei ore"], "vol_parte_1z": ["lin", 100, "% mai mult pe urcare decât pe coborâre"], "varf_cand": ["lin", 28, "zile (plus = vârful e mai nou)"], "rotund": ["lin", 100, "% din cât de aproape se poate"],
                      "ora_ei": ["exp", 1, "× o oră oarecare"]},
          "factor": {**{c: _OB for c, g in zip(FACTOR.cod, FACTOR.grup) if g == "mișcări"}, "f_zb_60": ["exp", 1, "× față de zi"], "f_zb_1z": ["exp", 1, "× față de săptămână"], "f_zb_7z": ["exp", 1, "× față de lună"], "f_zb_nivel": ["exp", 1.7, "% pe zi"],
                     **{f"f_loc_{k}": _LOC for k in ("1z", "7z", "28z")}, "f_drum_60": _DREPT, "f_drum_1z": _DREPT, "f_vol_60": ["exp", 1, "× cât de obicei"], "f_vol_1z": ["exp", 1, "× cât de obicei"],
                     "f_ceas_60": ["lin", 1, "(peste 2 = un obicei)"], "f_ceas_240": ["lin", 1, "(peste 2 = un obicei)"]}}

VARF_H, TREAPTA, CASUTE, ATINGERI = 12, 0.15, 60, 3         # un vârf: cel mai sus din ±12 ore; o căsuță: 0,15 din abaterea zilei; câte căsuțe privim în fiecare parte; de câte ori trebuie atinsă


def _loc(c, sus, jos):
    with np.errstate(all="ignore"):
        return np.where(sus - jos > 1e-9, (c - jos) / (sus - jos) - .5, 0.0)


def _trepte(q) -> tuple:
    """Prețuri la care s-a întors de mai multe ori în ultima lună (vârfuri și gropi pe ore, știute abia după 12 ore). → distanța în abateri ale zilei și ln(atingeri), pentru cea mai apropiată treaptă de
    deasupra și de dedesubt [R, M]; 3 abateri și 0 atingeri = niciuna."""
    sus, jos, K = q.O["sus"], q.O["jos"], len(q.ot)
    puncte = []
    for x, s in ((sus, 1), (jos, -1)):
        y = np.where(np.isfinite(x), s * x, -np.inf)
        W = np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full((VARF_H, q.M), -np.inf), y, np.full((VARF_H, q.M), np.inf)]), 2 * VARF_H + 1, 0)
        j, m = np.nonzero(np.isfinite(y) & (y >= W.max(-1)))      # ultimele 12 ore nu pot fi încă vârfuri: în dreapta lor e +∞
        puncte.append((j, m, x[j, m]))
    j, m, p = (np.concatenate(v) for v in zip(*puncte))
    o = np.argsort(j, kind="stable")
    j, m, p = j[o], m[o], p[o]
    zi = q.Z.sig * B_ZI ** .5                                # abaterea zilei
    pas, n = TREAPTA * zi, 2 * CASUTE + 1
    U = len(q.uh)
    dep, tare = np.full((2, U, q.M), np.nan), np.zeros((2, U, q.M))
    for u, h in enumerate(q.uh):
        a, b = np.searchsorted(j, (h - LUNA_H, h - VARF_H), "right")
        mm, pp = m[a:b], p[a:b]
        with np.errstate(all="ignore"):
            k = np.floor((pp - q.O["c"][h][mm]) / pas[mm])
        e = np.isfinite(k) & (np.abs(k) < CASUTE)
        k, mm, pp = k[e].astype(int) + CASUTE, mm[e], pp[e]
        cate = np.bincount(mm * n + k, minlength=q.M * n).reshape(q.M, n).astype("f8")
        ref = np.nan_to_num(q.O["c"][h])
        suma = np.bincount(mm * n + k, pp - ref[mm], minlength=q.M * n).reshape(q.M, n)
        c3, s3 = cate.copy(), suma.copy()                    # căsuța cu vecinele ei
        c3[:, 1:] += cate[:, :-1]
        c3[:, :-1] += cate[:, 1:]
        s3[:, 1:] += suma[:, :-1]
        s3[:, :-1] += suma[:, 1:]
        tari = c3 >= ATINGERI
        for i, (T, ia) in enumerate(((tari[:, CASUTE:], lambda x: CASUTE + x), (tari[:, CASUTE - 1::-1], lambda x: CASUTE - 1 - x))):
            x = ia(T.argmax(1))
            r = np.arange(q.M)
            dep[i, u] = np.where(T.any(1), ref + s3[r, x] / np.maximum(c3[r, x], 1), np.nan)
            tare[i, u] = np.where(T.any(1), np.log(np.maximum(c3[r, x], 1)), 0)
    c = q.B["c"][q.r]
    d_sus = np.where(np.isfinite(dep[0][q.inv]), np.clip((dep[0][q.inv] - c) / zi, -1, 3), 3.0)
    d_jos = np.where(np.isfinite(dep[1][q.inv]), np.clip((c - dep[1][q.inv]) / zi, -1, 3), 3.0)
    stiu = np.isfinite(zi)
    return tuple(np.where(stiu, x, np.nan) for x in (d_sus, tare[0][q.inv], d_jos, tare[1][q.inv]))


def din_cadru(q) -> tuple:
    """(X [R, M, d], Xf [R, 4 clase, d_f], ok [R, M]) pentru rândurile cadrului."""
    B, D = q.B, {}
    c = B["c"][q.r]
    with np.errstate(all="ignore"):
        lat = {w: q.sigma(w) for w in (1, 3, 12, 48, 144, B_ZI)}
        D["misc_1m"] = B["r1"][q.r] / (lat[1] / 5 ** .5) + 0 * c
        for k, w, _om in FERESTRE:
            D[f"misc_{k}"] = q.miscare(w) / lat[w]
        v7 = np.where(np.isfinite(q.v7), q.v7, q.v1z)
        v28 = np.where(np.isfinite(q.v28), q.v28, v7)
        for k, w, _om in ORE:
            D[f"misc_{k}"] = q.miscare_o(w) / np.sqrt((v28 if w == LUNA_H else v7) * w * 12)
        # zbuciumul
        D["zb_60"], D["zb_1z"], D["zb_7z"] = .5 * raport_ln(q.v1h, q.v1z), .5 * raport_ln(q.v1z, q.v7), .5 * raport_ln(q.v7, q.v28)
        D["zb_nivel"], D["zb_zgomot"] = np.log(np.sqrt(np.maximum(v7, 1e-10)) / .003), .5 * np.log(q.vr)
        z5 = np.clip(q.r5 / np.where(np.isfinite(q.Z.sig), q.Z.sig, 1.0), -8, 8)      # partea dispersiei făcută în sus, față de cea făcută în jos (−1…1)
        q._pune("us", np.where(z5 > 0, z5 ** 2, 0))
        q._pune("uj", np.where(z5 < 0, z5 ** 2, 0))
        for k, w in (("240", 48), ("720", 144)):
            D[f"urcus_{k}"] = (q.suma("us", w) - q.suma("uj", w)) / np.maximum(q.suma("us", w) + q.suma("uj", w), 1e-9)
        # locul în interval
        hi, lo = B["c"] + B["h"], B["c"] - B["l"]
        ext = {w: (q.extrem(hi, w), q.extrem(lo, w, -1)) for w in (12, B_ZI)}
        D["loc_60"], D["loc_1z"] = _loc(c, *ext[12]), _loc(c, *ext[B_ZI])
        for k, w in (("7z", 168), ("28z", LUNA_H)):
            s, j = np.fmax(q.extrem_o(q.O["sus"], w), ext[B_ZI][0]), np.fmin(q.extrem_o(q.O["jos"], w, -1), ext[B_ZI][1])
            D[f"loc_{k}"] = _loc(c, s, j)
        D["sub_varf"] = (c - s) / np.sqrt(v28 * LUNA_H * 12)
        c0 = np.nan_to_num(c[:1])                            # prețul mediu plătit: din barele de 5 minute, cântărite cu volumul (aici, ln-ul prețului, față de primul rând)
        q._pune("pv", np.nan_to_num(B["c"] - c0) * np.nan_to_num(B["v"].astype("f8")))
        for k, w in (("240", 48), ("1z", B_ZI)):
            D[f"platit_{k}"] = (c - c0 - q.suma("pv", w) / np.maximum(q.suma("v", w), 1)) / lat[w]
        # drumul
        for k, w in (("60", 13), ("1z", B_ZI + 1)):
            D[f"drum_{k}"] = np.nan_to_num(q.drept(B["c"], w, q.r))
        D["drum_7z"] = np.nan_to_num(q.drept(q.O["c"], 168, q.uh)[q.inv])
        # cozile: cât a urcat sau a coborât o bară peste capetele ei, înainte să se întoarcă
        op = np.concatenate([B["c"][:1], B["c"][:-1]]) + B["o"]
        q._pune("cs", np.nan_to_num(np.maximum(hi - np.maximum(op, B["c"]), 0)))
        q._pune("cj", np.nan_to_num(np.maximum(np.minimum(op, B["c"]) - lo, 0)))
        D["coada_sus_60"], D["coada_jos_60"], D["coada_sus_240"] = q.suma("cs", 12) / lat[12], q.suma("cj", 12) / lat[12], q.suma("cs", 48) / lat[48]
        # volumul
        n1 = np.maximum(q.suma("n", B_ZI), 1)
        nh = {w: np.maximum(q.suma_o("nh", w), 1) for w in (168, LUNA_H)}
        zi_v = q.suma("v", B_ZI)
        D["vol_5"] = raport_ln(B["v"][q.r] + 100, zi_v / n1 + 100)
        D["vol_60"] = raport_ln(q.suma("v", 12) + 1000, q.suma_o("qv", 168) / nh[168] + 1000)
        D["vol_1z"] = raport_ln(zi_v / n1 * B_ZI + 1e4, q.suma_o("qv", LUNA_H) / nh[LUNA_H] * 24 + 1e4)
        D["vol_nivel"] = np.log(q.suma_o("qv", 168) / nh[168] * 24 / 3e7 + 1e-4)
        D["vol_marime"] = raport_ln(q.suma("v", 12) / np.maximum(q.suma("n_", 12) if "n_" in q._c else _tranz(q, 12), 1), q.suma_o("qv", 168) / np.maximum(q.suma_o("nt", 168), 1))
        D["vol_misc_5"], D["vol_misc_60"] = D["misc_5"] * np.clip(D["vol_5"], -2, 3), D["misc_60"] * np.clip(D["vol_60"], -2, 3)
        D["rez_departe"], D["rez_tare"], D["spr_departe"], D["spr_tare"] = _trepte(q)
        lat_o = np.where(np.isfinite(q.Z.sig), q.Z.sig, np.nan) * 12 ** .5
        D["ceas_60"], D["ceas_240"] = (q.ceas(q.O["c"], h, 28, lat_o) for h in (1, 4))
        v = (q.tr[:, None] - q.F["listata"]) / 86400
        D["vechime"] = np.where(q.F["listata"] > 0, np.log(np.clip(v, 1, 365) / 60), 0.0)
        g = q.F["grup"]
        D["e_actiune"], D["e_marfa"] = (g == 1) * 1.0, (g == 2) * 1.0
        # drumul clasei
        E = {}
        f7, f28 = np.where(q.f7 > 0, q.f7, q.f1z), np.where(q.f28 > 0, q.f28, q.f1z)
        for k, w, _om in FERESTRE:
            E[f"f_misc_{k}"] = q.suma("f", w) / np.sqrt(.5 * (q.f1z + f7) * np.maximum(q.suma("fp", w), .02 * w))
        rest = q.suma("f", 12) * 0 + _de_la_ora(q)
        for k, w, _om in ORE:
            E[f"f_misc_{k}"] = (q.suma_o("fr", w) + rest) / np.sqrt((f28 if w == LUNA_H else f7) * w * 12)
        E["f_zb_60"], E["f_zb_1z"], E["f_zb_7z"] = .5 * raport_ln(q.f1h, q.f1z), .5 * raport_ln(q.f1z, q.f7), .5 * raport_ln(q.f7, q.f28)
        E["f_zb_nivel"] = np.log(np.sqrt(np.maximum(f7, 1e-10)) / .001)
        drum = np.cumsum(q.f5, 0)
        E["f_loc_1z"] = _loc(drum[q.r], q.extrem(drum, B_ZI), q.extrem(drum, B_ZI, -1))
        dh = np.cumsum(q.fo, 0)
        for k, w in (("7z", 168), ("28z", LUNA_H)):
            E[f"f_loc_{k}"] = _loc(dh[q.uh][q.inv], q.extrem_o(dh, w), q.extrem_o(dh, w, -1))
        E["f_drum_60"], E["f_drum_1z"] = (np.nan_to_num(q.drept(drum, w, q.r)) for w in (13, B_ZI + 1))
        E["f_ceas_60"], E["f_ceas_240"] = (q.ceas(dh, h, 28, q.Z.sf) for h in (1, 4))
        T = lambda x: np.stack([x[:, (g == k) & (q.Z.w > 0)].sum(1) for k in range(3)], 1)
        E["f_vol_60"], E["f_vol_1z"] = raport_ln(T(q.suma("v", 12)), T(q.suma_o("qv", 168)) / 168), raport_ln(T(zi_v), T(q.suma_o("qv", 168)) / 7)
        fara = ~np.array([((g == k) & (q.Z.w > 0)).any() for k in range(3)])
        E = {k: np.where(fara, np.nan, x) for k, x in E.items()}
    return PROPRIU.aduna(D, (q.R, q.M)), FACTOR.aduna({k: pe_clase(x) for k, x in E.items()}, (q.R, 4)), q.gata


def _tranz(q, w):
    """Numărul de tranzacții din ultimele w bare (numele `n` e ocupat în cadru de numărătoarea barelor)."""
    q._pune("n_", np.nan_to_num(q.B["n"].astype("f8")))
    return q.suma("n_", w)


def _de_la_ora(q):
    """Mișcarea factorului de la ultima oră încheiată până la rând [R, 3]."""
    k = ((q.tr - q.ot[q.uh][q.inv]) // 300).astype(int)      # câte bare au trecut de la ora întreagă
    x = q._c["f"]
    return x[q.r + 1] - x[q.r + 1 - k]


LAT_OBICEI = .025                                            # cam cât diferă piețele între ele la obiceiul acesta (martie 2025 și aprilie 2026)


def _obicei(Z) -> np.ndarray:
    """O dată pe zi, din orele ultimelor 28 de zile: cât își continuă fiecare piață, în următoarele 4 ore, mișcarea din 4 ore (minus = o dă înapoi), față de celelalte."""
    if getattr(Z, "_grafic", None) is None:
        d = suma_pe(Z.z, 4)
        Z._grafic = obiceiul(d[:-4], d[4:])
    return Z._grafic


def _varf_cand(q) -> np.ndarray:
    """[R, M]: cu câte ore e mai nou vârful lunii decât groapa ei, din 672; NaN sub o săptămână de istorie."""
    o = []
    for x, s in ((q.O["sus"], 1), (q.O["jos"], -1)):
        V = q.fereastra_o(s * x, LUNA_H)
        k = np.isfinite(V)
        o.append(np.where(k.sum(-1) >= 168, np.where(k, V, -np.inf)[..., ::-1].argmax(-1), np.nan))      # vechimea, în ore: 0 = ultima oră încheiată
    return ((o[1] - o[0]) / LUNA_H)[q.inv]


def rezerva(q, X) -> np.ndarray:
    """Intrările de rezervă [R, M, …] pentru rândurile cadrului; X = ce a dat `din_cadru`."""
    B, D, ora = q.B, {}, q.sigma(12)
    with np.errstate(all="ignore"):
        D["obicei_240"] = X[..., PROPRIU.cod.index("misc_240")].astype("f8") * np.clip(_obicei(q.Z) / LAT_OBICEI, -4, 4)
        sus, jos = q.extrem(q.r5, B_ZI), q.extrem(q.r5, B_ZI, -1)
        D["salt_1z"] = np.where(sus >= -jos, sus, jos) / ora
        q._pune("_vs", np.nan_to_num(B["v"].astype("f8")) * np.sign(q.r5))
        D["vol_parte_1z"] = q.suma("_vs", B_ZI) / np.where(q.suma("v", B_ZI) > 0, q.suma("v", B_ZI), np.nan)
        D["varf_cand"] = _varf_cand(q)
        # prețurile rotunde: două cifre (0,50; 1,1; 88.000); la o jumătate din mișcarea unei ore de el, semnul e cel mai tare
        c = B["c"][q.r]
        p = np.exp(c)
        pas = 10.0 ** (np.floor(np.log10(p)) - 1)
        u = np.log(p / (np.rint(p / pas) * pas)) / (.5 * ora)
        D["rotund"] = u * np.exp(1 - np.abs(u))
        a = q.uh[:, None] + 1 - H_ZI * np.arange(1, 29)      # aceeași oră de ceas, în ultimele 28 de zile
        V = np.where((a >= 0)[..., None], np.where(np.isfinite(q.O["rv"]), q.O["qv"], np.nan)[np.maximum(a, 0)], np.nan)
        k = np.isfinite(V)
        n = k.sum(1)
        asta = np.where(n >= 7, np.where(k, V, 0).sum(1) / np.maximum(n, 1), np.nan)[q.inv]
        D["ora_ei"] = raport_ln(asta + 1000, q.suma_o("qv", LUNA_H) / np.maximum(q.suma_o("nh", LUNA_H), 1) + 1000, 3)
    return REZERVA.aduna(D, (q.R, q.M))


def intrari(c) -> dict:
    return pe_viu(sys.modules[__name__], c)


def istoric(dosar, de_la, pana_la, viu=False) -> tuple:
    """Pentru mașina de noapte: rândurile de învățat (propriu, factor)."""
    return istoric_simt(sys.modules[__name__], dosar, de_la, pana_la, viu)
