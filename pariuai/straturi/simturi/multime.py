"""Banii mulțimii: ce poziții se deschid și se închid pe Binance, de ce parte stau conturile, cât se plătește pentru a sta LONG sau SHORT (finanțarea) și cât de scump e contractul față de indice (prima).

Ora la care se știe: pozițiile deschise și raportul LONG/SHORT cu ora T se folosesc abia la T + 5 minute (Binance le publică la 21–58 s), deci mișcarea lor se compară cu mișcarea prețului din aceleași
minute, nu cu cea de după. Prima ultimelor 5 minute se află abia după vreun minut, deci se folosește până la t − 5 minute. Finanțarea decontată se află la 5 minute după decontare; cea care vine se
socotește din prima de la ultima decontare încoace, cu formula Binance. Conturile și pozițiile mari
(`ta`, `tp`) nu se folosesc: pe viu cer cheie."""
from __future__ import annotations

import sys

import numpy as np

from . import Lista, media_clasei, obiceiul, pe_clase, pe_viu, raport_ln, semn_ln, suma_pe
from .bare import B_ZI, LUNA_H, istoric_simt
from ..comun import PRIMITE

ID = "multime"
CE = "poziții deschise, cine e LONG și cine e SHORT, finanțare, primă, lichidări"
BARE = 8640

PROPRIU = Lista(
    ("poziții deschise", [("poz_15", "pozițiile deschise în ultimele 15 minute, față de obicei"), ("poz_60", "pozițiile deschise în ultima oră"), ("poz_240", "pozițiile deschise în ultimele 4 ore"), ("poz_1z", "pozițiile deschise în ultima zi"),
                          ("poz_7z", "pozițiile deschise în ultima săptămână"), ("poz_luna", "câte poziții sunt deschise, față de media lunii"), ("poz_volum", "câte zile de volum stau în poziții")]),
    ("poziții și preț", [("noi_60", "poziții noi pe urcare (+) sau pe coborâre (−), ultima oră"), ("noi_1z", "poziții noi pe urcare (+) sau pe coborâre (−), ultima zi"),
                         ("inch_60", "poziții închise pe coborâre (+) sau pe urcare (−), ultima oră"), ("inch_1z", "poziții închise pe coborâre (+) sau pe urcare (−), ultima zi")]),
    ("LONG și SHORT", [("ls_nivel", "câte conturi stau LONG, față de luna ei"), ("ls_cat", "câte conturi stau LONG la fiecare cont SHORT"), ("ls_60", "cum s-au mutat conturile în ultima oră"), ("ls_240", "cum s-au mutat conturile în 4 ore"),
                       ("ls_1z", "cum s-au mutat conturile în ultima zi"), ("ls_fata", "câte conturi stau LONG, față de celelalte piețe")]),
    ("finanțare", [("fin_vine", "finanțarea care vine, pe zi"), ("fin_ultima", "ultima finanțare plătită, pe zi"), ("fin_schimb", "finanțarea care vine față de ultima"), ("fin_7z", "finanțarea medie a săptămânii"),
                   ("fin_fata", "finanțarea care vine, față de a celorlalte"), ("plata_vine", "plata care vine, cu cât e mai aproape"), ("plata_fost", "plata abia trecută"), ("fin_minute", "cât mai e până la decontare"),
                   ("fin_interval", "la câte ore se plătește")]),
    ("primă", [("pr_acum", "prima din ultimele 15 minute, față de obiceiul zilei"), ("pr_60", "prima ultimei ore, față de zi"), ("pr_1z", "prima zilei, față de săptămână"), ("pr_nivel", "cât de scump e contractul față de indice"),
               ("pr_sus", "cât de sus a sărit prima în ultima oră"), ("pr_jos", "cât de jos a căzut prima în ultima oră"), ("pr_fata", "prima ei, față de a celorlalte")]),
    ("lichidări", [("lich_long", "LONG-uri închise în cădere, ultima oră"), ("lich_short", "SHORT-uri închise în urcare, ultima oră"), ("lich_long_240", "LONG-uri închise în cădere, 4 ore"), ("lich_short_240", "SHORT-uri închise în urcare, 4 ore")]),
    ("clasa", [("e_actiune", "e acțiune sau indice"), ("e_marfa", "e marfă")]))
FACTOR = Lista(
    ("poziții deschise", [("f_poz_60", "pozițiile deschise în toată clasa, ultima oră"), ("f_poz_240", "pozițiile deschise în toată clasa, 4 ore"), ("f_poz_1z", "pozițiile deschise în toată clasa, ultima zi"),
                          ("f_noi_1z", "poziții noi pe urcare sau pe coborâre, toată clasa, ultima zi"), ("f_inch_1z", "poziții închise, toată clasa, ultima zi"), ("btc_poz_60", "pozițiile deschise pe BTC, ultima oră"), ("btc_poz_1z", "pozițiile deschise pe BTC, ultima zi")]),
    ("LONG și SHORT", [("f_ls_nivel", "câte conturi stau LONG în toată clasa"), ("f_ls_60", "cum s-au mutat conturile, toată clasa, ultima oră"), ("f_ls_1z", "cum s-au mutat conturile, toată clasa, ultima zi"), ("btc_ls", "câte conturi stau LONG pe BTC")]),
    ("finanțare și primă", [("f_fin", "finanțarea care vine, toată clasa"), ("f_fin_schimb", "finanțarea care vine față de ultima, toată clasa"), ("btc_fin", "finanțarea care vine pe BTC"), ("f_pr_60", "prima ultimei ore, toată clasa"),
                            ("f_pr_1z", "prima zilei față de săptămână, toată clasa"), ("btc_pr", "prima BTC din ultimele 15 minute")]),
    ("lichidări", [("f_lich_long", "LONG-uri închise în cădere, toată clasa"), ("f_lich_short", "SHORT-uri închise în urcare, toată clasa")]))
INTRARI = {"propriu": PROPRIU.cod, "factor": FACTOR.cod}      # lista aceasta o cere, neschimbată, și `hotarare/parere.py` (sigilat): ce e nou intră numai în rezervă
LISTE = {"propriu": PROPRIU, "factor": FACTOR}
# rezerva: un copil le poate primi prin gena `cu`; propoziția e pentru pagină
REZERVA = Lista((PRIMITE, [
    ("fin_cedat", "finanțarea de acum, peste obiceiul ei × cât cade ea de obicei după"), ("fin_de_cand", "de câte ore plătește aceeași parte mai mult ca de obicei"),
    ("prinsi_1z", "prețul de acum față de cel la care au intrat pozițiile ultimei zile"), ("arc_1z", "poziții noi adunate în ultima zi, cu prețul pe loc"),
    ("lich_varf_240", "cea mai violentă închidere forțată din 4 ore, stinsă cu timpul")]))
PROPOZITII = {
    "fin_cedat": "Cade ea după ce cei LONG plătesc mult? Finanțarea de acum, peste obiceiul ei, înmulțită cu cât a cedat ea în cele 8 ore de după, în ultimele 28 de zile.",
    "fin_de_cand": "De câte ore la rând plătește aceeași parte mai mult ca de obicei: plus = cei LONG, minus = cei SHORT.",
    "prinsi_1z": "La ce preț au intrat cei noi: prețul de acum față de prețul mediu la care s-au deschis pozițiile ultimei zile. Minus = cine a intrat LONG e pe pierdere.",
    "arc_1z": "Arcul strâns: poziții noi care se adună cât timp prețul stă pe loc. Întrebarea e dacă pleacă apoi mai tare.",
    "lich_varf_240": "Cea mai violentă închidere forțată din ultimele 4 ore: cât de mare a fost și de câtă vreme a trecut. Plus = LONG-uri închise în cădere, minus = SHORT-uri închise în urcare."}
# cum se scrie pe ecran fiecare intrare (formele, în VIU.md)
_OB, _ORA, _FIN = ["lin", 1, "× cât de obicei"], ["lin", .25, "× mișcarea unei ore"], ["semn", .01, "% pe zi"]
_ALT, _NOU = ["lin", 1, "puncte (0 = ca la celelalte)"], ["lin", 1, "puncte (0 = neschimbată)"]      # diferențe pe scara logaritmică a finanțării și a primei
VALORI = {"propriu": {**{c: _OB for c, g in zip(PROPRIU.cod, PROPRIU.grup) if g in ("poziții deschise", "poziții și preț", "LONG și SHORT")}, "poz_luna": ["exp", 1, "× media lunii"], "poz_volum": ["exp", 1, "zile de volum"],
                      "ls_cat": ["exp", 1, "LONG la un SHORT"], "ls_fata": ["exp", 1, "× față de celelalte"], "fin_vine": _FIN, "fin_ultima": _FIN, "fin_7z": _FIN, "fin_schimb": _NOU, "fin_fata": _ALT, "pr_fata": _ALT, "plata_vine": ["semn", .01, "%, scade cu depărtarea"], "plata_fost": ["semn", .01, "%, scade cu timpul"],
                      "fin_minute": ["exp", 60, "minute"], "fin_interval": ["exp", 8, "ore"], "pr_acum": _ORA, "pr_60": _ORA, "pr_1z": _ORA, "pr_nivel": ["semn", .01, "%"], "pr_sus": ["lin", .5, "× mișcarea unei ore"], "pr_jos": ["lin", .5, "× mișcarea unei ore"],
                      **{c: ["ln1p", 1, "× cât se închide de obicei"] for c in PROPRIU.cod if c.startswith("lich_")}, "e_actiune": ["da_nu"], "e_marfa": ["da_nu"],
                      "fin_cedat": ["lin", 1, "puncte (plus = de obicei cade)"], "fin_de_cand": ["semn", 1, "ore"], "prinsi_1z": _OB, "arc_1z": ["lin", 1, "puncte (0 = nimic adunat)"], "lich_varf_240": ["semn", 1, "× cât se închide de obicei"]},
          "factor": {**{c: _OB for c, g in zip(FACTOR.cod, FACTOR.grup) if g in ("poziții deschise", "LONG și SHORT")}, "f_fin": _FIN, "f_fin_schimb": _NOU, "btc_fin": _FIN, "f_pr_60": _ORA, "f_pr_1z": _ORA, "btc_pr": _ORA,
                     "f_lich_long": ["ln1p", 1, "× cât se închide de obicei"], "f_lich_short": ["ln1p", 1, "× cât se închide de obicei"]}}

DOBANDA, PRAG = 1e-4, 5e-4                                   # formula Binance: dobânda pe 8 ore și cât poate trage ea finanțarea spre sine


def _mers(q, camp, w_bare, w_ore, plafon):
    """Schimbările unui câmp (ln) pe ferestre de bare și de ore, împărțite la oscilația lui obișnuită de la o oră la alta (ultima săptămână) ori rădăcina ferestrei."""
    x, h = q.B[camp].astype("f8"), q.O[camp].astype("f8")
    d = np.concatenate([np.full((1, q.M), np.nan), h[1:] - h[:-1]])
    k = np.isfinite(d)
    q._pune_o(f"_d2{camp}", np.where(k, np.minimum(np.nan_to_num(d) ** 2, plafon ** 2), 0))
    q._pune_o(f"_dn{camp}", k)
    n = q.suma_o(f"_dn{camp}", 168)
    sd = np.where(n >= 24, np.sqrt(np.maximum(q.suma_o(f"_d2{camp}", 168) / np.maximum(n, 1), 1e-8)), np.nan)
    o = {w: (x[q.r] - q.inapoi(x, w)) / (sd * (w / 12) ** .5) for w in w_bare}
    o.update({("h", w): (x[q.r] - q.inapoi_o(camp, w)) / (sd * w ** .5) for w in w_ore})
    q._pune_o(f"_{camp}", np.nan_to_num(h))
    q._pune_o(f"_{camp}2", np.nan_to_num(h) ** 2)
    q._pune_o(f"_{camp}n", np.isfinite(h))
    m = np.maximum(q.suma_o(f"_{camp}n", LUNA_H), 1)
    med = np.where(m >= 72, q.suma_o(f"_{camp}", LUNA_H) / m, np.nan)
    lat = np.sqrt(np.maximum(q.suma_o(f"_{camp}2", LUNA_H) / m - med ** 2, 0))
    return x[q.r], o, sd, med, lat


def _finantarea(q) -> dict:
    """Finanțarea care vine (socotită) și cea abia trecută, pe decontare, în fracții; cât mai e și cât a trecut, în minute."""
    B = q.B
    ore = np.where(np.isfinite(B["fa"][q.r]), np.maximum(B["fh"][q.r], 1), np.nan).astype("f8")
    fa = B["fa"][q.r].astype("f8")
    pas = ore * 60
    trecut = np.where(np.isfinite(fa), np.mod(fa, pas), np.nan)                 # minute de la ultima decontare din orar
    ultima_stiuta = fa < pas                                 # cea din orar a fost și aflată
    # media primei de la decontare încoace, fiecare bară cântărită cu locul ei (formula Binance)
    p = B["pc"].astype("f8")
    k = np.arange(len(p), dtype="f8")[:, None]
    are = np.isfinite(p)
    for nume, x in (("_p", np.nan_to_num(p)), ("_kp", np.nan_to_num(p) * k), ("_pn", are * 1.0), ("_kpn", are * k)):
        if nume not in q._c:
            q._pune(nume, x)

    def medie(n):
        """Media cântărită a primei pe n bare (n [R, M]) până la t, fără ultima, care încă nu se știe."""
        b = q.r[:, None]
        a = np.maximum(b + 1 - n, 0).astype(int)
        i = np.arange(q.M)[None]
        S = lambda c: q._c[c][b, i] - q._c[c][a, i]
        return (S("_kp") - (a - 1) * S("_p")) / np.where(S("_pn") > 0, S("_kpn") - (a - 1) * S("_pn"), np.nan)

    def rata(P):
        return (P + np.clip(DOBANDA * 1.0 - P, -PRAG, PRAG)) / (8 / ore)
    n = np.nan_to_num(trecut // 5)
    vine = rata(np.where(n >= 3, medie(np.maximum(n, 1)), medie(np.full_like(n, 12))))
    ultima = np.where(ultima_stiuta, B["fr"][q.r], rata(medie(np.nan_to_num(pas / 5, nan=1).clip(1, 288))))      # abia decontată și încă neaflată: din prima
    return {"vine": vine, "ultima": ultima, "ramas": pas - trecut, "trecut": trecut, "ore": ore}


def din_cadru(q) -> tuple:
    B, D, E, F = q.B, {}, {}, q.F
    g, zero, ib = F["grup"], np.zeros((q.R, q.M)), F["btc"]
    with np.errstate(all="ignore"):
        # pozițiile deschise: fotografia de acum 5 minute, deci prețul cu care se compară e tot cel de acum 5 minute
        oi, z, sd, med, _lat = _mers(q, "oi", (3, 12, 48, B_ZI), (168,), .2)
        D["poz_15"], D["poz_60"], D["poz_240"], D["poz_1z"], D["poz_7z"] = z[3], z[12], z[48], z[B_ZI], z["h", 168]
        D["poz_luna"] = np.clip(oi - med, -4, 4)
        n7 = np.maximum(q.suma_o("nh", 168), 1)
        D["poz_volum"] = np.clip(oi + B["c"][q.r] - np.log(np.maximum(q.suma_o("qv", 168) / n7 * 24, 1)), -6, 6)
        c = B["c"]
        r1 = {w: q.inapoi(c, 1) - q.inapoi(c, 1 + w) for w in (12, B_ZI - 1)}
        for k, w, wr in (("60", 12, 12), ("1z", B_ZI, B_ZI - 1)):
            s = np.tanh(r1[wr] / q.sigma(w))
            D[f"noi_{k}"], D[f"inch_{k}"] = np.maximum(z[w], 0) * s, np.minimum(z[w], 0) * s
        # conturile
        ga, l, _sd, m, lat = _mers(q, "ga", (12, 48, B_ZI), (), .5)
        D["ls_nivel"], D["ls_cat"] = (ga - m) / np.maximum(lat, .03), ga
        D["ls_60"], D["ls_240"], D["ls_1z"] = l[12], l[48], l[B_ZI]
        D["ls_fata"] = ga - media_clasei(q, ga, True)[:, g]
        # finanțarea
        f = _finantarea(q)
        zi = 24 / f["ore"] * 1e4                             # pb pe zi
        D["fin_vine"], D["fin_ultima"] = semn_ln(f["vine"] * zi), semn_ln(f["ultima"] * zi)
        D["fin_schimb"] = D["fin_vine"] - D["fin_ultima"]
        fz = q.O["fz"].astype("f8")
        q._pune_o("_fz", np.nan_to_num(fz))
        q._pune_o("_fzn", np.isfinite(fz))
        D["fin_7z"] = semn_ln(q.suma_o("_fz", 168) / np.where(q.suma_o("_fzn", 168) >= 24, q.suma_o("_fzn", 168), np.nan) * 1e4)
        D["fin_fata"] = D["fin_vine"] - media_clasei(q, D["fin_vine"], True)[:, g]
        D["plata_vine"], D["plata_fost"] = semn_ln(f["vine"] * 1e4 * np.exp(-f["ramas"] / 45)), semn_ln(f["ultima"] * 1e4 * np.exp(-f["trecut"] / 45))
        D["fin_minute"], D["fin_interval"] = np.log(np.maximum(f["ramas"], 1) / 60), np.log(f["ore"] / 8)
        # prima
        ora = q.sigma(12)
        P = lambda w: q.suma("_p", w, 1) / np.where(q.suma("_pn", w, 1) > 0, q.suma("_pn", w, 1), np.nan)
        p3, p12, pz = P(3), P(12), P(B_ZI)
        pr = q.O["pr"].astype("f8")
        q._pune_o("_pr", np.nan_to_num(pr))
        q._pune_o("_prn", np.isfinite(pr))
        p7 = q.suma_o("_pr", 168) / np.where(q.suma_o("_prn", 168) >= 24, q.suma_o("_prn", 168), np.nan)
        D["pr_acum"], D["pr_60"], D["pr_1z"], D["pr_nivel"] = (p3 - pz) / ora * 4, (p12 - pz) / ora * 4, (pz - p7) / ora * 4, semn_ln(p12 * 1e4)
        D["pr_sus"], D["pr_jos"] = (q.extrem(B["ph"], 12, 1, 1) - p12) / ora * 2, (q.extrem(B["pl"], 12, -1, 1) - p12) / ora * 2
        D["pr_fata"] = D["pr_nivel"] - media_clasei(q, D["pr_nivel"], True)[:, g]
        # lichidări: pozițiile scad în aceleași 5 minute în care prețul cade (LONG-uri închise) sau urcă (SHORT-uri închise)
        x = B["oi"].astype("f8")
        d = np.concatenate([np.zeros((1, q.M)), np.nan_to_num(x[1:] - x[:-1])])
        r = np.concatenate([np.zeros((1, q.M)), q.r5[:-1]])
        sg = np.where(np.isfinite(q.Z.sig), q.Z.sig, 1.0)
        scade = np.maximum(-d, 0)
        q._pune("_ll", scade * (r < -sg))
        q._pune("_ls", scade * (r > sg))
        for k, w in (("", 12), ("_240", 48)):
            D["lich_long" + k], D["lich_short" + k] = np.log1p(q.suma("_ll", w) / (sd * (w / 12) ** .5)), np.log1p(q.suma("_ls", w) / (sd * (w / 12) ** .5))
        D["e_actiune"], D["e_marfa"] = (g == 1) * 1.0 + zero, (g == 2) * 1.0 + zero
        # clasa întreagă
        for a, b in (("f_poz_60", "poz_60"), ("f_poz_240", "poz_240"), ("f_poz_1z", "poz_1z"), ("f_noi_1z", "noi_1z"), ("f_inch_1z", "inch_1z"), ("f_ls_nivel", "ls_nivel"), ("f_ls_60", "ls_60"), ("f_ls_1z", "ls_1z"), ("f_fin", "fin_vine"),
                     ("f_fin_schimb", "fin_schimb"), ("f_pr_60", "pr_60"), ("f_pr_1z", "pr_1z"), ("f_lich_long", "lich_long"), ("f_lich_short", "lich_short")):
            E[a] = media_clasei(q, np.clip(D[b], -8, 8))
        for a, b in (("btc_poz_60", "poz_60"), ("btc_poz_1z", "poz_1z"), ("btc_ls", "ls_nivel"), ("btc_fin", "fin_vine"), ("btc_pr", "pr_acum")):
            E[a] = np.repeat(D[b][:, [ib]], 3, 1) if ib >= 0 else np.full((q.R, 3), np.nan)
        fara = ~np.array([((g == k) & (q.Z.w > 0)).any() for k in range(3)])
        E = {k: np.where(fara, np.nan, y) for k, y in E.items()}
    ok = q.gata & np.isfinite(oi) & np.isfinite(ga) & np.isfinite(D["pr_60"])
    return PROPRIU.aduna(D, (q.R, q.M)), FACTOR.aduna({k: pe_clase(y) for k, y in E.items()}, (q.R, 4)), ok


LAT_CEDAT, PLATA_MARE, ORE_PLATA = .02, 6e-4, 168            # cam cât diferă piețele între ele la obiceiul acesta (martie 2025 și aprilie 2026); de la cât pe zi plata celor LONG e peste cea obișnuită (3 pb); cel mult câte ore se numără


def _cedat(q) -> tuple:
    """O dată pe zi, din orele ultimelor 28 de zile: (obiceiul finanțării fiecărei piețe, în scara lui `fin_vine`; cât cade ea, fără piață, în cele 8 ore de după o finanțare peste obicei)."""
    Z = q.Z
    if getattr(Z, "_multime", None) is None:
        x = semn_ln(q.O["fz"][Z.ore].astype("f8") * 1e4)
        k = np.isfinite(x)
        med = np.where(k.sum(0) >= 72, np.where(k, x, 0).sum(0) / np.maximum(k.sum(0), 1), np.nan)
        y = suma_pe(Z.e[1:], 8)
        Z._multime = med, -obiceiul(x[:len(y)] - med, y)
    return Z._multime


def _de_cand(q) -> np.ndarray:
    """[R, M]: de câte ore la rând plătește aceeași parte mai mult ca de obicei; plus = LONG, minus = SHORT, 0 = niciuna."""
    x = q.fereastra_o(q.O["fz"].astype("f8"), ORE_PLATA)
    s = np.where(x < 0, -1, np.where(x > PLATA_MARE, 1, 0))
    alta = (s != s[..., -1:])[..., ::-1]                     # de la cea mai nouă oră înapoi: prima care nu mai e la fel
    return (s[..., -1] * np.where(alta.any(-1), alta.argmax(-1), ORE_PLATA))[q.inv].astype("f8")


def rezerva(q, X) -> np.ndarray:
    """Intrările de rezervă [R, M, …] pentru rândurile cadrului; X = ce a dat `din_cadru`."""
    B, D, ia = q.B, {}, lambda n: X[..., PROPRIU.cod.index(n)].astype("f8")
    med, cedat = _cedat(q)
    with np.errstate(all="ignore"):
        D["fin_cedat"] = (ia("fin_vine") - med) * np.clip(cedat / LAT_CEDAT, -4, 4)
        D["fin_de_cand"] = np.where(np.isfinite(ia("fin_ultima")), semn_ln(_de_cand(q)), np.nan)
        # pozițiile deschise într-o bară au intrat la prețul barei dinainte: fotografia lor e făcută cu cinci minute mai devreme
        oi, c = B["oi"].astype("f8"), B["c"]
        nou = np.concatenate([np.zeros((1, q.M)), oi[1:] - oi[:-1]])
        pret = np.concatenate([c[:1], c[:-1]])
        c0 = np.nan_to_num(c[:1])
        w = np.where(np.isfinite(pret), np.maximum(np.nan_to_num(nou), 0), 0)
        q._pune("_intr", w)
        q._pune("_intrp", w * np.nan_to_num(pret - c0))
        W = q.suma("_intr", B_ZI)
        D["prinsi_1z"] = np.where(W > 0, (c[q.r] - c0 - q.suma("_intrp", B_ZI) / np.where(W > 0, W, 1)) / q.sigma(B_ZI), np.nan)
        D["arc_1z"] = np.maximum(ia("poz_1z"), 0) * np.clip(-.5 * raport_ln(q.v1z, q.v7), 0, 2)
        # închiderile forțate, bară cu bară, în oscilații obișnuite; fiecare se stinge cu e la o oră, iar dintre cele rămase vorbește cea mai tare
        n = q.suma_o("_dnoi", 168)
        sd = np.where(n >= 24, np.sqrt(np.maximum(q.suma_o("_d2oi", 168) / np.maximum(n, 1), 1e-8) / 12), np.nan)
        r = np.concatenate([np.zeros((1, q.M)), q.r5[:-1]])
        sg = np.where(np.isfinite(q.Z.sig), q.Z.sig, 1.0)
        k = np.arange(len(oi))[:, None] / 12
        y = np.log(np.maximum(-np.nan_to_num(nou), 0)) + k
        a, b = (np.exp(q.extrem(np.where(m, y, np.nan), 48) - k[q.r]) for m in (r < -sg, r > sg))
        a, b = np.nan_to_num(a), np.nan_to_num(b)
        D["lich_varf_240"] = semn_ln(np.where(a >= b, a, -b) / sd)
    return REZERVA.aduna(D, (q.R, q.M))


def intrari(c) -> dict:
    return pe_viu(sys.modules[__name__], c)


def istoric(dosar, de_la, pana_la, viu=False) -> tuple:
    """Pentru mașina de noapte: rândurile de învățat (propriu, factor)."""
    return istoric_simt(sys.modules[__name__], dosar, de_la, pana_la, viu)
