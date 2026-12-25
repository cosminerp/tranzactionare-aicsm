"""Contul curajos (pariuai/curajos): motorul extins al plasei față de cel din studiu, bursa simulată comună, banii la cent, marja și lichidarea, viețile, executantul, comenzile, ziua, hrana,
creierele vii, repornirea fără dubluri, starea pentru ecran, paznicul și procesul separat. Fără rețea: un flux înregistrat mic, piețe false și un server de pe acest calculator.
Rulare: python tests/test_curajos.py (sub un minut). Nu depinde de ceas, de steagurile din rădăcină sau de variabilele de mediu."""
import calendar
import hashlib
import json
import math
import os
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import numpy as np  # noqa: E402
from flux_curajos import LIM, MARJA_10, MARJA_20, CeasFals, Flux, piete, reia  # noqa: E402
from test_plasa import COPIL, Server  # noqa: E402 — oprește și orice citire REST adevărată

from pariuai import curajos  # noqa: E402
from pariuai.curajos import convingere, ecran, invatare  # noqa: E402
from pariuai.curajos.brate import BursaUmbra, alege_batranul  # noqa: E402
from pariuai.curajos.casa import Casa  # noqa: E402
from pariuai.curajos.convingere import Oportunitate  # noqa: E402
from pariuai.curajos.flux import FluxViu, univers  # noqa: E402
from pariuai.curajos.jucator import Jucator, Tinta  # noqa: E402
from pariuai.curajos.piata import PiataVie  # noqa: E402
from pariuai.curajos.plasa_mare import FormatorMare, PlasaMare, marimi  # noqa: E402
from pariuai.curajos.proces import Proces  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402
from pariuai.plasa.bursa import Bursa, Latenta, cotatie_ev  # noqa: E402
from pariuai.plasa.conturi import MAKER, RAR, TAKER, Cont  # noqa: E402
from pariuai.plasa.formator import Formator  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="test_curajos_"))
B, S = "B", "S"
T0 = calendar.timegm((2026, 12, 28, 10, 0, 0)) * 1000
FISA = {"makerProtectionMillis": 20, "marginSchedules": {"europa": {"retail": MARJA_10}}, "marginLevels": MARJA_20}
DES = dict(tol_departare_pb=1.0, tol_apropiere_pb=3.0, pauza_apropiere_ms=1000)
_nr = [0]


def egal(a, b, e=1e-9):
    return abs(a - b) <= e * max(1.0, abs(a), abs(b))


def dosar():
    _nr[0] += 1
    d = TMP / str(_nr[0])
    d.mkdir()
    return d


# ================= o lume mică, cu registre puse de mână =================
def pune(p, b, a):
    """Registrul unei piețe, prețuri în pași: {preț: cantitate}."""
    c = p.carte
    c.b, c.a, c.ok = dict(b), dict(a), True
    c.bb, c.ba = max(b, default=0), min(a, default=0)


def piata(pf="PF_AUSD", pret=100.0, cant=50.0, **k):
    """Pasul 0,01; cel mai bun preț 99,95 / 100,05, apoi câte un nivel la fiecare pas."""
    p = PiataVie(pf, {"pas": 0.01, "zecimale": 2, "S": 20.0, "adv_usd": 1e9, "beta": 1.0, "binance": None, **k}, FISA)
    p.marcaj, p.t_marcaj, p.sigma, p.baza, p.date_bune = pret, 1, 10.0, 0.0, True
    m = round(pret * 100)
    pune(p, {m - 5 - i: cant for i in range(30)}, {m + 5 + i: cant for i in range(30)})
    return p


class Lume:
    """O casă pe piețe false, cu ora în mâna testului."""
    def __init__(self, n=1, capital=10000.0, poarta=False, jucatori=()):
        self.t, self.erori = T0, []
        self.piete = {f"PF_{chr(65 + i)}USD": piata(f"PF_{chr(65 + i)}USD") for i in range(n)}
        self.lat = Latenta(250)
        self.reg = Registru(dosar())
        self.casa = Casa("curajos", "Contul curajos", self.piete, self.lat, self.reg, lambda: self.t, lambda u, e: self.erori.append((u, e)), capital)
        if not poarta:
            self.casa.bursa.poarta = self.casa.bursa.poarta_imediat = None
        for j in jucatori:
            self.casa.adauga(j(self.piete, ".", {}))
        self.cont, self.bursa, self.ex = self.casa.cont, self.casa.bursa, self.casa.executant

    def pana(self, dt):
        """Trece timpul: mesajele ajung, secundele bat."""
        for _ in range(int(dt // 50)):
            self.t += 50
            self.bursa.pana_la(self.t)
            if self.t % 1000 == 0:
                self.casa.secunda(self.t)

    def pret(self, pf, pret, cant=50.0):
        """Toată piața se mută la prețul nou; marcajul vine cu un ticker nou."""
        p, m = self.piete[pf], round(pret * 100)
        p.marcaj, p.t_marcaj = pret, self.t
        pune(p, {m - 5 - i: cant for i in range(30)}, {m + 5 + i: cant for i in range(30)})
        self.casa.carte(pf, self.t)


class Proba(Jucator):
    id, nume = "proba", "Proba"

    def __init__(self, *a):
        super().__init__(*a)
        self.rez, self.ord, self.vieti = [], [], 0

    def rezultat(self, op, rez):
        self.rez.append(rez)

    def la_ordin(self, t, loc, ev):
        self.ord.append((t, loc, ev))

    def viata_noua(self, t):
        self.vieti += 1


def op(L, sens=1, mu=60.0, sd=80.0, **k):
    k = {"orizont_s": 60, "stop_pb": 50.0, "n_dovezi": 10000, "t_sursa": 20.0, "usd_max": 1000.0, "valabil_ms": 1000, "de_ce": "probă", **k}
    return Oportunitate("proba", k.pop("piata", "PF_AUSD"), sens, L.t, mu, sd, **k)


# ================= motorul plasei =================
def test_paritate():
    """Pe registrul adevărat: motorul extins, cu lățimi egale și fără locuri, dă exact umplerile formatorului din studiu; iar prin bursa comună a contului ies tot ele."""
    F = Flux()
    C, pi, lat = CeasFals(F.t0), piete(F), Latenta(250)
    U, conturi, case = {}, [], []

    def scrie(nume):
        U[nume] = []
        return lambda c, pf, sens, pret, cant, t, fel, inch, com, poz: U[nume].append((pf, t, sens, round(pret, 9), round(cant, 6), fel))
    for v, (k, q, tol) in enumerate(((0.3, 100.0, RAR), (0.5, 1000.0, DES))):
        par = {**tol, "Q": q, "plafon": 3 * q, "plafon_net_usd": None, "plafon_parte_usd": None}
        a, b = (Cont(f"{x}{v}", pi, lat, par, {}, k, scrie(f"{x}{v}")) for x in "ab")
        m = FormatorMare({pf: p.pas for pf, p in pi.items()}, par, {})
        m.k_piata, m.k_parte = dict.fromkeys(pi, 99.0), {B: dict.fromkeys(pi, k), S: dict.fromkeys(pi, k)}      # lățimea vine numai din cea pe parte
        b.motor, b.bursa = m, {pf: Bursa(m, pf, p.pas, lat, b, p.lot, p.carte) for pf, p in pi.items()}
        conturi += [a, b]
        casa = Casa(f"c{v}", "C", pi, lat, Registru(dosar()), C.ms, lambda u, e: (_ for _ in ()).throw(AssertionError((u, e))), 1e7)
        casa.bursa.poarta = None
        j = PlasaMare(pi, ".", {"marime": {"usd_pe_ordin": q, "usd_pe_piata": 3 * q, "usd_pe_parte": 1e9}})
        casa.adauga(j)
        j.motor.p.update(par)
        j.condu(dict.fromkeys(pi, k), dict.fromkeys(pi, k), {B: [], S: []})
        U[f"c{v}"] = u = []
        casa.cont.la_umplere = lambda d, u=u: u.append((d["piata"], d["t"], d["sens"], round(d["pret"], 9), round(d["cant"], 6), d["cum"]))
        case.append(casa)

    class Gazda:
        def inainte(self, t):
            for c in case:
                c.bursa.pana_la(t)
            for c in conturi:
                for b in c.bursa.values():
                    b.pana_la(t)

        def carte(self, p, t):
            e = cotatie_ev(p.simbol, t, p.carte.bb, p.carte.ba, p.pas)
            for c in conturi:
                c.bursa[p.simbol].cotatie(t, p.carte.bb, p.carte.ba, e)
            for c in case:
                c.carte(p.simbol, t)

        def carte_traversata(self, p, t):
            for c in case:
                if c.bursa.traversat(p.simbol):
                    c.bursa.cotatie(p.simbol, t)

        def nivel_disparut(self, p, cumparare, P):
            for c in case:
                c.bursa.nivel_disparut(p.simbol, B if cumparare else S, P)

        def tranzactie(self, p, t, cumparare, P, q, *_):
            for c in conturi:
                c.bursa[p.simbol].tranzactie(t, B if cumparare else S, P, q)
            for c in case:
                c.bursa.tranzactie(p.simbol, t, cumparare, P, q)

        def reper(self, p, t, fel):
            if fel == "marcaj" or p.cu_binance:
                for c in conturi:
                    c.bursa[p.simbol].reper(t, dict(fel="binance", piata=p.simbol, t=t, pret=p.reper()))
            for c in case:
                c.spune(t, p.simbol, fel)

        def calitate(self, p, t):
            for c in case:
                c.date_schimbate(p.simbol, t, p.date_bune)
            if not p.date_bune:
                for c in conturi:
                    c.bursa[p.simbol].cotatie(t, 0, 0, cotatie_ev(p.simbol, t, 0, 0, p.pas))

        def marimi(self, p, t):
            for c in conturi:
                c.motor.la_eveniment(dict(fel="marime", piata=p.simbol, t=t, S=p.S, sigma=p.sigma, baza=p.baza or 0.0))
            for c in case:
                c.jucatori["plasa"].marimi_noi(t, p.simbol)

        def reper_schimbat(self, p):
            for m in [c.motor for c in conturi] + [c.jucatori["plasa"].motor for c in case]:
                m.P[p.simbol].bin, m.P[p.simbol].ist = None, []

        def eroare(self, *a):
            raise AssertionError(a)

        secunda = minut = eveniment = lambda self, *a: None
    P = types.SimpleNamespace(flux=FluxViu(pi, Gazda(), C, None, LIM))
    reia(P, F, C)
    for v, minim in ((0, 13), (1, 16)):
        assert U[f"a{v}"] == U[f"b{v}"] == U[f"c{v}"] and len(U[f"a{v}"]) >= minim, (v, {k: len(x) for k, x in U.items()})
        a, c = conturi[2 * v], case[v].cont
        assert egal(a.net_total(), c.evalueaza() - 1e7, 1e-6)
    assert {x[5] for x in U["a1"]} == {0, 1, 2}              # și trecut prin noi, și la rând, și piața trecută peste noi


def motor(n=3, q=1000.0, piata_usd=3000.0):
    """Motorul extins pe n piețe la 100,00 (cel mai bun preț 99,95 / 100,05), S = 20 pb, sigma = 10 pb."""
    M = FormatorMare({f"P{i}": 0.01 for i in range(n)}, {**RAR, "Q": q, "plafon": piata_usd, "plafon_net_usd": None, "plafon_parte_usd": None}, {})
    M.k_piata = dict.fromkeys(M.P, None)
    for pf in M.P:
        M.la_eveniment(dict(piata=pf, t=0, fel="marime", S=20.0, sigma=10.0, baza=0.0))
        M.la_eveniment(dict(piata=pf, t=0, fel="binance", pret=100.0))
        M.la_eveniment(dict(cotatie_ev(pf, 1, 9995, 10005, 0.01)))
    return M


def test_latimi_pe_parte():
    """Lățime și mărime separate pe parte; None = pe partea aceea nu se deschide; partea care închide ascultă numai de regula din studiu."""
    M = motor(1)
    M.k_parte, M.q_parte = {B: {"P0": 2.0}, S: {"P0": 5.0}}, {B: {"P0": 400.0}, S: {}}
    A = {a["parte"]: a for a in M.la_eveniment(dict(piata="P0", t=60000, fel="binance", pret=100.0))}
    assert egal(A[B]["pret"], 99.70) and egal(A[S]["pret"], 100.60) and egal(A[B]["cant"], 4.0) and egal(A[S]["cant"], 10.0)      # 10 + 2 · 10 pb jos, 10 + 5 · 10 pb sus
    M.k_parte[S]["P0"] = None
    A = M.la_eveniment(dict(piata="P0", t=61000, fel="binance", pret=100.0))
    assert [(a["parte"], a["fel"]) for a in A] == [(S, "anuleaza")]
    M.k_parte[B]["P0"] = None
    M.la_eveniment(dict(piata="P0", t=62000, fel="umplere", parte=B, pret=99.70, cant=4.0))
    A = [a for a in M.la_eveniment(dict(piata="P0", t=90000, fel="binance", pret=100.0)) if a["parte"] == S]
    assert M.P["P0"].cred[S][2] and egal(M.P["P0"].cred[S][1], 4.0) and egal(M.P["P0"].cred[S][0], 10005) and M.P["P0"].cred[B] is None
    f = Formator({"P0": 0.01}, {**RAR, "plafon_net_usd": None})      # aceeași poziție la motorul din studiu: aceeași ieșire
    f.P["P0"].__dict__.update({k: v for k, v in M.P["P0"].__dict__.items()})
    assert f.tinta(f.P["P0"], S, 90000) == M.tinta(M.P["P0"], S, 90000)
    M.inchise.add("P0")
    M.k_parte[B]["P0"] = 1.0
    assert M.tinta(M.P["P0"], B, 90000) is None and M.tinta(M.P["P0"], S, 90000)


def test_locurile():
    """Plafonul pe o parte ține ordinele de intrare plus stocul; locurile se dau în ordine, cel care nu încape întreg se micșorează; când stocul crește, ordinele se strâng."""
    M = motor(5)
    pf = list(M.P)
    M.k_parte = {B: dict.fromkeys(pf, 1.0), S: dict.fromkeys(pf, 1.0)}
    ordine = {B: ["P3", "P1", "P0", "P2", "P4"], S: ["P0"]}
    M.aloca(3500.0, ordine)
    assert M.alocat[B] == {"P3": 1000.0, "P1": 1000.0, "P0": 1000.0, "P2": 500.0} and M.alocat[S] == {"P0": 1000.0}
    for p in pf:
        M.la_eveniment(dict(piata=p, t=60000, fel="binance", pret=100.0))
    usd = lambda parte: sum(x.cred[parte][1] * 100 for x in M.P.values() if x.cred[parte] and not x.cred[parte][2])
    assert egal(usd(B), 3500.0) and egal(usd(S), 1000.0) and M.P["P4"].cred[B] is None
    M.la_eveniment(dict(piata="P3", t=61000, fel="umplere", parte=B, pret=99.8, cant=10.0))      # 1.000 USD în stoc: din 3.500 mai rămân 2.500
    M.aloca(3500.0, ordine)
    assert M.alocat[B] == {"P3": 1000.0, "P1": 1000.0, "P0": 500.0}
    for p in pf:
        M.la_eveniment(dict(piata=p, t=80000, fel="binance", pret=100.0))
    assert egal(usd(B) + M.stoc_parte()[B], 3500.0) and egal(M.P["P0"].cred[B][1], 5.0) and M.P["P2"].cred[B] is None
    M.P["P1"].cota, M.P["P1"].rulat = 5000.0, 5000.0         # o piață cu limita de volum atinsă, una fără date și una închisă nu ocupă loc
    M.la_eveniment(dict(cotatie_ev("P0", 81000, 0, 0, 0.01)))
    M.inchise.add("P2")
    M.aloca(3500.0, ordine)
    assert M.alocat[B] == {"P3": 1000.0, "P4": 1000.0}
    M.aloca(0.0, ordine)
    assert not M.alocat[B] and not M.alocat[S]
    T = marimi()
    assert [T[k]["usd_pe_ordin"] for k in (1, 2, 3, 4, 5, "prudent")] == [100, 500, 1000, 1000, 1000, 500] and [T[k]["usd_pe_parte"] for k in (1, 2, 3, 4, 5, "prudent")] == [3000, 7500, 15000, 15000, 15000, 3000]


# ================= bursa simulată =================
def test_bursa_in_asteptare():
    L = Lume(jucatori=[Proba])
    b, p, j = L.bursa, L.piete["PF_AUSD"], L.casa.jucatori["proba"]
    loc = lambda x: ("proba", "PF_AUSD", x)
    um = lambda: [(e["cum"], round(e["pret"], 2), round(e["cant"], 6)) for _t, _l, e in j.ord if e["fel"] == "umplere"]
    b.asteapta(L.t, loc(1), "proba", "PF_AUSD", B, 9990, 2.0)
    b.asteapta(L.t, loc(2), "proba", "PF_AUSD", B, 9980, 3.0)
    b.asteapta(L.t, loc(3), "proba", "PF_AUSD", B, 10005, 1.0)      # ar trece peste piață: bursa îl refuză
    L.t += 249
    b.pana_la(L.t)
    assert not b.viu and not j.ord
    L.t += 1
    b.pana_la(L.t)
    assert set(b.viu) == {loc(1), loc(2)} and [e["respins"] for _t, l, e in j.ord if l == loc(3)] == ["ar trece peste piață"]
    b.tranzactie("PF_AUSD", L.t, False, 9970, 9.0)           # în aceeași milisecundă cu sosirea: nu ne atinge
    b.tranzactie("PF_AUSD", L.t + 1, True, 9970, 9.0)        # un cumpărător grăbit lovește vânzările, nu cumpărările noastre
    b.tranzactie("PF_AUSD", L.t + 1, False, 9991, 9.0)
    assert not um()
    b.tranzactie("PF_AUSD", L.t + 2, False, 9990, 45.0)      # la prețul nostru stăteau 50 în față
    b.tranzactie("PF_AUSD", L.t + 3, False, 9990, 5.5)
    assert um() == [(1, 99.90, 0.5)]
    b.tranzactie("PF_AUSD", L.t + 4, False, 9979, 2.5)       # trece prin amândouă: întâi cel mai bun preț, în total cel mult cât s-a tranzacționat
    assert um()[1:] == [(0, 99.90, 1.5), (0, 99.80, 1.0)] and loc(1) not in b.viu and egal(b.viu[loc(2)].rest, 2.0)
    com = sum(e["cant"] * e["pret"] * MAKER for _t, _l, e in j.ord if e["fel"] == "umplere")
    assert egal(L.cont.poz[("proba", "PF_AUSD")].comision, com) and egal(L.cont.poz[("proba", "PF_AUSD")].cant, 3.0)
    # mutarea: până ajunge mesajul, ordinul vechi e valabil; ce s-a umplut între timp se scade din cel nou
    b.asteapta(L.t + 10, loc(2), "proba", "PF_AUSD", B, 9985, 2.0)
    b.tranzactie("PF_AUSD", L.t + 20, False, 9979, 0.5)
    b.pana_la(L.t + 260)
    assert b.viu[loc(2)].P == 9985 and egal(b.viu[loc(2)].rest, 1.5) and egal(b.viu[loc(2)].fata, 50.0) and egal(L.cont.ord["PF_AUSD"][0], 1.5)
    # piața trece peste noi fără tranzacții: numai cantitatea care a ajuns acolo, și nu de două ori
    L.t += 1000
    n = len(um())
    pune(p, {9960: 5.0}, {9984: 0.4, 9985: 0.3, 9990: 9.0})
    b.cotatie("PF_AUSD", L.t)
    assert um()[n:] == [(2, 99.85, 0.7)]
    b.cotatie("PF_AUSD", L.t + 5)
    assert len(um()) == n + 1 and b.traversat("PF_AUSD")
    p.carte.a[9984] = 0.6                                    # au mai venit 0,2
    b.cotatie("PF_AUSD", L.t + 6)
    assert um()[-1] == (2, 99.85, 0.2)
    b.nivel_disparut("PF_AUSD", S, 9985)                     # nivelul a dispărut și a reapărut: e cantitate nouă
    b.cotatie("PF_AUSD", L.t + 7)
    assert um()[-1] == (2, 99.85, 0.3) and egal(b.viu[loc(2)].rest, 0.3)
    # un ordin care ajunge cât registrul se reface: bursa nu poate confirma, deci e respins, nu primește rândul din față
    b.asteapta(L.t + 8, loc(4), "proba", "PF_AUSD", B, 9950, 1.0)
    vechi, p.carte.ok = (p.carte.b, p.carte.a, p.carte.bb, p.carte.ba), False
    p.carte.goleste()
    b.pana_la(L.t + 300)
    assert loc(4) not in b.viu and j.ord[-1][1] == loc(4) and j.ord[-1][2]["respins"] == "registrul nu e valid" and j.ord[-1][2]["pret"] is None
    p.carte.b, p.carte.a, p.carte.bb, p.carte.ba, p.carte.ok = *vechi, True
    L.t += 300
    b.anuleaza(L.t + 8, loc(2), "proba", "PF_AUSD", B)
    b.pana_la(L.t + 258)
    assert not b.viu and j.ord[-1][2]["pret"] is None and egal(sum(L.cont.ord["PF_AUSD"]), 0.0, 1e-6) and not L.erori


def test_bursa_imediat():
    L = Lume(jucatori=[Proba])
    b, p, j = L.bursa, L.piete["PF_AUSD"], L.casa.jucatori["proba"]
    pune(p, {9995: 1.0, 9990: 2.0}, {10005: 1.0, 10010: 2.0, 10020: 100.0})
    cere = lambda x, parte, cant, **k: b.imediat(L.t, ("proba", "PF_AUSD", x), "proba", "PF_AUSD", parte, cant, **k)
    cere(1, B, 5.0, limita=10010)
    b.pana_la(L.t + 269)
    assert not j.ord                                         # 250 ms + 20 ms de protecție
    b.pana_la(L.t + 270)
    e = j.ord[-1][2]
    assert e["fel"] == "gata" and egal(e["umplut"], 3.0) and egal(e["pret"], (100.05 + 2 * 100.10) / 3) and egal(e["rest"], 2.0)
    x = L.cont.poz[("proba", "PF_AUSD")]
    assert egal(x.comision, 3.0 * e["pret"] * TAKER) and egal(x.bani, -3.0 * e["pret"] - x.comision)
    L.t += 1000
    cere(2, B, 5.0, limita=10010)                            # ce am luat noi nu se reface decât după un minut sau dacă nivelul dispare
    b.pana_la(L.t + 270)
    assert j.ord[-1][2]["umplut"] == 0 and b.n["nimic_de_luat"] == 1
    L.t += 61000
    cere(3, B, 1.0, limita=10010)
    b.pana_la(L.t + 270)
    assert egal(j.ord[-1][2]["umplut"], 1.0)
    cere(4, S, 9.0, inchide=True)                            # un ordin de închidere nu deschide poziția opusă, oricât ar cere: aveam 4, în registru stau 3
    b.pana_la(L.t + 600)
    assert egal(j.ord[-1][2]["umplut"], 3.0) and egal(x.cant, 1.0)
    L.t += 1000
    cere(5, S, 1.0, pana_la=L.t + 100)                       # a ajuns prea târziu: nu mai ia nimic
    b.pana_la(L.t + 270)
    assert j.ord[-1][2]["umplut"] == 0 and egal(x.cant, 1.0)
    L.t += 62000
    for i, (vrem, umplut) in enumerate(((9.0, 1.0), (9.0, 0.0))):      # mai avea 1 de închis, deși în registru stau 3; apoi nimic
        cere(6 + i, S, vrem, inchide=True)
        L.t += 300
        b.pana_la(L.t)
        assert egal(j.ord[-1][2]["umplut"], umplut) and abs(x.cant) < 1e-9
    # limita de mesaje: împreună cel mult 500 de unități la 10 secunde
    L2 = Lume(poarta=True)
    assert L2.bursa.poarta.limita + L2.bursa.poarta_imediat.limita <= 500
    for i in range(12):
        L2.bursa.imediat(L2.t + i, ("x", "PF_AUSD", i), "x", "PF_AUSD", B, 1.0)
    ore = sorted(o for o, _n, _m in L2.bursa.drum)
    assert ore[9] - ore[0] < 20 and ore[10] >= L2.t + 10000 and L2.bursa.poarta_imediat.maxim <= 100


def test_umbra_atinsa():
    """La umbre, când piața trece peste ordin fără tranzacții se umple numai cât a ajuns acolo; bursa plasei umplea tot ordinul de 1.000 USD."""
    p = piata()
    M = motor(1)
    u = []
    c = types.SimpleNamespace(poarta=None, respinse=0, mesaj=lambda *a: None, umplere=lambda *a: u.append(a))
    b = BursaUmbra(M, "P0", 0.01, Latenta(250), c, 0.01, p.carte)
    b.viu[B] = [9980, 10.0, 0, False, 0.0]
    ev = lambda t: b.cotatie(t, p.carte.bb, p.carte.ba, cotatie_ev("P0", t, p.carte.bb, p.carte.ba, 0.01))
    pune(p, {9970: 1.0}, {9979: 2.0, 9981: 50.0})
    ev(5)
    ev(6)
    assert len(u) == 1 and egal(u[0][3], 2.0) and egal(u[0][2], 99.80) and egal(b.viu[B][1], 8.0)
    pune(p, {9970: 1.0}, {9978: 1.0, 9979: 3.0})
    ev(7)
    assert egal(sum(x[3] for x in u), 4.0)
    pune(p, {9990: 1.0}, {9995: 1.0})
    ev(8)
    assert not b.luat


# ================= banii, marja, viețile =================
def test_marja():
    L = Lume(2, jucatori=[Proba])
    c, p = L.cont, L.piete["PF_AUSD"]
    um = lambda j, pf, sens, cant, pret=100.0: c.umplere(j, pf, sens, pret, cant, L.t, 0, 0.0)
    assert p.marja(1e3) == (0.1, 0.05) and p.marja(6e5) == (0.2, 0.1) and p.marja(1e3, True) == (0.05, 0.025) and PiataVie("PF_ZUSD", {"pas": 1}).marja(1) == (0.5, 0.25)
    um("a", "PF_AUSD", 1, 100.0)
    assert egal(c.im_total, 1000.0) and egal(c.intretinere(), 500.0)
    um("b", "PF_AUSD", -1, 60.0)                             # bursa ar vedea o singură poziție: 40 LONG
    assert egal(c.im_total, 400.0) and egal(c.net_cant["PF_AUSD"], 40.0) and egal(c.intretinere(), 200.0) and c.expunere() == {"pozitii": 2, "brut": 16000.0, "net": 4000.0, "la_bursa": 4000.0}
    c.ordin_schimbat("PF_AUSD", B, 30.0)                     # ordinele care așteaptă blochează și ele marjă, pe partea cea mai încărcată
    c.ordin_schimbat("PF_AUSD", S, 100.0)
    assert egal(c.im_total, 700.0)
    c.evalueaza()
    assert c.incape("PF_AUSD", B, 900.0) and not c.incape("PF_AUSD", B, 940.0) and egal(c.cat_incape("PF_BUSD", S, 1e6, 100.0), 930.0, 1e-3)
    assert not L.bursa.asteapta(L.t, ("proba", "PF_BUSD", 1), "proba", "PF_BUSD", B, 9900, 0.001) and L.bursa.asteapta(L.t, ("proba", "PF_BUSD", 1), "proba", "PF_BUSD", B, 9900, 950.0)
    L.bursa.pana_la(L.t + 300)
    assert L.bursa.n["fara_marja"] == 1 and L.casa.jucatori["proba"].ord[-1][2]["respins"] == "marjă"
    c.general = True
    c.reface_marja()
    assert egal(c.im_total, 350.0) and c.levier_max("PF_AUSD") == 20.0
    # finanțarea: 1 pb pe oră, plătește cine e LONG
    p.finantare_ora = 1e-4
    x = c.poz[("a", "PF_AUSD")]
    c.finanteaza(x, "PF_AUSD", L.t + 1800000)
    assert egal(x.finantare, -0.5) and egal(c.bani_total, -4000.5)


def test_lichidare_si_vieti():
    L = Lume(2, jucatori=[Proba])
    c, k, j = L.cont, L.casa, L.casa.jucatori["proba"]
    for _ in range(3):
        k.minut(L.t)
        L.t += 60000
    c.umplere("proba", "PF_AUSD", 1, 100.05, 700.0, L.t, 4, TAKER)
    c.umplere("alt", "PF_BUSD", -1, 99.95, 10.0, L.t, 4, TAKER)
    k.secunda(L.t)
    assert c.viata == 1 and egal(c.expunere()["la_bursa"] / c.valoare, 71000 / c.valoare)
    L.pret("PF_AUSD", 92.0)
    k.secunda(L.t)
    assert c.viata == 1 and c.valoare > c.intretinere()      # 4.330 USD față de 3.270 marjă de întreținere: încă trăiește
    L.bursa.asteapta(L.t, ("proba", "PF_AUSD", 9), "proba", "PF_AUSD", B, 9000, 1.0)
    L.t += 500
    L.pret("PF_AUSD", 90.0)
    L.t += 500
    k.secunda(L.t)
    assert c.viata == 1 and c.valoare < c.intretinere()      # prima verificare: mort; se judecă din nou, numai cu un ticker venit după ea
    L.t += 1000
    k.secunda(L.t)
    assert c.viata == 1
    L.piete["PF_AUSD"].t_marcaj = L.t + 400
    L.t += 1000
    k.secunda(L.t)
    assert c.viata == 2 and j.vieti == 1 and egal(c.valoare, 10000.0) and not c.poz and not L.bursa.drum and not L.bursa.viu and c.im_total == 0
    L.reg.scrie()
    r = L.reg.c.execute("SELECT * FROM vieti").fetchall()
    a = json.loads(r[0][8])
    # 700 vândute în registrul de atunci: 50 pe nivel, primele 14 niveluri de la 89,95 în jos, comision 5 pb
    iesire = sum(50 * (89.95 - 0.01 * i) for i in range(14))
    final = 10000 - 700 * 100.05 * (1 + TAKER) + iesire * (1 - TAKER) + 10 * 99.95 * (1 - TAKER) - 10 * 100.05 * (1 + TAKER)
    assert len(r) == 1 and r[0][1] == 1 and egal(r[0][5], round(final, 2), 1e-6) and "întreținere" in r[0][6] and a["motiv"] == "lichidat" and a["piete_rele"][0][0] == "PF_AUSD" and a["pe_jucatori"]["proba"] < -6900
    assert "Proba" in r[0][7] and egal(a["la_jumatate_de_marime"], round(10000 + (final - 10000) / 2, 2), 1e-6)
    assert egal(c.intrat, 20000 - final) and egal(c.valoare - c.intrat, final - 10000) and egal(c.net_total("proba") + c.net_total("alt"), final - 10000)      # netul peste toate viețile nu se pierde
    # golit: sub 1.000 USD, chiar dacă marja ar mai ține
    c.umplere("proba", "PF_AUSD", 1, 90.0, 100.0, L.t, 0, 0.0)
    c.bani_total -= 9050.0
    c.poz[("proba", "PF_AUSD")].bani -= 9050.0
    k.secunda(L.t + 1000)
    L.piete["PF_AUSD"].t_marcaj = L.t + 1500
    assert c.viata == 2
    k.secunda(L.t + 2000)
    assert c.viata == 3 and j.vieti == 2
    # după o repornire nu se judecă nimic până nu vine un marcaj nou pentru fiecare poziție
    c.umplere("proba", "PF_AUSD", 1, 90.0, 900.0, L.t, 0, 0.0)
    L.piete["PF_AUSD"].marcaj, L.piete["PF_AUSD"].t_marcaj = 80.0, 0
    k.secunda(L.t + 3000)
    assert c.viata == 3
    for dt in (3500, 4500):
        L.piete["PF_AUSD"].t_marcaj = L.t + dt
        k.secunda(L.t + dt + 500)
    assert c.viata == 4 and not L.erori
    for i in range(1, 70):
        k.minut(L.t + i * 60000)
    assert c.ora_rea == 0.0 and c.valoare == 10000.0         # cea mai proastă oră e a vieții de acum


def proces_cu_flux(d, usd=40000.0, **k):
    """Procesul pe o piață falsă, cu mesaje adevărate (registru, tickere) și o poziție LONG de `usd` la 100."""
    C = CeasFals(T0)
    pf = "PF_AUSD"
    P = Proces(d / "curajos", piete={pf: piata(pf)}, ceas=C, lim=LIM, jucatori=(), brate=False, prudent=False, **k)
    P.casa.adauga(Proba(P.piete, ".", {}))
    f, seq = P.flux, [0]
    P.piete[pf].sigma, P.piete[pf].baza = 10.0, 0.0
    f.mesaj(("K", None, "sus", ""), C.t)

    def registru(pret):
        seq[0] += 1000
        m = round(pret * 100)
        f.mesaj(("K", json.dumps({"feed": "book_snapshot", "product_id": pf, "timestamp": C.t, "seq": seq[0], "bids": [{"price": (m - 5 - i) / 100, "qty": 50.0} for i in range(30)],
                                  "asks": [{"price": (m + 5 + i) / 100, "qty": 50.0} for i in range(30)]})), C.t)

    def ticker(pret):
        f.mesaj(("K", '{"feed":"ticker","product_id":"%s","markPrice":%s,"relative_funding_rate":0.0,"volumeQuote":1e6}' % (pf, pret)), C.t)

    def secunda(pret_registru, *tickere):
        """O secundă: registrul, apoi tickerele ei, apoi bătaia ceasului."""
        C.t += 300
        registru(pret_registru)
        for x in tickere:
            C.t += 200
            ticker(x)
        C.t = (C.t // 1000 + 1) * 1000
        f.bate(C.t)
    secunda(100.0, 100.0)
    P.casa.cont.umplere("proba", pf, 1, 100.0, usd / 100.0, C.t, 4, TAKER)
    secunda(100.0, 100.0)
    return P, C, registru, ticker, secunda


def test_marcaj_gresit():
    """Un marcaj greșit, o secundă sau două, nu omoară contul; o cădere adevărată îl lichidează în cel mult două secunde de când nu mai are marjă."""
    P, C, registru, ticker, secunda = proces_cu_flux(dosar())
    c, p = P.casa.cont, P.piete["PF_AUSD"]
    v = c.valoare
    for rau in ("70.0", "NaN", "1e400", "-5", "0", "null", "1e-9"):
        secunda(100.0, rau)
        assert p.marcaj == 100.0 and c.viata == 1 and c.valoare == v, rau
        secunda(100.0, 100.0)
    assert P.flux.n["marcaje_suspecte"] == 2                 # 70 și 1e-9; celelalte nici nu sunt numere
    secunda(100.0, 70.0)
    secunda(100.0, 70.1)                                     # al doilea ticker îl confirmă: marcajul se crede, dar contul se judecă din nou, cu al treilea
    assert p.marcaj == 70.1 and c.viata == 1 and c.valoare < 1000
    secunda(100.0, 100.0)
    assert c.viata == 1 and c.valoare == v and P.casa.dubiu is None
    secunda(100.0, 100.0)
    p.marcaj, p.t_marcaj = 70.0, C.t - 1                     # greșit fără niciun ticker nou: oricâte secunde trec, nu e o confirmare
    for _ in range(5):
        secunda(100.0)
    assert c.viata == 1 and c.maxim == 10000.0 and c.scadere_max < 0.0021      # singura scădere adevărată: comisionul intrării
    secunda(100.0, 100.0)
    # maximul și scăderea maximă: numai ce confirmă două tickere la rând (aici marcaje greșite cu 9%, pe care registrul nu le respinge)
    mx, sc = c.maxim, c.scadere_max
    for rau in (109.0, 91.0):
        secunda(100.0, rau)
        assert abs(c.valoare - v) > 3500 and c.maxim == mx and c.scadere_max == sc, rau
        secunda(100.0)                                       # nici dacă nu mai vine niciun ticker
        assert c.maxim == mx and c.scadere_max == sc
        secunda(100.0, 100.0)
        secunda(100.0, 100.0)
    secunda(102.0, 102.0)
    secunda(102.0, 102.0)
    assert egal(c.maxim, v + 800.0) and c.scadere_max == sc
    secunda(100.0, 100.0)
    secunda(100.0, 100.0)
    assert egal(c.scadere_max, 800.0 / (v + 800.0))
    # o cădere de 1% pe secundă, registru și marcaj împreună: din secunda în care nu mai are marja de întreținere, cel mult două
    pret, mort_la = 100.0, None
    for i in range(60):
        pret *= 0.99
        secunda(pret, pret)
        if mort_la is None and (c.viata == 2 or c.judecata({})[0] <= max(c.judecata({})[1], 1000.0)):
            mort_la = i
        if c.viata == 2:
            break
    assert c.viata == 2 and i - mort_la <= 2, (i, mort_la)
    P.reg.scrie()
    motiv, final = P.reg.c.execute("SELECT motiv, final FROM vieti").fetchone()
    assert "întreținere" in motiv and -500 < final < 2500
    # o prăbușire dintr-odată, 40% într-o secundă: marcajul sare și el, îl confirmă registrul, iar al doilea ticker confirmă lichidarea
    P2, C, registru, ticker, secunda = proces_cu_flux(dosar())
    secunda(60.0, 60.0)
    assert P2.casa.cont.viata == 1
    secunda(59.0, 59.0)
    assert P2.casa.cont.viata == 2 and not P.erori and not P2.erori
    # prăbușirea cu registrul rămas în urmă: marcajul e crezut de la al doilea ticker, contul moare la al treilea
    P3, C, registru, ticker, secunda = proces_cu_flux(dosar())
    for n, viata in ((1, 1), (2, 1), (3, 2)):
        secunda(100.0, 60.0 - n)
        assert P3.casa.cont.viata == viata, n


def test_un_rezultat_pe_pozitie():
    """O poziție închisă în zece bucăți e un singur rezultat, cu netul adunat; una care trece prin zero pe partea cealaltă înseamnă două poziții."""
    L = Lume(1)
    c, pf = L.cont, "PF_AUSD"
    info = lambda s: {"siguranta_pct": s, "risc_pb": 120.0}

    def um(sens, cant, pret, s=None, dt=3000, rata=MAKER):
        L.t += dt
        c.umplere("plasa", pf, sens, pret, cant, L.t, 1, rata, info(s) if s else None)
    t0 = L.t + 3000
    um(1, 10.0, 100.0, 65.0)
    L.piete[pf].finantare_ora = 1e-4                         # finanțarea plătită pe drum intră în rezultat
    for _ in range(10):
        um(-1, 1.0, 100.5)
    n1 = c.net(("plasa", pf))
    um(1, 4.0, 100.0, 70.0)
    um(1, 4.0, 100.0, 60.0)                                  # siguranța poziției: media celor două intrări
    um(-1, 13.0, 97.0, 55.0, rata=TAKER)                     # închide 8 LONG și deschide 5 SHORT dintr-un foc
    assert c.inchideri == 2 and c.castigatoare == 1
    um(1, 5.0, 96.0)
    L.reg.scrie()
    R = L.reg.c.execute("SELECT sens, siguranta_pct, net, deschisa_la, inchisa_la FROM pozitii_inchise ORDER BY nr").fetchall()
    assert [x[0] for x in R] == [1, 1, -1] and [round(x[1], 6) for x in R] == [65.0, 65.0, 55.0] and [x[2] > 0 for x in R] == [True, False, True] and R[0][3] == t0 and R[0][4] == t0 + 30000 and R[1][4] == R[2][3]
    assert egal(R[0][2], n1) and egal(sum(x[2] for x in R), c.net(("plasa", pf))) and c.inchideri == 3 and c.castigatoare == 2 and L.reg.c.execute("SELECT COUNT(*) FROM tranzactii WHERE ce='închide'").fetchone()[0] == 12
    k = ecran.calibrarea(L.reg, L.casa)
    assert k == [{"de_la": 55, "pana_la": 60, "zis_pct": 55.0, "iesit_pct": 100.0, "n": 1}, {"de_la": 65, "pana_la": 70, "zis_pct": 65.0, "iesit_pct": 50.0, "n": 2}], k
    # ce e pe jumătate închis trece peste o repornire
    um(1, 10.0, 100.0, 65.0)
    um(-1, 4.0, 101.0)
    d = json.loads(json.dumps(L.casa.stare()))
    L2 = Lume(1)
    L2.casa.reia(d, L.t)
    L2.cont.umplere("plasa", pf, -1, 101.0, 6.0, L.t + 3000, 1, MAKER)
    x = L2.reg.randuri["pozitii_inchise"]
    assert len(x) == 1 and L2.cont.inchideri == 4 and x[0][8] == 65.0 and egal(x[0][9], 10.0 - (1000 + 1010) * MAKER, 1e-2)
    # direcția notează aceeași poziție în fiecare zi, cu greutate mică: pe ecran apar rezultatele de sine stătătoare, nu notările
    cal = convingere.Calibrare()
    for _ in range(28 * 40):
        cal.noteaza("directia", {"mu_pb": 5.0, "sd_pb": 500.0, "siguranta_pct": 51.0, "siguranta_bruta_pct": 51.0}, 30.0, greutate=10 / 40 / 7)
    assert cal.tabel()[0]["n"] == 40


def test_ora_rea():
    L = Lume()
    c = L.cont
    for m, v in ((0, 0.0), (10, 50.0), (40, -30.0), (69, -100.0), (71, -110.0), (120, 500.0)):
        c.bani_total = v
        c.evalueaza()
        c.inseamna_minutul(T0 // 60000 + m)
    assert egal(c.ora_rea, -150.0) and egal(c.maxim, 10500.0) and egal(c.scadere_max, 160 / 10050)


# ================= executantul =================
def test_oportunitati():
    L = Lume(2, jucatori=[Proba])
    p, j, ex, c = L.piete["PF_AUSD"], L.casa.jucatori["proba"], L.ex, L.cont

    def porneste(**k):
        j.rez.clear()
        ex.primeste([op(L, **k)], L.t)
        L.pana(1000)
    porneste()
    x = next(iter(ex.vii.values()))
    h = convingere.hotaraste(op(L), c, 3, L.casa.calibrare)
    assert x.stare == "ține" and egal(x.cant, 10.0) and egal(x.mediu, 100.05) and egal(x.alunecare, 5.0) and egal(h["usd"], 1000.0) and h["taiat_de"] == "lichiditate"      # cât duce lichiditatea spusă de jucător
    ex.primeste([op(L)], L.t)
    assert ex.refuzate == {"are deja o tranzacție pe piața asta": 1}
    # stopul: judecat pe mijloc, executat pe registru
    L.pret("PF_AUSD", 99.60)
    assert x.stare == "ține"
    L.pret("PF_AUSD", 99.54)
    assert x.stare == "iese"
    L.pana(1000)
    r = j.rez[0]
    assert r["motiv"] == "stop" and not ex.vii and egal(r["net_usd"], x.usd / 100.05 * (99.49 - 100.05) - (x.usd + x.usd / 100.05 * 99.49) * TAKER, 1e-6) and egal(r["net_pb"], 1e4 * r["net_usd"] / r["usd"])
    assert egal(r["net_usd"], c.net(("proba", "PF_AUSD")), 1e-6) and c.poz[("proba", "PF_AUSD")].cant == 0
    # ținta: un ordin care așteaptă, comision 2 pb
    L.pret("PF_AUSD", 100.0)
    porneste(sens=-1, tinta_pb=30.0, orizont_s=600)
    x = next(iter(ex.vii.values()))
    P = math.floor(99.95 * (1 - 30e-4) * 100 + 1e-6)
    assert L.bursa.viu[x.loc].P == P and L.bursa.viu[x.loc].inchide
    L.bursa.tranzactie("PF_AUSD", L.t, False, P - 1, 4.0)
    assert not j.rez and egal(x.cant, x.usd / 99.95 - 4.0)
    L.bursa.tranzactie("PF_AUSD", L.t + 1, False, P - 1, 40.0)
    assert j.rez[0]["motiv"] == "tinta" and egal(j.rez[0]["net_usd"], x.usd - x.usd / 99.95 * P / 100 - x.usd * TAKER - x.usd / 99.95 * P / 100 * MAKER, 1e-6)
    # orizontul
    porneste(orizont_s=20)
    L.pana(21500)
    assert j.rez[0]["motiv"] == "orizont" and 19 <= j.rez[0]["durata_s"] <= 21.5
    # registru subțire: se închide pe bucăți până se termină, fără să întoarcă poziția
    porneste(orizont_s=5)
    pune(p, {9995: 3.0, 9994: 2.0}, p.carte.a)
    L.pana(6000)
    assert not j.rez and ex.vii and c.poz[("proba", "PF_AUSD")].cant > 0
    L.pana(70000)
    assert not ex.vii or c.poz[("proba", "PF_AUSD")].cant > 0
    L.pana(70000)
    assert j.rez[0]["motiv"] == "orizont" and c.poz[("proba", "PF_AUSD")].cant == 0
    # intrare care așteaptă: neumplută la termen, apoi umplută pe jumătate
    L.pret("PF_AUSD", 100.0)
    porneste(intrare="asteptare", valabil_ms=3000)
    assert len(L.bursa.viu) == 1
    L.pana(4000)
    assert j.rez[0]["motiv"] == "neumplut" and j.rez[0]["net_usd"] == 0 and not L.bursa.viu and not ex.vii
    porneste(intrare="asteptare", valabil_ms=3000, orizont_s=30)
    L.bursa.tranzactie("PF_AUSD", L.t, False, 9990, 4.0)
    L.pana(4000)
    x = next(iter(ex.vii.values()))
    assert x.stare == "ține" and egal(x.cant, 4.0) and not L.bursa.viu
    L.pana(30000)
    assert j.rez[0]["motiv"] == "orizont" and not ex.vii
    # prea târziu, prea scump, fără date, oprit din comenzi
    porneste(valabil_ms=100)
    assert j.rez[0]["motiv"] == "neumplut"
    porneste(pret_max=100.0)
    assert j.rez[0]["motiv"] == "neumplut"
    p.date_bune = False
    porneste()
    p.date_bune = True
    L.casa.piete_oprite = frozenset(["PF_AUSD"])
    porneste()
    porneste(mu=-5.0, piata="PF_BUSD")
    assert not ex.vii and ex.refuzate["fără date bune"] == 1 and ex.refuzate["oprit din comenzi"] == 1 and sum(ex.refuzate.values()) == 4
    n = L.reg.randuri["oportunitati"]
    assert len(n) == 5 and {r[21] for r in n} == {"stop", "tinta", "orizont"} and L.casa.calibrare.j["proba"]["n"] == 5 and not L.erori


def test_tinte():
    L = Lume(1, jucatori=[Proba])
    ex, c, b = L.ex, L.cont, L.bursa
    cant = lambda: c.poz[("proba", "PF_AUSD")].cant if ("proba", "PF_AUSD") in c.poz else 0.0
    cere = lambda usd, **k: ex.primeste([Tinta("proba", "PF_AUSD", usd, L.t, **{"siguranta_pct": 55.0, **k})], L.t)
    cere(2000.0)
    L.pana(2000)
    assert egal(cant(), 20.0) and c.poz[("proba", "PF_AUSD")].info["siguranta_pct"] == 55.0
    cere(-1000.0)                                            # întâi închide, apoi deschide invers
    L.pana(6000)
    assert egal(cant(), -10.0)
    cere(500.0, intrare="asteptare", valabil_ms=6000)
    L.pana(1500)
    o = b.viu[("proba", "PF_AUSD", "țintă")]
    assert o.P == 9995 and o.parte == B and o.inchide and egal(o.rest, 10.0)
    b.tranzactie("PF_AUSD", L.t, False, 9990, 10.0)
    L.pana(1500)
    assert egal(cant(), 0.0) and egal(b.viu[("proba", "PF_AUSD", "țintă")].rest, 5.0)
    L.pana(8000)                                             # nu s-a umplut la timp și insistă: intră imediat
    assert egal(cant(), 5.0) and not b.viu
    cere(1000.0, stop_pb=100.0)
    L.pana(3000)
    assert egal(cant(), 10.0)
    n = b.n["imediat"]
    for x in (99.5, 100.6, 99.4, 103.0):                     # prețul se mișcă: poziția atinsă rămâne cum e, nu se cumpără și nu se vând câțiva dolari
        L.pret("PF_AUSD", x)
        L.pana(3000)
    assert egal(cant(), 10.0) and b.n["imediat"] == n and not b.viu
    cere(1015.0, stop_pb=1000.0)                             # la mai puțin de 2% de țintă: socotită atinsă
    L.pana(3000)
    assert b.n["imediat"] == n
    cere(1000.0, stop_pb=100.0)
    L.pret("PF_AUSD", 98.5)
    L.pana(4000)
    assert cant() == 0.0
    L.pana(5000)
    assert cant() == 0.0                                     # stopul ține închis până la ținta următoare
    cere(1000.0)
    L.pana(3000)
    assert cant() > 0
    L.casa.piete_oprite = frozenset(["PF_AUSD"])
    cere(3000.0)
    L.pana(3000)
    assert egal(cant() * 98.5, 1000.0, 0.02)                 # piață oprită din comenzi: numai micșorări
    L.casa.deschide = False
    L.pana(3000)
    assert cant() == 0.0 and not L.erori


def test_impartirea():
    """Contul întreg are un plafon; fiecare jucător primește partea lui, iar plasa își micșorează plafonul pe parte."""
    class Mare(Proba):
        id, nume = "mare", "Mare"

        def cerere(self):
            return {"jucator": "mare", "brut_usd": 40000.0, "castig_zi_usd": 20.0}
    L = Lume(1, jucatori=[Mare, Proba])
    pl = PlasaMare(L.piete, ".", {"marime": marimi()[3]})
    L.casa.adauga(pl)
    assert pl.plafon_parte == 15000
    L.casa.minut(L.t)
    loc = L.casa.loc
    assert set(loc) == {"mare", "plasa"} and loc["mare"] + loc["plasa"] <= 50000 + 1 and pl.plafon_parte == min(15000, loc["plasa"]) and egal(L.casa.loc_liber("proba"), 50000.0)
    L.cont.umplere("mare", "PF_AUSD", 1, 100.0, 300.0, L.t, 0, 0.0)
    assert egal(L.casa.loc_liber("proba"), 20000.0) and egal(L.casa.loc_liber("mare"), min(20000.0, loc["mare"] - 30000.0))


def test_jucator_stricat():
    class Rau(Proba):
        id, nume = "rau", "Rău"

        def la_secunda(self, t):
            raise ValueError("stricat")
    L = Lume(1, jucatori=[Rau, Proba])
    L.cont.umplere("rau", "PF_AUSD", 1, 100.0, 5.0, L.t, 0, 0.0)
    L.pana(25000)
    assert "rau" in L.casa.opriti and len(L.erori) == 20 and "proba" not in L.casa.opriti and L.cont.poz[("rau", "PF_AUSD")].cant == 0
    # un jucător scos din aplicație: la repornire pozițiile lui se închid, nu rămân fără stăpân
    L.cont.umplere("plecat", "PF_AUSD", -1, 100.0, 5.0, L.t, 0, 0.0)
    L.casa.reia(json.loads(json.dumps(L.casa.stare())), L.t)
    L.pana(3000)
    assert L.cont.poz[("plecat", "PF_AUSD")].cant == 0 and not L.ex.tinte


# ================= gazda întreagă, pe fluxul înregistrat =================
class Rapid(Proba):
    """Cere la întâmplare, ca să treacă prin toate drumurile."""
    id, nume = "rapid", "Rapidul"

    def __init__(self, *a):
        super().__init__(*a)
        self.t, self.r = 0, random.Random(7)

    def la_eveniment(self, t, pf, fel):
        if fel != "binance" or t - self.t < 45000:
            return ()
        self.t, r = t, self.r
        return [Oportunitate("rapid", pf, r.choice((1, -1)), t, 40.0, 60.0, r.choice((20, 120)), 25.0, tinta_pb=r.choice((None, 15.0)), n_dovezi=1000, t_sursa=5.0, usd_max=3000.0, de_ce="probă",
                             intrare=r.choice(("imediat", "asteptare")), valabil_ms=5000)]


class Portofoliu(Proba):
    id, nume = "port", "Portofoliul"

    def la_minut(self, t):
        z = (t // 600000) % 3 - 1
        return [Tinta("port", pf, z * 800.0, t, intrare="asteptare", valabil_ms=120000, siguranta_pct=55.0, levier=3.0, stop_pb=100.0, de_ce="probă") for pf in self.piete] if t // 60000 % 10 == 0 else ()


def gazda(d, F, C, jucatori=(Rapid, Portofoliu), **k):
    """Procesul întreg pe piețele fluxului; alegerea Bătrânului pusă de mână (k = 0,6 sau 1), fiindcă fluxul e din noiembrie, iar semințele din decembrie."""
    P = Proces(d / "curajos", piete=piete(F), ceas=C, lim=LIM, jucatori=(), **k)
    for j in jucatori:
        P.casa.adauga(j(P.piete, d, {}))
    if jucatori and P.reluat:
        P.casa.ultimele.clear()
        P.casa.cont.minute.clear()
        P.casa.reia(P.reg.ia("casa_curajos"), C.t)
    P.sam = json.loads(json.dumps(P.sam))
    P.sam["zile"] = [f"2026-10-{i:02d}" for i in range(18, 32)]
    for x in P.sam["piete"].values():
        x["1"] = {**x["1"], "net": [10.0 + i % 3 for i in range(14)], "umpleri": [10] * 14}
    return P


def test_bani_si_repornire():
    """Fluxul întreg cu o oprire la mijloc: banii din umpleri sunt banii din cont, nicio umplere de două ori, tot ce era deschis continuă, starea se citește ca un JSON curat."""
    F, d = Flux(), dosar()
    C = CeasFals(F.t0)
    P = gazda(d, F, C)
    reia(P, F, C, pana_la=F.t0 + 42 * 60000 + 30000)
    c = P.casa.cont
    inainte = (c.stare(), P.casa.executant.stare(), P.casa.calibrare.stare(), {u.nume: (u.nr, round(u.net_acum(), 9)) for u in P.umbre}, P.prudent.cont.stare(), c.valoare, P.curba)
    assert not P.erori and c.nr > 30 and P.casa.executant.nr > 20, (list(P.erori), c.nr)
    P.inchide()
    P = gazda(d, F, C)
    c = P.casa.cont
    assert P.reluat
    dupa = (c.stare(), P.casa.executant.stare(), P.casa.calibrare.stare(), {u.nume: (u.nr, round(u.net_acum(), 9)) for u in P.umbre}, P.prudent.cont.stare(), c.valoare, P.curba)
    for i, (a, b) in enumerate(zip(inainte, dupa)):
        assert json.loads(json.dumps(a)) == json.loads(json.dumps(b)), (i, a, b)
    reia(P, F, C)
    c = P.casa.cont
    assert not P.erori, list(P.erori)
    P.scrie(C.t)
    q = P.reg.c.execute
    n, n2, bani = q("SELECT COUNT(*), COUNT(DISTINCT nr), -SUM(sens * usd) - SUM(comision) FROM umpleri WHERE cont='curajos'").fetchone()
    fin = sum(x.finantare for x in c.poz.values())
    assert n == n2 == c.nr and egal(bani + fin, c.bani_total, 1e-7)
    for (j, pf), x in c.poz.items():
        r = q("SELECT SUM(sens * cant), -SUM(sens * usd) - SUM(comision) FROM umpleri WHERE cont='curajos' AND jucator=? AND piata=?", (j, pf)).fetchone()
        assert abs(r[0] - x.cant) * 0.2 < 1e-4 and egal(r[1] + x.finantare, x.bani, 1e-7)
    realizat = q("SELECT SUM(net) FROM tranzactii WHERE cont='curajos' AND ce='închide'").fetchone()[0]
    deschis = sum(x.cant * ((P.piete[pf].marcaj) - x.mediu) - x.com + x.fin for (_j, pf), x in c.poz.items() if x.cant)
    assert egal(realizat + deschis, c.evalueaza() - 10000.0, 1e-7), (realizat, deschis, c.valoare)      # tranzacțiile de pe ecran se adună exact la netul contului
    u = P.brate[1.0]
    nu, bu = q("SELECT COUNT(DISTINCT nr), -SUM(sens * pret * cant) - SUM(pret * cant * CASE WHEN fel = 4 THEN 5e-4 ELSE 2e-4 END) FROM umpleri_umbre WHERE cont='k1'").fetchone()
    assert nu == u.nr >= 5 and egal(bu, sum(s.bani - s.finantare for s in u.stoc.values()), 1e-7)
    g = P.casa.poarta
    assert g.maxim <= g.limita and P.casa.poarta_imediat.maxim <= 100
    # niciodată mai mult volum decât a trecut prin piață
    vol = sum(q_ for _t, fel, i, _p, _P, q_ in F.L if fel == 1)
    prins = q("SELECT SUM(cant) FROM umpleri WHERE cont='curajos' AND cum IN (0, 1)").fetchone()[0]
    assert 0 < prins < vol
    ecranul_e_bun(P, d)
    P.inchide()


CHEI = {"": "versiune scris_la simulare stare text tinta_pct_zi viata cont conduce indrazneala curba zile piete ultimele vieti umbre date jucatori pozitii calibrare putere",
        "viata": "nr pornita_la capital_start",
        "cont": "valoare net_total net_total_pct net_24h net_24h_pct net_azi net_azi_pct tranzactii_azi tranzactii_total tranzactii_24h rulaj_24h comisioane_total finantare_total pozitii pozitii_usd "
                "pozitii_net_usd ordine_deschise ordine_cumparare_usd ordine_vanzare_usd levier marja_pct scadere_max_pct cea_mai_proasta_ora_usd pct_castigatoare",
        "conduce": "creier nume de_la", "indrazneala": "acum usd_pe_ordin usd_pe_parte text trepte", "date": "kraken binance piete_urmarite procesor_pct", "putere": "masurata necesara_05 necesara_1 text"}
RANDURI = {"piete": "piata net tranzactii k_cumparare k_vanzare usd pozitie_usd", "ultimele": "t piata sens ce pret usd net jucator siguranta_pct levier risc_pct orizont_s de_ce",
           "jucatori": "id nume text pornit net_total net_azi tranzactii_azi tranzactii_total putere", "umbre": "id nume net_usd umpleri usd_zi", "calibrare": "de_la pana_la zis_pct iesit_pct n",
           "pozitii": "piata sens usd levier siguranta_pct risc_pct jucator deschisa_la net stop_pb lichidare_pb orizont_s de_ce"}


def ecranul_e_bun(P, d):
    """Fișierul are toate câmpurile din contract, fără NaN, cu timpul în secunde, sub 150 KB."""
    text = (d / "curajos" / "stare.json").read_text(encoding="utf-8")

    def nu(x):
        raise AssertionError(x)
    s = json.loads(text, parse_constant=nu)
    for unde, chei in CHEI.items():
        lipsa = set(chei.split()) - set(s[unde] if unde else s)
        assert not lipsa, (unde, lipsa)
    for unde, chei in RANDURI.items():
        for r in s[unde]:
            assert not set(chei.split()) - set(r), (unde, set(chei.split()) - set(r))
    assert s["ultimele"] and s["jucatori"] and s["calibrare"] and len(s["ultimele"]) <= 60 and len(text) < 150000 and s["stare"] == "merge" and s["simulare"] is True
    t = P.ceas.ms() // 1000
    assert abs(s["scris_la"] - t) < 10 and all(abs(x["t"] - t) < 10000 for x in s["ultimele"]) and s["ultimele"][0]["t"] >= s["ultimele"][-1]["t"] and all(abs(x[0] - t) < 10000 for x in s["curba"])
    assert [x["nivel"] for x in s["indrazneala"]["trepte"]] == [1, 2, 3, 4, 5] and [x["levier_max"] for x in s["indrazneala"]["trepte"]] == [5, 5, 5, 7.5, 10] and all("10 octombrie 2025" in x["text"] for x in s["indrazneala"]["trepte"])
    pl = P.reg.c.execute("SELECT siguranta_pct, risc_pct, orizont_s, levier, de_ce FROM tranzactii WHERE cont='curajos' AND jucator='plasa'").fetchall()
    assert pl and all(50 < x[0] < 80 and x[1] > 0 and x[2] == 14400 and x[3] >= 1 and re.search(r"cu \d+,\d+% mai (jos|sus)$", x[4]) for x in pl), pl[:2]
    v = s["indrazneala"]["trepte"]
    assert egal(v[2]["usd_la_60"], round(0.2 * s["cont"]["valoare"], -1), 1e-3) and v[0]["usd_la_60"] < v[4]["usd_la_60"]


def proces_mic(d, n=3, ora=T0, **k):
    """Procesul pe piețe false, fără flux."""
    C = CeasFals(ora)
    pi = {f"PF_{chr(65 + i)}USD": piata(f"PF_{chr(65 + i)}USD") for i in range(n)}
    for p in pi.values():
        p.date_bune = True
    P = Proces(d / "curajos", piete=pi, ceas=C, jucatori=(), **k)
    P.flux.k_sus = True
    for p in pi.values():
        p.S_studiu, p.S, p.sigma, p.baza = 20.0, 20.0, 10.0, 0.0      # la încărcare se socotesc din istorie, iar aici nu e
        P.marimi(p, ora)
    return P, C


def test_comenzi():
    d = dosar()
    f = d / "dirijor" / "comenzi.json"
    f.parent.mkdir()

    def scrie(**k):
        f.write_text(json.dumps({"versiune": 1, "curajos": k}), encoding="utf-8")
        os.utime(f, ns=(time.time_ns(), _nr[0] * 10**9 + scrie.n * 1_000_000))      # pași de 1 ms: ceasul fișierelor de pe Windows nu ține nanosecunde
        scrie.n += 1
    scrie.n = 1
    scrie(pornit=True, indrazneala=3, viata_noua=5)          # numărătorul de la prima pornire e punctul de plecare, nu o comandă
    P, C = proces_mic(d, capital=10000.0)
    pl = P.casa.jucatori["plasa"]

    def treci(s=6):
        for _ in range(s):
            C.t += 1000
            P.secunda(C.t)
    treci()
    assert P.casa.cont.viata == 1 and P.comenzi["viata_noua"] == 5 and pl.marime["usd_pe_ordin"] == 1000 and not P.casa.cont.general      # marja europeană până la treapta 4
    scrie(indrazneala=1, piete_oprite=["PF_BUSD"], piete_favorite=["PF_CUSD"], viata_noua=5)
    treci()
    assert pl.marime["usd_pe_ordin"] == 100 and pl.marime["usd_pe_parte"] == 3000 and "PF_BUSD" in pl.motor.inchise and P.casa.piete_favorite == ("PF_CUSD",) and P.prudent.jucatori["plasa"].marime["usd_pe_ordin"] == 500
    assert "PF_BUSD" not in P.inchise and not P.casa.cont.general
    P.marimi(P.piete["PF_BUSD"], C.t)
    assert "PF_BUSD" in pl.motor.inchise                     # rămâne oprită și când piața își reface mărimile
    f.write_text("{pe jumătate", encoding="utf-8")
    treci()
    assert P.comenzi["indrazneala"] == 1
    scrie(indrazneala=9, piete_oprite="x", campion=3, pornit="da")      # valori fără sens: rămân cele de dinainte
    treci()
    assert P.comenzi["indrazneala"] == 1 and P.comenzi["piete_oprite"] == ["PF_BUSD"] and P.comenzi["pornit"] is True
    scrie(indrazneala=5, piete_oprite=[], viata_noua=6)
    P.casa.cont.umplere("proba", "PF_AUSD", 1, 100.0, 10.0, C.t, 0, 0.0)
    treci()
    assert P.casa.cont.viata == 2 and not P.casa.cont.net_cant and P.casa.cont.general and "PF_BUSD" not in pl.motor.inchise and P.prudent.cont.viata == 1
    scrie(indrazneala=5, viata_noua=6, pornit=False)
    os.utime(f, ns=(0, _nr[0] * 10**9 + (scrie.n - 2) * 1_000_000))      # aceeași oră ca la scrierea dinainte: se vede după mărime
    treci()
    assert not P.casa.deschide and not pl.pornit and ecran.ecranul(P, C.t)["stare"] == "oprit"
    P.inchide()
    P, C2 = proces_mic(d, ora=C.t)                           # după repornire comenzile rămân, iar viața nu se repetă
    assert P.comenzi["viata_noua"] == 6 and P.casa.cont.viata == 2 and P.casa.indrazneala == 5 and not P.casa.deschide
    P.secunda(C2.t + 1000)
    assert P.casa.cont.viata == 2 and not P.erori
    P.inchide()


def test_ziua():
    """La 00:00 UTC: rândurile zilei, scorul pe 14 zile, numai zile vii cu destule date; ziua nu se încheie de două ori; șansele plasei se corectează cu ce a ieșit."""
    d, miez = dosar(), calendar.timegm((2026, 12, 29, 0, 0, 0)) * 1000
    P, C = proces_mic(d, ora=miez - 120000)
    P.minut(C.t)
    a, k1 = "PF_AUSD", P.brate[1.0]
    assert P.zi == "2026-12-28" and P.alegere_zi == P.zi and not P.batran.motor.k_parte[B][a]
    k1.umplere(a, 1, 100.0, 10.0, C.t, 0, False)
    k1.motor.P[a].poz = 10.0
    P.casa.cont.umplere("plasa", a, 1, 100.0, 10.0, C.t, 0, MAKER)
    for i in range(7):                                       # șapte zile vii bune pentru A, una proastă pentru B
        z = f"2026-12-{21 + i}"
        P.reg.adauga("acoperire", z, a, 86400000, 1000, 20.0, 10.0, 1e6)
        P.reg.adauga("acoperire", z, "PF_BUSD", 86400000, 40000000, 20.0, 10.0, 1e6)
        for pf in (a, "PF_BUSD"):
            P.reg.adauga("zile_umbre", z, "k2", pf, 20.0 + i, 5, 1e4, 2.0, 0.0)
    P.reg.scrie()
    for p in P.piete.values():
        p.ms_total, p.ms_fara_date, p.marcaj, p.vol24 = 86400000, 0, 101.0, 2e9
    P.sam["piete"][a] = P.sam["piete"]["PF_XMRUSD"]
    v = P.casa.cont.evalueaza()
    C.t = miez
    P.minut(C.t)
    P.minut(C.t + 60000)
    P.reg.scrie()
    q = P.reg.c.execute
    r = q("SELECT net, umpleri FROM zile_umbre WHERE zi='2026-12-28' AND cont='k1'").fetchall()
    assert len(r) == 1 and egal(r[0][0], 10 * 1.0 - 1000 * MAKER) and r[0][1] == 1 and k1.net_azi(a) == 0
    r = q("SELECT jucator, net, tranzactii, valoare FROM zile WHERE zi='2026-12-28' AND cont='curajos' ORDER BY jucator").fetchall()
    assert [x[0] for x in r] == ["*", "plasa"] and egal(r[0][1], v - 10000) and egal(r[1][1], v - 10000) and r[0][2] == r[1][2] == 1 and egal(r[0][3], v)
    assert q("SELECT COUNT(*) FROM evenimente WHERE fel='zi'").fetchone()[0] == 1 and egal(P.piete[a].adv, (13e9 + 2e9) / 14) and egal(P.cota[a], 0.05 * P.piete[a].adv)
    assert P.alegere_zi == "2026-12-29" and P.alegere[0] == {a: P.alegere[0][a], "PF_BUSD": None, "PF_CUSD": None} and P.alegere[0][a] in (1.0, 2.0, 3.5) and "2026-12-25" in P.trecut_brate[a][2.0] and set(P.trecut_brate["PF_BUSD"][2.0]) == {"2026-12-28"}
    assert egal(P.trecut_brate[a][2.0]["2026-12-25"][0], 24.0) and P.trecut_brate[a][1.0]["2026-12-25"] == (0.0, 0)      # zi bună fără umpleri = zero, nu lipsă
    u = {pf: {k: {f"2026-12-{10 + i}": (g * (1 + i % 2), n) for i in range(14)} for k, (g, n) in x.items()} for pf, x in
         {"X": {1.0: (1, 5), 2.0: (9, 5), 3.5: (1, 1)}, "Y": {1.0: (-1, 9), 2.0: (-2, 9)}, "Z": {3.5: (5, 1)}, "W": {1.5: (50, 9)}}.items()}
    assert {pf: k for pf, (k, _s) in alege_batranul(u).items()} == {"X": 2.0}      # Z: sub 20 de umpleri; W: lățimea 1,5 nu e în regula R5
    # siguranța plasei: 30 de cazuri vii cântăresc cât istoricul pieței
    P.sanse = {}
    P._socoteste_sansele()
    s0 = P.sansa(a, 2.0)
    P.sanse[(a, 2.0)] = [30, 0]
    P._socoteste_sansele()
    assert 55 < s0 < 72 and P.sansa(a, 2.0) < 0.55 * s0 and P.sansa("PF_NOUA", 5.0) > P.sansa("PF_NOUA", 1.0) and P.sansa(a, 9.0) is None
    P.inchide()
    P, C = proces_mic(d, ora=miez + 300000)
    P.minut(C.t)
    assert P.reg.c.execute("SELECT COUNT(*) FROM evenimente WHERE fel='zi'").fetchone()[0] == 1 and P.zi == "2026-12-29" and not P.erori
    P.inchide()


# ================= creierele și hrana =================
def fabrica():
    """Modulele fabricii de creiere, dacă sunt lângă noi; rețeaua e înlocuită cu una falsă, care stă mereu cu k = 1 la cumpărare și nu stă la vânzare."""
    try:
        from pariuai.creiere import hrana, intrari
    except ImportError:
        return None

    class Retea(types.ModuleType):
        def incarca(self, cale):
            z = json.loads(Path(cale).read_text())
            if "k" not in z:
                raise ValueError("model stricat")
            return z

        def calculeaza(self, model, X):
            assert X.shape[1:] == (2, intrari.D) and np.isfinite(X).all()
            k = np.full(X.shape[:2], -1)
            k[:, 0] = model["k"]
            return k, np.where(k >= 0, 1.0 + np.arange(len(k))[:, None], 0.0), np.full(k.shape, 500.0)

        def imparte(self, pret, suma, loc, plafon, minim=10.0):
            q, liber = np.zeros(len(pret)), plafon
            for j in np.argsort(-np.asarray(pret), kind="stable"):
                q[j] = min(loc[j], max(liber, 0.0)) if pret[j] > 0 else 0.0
                liber -= q[j]
            return q
    return hrana, intrari, Retea("pariuai.creiere.retea")


def test_creiere():
    M = fabrica()
    if M is None:
        d = dosar()
        P, C = proces_mic(d)
        P.minut(C.t)
        assert P.inv.motiv and P.inv.ecran()["merge"] is False and P.conduce["nume"] == "Bătrânul" and not P.erori
        P.inchide()
        return "fără fabrica de creiere: numai drumul Bătrânului"
    hrana, intrari, retea = M
    import pariuai.creiere as pachet
    vechi = sys.modules.get("pariuai.creiere.retea"), getattr(pachet, "retea", None), invatare.MINUTE_CREIER
    sys.modules["pariuai.creiere.retea"], pachet.retea, invatare.MINUTE_CREIER = retea, retea, 2
    try:
        d = dosar()
        (d / "creiere" / "modele").mkdir(parents=True)
        am = {}
        for i, k in (("ada-1", 0), ("bob-1", 2)):
            f = d / "creiere" / "modele" / f"{i}.npz"
            f.write_text(json.dumps({"k": k}))
            am[i] = hashlib.sha256(f.read_bytes()).hexdigest()

        def vii(campion, *ids, **k):
            f = d / "creiere" / "vii.json"
            f.write_text(json.dumps({"versiune": 1, "campion": campion, "vii": [{"id": i, "nume": i.title(), "model": k.get("model") or f"modele/{i}.npz", "sha256": am.get(i, "0")} for i in ids]}))
            os.utime(f, ns=(1, vii.n * 10**9))
            vii.n += 1
        vii.n = 1
        vii("ada-1", "ada-1", "bob-1", "lipsa")
        P, C = proces_mic(d, 4, ora=T0 // 3600000 * 3600000 + 1800000)
        assert P.inv.R is retea
        pl = P.casa.jucatori["plasa"]

        def minute(n):
            for _ in range(n):
                C.t += 60000
                for p in P.piete.values():
                    p.t_marcaj = C.t
                P.secunda(C.t)
                P.minut(C.t)
        minute(1)
        for pf, p in P.piete.items():                        # motoarele văd registrul și reperul
            P.carte(p, C.t)
            P.reper(p, C.t, "marcaj")
        assert set(P.inv.creiere) == {"ada-1", "bob-1"} and P.conduce["creier"] is None and P.n_erori == 1      # prea puțină istorie; modelul lipsă s-a notat o dată
        minute(3)
        ada = P.inv.creiere["ada-1"].umbra
        assert P.conduce["creier"] == "ada-1" and P.n_erori == 1 and set(pl.motor.k_parte[B].values()) == {1.0} and set(pl.motor.k_parte[S].values()) == {None} and set(ada.motor.k_parte[B].values()) == {1.0}, (P.conduce, list(P.erori), pl.motor.k_parte, ada.motor.k_parte)
        assert set(P.inv.creiere["bob-1"].umbra.motor.k_parte[B].values()) == {2.0} and pl.ordinea[B][0] == "PF_DUSD" and not P.prudent.jucatori["plasa"].motor.k_parte[B]["PF_AUSD"]
        x = pl.motor.P["PF_DUSD"]
        x.bin, x.poz = 100.0, 25.0                           # ține deja 2.500 USD acolo: pe piața aceea mai încap 500
        pl.motor.ocupate["PF_DUSD"] = x
        minute(1)
        assert egal(pl.motor.q_parte[B]["PF_DUSD"], 500.0) and egal(pl.motor.q_parte[B]["PF_AUSD"], 1000.0)
        P.inchise.add("PF_AUSD")                             # o piață închisă acum nu primește ordine de intrare
        pl.motor.inchise.add("PF_AUSD")
        minute(1)
        assert pl.motor.k_parte[B]["PF_AUSD"] is None and ada.motor.k_parte[B]["PF_AUSD"] is None and not P.inv.bune[0]
        P.inchise.clear()
        pl.motor.inchise.clear()
        P.comenzi["campion"] = "bob-1"
        minute(1)
        assert P.conduce["creier"] == "bob-1"
        P.comenzi["campion"] = "batranul"
        minute(1)
        assert P.conduce["creier"] is None and set(pl.motor.k_parte[B].values()) == {None}
        P.comenzi["campion"] = "automat"
        ada.umplere("PF_BUSD", 1, 100.0, 5.0, C.t, 0, False)
        ada.motor.P["PF_BUSD"].poz = 5.0
        vii("bob-1", "bob-1")
        minute(1)
        assert set(P.inv.creiere) == {"bob-1"} and P.conduce["creier"] == "bob-1" and len(P.umbre_pf["PF_AUSD"]) == 8
        P.reg.scrie()
        # hrana: umplerile brațelor ajung în fișierul orei; repornirea la mijloc nu pierde și nu dublează nimic
        k1, ora = P.brate[1.0], C.t // 3600000 * 3600
        k1.umplere("PF_AUSD", 1, 99.5, 10.0, C.t + 5000, 0, False)
        P.inv.tranzactie(P.piete["PF_AUSD"], False, 9950, 10.0, C.t + 5000, "partialLiquidation")
        minute(2)
        X = P.inv.X_ore[ora][0].copy()
        P.scrie(C.t)
        P.inv.salveaza(C.t)
        k1.umplere("PF_AUSD", -1, 100.0, 4.0, C.t + 1000, 0, True)      # după ultima salvare: se ia la pornire din registru
        k1.motor.P["PF_AUSD"].poz = 6.0
        P.scrie(C.t)
        rez = json.loads(json.dumps(P.inv.soc.stare()))
        P.inv.fir.shutdown(wait=True)
        P.reg.inchide()
        P2, C = proces_mic(d, 5, ora=C.t)                    # între timp a apărut o piață nouă
        P = P2
        s = json.loads(json.dumps(P.inv.soc.stare()))
        assert [x[:2] + [[y[2:4] for y in x[2]]] for x in s["loturi"]] == [x[:2] + [[y[2:4] for y in x[2]]] for x in rez["loturi"] if x[2]] and sorted(map(str, s["rez"])) == sorted(map(str, rez["rez"]))
        assert P.inv.col.M == 5 and P.inv.col.minute >= 9 and np.array_equal(P.inv.X_ore[ora][0][:, :4], X) and not P.inv.X_ore[ora][1][:, 4].any()
        k1 = P.brate[1.0]
        assert k1.nr == 2 and k1.poz("PF_AUSD") == 6.0
        for p in P.piete.values():
            p.marcaj = 101.0

        def merge(minute_):
            for _ in range(minute_):
                C.t += 60000
                P.inv.minut(C.t)
        merge(1)
        k1.umplere("PF_AUSD", -1, 101.0, 6.0, C.t + 1000, 0, True)
        merge(160)
        P.inv.fir.submit(lambda: None).result()
        f = d / "curajos" / "invatare" / hrana.nume_fisier(ora)
        z = hrana.citeste(f)
        assert not hrana.verifica(f) and list(z["piete"]) == P.inv.simboluri and z["final"] == 1 and egal(float(z["usd"].sum()), 995.0) and z["ok"].sum() > 20
        m = int(np.flatnonzero(z["usd"][:, 0, 0, 0])[0])
        com = 995 * MAKER + 400 * MAKER + 606 * MAKER
        assert egal(float(z["rez"][m, 0, 0, 0]), 4 * 0.5 + 6 * 1.5 - com, 1e-4) and egal(float(z["rez30"][m, 0, 0, 0]), 10 * 1.5 - 2 * 995 * MAKER, 1e-4)
        assert z["X"][m + 1, 0, 0, intrari.IX["val_n1"]] > 0 == z["X"][m + 1, 0, 1, intrari.IX["val_n1"]] and z["X"][m + 1, 0, 0, intrari.IX["lichid_n15"]] > 0      # valul de vânzători se vede în minutul următor, pe partea cumpărării
        c = P.inv.castigate(ora, ora + 3600)
        assert c == {("PF_AUSD", 1.0): [1, 1]}
        merge(26 * 60)
        assert not [k for k in P.inv.soc.rez if k[0] < ora + 3600] and ora not in P.inv.ore and P.inv.col.minute == 1440 and not [x for x in P.erori if "lipsa" not in x], list(P.erori)
        P.inchide()
    finally:
        invatare.MINUTE_CREIER = vechi[2]
        if vechi[0] is None:
            del sys.modules["pariuai.creiere.retea"], pachet.retea
        else:
            sys.modules["pariuai.creiere.retea"], pachet.retea = vechi[0], vechi[1]


# ================= piețele, sursele, paznicul, procesul =================
def test_univers():
    """Cele 68 studiate plus orice perpetuă cu volum; fără răspuns de la bursă, lista de pe disc."""
    from pariuai.curajos.flux import fise_statice
    st = fise_statice()
    f = lambda s, **k: {"symbol": s, "tickSize": 0.01, "contractValueTradePrecision": 1, "tradeable": True, "marginSchedules": {"europa": {"retail": MARJA_10}}, **k}
    I = [f(s) for s in st["piete"]] + [f("PF_NOUAUSD"), f("PF_MICAUSD"), f("PF_OPRITAUSD", tradeable=False), f("PF_ARPOZITIEUSD"), f("PF_LUNA2USD"), f("FI_XBTUSD_261225")]
    T = [{"symbol": s, "volumeQuote": v, "bid": 9.99, "ask": 10.01} for s, v in (("PF_NOUAUSD", 5e5), ("PF_MICAUSD", 5e3), ("PF_OPRITAUSD", 9e9), ("PF_ARPOZITIEUSD", 1.0), ("PF_LUNA2USD", 9e9))]
    U = univers(I, T, pastreaza={"PF_ARPOZITIEUSD"})
    studiate = {s for s, x in st["piete"].items() if x["studiata"]}
    assert len(studiate) == 68 and studiate <= set(U) and "PF_NOUAUSD" in U and egal(U["PF_NOUAUSD"].S, 20.0, 1e-6) and "PF_ARPOZITIEUSD" in U and not {"PF_MICAUSD", "PF_OPRITAUSD", "PF_LUNA2USD", "FI_XBTUSD_261225"} & set(U)
    assert U["PF_NOUAUSD"].marja(1.0) == (0.1, 0.05) and egal(U["PF_NOUAUSD"].lot, 0.1)
    U = univers()
    assert len(U) == 68 and U["PF_XMRUSD"].marja(1.0) == (0.5, 0.25)
    # repornire fără internet: fișele de data trecută, deci poziția de pe o piață nestudiată nu se pierde
    d, merge = dosar(), [True]

    def get(url, _t=0):
        if not merge[0]:
            raise OSError("fără internet")
        return {"instruments": I} if url.endswith("instruments") else {"tickers": T}
    P = Proces(d / "curajos", ceas=CeasFals(T0), get=get, jucatori=())
    prima = set(P.piete)
    assert "PF_NOUAUSD" in prima and P.cu_fise
    P.casa.cont.umplere("plasa", "PF_NOUAUSD", 1, 10.0, 100.0, T0, 0, MAKER)
    P.casa.murdar = True
    P.piete["PF_NOUAUSD"].marcaj = 11.0
    P.inchide()
    merge[0] = False
    P = Proces(d / "curajos", ceas=CeasFals(T0 + 60000), get=get, jucatori=())
    c = P.casa.cont
    assert not P.cu_fise and set(P.piete) == prima and P.piete["PF_NOUAUSD"].marja(1.0) == (0.1, 0.05)
    assert egal(c.poz[("plasa", "PF_NOUAUSD")].cant, 100.0) and egal(c.valoare, 10100.0 - 0.2)
    P.inchide()
    (d / "curajos" / "fise.json").unlink()                   # nici fișele nu mai sunt: poziția se încheie la ultimul marcaj știut, banii nu dispar
    P = Proces(d / "curajos", ceas=CeasFals(T0 + 120000), get=get, jucatori=())
    c = P.casa.cont
    assert "PF_NOUAUSD" not in P.piete and c.poz[("plasa", "PF_NOUAUSD")].cant == 0 and egal(c.valoare, 10100.0 - 0.2)
    P.inchide()


def test_sursele():
    """Nicio cale de trimis ordine, nicio cheie; fără promisiuni în texte."""
    for f in sorted((RAD / "pariuai" / "curajos").glob("*.py")):
        s = f.read_text(encoding="utf-8")
        jos = s.lower()
        for r in ("sendorder", "batchorder\"", "api_key", "apikey", "authent", "api_secret", "requests", "method=\"post\"", "ghicește", "garantat", "ghicit"):
            assert r not in jos, (f.name, r)
    for n in ("ordine.py", "cont.py", "casa.py", "executant.py", "plasa_mare.py", "brate.py", "convingere.py", "ecran.py"):
        s = (RAD / "pariuai" / "curajos" / n).read_text(encoding="utf-8")
        assert not re.search(r"^\s*(import|from)\s+(urllib|http|socket|websocket)", s, re.M), n


def test_paznicul():
    d = dosar()
    j = d / "jurnal.txt"
    for text, vrea in ((None, False), ("0 oprit până luni", False), ("", True), ("\ufeff0\n", False), ("1\n", True)):
        (d / curajos.STEAG).unlink(missing_ok=True)
        if text is not None:
            (d / curajos.STEAG).write_text(text, encoding="utf-8")
        assert curajos.activ(d) is vrea, text
    c = curajos.comanda(Path("x") / "date" / "curajos")
    assert c[1:5] == ["-X", "utf8", "-m", "pariuai.curajos"] and c[c.index("--date") + 1] == str(Path("x") / "date") and c[-1] == str(os.getpid())
    note, stop, cmd = [], threading.Event(), [[sys.executable, "-c", COPIL, str(j)]]
    fir = threading.Thread(target=curajos.supravegheaza, args=(d, d / "date", stop, note.append, lambda r, x: curajos.porneste_copil(r, x, cmd[0]), (.05, .1), .03), daemon=True)
    fir.start()

    def asteapta(f, s=15):
        t = time.time()
        while time.time() - t < s:
            if f():
                return True
            time.sleep(.02)
        return False
    scris = lambda: j.read_text().split() if j.exists() else []
    assert asteapta(lambda: scris() == ["sus"])
    (d / curajos.STEAG).write_text("0", encoding="utf-8")
    assert asteapta(lambda: scris() == ["sus", "jos"])
    cmd[0] = [sys.executable, "-c", COPIL, str(j), "cade"]
    (d / curajos.STEAG).write_text("da", encoding="utf-8")
    assert asteapta(lambda: len([n for n in note if "s-a oprit (cod 5)" in n]) >= 3)
    stop.set()
    fir.join(10)
    assert not fir.is_alive()


def test_procesul():
    """`python -m pariuai.curajos` adevărat, cu un server de pe acest calculator: pornește, scrie starea, ține lacătul, se oprește ordonat; a doua oară continuă."""
    d = dosar()

    def la_mesaj(c, m):
        for pf in m.get("product_ids") or ():
            if m["event"] == "subscribe" and m["feed"] == "book":
                Server.trimite(c, dict(feed="book_snapshot", product_id=pf, timestamp=int(time.time() * 1000), seq=5, bids=[dict(price=9.9, qty=50.0)], asks=[dict(price=10.0, qty=50.0)]))
    k = Server(la_mesaj)
    for tura in (0, 1):
        (d / "curajos" / "stare.json").unlink(missing_ok=True)
        cmd = [sys.executable, "-X", "utf8", "-m", "pariuai.curajos", "--dosar", str(d / "curajos"), "--date", str(d), "--parinte", str(os.getpid())]
        p = subprocess.Popen(cmd, cwd=str(RAD), env=dict(os.environ, CURAJOS_PROBA_URL=k.url), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        t = time.time()
        while time.time() - t < 30 and not (d / "curajos" / "stare.json").exists() and p.poll() is None:
            time.sleep(.05)
        from pariuai.plasa.__main__ import Lacat
        lacat = Lacat(d / "curajos" / "lacat")
        tine = not lacat.incuie()
        lacat.f.close()
        p.stdin.close()
        cod, iesire = p.wait(15), p.stdout.read().decode("utf-8", "replace")
        p.stdout.close()
        assert cod == 0 and tine and "Traceback" not in iesire and ("reluat" if tura else "de la zero") in iesire, iesire
        s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
        assert s["stare"] in ("incalzire", "asteapta_date") and s["date"]["piete_urmarite"] == 68 and s["cont"]["valoare"] == 10000 and s["viata"]["nr"] == 1
    k.inchide()
    c = sqlite3.connect(d / "curajos" / "curajos.db")
    assert [r[0] for r in c.execute("SELECT fel FROM evenimente WHERE fel IN ('pornire','stop') ORDER BY t, rowid")] == ["pornire", "stop"] * 2
    c.close()


def main():
    t0 = time.time()
    n = 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f):
            if len(sys.argv) > 1 and not any(a in nume for a in sys.argv[1:]):
                continue
            t = time.time()
            nota = f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s{' — ' + nota if nota else ''}", flush=True)
    print(f"test_curajos: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
