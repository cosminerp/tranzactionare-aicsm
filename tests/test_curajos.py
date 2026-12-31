"""Contul curajos (pariuai/curajos): motorul extins al plasei față de cel din studiu, bursa simulată comună, banii la cent, marja și lichidarea, viețile, executantul, comenzile, ziua, hrana,
creierele vii, repornirea fără dubluri, starea pentru ecran, paznicul și procesul separat. Fără rețea: un flux înregistrat mic, piețe false și un server de pe acest calculator.
Rulare: python tests/test_curajos.py (sub un minut). Nu depinde de ceas, de steagurile din rădăcină sau de variabilele de mediu."""
import calendar
import dataclasses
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
from pariuai.curajos import claude, claude_limite as CLIM, cititori, clipe, convingere, ecran, flux, garda, gemeni, intregi, invatare, noi, oracol, parcurs, piete_vii, proces  # noqa: E402
from pariuai.curajos.brate import BursaUmbra, Umbra, alege_batranul  # noqa: E402
from pariuai.curajos.casa import Casa  # noqa: E402
from pariuai.curajos.convingere import Oportunitate  # noqa: E402
from pariuai.curajos.flux import FluxViu, univers  # noqa: E402
from pariuai.curajos.jucator import Jucator, Tinta  # noqa: E402
from pariuai.curajos.ordine import ANULAT  # noqa: E402
from pariuai.curajos.piata import PiataVie  # noqa: E402
from pariuai.curajos.plasa_mare import FormatorMare, PlasaMare, cate, marimi  # noqa: E402
from pariuai.curajos.proces import Proces  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402
from pariuai.plasa import fluxuri  # noqa: E402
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

        secunda = minut = eveniment = bate = lambda self, *a: None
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
    # fluxul era în urmă și și-a revenit: mesajul plecat al doilea nu-l depășește pe primul (altfel la bursă ar rămâne prețul vechi)
    L.t += 1000
    for lat, P_ in ((900, 9970), (250, 9960)):
        L.lat.ms = lat
        b.asteapta(L.t, loc(5), "proba", "PF_AUSD", B, P_, 1.0)
    b.asteapta(L.t, loc(6), "proba", "PF_AUSD", B, 9950, 1.0)      # alt loc: nu are după cine aștepta
    b.pana_la(L.t + 300)
    assert set(b.viu) == {loc(6)}
    b.pana_la(L.t + 900)
    assert b.viu[loc(5)].P == 9960 and not b.pe_drum and [round(e["pret"], 2) for _t, l, e in j.ord if l == loc(5)] == [99.70, 99.60]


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
    # limita de mesaje: împreună cel mult 500 de unități la 10 secunde, cu cele 25 ale semnului de viață al întrerupătorului
    L2 = Lume(poarta=True)
    assert L2.bursa.poarta.limita + L2.bursa.poarta_imediat.limita <= 475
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


def test_umbra_fara_registru():
    """La umbre, un ordin ajuns cât registrul se reface e refuzat, iar cel vechi din locul lui se pierde (mesajul l-a mutat); anulările trec. După instantaneu merge din nou."""
    ev, p, c = [], piata(), types.SimpleNamespace(poarta=None, respinse=0, mesaj=lambda *a: None, umplere=lambda *a: None)
    b = BursaUmbra(types.SimpleNamespace(la_eveniment=lambda e: ev.append((e["t"], e))), "P0", 0.01, Latenta(250), c, 0.01, p.carte)
    b.ask = 1 << 62
    pune_ = lambda t, P, q=1.0: b.zb[B].append([t, dict(piata="P0", parte=B, fel="pune", pret=P * 0.01, cant=q, inchide=False), 0.0])
    pune_(10, 9990)
    b.pana_la(10)
    assert b.viu[B][0] == 9990 and not ev[-1][1]["respins"]
    p.carte.ok = False
    pune_(20, 9985)
    b.pana_la(19)
    assert b.viu[B][0] == 9990 and len(ev) == 1
    b.pana_la(25)
    assert b.viu[B] is None and ev[-1] == (20, dict(piata="P0", t=20, fel="confirmare", parte=B, pret=None, respins=True)) and c.respinse == 1 and not b.zb[B]
    b.zb[S].append([30, dict(piata="P0", parte=S, fel="anuleaza"), 0.0])
    b.pana_la(30)
    assert ev[-1][1]["respins"] is False and c.respinse == 1
    p.carte.ok = True
    pune_(40, 9985)
    b.pana_la(40)
    assert b.viu[B][0] == 9985 and b.viu[B][4] == 50.0 and c.respinse == 1


def test_textele():
    """Numele numerelor („23 de poziții”), treptele fără laude, sumele puse în total, cifrele din povești."""
    assert [cate(n, "o poziție", "poziții") for n in (0, 1, 2, 19, 20, 23, 100, 101, 119, 120, 1000, 1005)] == \
        ["0 poziții", "o poziție", "2 poziții", "19 poziții", "20 de poziții", "23 de poziții", "100 de poziții", "101 poziții", "119 poziții", "120 de poziții", "1.000 de poziții", "1.005 poziții"]
    P, C = proces_mic(dosar(), 3)
    for i in range(23):
        P.casa.cont.umplere(f"j{i}", "PF_AUSD", 1, 100.0, 0.5, C.t, 0, MAKER)
    s = ecran.ecranul(P, C.t)
    assert s["text"].startswith("Merge pe 3 din 3 piețe: 23 de poziții, 0 ordine care așteaptă."), s["text"]
    T = {x["nivel"]: x["text"] for x in s["indrazneala"]["trepte"]}
    assert "crește cel mai repede" not in str(T) and "Dacă viul iese ca în simulator, plasa aduce circa 0,11% pe zi; dacă iese pe jumătate, cât s-a văzut până acum pe registrul adevărat, pierde circa 0,05% pe zi." in T[3]
    assert "aduce circa 0,06% pe zi" in T[1] and "aduce circa 0,01% pe zi" in T[1] and "iese cam pe zero" in T[2] and all(re.search(r"O zi ca 10 octombrie 2025 ar costa circa [\d.]+ USD, la ghinion [\d.]+\.$", x) for x in T.values())
    assert s["viata"]["pus_total"] == 10000.0 and s["viata"]["pauza"] is None and s["stare"] == "merge"
    assert P.casa.jucatori["plasa"].ecran()["text"] == "Nu are niciun ordin pe piață acum; ar pune ordine de cel mult 1.000 USD fiecare și 15.000 USD pe o parte."
    spus, P.parcurs.invatat = [], lambda text: spus.append(text)
    P.minut(C.t)
    assert spus == ["Bătrânul a ales din nou, după ultimele 14 zile: nicio piață nu merită acum", "plasa mare e condusă acum de Bătrânul"]
    P.casa.sfarsit(C.t, "golit")
    c = P.casa.cont
    s = ecran.ecranul(P, C.t + 3600000)
    assert s["stare"] == "pauza" and s["text"] == s["viata"]["pauza"]["text"] and "cel târziu peste 23 de ore" in s["text"] and "acum" not in s["text"] and s["viata"]["nr"] == 2 and egal(s["viata"]["pus_total"], 20000 - P.casa.pauza["final"], 1e-6)
    assert egal(c.valoare - s["viata"]["pus_total"], s["cont"]["net_toate_vietile"], 1e-3) and s["cont"]["scadere_max_pct"] > 0
    P.inchide()
    assert [parcurs.cifra(x) for x in (0.81234567, 47012.5, 1230, 0.00001234567, 3.4, 999999.6, 0)] == ["0,81235", "47.012", "1.230", "0,000012346", "3,4", "1.000.000", "0"] and parcurs.cifra(-0.9, 2) == "0,9"
    assert parcurs.bani(4.1) == "+4,10 USD" and parcurs.bani(-1234567.891) == "−1.234.567,89 USD" and [parcurs.durata(x) for x in (5, 60, 2280, 7200, 90000, 200000)] == ["sub un minut", "un minut", "38 de minute", "2 ore", "25 de ore", "2 zile"]
    ro = lambda *a: parcurs.zi_ro(calendar.timegm(a) * 1000)
    for inainte, dupa, zile in (((2026, 12, 25, 21, 59, 59), (2026, 12, 25, 22, 0, 0), "2026-12-25 2026-12-26"), ((2026, 7, 1, 20, 59, 59), (2026, 7, 1, 21, 0, 0), "2026-07-01 2026-07-02"),
                                ((2026, 10, 25, 21, 59, 59), (2026, 10, 25, 22, 0, 0), "2026-10-25 2026-10-26"), ((2026, 3, 28, 22, 0, 0), (2026, 3, 29, 20, 59, 59), "2026-03-29 2026-03-29")):
        assert f"{ro(*inainte)} {ro(*dupa)}" == zile         # iarna la 22:00 UTC, vara la 21:00; în ziua schimbării orei, care are 23 de ore, tot o singură zi


# ================= banii, marja, viețile =================
def test_marja():
    L = Lume(2, jucatori=[Proba])
    c, p = L.cont, L.piete["PF_AUSD"]
    um = lambda j, pf, sens, cant, pret=100.0: c.umplere(j, pf, sens, pret, cant, L.t, 0, 0.0)
    assert p.marja(1e3) == (0.1, 0.05) and p.marja(6e5) == (0.2, 0.1) and p.marja(1e3, True) == (0.05, 0.025)
    # fără tabel european în lista bursei: 10% la piețele studiate (clasa E), 20% la monedele mici, până la 25.000 USD (clasa F)
    for studiata, usd, cat in ((True, 1.0, (0.1, 0.05)), (True, 3e5, (0.2, 0.1)), (False, 24999.0, (0.2, 0.1)), (False, 25000.0, (0.5, 0.25))):
        x = PiataVie("PF_ZUSD", {"pas": 1, "studiata": studiata})
        assert x.marja(usd) == cat
        x.pune_fisa({**FISA, "marginSchedules": {"dlt": {"retail": MARJA_20}}})
        assert x.marja(usd) == cat and x.marja(1.0, True) == (0.05, 0.025)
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
    assert c.valoare == 10000.0 and egal(c.ora_rea, c.valoare - c.intrat) and c.ora_rea < -16000 and c.scadere_max > 0.9      # trei vieți într-o oră: cât a costat curajul rămâne scris


def test_lectia():
    """Lecția spune cauza adevărată: ce piață, ce jucător, cât din pierdere, ce s-a întâmplat și ce ar fi fost cu sume pe jumătate."""
    class A(Proba):
        id, nume = "a", "Direcția"

    class D(Proba):
        id, nume = "d", "Plasa mare"

    def lume(n=6):
        L = Lume(n, jucatori=[A, D])
        L.piete["PF_XBTUSD"] = piata("PF_XBTUSD")
        L.bursa.asezate["PF_XBTUSD"] = {B: [], S: []}
        for i in range(61):
            for p in L.piete.values():
                p.ora_pret.append(100.0)
            L.casa.minut(L.t)
            L.t += 60000
        return L, lambda j, pf, sens, cant: L.cont.umplere(j, pf, sens, 100.0, cant, L.t, 4, TAKER)

    def moare(L, motiv):
        L.cont.evalueaza()
        L.casa.sfarsit(L.t, motiv)
        L.reg.scrie()
        lectie, a = L.reg.c.execute("SELECT lectie, autopsie FROM vieti ORDER BY nr DESC LIMIT 1").fetchone()
        a = json.loads(a)
        p = a["pierdere"]
        assert egal(p["total"], p["pret"] + p["comisioane"] + p["finantare"], 1e-4) and egal(p["total"], 10000 - a["final"], 1e-4) and egal(sum(a["pe_jucatori"].values()), -p["total"], 1e-4)
        assert "greșeala" not in lectie and "mii" not in lectie and len(lectie) < 520, lectie
        return lectie, a
    # o cădere a întregii piețe
    L, um = lume()
    um("a", "PF_AUSD", 1, 300.0)
    um("a", "PF_BUSD", 1, 120.0)
    um("d", "PF_CUSD", 1, 50.0)
    for pf in L.piete:
        L.pret(pf, 80.0 if pf != "PF_XBTUSD" else 88.0)
    l, a = moare(L, "golit")
    assert l.startswith("Cădere mare a pieței: în ultima oră 7 din 7 piețe au scăzut cu peste 5%, Bitcoin cu 12%, iar contul ținea LONG 37.600 USD cu totul. Cel mai mult a pierdut Direcția: 8."), l
    assert "din care 6.0" in l and "USD pe A, unde ținea LONG, iar prețul a scăzut cu 20% de la intrare. Cu sume pe jumătate ar fi rămas cu 5." in l and l.endswith("USD și mergea mai departe."), l
    # urcare mare, cu SHORT, până la lichidare
    L, um = lume()
    um("a", "PF_AUSD", -1, 450.0)
    for pf in L.piete:
        L.pret(pf, 116.0)
    l, a = moare(L, "lichidat")
    assert l.startswith("Lichidat: ținea 52.200 USD, iar cei 2.7") and "nu mai acopereau marja de întreținere (2.610 USD). Urcare mare a pieței: în ultima oră 7 din 7 piețe au urcat cu peste 5%, Bitcoin cu 16%, iar contul ținea SHORT 52.200 USD" in l, l
    # o singură piață se prăbușește, restul stau
    L, um = lume()
    um("a", "PF_AUSD", 1, 300.0)
    um("d", "PF_BUSD", 1, 100.0)
    L.pret("PF_AUSD", 69.0)
    l, a = moare(L, "golit")
    assert l.startswith("O singură piață a făcut pagubă mare: A, 9.") and "a scăzut cu 31% de la intrare" in l and "Cel mai mult a pierdut Direcția" in l, l
    # finanțarea și comisioanele: prețul nu s-a mișcat deloc
    L, um = lume()
    um("d", "PF_AUSD", 1, 300.0)
    L.piete["PF_AUSD"].finantare_ora = 0.001
    L.t += 300 * 3600000
    L.casa.minut(L.t)
    l, a = moare(L, "golit")
    assert l.startswith("Finanțarea a luat cel mai mult: 9.000 USD (99% din pierdere), din care 9.000 USD la Plasa mare, pe A."), l
    L, um = lume()
    for i in range(170):
        um("d", "PF_AUSD", 1 - 2 * (i % 2), 1000.0)
        L.t += 5000
    l, a = moare(L, "golit")
    assert l.startswith("Comisioanele au luat cel mai mult: 8.500 USD (100% din pierdere), în 170 de tranzacții."), l
    # pierderi adunate încet, pe mai multe piețe; nici jumătate din mărime nu ajungea
    L, um = lume()
    for i, pf in enumerate(list(L.piete) * 4):
        um("ad"[i % 2], pf, 1, 100.0)
        L.t += 7200000
        L.cont.umplere("ad"[i % 2], pf, -1, 93.5 if i % 7 else 101.0, 100.0, L.t, 4, TAKER)
        L.t += 1000
    l, a = moare(L, "golit")
    assert l.startswith("Fără o mișcare mare a pieței în ultima oră: pierderile s-au adunat în 2 zile, iar 24 din 28 de poziții închise au ieșit pe minus. Cel mai mult a pierdut") and "Nici cu sume pe jumătate nu scăpa: ar fi rămas cu" not in l, l
    assert L.casa._lectie({"pe_jucatori": {}, "piete_rele": [], "la_jumatate_de_marime": 600.0}, "golit") == "Nici cu sume pe jumătate nu scăpa: ar fi rămas cu 600 USD."
    # cerută: nu e o moarte; sub 500 USD pierduți nu e nimic de explicat
    L, um = lume()
    um("a", "PF_AUSD", 1, 10.0)
    l, a = moare(L, "cerut")
    assert l == "Contul nu a murit: altă viață a fost cerută la 9.998 USD.", l
    um("a", "PF_AUSD", 1, 200.0)
    L.pret("PF_AUSD", 90.0)
    l, a = moare(L, "cerut")
    assert l.startswith("Contul nu a murit: altă viață a fost cerută la 7.9") and "O singură piață" in l and "Cu sume pe jumătate pierderea era de circa 1.0" in l, l


def test_pauza_dupa_golire():
    """După o golire viața nouă e gata, dar nu deschide nimic până nu se liniștește Bitcoin (sub 1,5% într-o oră) sau până trec 24 de ore; cea cerută pornește pe loc. Trece peste o repornire."""
    class Tine(Proba):
        id, nume = "tine", "Ține"

        def la_minut(self, t):
            return [Tinta("tine", "PF_AUSD", 5000.0, t)]
    L = Lume(1, jucatori=[Tine])
    pl = PlasaMare(L.piete, ".", {"marime": marimi()[3]})
    L.casa.adauga(pl)
    b = L.piete["PF_XBTUSD"] = piata("PF_XBTUSD")
    L.bursa.asezate["PF_XBTUSD"] = {B: [], S: []}
    k, c, j = L.casa, L.cont, L.casa.jucatori["tine"]
    P = types.SimpleNamespace(casa=k, comenzi={"pornit": True}, piete=L.piete)

    def minute(n, pret):
        for i in range(n):
            b.ora_pret.append(pret(i))
            k.minut(L.t)
            L.pana(60000)
            for p in L.piete.values():
                p.t_marcaj = L.t
    minute(3, lambda i: 100.0)
    assert k.joaca and egal(c.poz[("tine", "PF_AUSD")].cant, 50.0, 0.01)
    k.sfarsit(L.t, "golit")
    assert c.viata == 2 and not k.joaca and k.pauza["de_la"] == L.t and j.vieti == 1 and c.valoare == 10000.0
    minute(70, lambda i: 100.0 + i % 3)                      # se mișcă 2% într-o oră: așteaptă
    assert c.viata == 2 and not k.joaca and not c.net_cant and not L.bursa.viu and pl.motor.alocat == {B: {}, S: {}} and egal(k.miscarea_orei(), 0.02)
    st, text = ecran._starea(P, 2, L.t)
    assert st == "pauza" and text.startswith("Viața 1 s-a încheiat cu 9.99") and text.endswith("USD. Pornesc din nou când Bitcoin se mișcă sub 1,5% pe oră (acum 2,0%); cel târziu peste 23 de ore."), text
    x = op(L)
    L.ex.primeste([x], L.t)
    assert L.ex.refuzate == {"așteaptă să se liniștească piața": 1}
    d = json.loads(json.dumps(k.stare()))                    # o repornire nu scurtează așteptarea
    L2 = Lume(1)
    L2.casa.reia(d, L.t)
    assert L2.casa.pauza == k.pauza and not L2.casa.joaca
    b.ora_pret.clear()                                       # fără o oră întreagă de prețuri nu se știe
    assert k.miscarea_orei() is None and not k.linistit(L.t)
    minute(54, lambda i: 100.0)
    assert not k.joaca
    minute(4, lambda i: 101.0)
    assert k.joaca and k.pauza is None and c.viata == 2 and j.vieti == 2 and L.t - c.pornita_la < 300000 and egal(c.poz[("tine", "PF_AUSD")].cant, 50.0, 0.01) and ecran._pauza(k, L.t) is None
    # la cerere pornește pe loc, chiar în mijlocul unei prăbușiri; o pauză începută se încheie și ea la cerere, fără încă o viață în listă
    minute(3, lambda i: 100.0 - 10 * i)
    k.sfarsit(L.t, "cerut")
    assert c.viata == 3 and k.joaca
    k.sfarsit(L.t, "golit")
    assert c.viata == 4 and not k.joaca
    k.sfarsit(L.t, "cerut")
    assert c.viata == 4 and k.joaca and len([r for r in L.reg.randuri["vieti"]]) == 3
    # fără date despre Bitcoin: cel târziu după 24 de ore
    k.sfarsit(L.t, "lichidat")
    b.ora_pret.clear()
    k.secunda(L.t + 24 * 3600000 - 1000)
    assert not k.joaca
    k.secunda(L.t + 24 * 3600000)
    assert k.joaca and not L.erori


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


def test_finantare_gresita():
    """O rată de finanțare care nu e număr sau trece de 1% pe oră nu intră în bani: rămâne cea dinainte și se notează o dată."""
    P, C, _r, _t, _s = proces_cu_flux(dosar())
    c, p, pf = P.casa.cont, P.piete["PF_AUSD"], "PF_AUSD"
    ticker = lambda rata, ce="relative_funding_rate": P.flux.mesaj(("K", '{"feed":"ticker","product_id":"%s","markPrice":100.0,"%s":%s,"volumeQuote":1e6}' % (pf, ce, rata)), C.t)
    ev = lambda: [x[2] for x in P.reg.randuri.get("evenimente", ()) if x[1] == "finantare"]
    ticker("0.0001")
    assert p.finantare_ora == 1e-4
    for rau in ("NaN", "1e400", "-1e400", "0.02", "-0.011"):
        ticker(rau)
        assert p.finantare_ora == 1e-4, rau
    ticker("5.0", "funding_rate")                            # 5 USD pe oră la un preț de 100: 5%
    assert p.finantare_ora == 1e-4 and len(ev()) == 1 and pf in ev()[0]
    ticker("0.009")
    assert p.finantare_ora == 0.009
    ticker("NaN")
    assert len(ev()) == 2 and p.finantare_ora == 0.009
    v = c.evalueaza()
    p.finantare_ora = float("nan")                           # chiar dacă ar ajunge în piață pe altă cale, banii rămân numere
    C.t += 60000
    P.casa.minut(C.t)
    assert math.isfinite(c.valoare) and egal(c.valoare, v) and not P.erori


def test_legatura_rupta():
    """Cât legătura e ruptă, anulările nu ajung la bursă și ordinele rămân acolo; la întoarcere le lovesc tranzacțiile din pauză și prețul nou, abia apoi se anulează. Tranzacțiile nevăzute se numără."""
    P, C, registru, ticker, secunda = proces_cu_flux(dosar(), usd=1000.0)
    f, b, j, pf, c = P.flux, P.casa.bursa, P.casa.jucatori["proba"], "PF_AUSD", P.casa.cont
    loc, t0 = ("proba", pf, "B"), C.t
    tr = lambda seq, dt, side, pret, q, fel="fill": {"product_id": pf, "side": side, "type": fel, "seq": seq, "time": t0 + dt, "qty": q, "price": pret}
    trimite = lambda **d: f.mesaj(("K", json.dumps({"product_id": pf, **d})), C.t)

    def ordin(P_, q=10.0):
        """Un ordin care ajunge să stea, apoi legătura cade, iar jucătorul îl anulează."""
        secunda(100.0, 100.0)
        b.asteapta(C.t, loc, "proba", pf, B, P_, q)
        secunda(100.0, 100.0)
        assert b.viu[loc].fata == 50.0
        C.t += 100
        f.mesaj(("K", None, "jos", "închis"), C.t)
        b.anuleaza(C.t, loc, "proba", pf, B)
        j.ord.clear()
        for _ in range(3):
            C.t += 1000
            f.bate(C.t)
        assert loc in b.viu and loc in b.pe_drum and not j.ord and not P.piete[pf].date_bune
        f.mesaj(("K", None, "sus", ""), C.t)
    trimite(feed="trade", **tr(100, 0, "buy", 100.05, 1.0))
    ordin(9980)
    trimite(feed="trade_snapshot", trades=[tr(105, 2900, "sell", 90.0, 99.0, "block"), tr(104, 2800, "buy", 99.8, 500.0), tr(103, 2700, "sell", 99.8, 55.0), tr(100, 0, "buy", 100.05, 1.0), tr(99, -5, "sell", 99.0, 500.0)])
    assert loc in b.viu and not j.ord                        # fără registrul nou nu se hotărăște nimic
    registru(100.0)
    assert loc not in b.viu and loc not in b.pe_drum and [x[2]["fel"] for x in j.ord] == ["umplere", "confirmare"] and egal(j.ord[0][2]["cant"], 5.0) and not b.rupte      # 50 stăteau în față, 5 rămân pentru noi
    secunda(100.0, 100.0)
    ev = [x[2] for x in P.reg.randuri["evenimente"] if x[1] == "pauza"]
    assert len(ev) == 1 and "a lipsit 4 s" in ev[0] and "o umplere (499 USD)" in ev[0] and "2 tranzacții publice au rămas nevăzute" in ev[0] and f.gol is None and P.goluri == {"n": 1, "secunde": 4, "umpleri": 1, "usd": 499.0, "nevazute": 2}
    # o prăbușire în pauză: prețul de acum e sub ordin, deci s-a umplut, chiar dacă tranzacțiile de atunci nu se mai văd
    ordin(9980)
    trimite(feed="trade_snapshot", trades=[tr(9000 + i, 10**6 + i, "buy", 90.0, 1.0) for i in range(100)])
    registru(90.0)
    assert [x[2]["fel"] for x in j.ord] == ["umplere", "confirmare"] and egal(j.ord[0][2]["cant"], 10.0) and egal(j.ord[0][2]["pret"], 99.80)
    secunda(90.0, 90.0)
    assert P.goluri["nevazute"] == 2 + 9000 - 105 - 1 and P.goluri["umpleri"] == 2
    # prețul n-a ajuns la ordin: nu se umple nimic, iar anularea trece; fără tranzacțiile de la abonare se așteaptă cel mult 10 secunde
    secunda(100.0, 100.0)
    ordin(9970)
    registru(100.0)
    assert loc in b.viu
    for _ in range(11):
        secunda(100.0, 100.0)
    assert loc not in b.viu and [x[2]["fel"] for x in j.ord] == ["confirmare"] and f.gol is None and P.goluri["n"] == 3 and P.goluri["umpleri"] == 2
    # Kraken tace 4 secunde, apoi aceeași legătură își revine: tranzacțiile vin la rândul lor, anularea ajunge după ele
    f.lim["tacere_kraken_ms"] = 3000
    b.asteapta(C.t, loc, "proba", pf, B, 9980, 10.0)
    secunda(100.0, 100.0)
    j.ord.clear()
    for _ in range(4):
        C.t += 1000
        f.bate(C.t)
    b.anuleaza(C.t, loc, "proba", pf, B)
    C.t += 900
    f.bate(C.t)
    assert loc in b.viu and f.gol and P.piete[pf].motiv == "fluxul Kraken e în urmă"
    trimite(feed="trade", **tr(9200, 2 * 10**6, "sell", 99.79, 3.0))
    secunda(100.0, 100.0)
    assert loc not in b.viu and [x[2]["fel"] for x in j.ord] == ["umplere", "confirmare"] and egal(j.ord[0][2]["cant"], 3.0) and f.gol is None and P.goluri["n"] == 4
    # o renaștere în mijlocul pauzei nu lasă nimic în urmă
    ordin(9980)
    P.casa.sfarsit(C.t, "cerut")
    assert not b.viu and not b.pe_drum and b.rupte == {pf: []} and not P.erori
    # umbrele: la fel
    ev, p, c = [], piata(), types.SimpleNamespace(poarta=None, respinse=0, mesaj=lambda *a: None, umplere=lambda *a: ev.append(("umplere", a[3])))
    u = BursaUmbra(types.SimpleNamespace(la_eveniment=lambda e: ev.append((e["fel"], e.get("respins")))), "P0", 0.01, Latenta(250), c, 0.01, p.carte)
    u.viu[B], u.rupta = [9980, 10.0, 0, False, 50.0], True
    u.zb[B].append([300, dict(piata="P0", parte=B, fel="anuleaza"), 0.0])
    u.cotatie(400, 0, 0, dict(fel="cotatie"))
    assert u.viu[B] and u.zb[B]
    u.intoarce(500, [(False, 9980, 54.0)], 9995, 10005, dict(fel="cotatie"))
    assert ev == [("cotatie", None), ("umplere", 4.0), ("umplere", None), ("cotatie", None), ("confirmare", False)] and u.viu[B] is None and not u.rupta


def pauza_de(P, C, trimite, secunde, la=None, cade=6):
    """Kraken tace: după `cade` secunde se rupe și legătura, iar după `secunde` se leagă din nou; `la`: {secunda: ce se întâmplă atunci}. Întoarce ora ultimei date primite."""
    f = P.flux
    trimite(feed="heartbeat")
    t0 = C.t
    for i in range(1, secunde + 1):
        C.t = t0 + 1000 * i
        if i in (cade, secunde):
            f.mesaj(("K", None, "jos" if i == cade else "sus", "tăcere"), C.t)
            if f.kr is not None:
                f.kr.sus = i != cade
        f.bate(C.t)
        if la and i in la:
            la[i]()
    return t0


def test_intrerupatorul():
    """După 60 de secunde fără nicio dată de la Kraken bursa ne-a anulat singură ordinele: le mai lovesc numai tranzacțiile din primul minut, nu și prețul de la întoarcere; ce am trimis în pauză nu a ajuns;
    jucătorul află și poate pune la loc pe dată. O pauză mai scurtă merge ca înainte."""
    d = dosar()
    P, C, registru, _ticker, secunda = proces_cu_flux(d, usd=1000.0)
    f, b, j, pf, c = P.flux, P.casa.bursa, P.casa.jucatori["proba"], "PF_AUSD", P.casa.cont
    assert not f.tace_de_mult(C.t + 3600000)                 # cât tăcerea nu se urmărește (în probe), nici întrerupătorul nu lucrează
    f.lim["tacere_kraken_ms"] = 3000
    assert f.tace_de_mult(f.t_date_k + 60000) and not f.tace_de_mult(f.t_date_k + 59999)
    P.piete[pf].calculeaza, P.piete[pf].sigma, P.piete[pf].baza = lambda: None, 10.0, 0.0      # își ține mărimile, ca și cum ar avea istorie
    seq = [100]
    trimite = lambda **x: f.mesaj(("K", json.dumps({"product_id": pf, **x})), C.t)
    ev = lambda fel="pauza", de_la=0: P.reg.scrie() or [x for x, in P.reg.c.execute("SELECT text FROM evenimente WHERE fel=? AND t>? ORDER BY rowid", (fel, de_la))]

    def tr(ora, side, pret, q, gol=0):
        seq[0] += 1 + gol
        return {"product_id": pf, "side": side, "type": "fill", "seq": seq[0], "time": ora, "qty": q, "price": pret}
    locuri = {k: ("proba", pf, k) for k in "abc"}

    def ordine():
        """Două cumpărări și o vânzare, care ajung să stea; în fața fiecăreia, 50 de bucăți."""
        secunda(100.0, 100.0)
        trimite(feed="trade", **tr(C.t, "buy", 100.05, 0.01))
        for k, parte, P_, q in (("a", B, 9980, 10.0), ("b", B, 9970, 7.0), ("c", S, 10030, 4.0)):
            b.asteapta(C.t, locuri[k], "proba", pf, parte, P_, q, info={"jucator": "proba"})
        secunda(100.0, 100.0)
        assert len(b.viu) == 3 and all(o.fata == 50.0 for o in b.viu.values()) and c.ord[pf] == [17.0, 4.0]
        j.ord.clear()
    rasp = lambda k: [x[2] for x in j.ord if x[1] == locuri[k]]

    # 59 de secunde: ordinele stau, iar la întoarcere le lovește și prețul de acum
    ordine()
    pauza_de(P, C, trimite, 59)
    assert len(b.viu) == len(b.stau()) == 3 and not b.anulate and not ev()
    trimite(feed="trade_snapshot", trades=[tr(C.t - 100, "buy", 100.0, 0.01)])
    registru(90.0)
    assert [x["fel"] for x in rasp("a")] == ["umplere"] and set(b.viu) == {locuri["c"]} and P.intreruperi == {"n": 0, "ordine": 0}
    secunda(90.0, 90.0)
    assert f.gol is None and len(ev()) == 1 and "a lipsit 59 s" in ev()[0] and "2 umpleri" in ev()[0]
    b.uita()
    # 90 de secunde, cu un preț care cade: umple numai ce s-a tranzacționat până în secunda 60 inclusiv
    ordine()
    n, venit = c.nr, {}
    la = {20: lambda: b.anuleaza(C.t, locuri["b"], "proba", pf, B), 59: lambda: venit.update(stau59=len(b.stau())), 60: lambda: venit.update(stau60=len(b.stau()), viu=len(b.viu), s=ecran.ecranul(P, C.t)),
          70: lambda: (b.asteapta(C.t, ("proba", pf, "nou"), "proba", pf, B, 9990, 5.0), b.imediat(C.t, ("proba", pf, "iese"), "proba", pf, S, 3.0))}
    t0 = pauza_de(P, C, trimite, 90, la)
    assert venit["stau59"] == 3 and venit["stau60"] == 0 and venit["viu"] == 3 and venit["s"]["cont"]["ordine_deschise"] == 0 and [x["usd"] for x in venit["s"]["piete"]] == [0.0]
    assert venit["s"]["stare"] == "asteapta_date" and venit["s"]["text"].startswith("Așteaptă date: Kraken deconectat. Kraken tace de peste un minut, deci bursa ne-a anulat singură ordinele"), venit["s"]["text"]
    assert len(ev()) == 2 and "Kraken tace de un minut" in ev()[1] and "(3 ordine în contul curajos)" in ev()[1]
    f.mesaj(("K", '{"event":"info","version":1}'), C.t)      # salutul serverului nu e un semn că bursa merge
    assert f.t_date_k == t0
    registru(90.0)
    trimite(feed="book", side="sell", seq=P.piete[pf].carte.seq + 1, price=90.20, qty=70.0, timestamp=C.t)
    f.goleste_schimbarile(C.t)
    f.bate(C.t)
    assert not j.ord and len(b.viu) == 3 and f.gol and P.piete[pf].date_bune, P.piete[pf].motiv      # fără tranzacțiile din pauză nu se hotărăște nimic; prețul de acum nu mai are ce lovi
    b.asteapta(C.t, ("proba", pf, "dupa"), "proba", pf, B, 8000, 1.0)      # trimis după întoarcere: ajunge
    trimite(feed="trade_snapshot", trades=[tr(t0 + 30000, "sell", 99.80, 53.0), tr(t0 + 60000, "sell", 99.80, 1.0), tr(t0 + 60001, "sell", 99.0, 500.0), tr(t0 + 80000, "buy", 101.0, 500.0)])
    assert c.nr == n + 2 and egal(sum(x["cant"] for x in rasp("a") if x["fel"] == "umplere"), 4.0) and rasp("a")[0]["pret"] == 99.80      # 50 stăteau în față; din 53 ne rămân 3, apoi încă una
    ultim = {k: rasp(k)[-1] for k in "abc"}
    assert all(x["fel"] == "confirmare" and x["pret"] is None and x["respins"] == ANULAT for x in ultim.values()) and [len(rasp(k)) for k in "abc"] == [3, 1, 1]
    assert egal(ultim["a"]["ordin"].rest, 6.0) and ultim["a"]["ordin"].P == 9980 and ultim["b"]["ordin"].rest == 0 and egal(ultim["c"]["ordin"].rest, 4.0)      # la b răspunde anularea pierdută
    alte = {x[1][2]: x[2] for x in j.ord if x[1] not in locuri.values()}
    assert alte["nou"]["respins"] == ANULAT and alte["iese"] == {"fel": "gata", "umplut": 0.0, "pret": None, "rest": 3.0}
    assert not b.viu and not b.anulate and not b.rupte and c.ord[pf] == [0.0, 0.0] and b.n["anulate_de_bursa"] == 3
    secunda(90.0, 90.0)
    assert set(b.viu) == {("proba", pf, "dupa")} and f.gol is None and P.intreruperi == {"n": 1, "ordine": 3} and P.goluri["n"] == 2
    assert len(ev()) == 3 and "a lipsit 90 s; în primul minut ordinele contului curajos au avut 2 umpleri (399 USD), apoi bursa ne-a anulat singură 3 ordine; punem la loc" in ev()[2] and "nu se mai văd" not in ev()[2], ev()[2]
    s = ecran.ecranul(P, C.t)
    assert s["date"]["pauze"]["peste_un_minut"] == 1 and s["date"]["pauze"]["ordine_anulate"] == 3 and s["cont"]["ordine_deschise"] == 1
    b.uita()
    # din cele 100 de tranzacții de la abonare lipsește primul minut: se spune; nu se umple nimic, nici la prețul de acum
    ordine()
    n = c.nr
    t0 = pauza_de(P, C, trimite, 600)
    trimite(feed="trade_snapshot", trades=[tr(t0 + 500000, "sell", 90.0, 99.0, gol=4000)])
    registru(90.0)
    secunda(90.0, 90.0)
    assert c.nr == n and not b.viu and "pe o piață nu se mai văd tranzacțiile din primul minut; 0 tranzacții publice au rămas nevăzute" in ev()[-1] and P.goluri["nevazute"] == 0, ev()[-1]
    # lipsesc câteva din mijlocul primului minut: se numără, ca înainte; dacă în primul minut n-a fost nimic, nu lipsește nimic
    for ora, gol, text in ((30000, 7, "nevoie; 7 tranzacții publice au rămas nevăzute"), (70000, 0, "nevoie; 0 tranzacții publice au rămas nevăzute")):
        ordine()
        t0 = pauza_de(P, C, trimite, 100)
        trimite(feed="trade_snapshot", trades=[tr(t0 + ora, "buy", 100.0, 0.01, gol)])
        registru(100.0)
        secunda(100.0, 100.0)
        assert text in ev()[-1], ev()[-1]
    # două tăceri lungi la rând, cu un semn între ele: ordinele au murit la prima; o mutare cerută atunci își știe restul
    ordine()
    n = c.nr
    t0 = pauza_de(P, C, trimite, 70, {10: lambda: b.asteapta(C.t, locuri["a"], "proba", pf, B, 9985, 12.0)})
    t1 = pauza_de(P, C, trimite, 80)
    assert t1 == t0 + 70000 and b.anulate == {pf: t0 + 60000}
    trimite(feed="trade_snapshot", trades=[tr(t0 + 50000, "sell", 99.80, 52.0), tr(t1 + 30000, "sell", 99.0, 500.0)])
    registru(100.0)
    assert c.nr == n + 1 and [x["fel"] for x in rasp("a")] == ["umplere", "confirmare"] and egal(rasp("a")[1]["ordin"].rest, 10.0) and not b.viu
    secunda(100.0, 100.0)
    assert P.intreruperi == {"n": 5, "ordine": 15} and sum("Kraken tace de un minut" in x for x in ev()) == 6 and not b.viu
    # legătura se întoarce și cade iar, de fiecare dată sub un minut: ordinele rămân
    ordine()
    for _ in range(3):
        pauza_de(P, C, trimite, 45)
    assert not b.anulate and len(b.stau()) == 3
    registru(100.0)
    trimite(feed="trade_snapshot", trades=[])
    secunda(100.0, 100.0)
    assert f.gol is None and len(b.viu) == 3 and P.intreruperi["n"] == 5
    # serverul ne primește la fiecare 14 secunde, salută și tace: minutul merge mai departe
    j.ord.clear()
    trimite(feed="heartbeat")
    t0 = C.t
    for i in range(1, 90):
        C.t += 1000
        if i % 14 in (6, 8):
            f.mesaj(("K", None, "sus" if i % 14 == 8 else "jos", "tăcere"), C.t)
        if i % 14 == 8:
            f.mesaj(("K", '{"event":"info","version":1}'), C.t)
        f.bate(C.t)
        assert bool(b.anulate) == (i >= 60) and len(b.viu) == 3, i
    assert 7 <= len(ev("kraken", t0)) <= 9, ev("kraken", t0)      # după primul minut încercările nu mai lasă rânduri
    # o viață nouă în mijloc: nu rămâne nimic, iar ordinele noi nu sunt atinse la întoarcere
    P.casa.sfarsit(C.t, "cerut")
    assert not b.viu and not b.pe_drum and b.anulate
    b.asteapta(C.t, locuri["a"], "proba", pf, B, 9950, 1.0)
    C.t += 1000
    f.mesaj(("K", None, "sus", ""), C.t)
    trimite(feed="trade_snapshot", trades=[])
    registru(100.0)
    secunda(100.0, 100.0)
    secunda(100.0, 100.0)
    assert not b.anulate and not b.rupte and not b.viu and [x["respins"] for x in rasp("a")] == [ANULAT]      # cerut cât Kraken tăcea: nici el nu a ajuns
    # un portofoliu cerut înainte de pauză mai are din așteptare tot, mai puțin primul minut
    P.casa.executant.primeste([Tinta("proba", pf, 5000.0, C.t, intrare="asteptare", valabil_ms=900000)], C.t)
    secunda(100.0, 100.0)
    secunda(100.0, 100.0)
    x = P.casa.executant.tinte[("proba", pf)]
    assert ("proba", pf, "țintă") in b.viu
    inainte = C.t - x["t"]
    pauza_de(P, C, trimite, 1200)
    trimite(feed="trade_snapshot", trades=[])
    registru(100.0)
    assert C.t - x["t"] == inainte + 60000 and not b.viu
    secunda(100.0, 100.0)
    secunda(100.0, 100.0)
    assert ("proba", pf, "țintă") in b.viu and "a lipsit 20 de minute" in ev()[-1], ev()[-1]
    # numărătoarea trece peste o repornire
    assert P.intreruperi["n"] == 7 and not P.erori, list(P.erori)
    P.inchide()
    P2 = Proces(d / "curajos", piete={pf: piata(pf)}, ceas=C, lim=LIM, jucatori=(), brate=False, prudent=False)
    assert P2.intreruperi == P.intreruperi and P2.goluri == P.goluri
    P2.inchide()


def test_intrerupatorul_in_bucla_oprita():
    """Calculatorul a dormit 70 de secunde, iar legătura a rămas în picioare: și atunci semnul nostru de viață a lipsit un minut. Mesajele adunate vin la rând: cele din primul minut lovesc ordinele, celelalte nu."""
    P, C, registru, _ticker, secunda = proces_cu_flux(dosar(), usd=1000.0)
    f, b, j, pf, c = P.flux, P.casa.bursa, P.casa.jucatori["proba"], "PF_AUSD", P.casa.cont
    f.lim["tacere_kraken_ms"] = 3000
    loc = ("proba", pf, "a")
    b.asteapta(C.t, loc, "proba", pf, B, 9990, 10.0)
    secunda(100.0, 100.0)
    b.asteapta(C.t, ("proba", pf, "drum"), "proba", pf, B, 9980, 1.0)      # pe drum când se oprește bucla: ajunge
    j.ord.clear()
    seq, t0 = P.piete[pf].carte.seq, C.t
    assert f.t_date_k <= t0
    vechi = lambda i, dt, q: f.mesaj(("K", json.dumps({"feed": "trade", "product_id": pf, "side": "sell", "type": "fill", "seq": i, "time": t0 + dt, "qty": q, "price": 99.9})), C.t)
    C.t += 70000
    vechi(1, 20000, 52.0)
    assert f.gol and b.anulate and egal(j.ord[-1][2]["cant"], 2.0) and len(b.viu) == 2 and P.casa.bursa.stau() == []
    vechi(2, 55000, 1.0)
    f.bate(C.t)
    f.bate(C.t + 1000)
    C.t += 1000
    assert f.gol and egal(j.ord[-1][2]["cant"], 1.0) and f.lag_k > 1000      # fluxul e încă în urmă, deci ordinele nu s-au lămurit
    vechi(3, 61000, 100.0)
    f.mesaj(("K", json.dumps({"feed": "book", "product_id": pf, "side": "sell", "seq": seq + 1, "price": 99.0, "qty": 50.0, "timestamp": t0 + 62000})), C.t)
    f.goleste_schimbarile(C.t)
    assert egal(c.poz[("proba", pf)].cant, 13.0) and len(b.viu) == 2 and [x[2]["fel"] for x in j.ord] == ["confirmare", "umplere", "umplere"]
    for i in range(200):                                     # a ajuns la zi
        f.mesaj(("K", json.dumps({"feed": "book", "product_id": pf, "side": "sell", "seq": seq + 2 + i, "price": 99.0, "qty": 50.0 + i, "timestamp": C.t})), C.t)
    C.t = (C.t // 1000 + 1) * 1000
    f.bate(C.t)
    assert f.gol is None and not b.viu and not b.anulate and [x[2]["respins"] for x in j.ord[-2:]] == [ANULAT] * 2 and P.intreruperi == {"n": 1, "ordine": 2} and not P.erori, (f.gol, j.ord)
    # o oprire scurtă, sub un minut: ca înainte
    b.asteapta(C.t, loc, "proba", pf, B, 9800, 10.0)
    secunda(100.0, 100.0)
    C.t += 50000
    registru(100.0)
    f.bate(C.t)
    assert loc in b.viu and f.gol is None and P.goluri["n"] == 1


def test_intrerupatorul_unei_umbre():
    """Motorul unei umbre primește câte un răspuns pentru fiecare mesaj pierdut; dacă nu avea niciunul pe drum, unul pentru ordinul anulat; ce a plecat după întoarcere ajunge."""
    def umbra(viu, *zbor):
        ev, u, p = [], [], piata()
        c = types.SimpleNamespace(poarta=None, respinse=0, mesaj=lambda *a: None, umplere=lambda *a: u.append(a[3]))
        b = BursaUmbra(types.SimpleNamespace(la_eveniment=lambda e: ev.append((e["fel"], e.get("parte"), e.get("respins"), e["t"]))), "P0", 0.01, Latenta(250), c, 0.01, p.carte)
        b.bid, b.ask = 9995, 10005
        b.viu[B] = [9980, 10.0, 0, False, 50.0] if viu else None
        for t, fel in zbor:
            b.zb[B].append([t, dict(piata="P0", parte=B, fel=fel, pret=99.7, cant=10.0, inchide=False), 0.0])
        b.rupta = True
        b.intrerupator(60000, 60500)
        return b, ev, u
    e, resp = dict(fel="cotatie", t=70000), ("confirmare", B, True, 70000)
    for viu, zbor, raspunsuri in ((True, (), 1), (False, (), 0), (True, ((300, "anuleaza"),), 1), (False, ((300, "anuleaza"),), 1), (True, ((300, "muta"), (60500, "anuleaza")), 2), (True, ((70100, "muta"),), 0), (True, ((300, "anuleaza"), (70100, "pune")), 1)):
        b, ev, u = umbra(viu, *zbor)
        b.intoarce(70000, [], 9995, 10005, e)
        assert ev == [resp] * raspunsuri + [("cotatie", None, None, 70000)] and b.viu == {B: None, S: None} and b.anulata is None and not b.rupta, (viu, zbor, ev)
        b.pana_la(70100)
        vine = zbor and zbor[-1][0] > 70000
        assert bool(b.viu[B]) == bool(vine) and len(ev) == raspunsuri + 1 + bool(vine) and not b.zb[B], (viu, zbor, ev)
    # tranzacțiile: până în secunda 60 inclusiv; o a doua tăcere nu mută ora; prețul de acum nu lovește
    b, ev, u = umbra(True)
    b.intrerupator(90000, 90000)
    b.tranzactie(69000, S, 9979, 1.0, 60001)
    b.tranzactie(69000, S, 9979, 1.0)
    pune(b, {9900: 50.0}, {9910: 50.0})
    b.cotatie(69500, 9900, 9910, dict(fel="cotatie", t=69500))
    assert not u and b.viu[B]
    b.intoarce(95000, [(False, 9979, 2.0, 60000), (False, 9979, 4.0, 60001), (False, 9979, 8.0, 89000)], 9900, 9910, dict(fel="cotatie", t=95000))
    assert u == [2.0] and b.viu[B] is None


def test_intrerupatorul_la_executant():
    """Bursa ne-a anulat singură ordinele: intrarea care aștepta și e încă valabilă se pune la loc pe dată, ținta și portofoliile la secunda următoare; ieșirea hotărâtă în pauză se cere din nou."""
    for ce in ("tinta", "intrare", "intrare veche", "intrare veche, bucla oprită", "portofoliu", "orizont", "tinta umpluta"):
        L = Lume(2, jucatori=[Proba])
        ex, b, j, c, pf = L.ex, L.bursa, L.casa.jucatori["proba"], L.cont, "PF_AUSD"
        if ce == "portofoliu":
            ex.primeste([Tinta("proba", pf, 1000.0, L.t, intrare="asteptare", valabil_ms=3600000)], L.t)
        else:
            ex.primeste([op(L, orizont_s=30 if ce == "orizont" else 3600, **({"intrare": "asteptare", "valabil_ms": 100000 if ce == "intrare" else 3000} if "intrare" in ce else {"tinta_pb": 30.0}))], L.t)
        L.pana(1500)
        (loc, o), = b.viu.items()
        cant, P_, info = o.rest, o.P, o.info
        assert o.pf == pf and o.inchide == ("intrare" not in ce and ce != "portofoliu")
        if ce == "intrare":
            b.tranzactie(pf, L.t, False, P_ - 1, 4.0)
        t0 = L.t
        b.rupe()
        trece = (lambda ms, L=L: setattr(L, "t", L.t + ms)) if "oprită" in ce else L.pana
        trece(60000)
        b.intrerupator(t0 + 60000)                           # la împlinirea minutului
        trece(5000)
        b.intrerupator(t0 + 60000)                           # la prima dată primită
        assert b.stau() == [] and b.viu
        if ce == "tinta umpluta":
            b.intoarce(pf, L.t, [(True, P_ + 1, 1000.0, t0 + 40000)])
            assert j.rez[0]["motiv"] == "tinta" and not ex.vii and not b.viu and not b.pe_drum
            continue
        b.intoarce(pf, L.t, [(ce != "portofoliu" and o.inchide, P_, 1000.0, t0 + 60001)])
        assert not b.viu and (not j.rez or "veche" in ce)
        assert "veche" not in ce or not b.pe_drum
        L.pana(1500)
        if ce == "orizont":
            assert j.rez[0]["motiv"] == "orizont" and not ex.vii and c.poz[("proba", pf)].cant == 0 and not b.viu      # ieșirea trimisă în pauză nu a ajuns, deci a plecat încă o dată
        elif "veche" in ce:
            assert j.rez[0]["motiv"] == "neumplut" and not ex.vii and not b.viu
        else:
            (loc2, o2), = b.viu.items()
            assert loc2 == loc and o2 is not o and o2.P == P_ and o2.inchide == o.inchide and egal(o2.rest, cant - (4.0 if ce == "intrare" else 0.0)) and o2.info == info and o2.t_viu > t0 + 60000, ce
            x = next(iter(ex.vii.values()), None)
            assert ce == "portofoliu" or x.stare == ("intră" if ce == "intrare" else "ține")
        assert "PF_BUSD" in b.rupte and not L.erori          # cealaltă piață încă nu s-a lămurit
    # un portofoliu mai așteaptă cât îi rămăsese când i s-a anulat ordinul: nu ia tot imediat fiindcă între timp a trecut termenul; la fel unul cerut în pauză
    for cerut, varsta in ((-4, 64000), (30, 30000), (65, 0)):
        L = Lume(2, jucatori=[Proba])
        b, p, cere = L.bursa, L.piete["PF_AUSD"], lambda L=L: L.ex.primeste([Tinta("proba", "PF_AUSD", 1000.0, L.t, intrare="asteptare", valabil_ms=100000)], L.t)
        L.piete["PF_BUSD"].date_bune = False
        L.ex.primeste([Tinta("proba", "PF_BUSD", 1000.0, L.t, intrare="asteptare", valabil_ms=10**7)], L.t)
        if cerut < 0:
            cere()
        L.pana(4000)
        assert len(b.viu) == (cerut < 0)
        b.rupe()
        p.date_bune, t0 = False, L.t
        L.pana(1000 * max(cerut, 0))
        if cerut > 0:
            cere()
        L.pana(600000 - 1000 * max(cerut, 0))
        b.intrerupator(t0 + 60000)
        L.casa.intoarce("PF_AUSD", L.t, [])
        assert L.t - L.ex.tinte[("proba", "PF_AUSD")]["t"] == varsta and L.t - L.ex.tinte[("proba", "PF_BUSD")]["t"] == 604000      # pe B nu s-a lămurit nimic încă
        p.date_bune = True
        L.pana(95000 - varsta)
        assert len(b.viu) == 1 and b.n["imediat"] == 0 and not L.cont.poz, cerut
        L.pana(8000)
        assert b.n["imediat"] == 1 and egal(L.cont.poz[("proba", "PF_AUSD")].cant, 10.0) and not b.viu and not L.erori
    # la fel când ordinul țintei dispare altfel (gazda scoate ordinele unei piețe când bursa îi schimbă treapta de preț)
    L = Lume(1, jucatori=[Proba])
    L.ex.primeste([op(L, orizont_s=3600, tinta_pb=30.0)], L.t)
    L.pana(1500)
    (loc, o), = L.bursa.viu.items()
    L.bursa.uita(pf="PF_AUSD")
    L.piete["PF_AUSD"].date_bune = False
    L.pana(2000)
    assert not L.bursa.viu and not L.bursa.pe_drum
    L.piete["PF_AUSD"].date_bune = True
    L.lat.ms = 2500                                          # cât e pe drum nu se mai cere o dată
    L.pana(8000)
    assert L.bursa.viu[loc].P == o.P and L.bursa.viu[loc].rest == o.rest and L.bursa.viu[loc].inchide
    assert L.bursa.n["asteapta"] == 2 and L.bursa.n["muta"] == 0 and not L.erori


def test_intrerupatorul_pe_umbre():
    """Aceeași regulă pe hârtie și în conturi: umplu numai tranzacțiile din primul minut, ordinele sunt la loc în cel mult două secunde de la întoarcere, iar motoarele știu exact ce stă la bursă."""
    P, C, L = lume_vie(dosar(), n=2)
    f, A, B_ = P.flux, "PF_AUSD", "PF_BUSD"
    f.lim["tacere_kraken_ms"] = 3000
    toate = {pf: 1.0 for pf in P.piete}
    P.alegere = (toate, dict(toate), {B: list(toate), S: list(toate)}, {}, {})
    P.batran.condu(*P.alegere)
    P._alege = lambda t, zi: setattr(P, "alegere_zi", zi)
    for pf in P.piete:
        P.piete[pf].calculeaza = lambda: None
    trimite = lambda pf=None, **x: f.mesaj(("K", json.dumps({**({"product_id": pf} if pf else {}), **x})), C.t)

    def merge(secunde, pret=100.0):
        for _ in range(secunde):
            trimite(feed="heartbeat")
            for pf in P.piete:
                L.vin(pf, pret)
            L.bate(1000)
    merge(61 - C.t // 1000 % 60)
    merge(17)

    def motoare():
        """(motorul, piața, ce stă la bursă pe parte, câte mesaje sunt pe drum pe parte) pentru toate umbrele și casele cu plasă."""
        for u in P.umbre:
            for pf, x in u.bursa.items():
                yield u.nume, u.motor.P[pf], {k: x.viu[k] and (x.viu[k][0], round(x.viu[k][1], 6)) for k in (B, S)}, {k: len(x.zb[k]) for k in (B, S)}
        for k_ in P.case:
            if "plasa" in k_.jucatori:
                for pf in P.fixe:
                    o = {k: k_.bursa.viu.get(("plasa", pf, k)) for k in (B, S)}
                    yield k_.id, k_.jucatori["plasa"].motor.P[pf], {k: x and (x.P, round(x.rest, 6)) for k, x in o.items()}, {k: len(k_.bursa.pe_drum.get(("plasa", pf, k), ())) for k in (B, S)}

    def stiu():
        for cine, x, viu, drum in motoare():
            assert {k: len(v) for k, v in x.zbor.items()} == drum, (cine, x.nume, x.zbor, drum)
            for k in (B, S):
                if not drum[k]:
                    assert (x.cred[k] and (x.cred[k][0], round(x.cred[k][1], 6))) == viu[k], (cine, x.nume, k, x.cred[k], viu[k])
    stau = lambda: {(cine, x.nume, k) for cine, x, viu, _d in motoare() for k in (B, S) if viu[k]}
    umpleri = lambda: {u.nume: u.nr for u in P.umbre} | {k.id: k.cont.nr for k in P.case if "plasa" in k.jucatori}
    stiu()
    inainte = stau()
    assert len({x[0] for x in inainte}) == len(P.umbre) + 2 and not any(umpleri().values()), (len(inainte), umpleri())
    # 45 de secunde de tăcere, apoi prețul e sub cumpărări: le umple registrul de acum, și la conturi, și la umbre
    for pf in (A, B_):
        trimite(pf, feed="trade", side="buy", type="fill", seq=1, time=C.t, qty=0.01, price=100.05)
    pauza_de(P, C, trimite, 45)
    for pf in (A, B_):
        trimite(pf, feed="trade_snapshot", trades=[])
        L.vin(pf, 99.0 if pf == A else 100.0)
    n = umpleri()
    assert all(n.values()) and not P.intreruperi["n"], n
    L.bate(1000)
    stiu()
    merge(40)
    # 5 minute de tăcere: în primul minut cineva vinde în grabă pe A, apoi prețul trece de toate ordinele, în jos pe A și în sus pe B; la întoarcere nu mai umple nimic
    inainte, n0 = stau(), umpleri()
    assert {x[1] for x in inainte} == {A, B_}
    t0 = pauza_de(P, C, trimite, 300)
    assert all(b.anulata for L_ in P.umbre_pf.values() for b in L_) and stau() == inainte and P.casa.jucatori["plasa"].ecran()["text"].startswith("Nu are niciun ordin pe piață acum")
    trimite(A, feed="trade_snapshot", trades=[{"side": "sell", "type": "fill", "seq": 2, "time": t0 + 30000, "qty": 1.0, "price": 60.0}, {"side": "sell", "type": "fill", "seq": 3, "time": t0 + 61000, "qty": 1000.0, "price": 50.0}])
    trimite(B_, feed="trade_snapshot", trades=[{"side": "buy", "type": "fill", "seq": 2, "time": t0 + 61000, "qty": 1000.0, "price": 150.0}])
    f.lim["marcaj_vechi_ms"] = 120000
    trimite(A, feed="book_snapshot", timestamp=C.t, seq=10**9, bids=[{"price": 95.95, "qty": 50.0}], asks=[{"price": 96.05, "qty": 50.0}])
    assert P.piete[A].motiv == "marcaj vechi" and not any(x.zb[k] for x in P.umbre_pf[A] for k in (B, S))      # lămurită, dar fără ticker nou motoarele nu au voie să vadă prețul
    f.lim["marcaj_vechi_ms"] = 10**8
    L.vin(A, 96.0)
    L.vin(B_, 103.0)
    n1 = umpleri()
    cu_cumparari = {x[0] for x in inainte if x[1:] == (A, B)}
    assert {k for k in n1 if n1[k] != n0[k]} == cu_cumparari and all(n1[k] - n0[k] == 1 for k in cu_cumparari), (n0, n1)
    assert not any(b.anulata or b.rupta for L_ in P.umbre_pf.values() for b in L_)
    stiu()
    L.bate(500)
    stiu()
    rau = lambda x: x[1:] in ((A, B), (B_, S))               # partea împotriva căreia s-a mișcat piața așteaptă 3 secunde, ca după orice mișcare
    assert {x for x in inainte if not rau(x) and x[0][0] == "k"} <= stau()      # brațele: la loc în jumătate de secundă
    L.bate(500)                                              # celorlalți le trebuie întâi locul sub plafon, care se împarte la secundă
    L.vin(B_, 103.0)
    L.bate(500)
    assert {x for x in inainte if not rau(x)} <= stau(), {x for x in inainte if not rau(x)} - stau()
    L.bate(2500)
    L.vin(A, 96.0)
    L.vin(B_, 103.0)
    L.bate(1500)
    L.vin(A, 96.0)
    L.vin(B_, 103.0)
    L.bate(500)
    stiu()
    assert inainte <= stau(), inainte - stau()
    assert P.intreruperi["n"] == 1 and P.intreruperi["ordine"] == sum(x[0] == "curajos" for x in inainte) and not P.erori, (P.intreruperi, list(P.erori))
    # o piață scoasă cât Kraken tace nu lasă nimic în urmă
    b = P.casa.bursa
    b.anulate[B_] = 1
    b.scoate_piata(B_)
    assert B_ not in b.anulate
    b.adauga_piata(B_)
    # o umbră venită cât Kraken tace nu are ordine de anulat și nu rămâne surdă după aceea
    u = Umbra("k9", "Nou", P.piete, P.lat, {}, k=1.0, des=True)
    ordine0 = pauza_de(P, C, trimite, 100, {50: lambda: (P.brate.update({9.0: u}), P.leaga_umbrele())})
    assert ordine0 and not u.bursa[A].rupta and u.bursa[A].anulata is None
    for pf in (A, B_):
        trimite(pf, feed="trade_snapshot", trades=[])
        L.vin(pf, 96.0 if pf == A else 103.0)
    L.bate(2000)
    assert u.bursa[A].viu[S] and not P.erori
    trimite(A, feed="trade", side="buy", type="fill", seq=10, time=C.t, qty=1.0, price=200.0)
    assert u.nr == 1
    # calculatorul doarme 70 de secunde, cu legătura în picioare: și pe hârtie umple numai ce s-a tranzacționat în primul minut
    for _ in range(20):
        trimite(feed="heartbeat")
        L.vin(A, 96.0)
        L.vin(B_, 103.0)
        L.bate(1000)
    stiu()
    n0, t0, cu_cumparari = umpleri(), f.t_date_k, {x[0] for x in stau() if x[1:] == (B_, B)}
    C.t += 70000
    for i, (dt, q) in enumerate(((30000, 0.5), (61000, 1000.0))):
        trimite(B_, feed="trade", side="sell", type="fill", seq=20 + i, time=t0 + dt, qty=q, price=50.0)
        assert {k for k, v in umpleri().items() if v != n0.get(k)} == cu_cumparari and len(cu_cumparari) >= 9 and all(umpleri()[k] - n0[k] == 1 for k in cu_cumparari)
    for i in range(200):
        trimite(B_, feed="trade", side="sell", type="fill", seq=30 + i, time=C.t, qty=1.0, price=103.0)
    L.bate(1000)
    assert f.gol is None and P.intreruperi["n"] == 3
    stiu()
    # se oprește a doua oară când numai o piață se lămurise: ordinele de pe amândouă au murit
    pauza_de(P, C, trimite, 10)
    trimite(A, feed="trade_snapshot", trades=[])
    L.vin(A, 96.0)
    L.bate(1000)
    assert f.gol["gata"] == {A} and set(P.casa.bursa.rupte) == {B_}
    C.t += 70000
    trimite(feed="heartbeat")
    assert set(P.casa.bursa.anulate) == {A, B_} and all(b.anulata for L_ in P.umbre_pf.values() for b in L_) and not P.erori
    P.inchide()


def test_legarea_din_nou():
    """Cât Kraken nu răspunde, încercările nu se răresc până la un minut, ca la celelalte fluxuri: cel mult 10 secunde între ele."""
    e, vechi = flux._Oprire(), flux.REVINE_S
    try:
        flux.REVINE_S = 0.05
        t = time.monotonic()
        assert e.wait(60) is False and time.monotonic() - t < 30
        e.set()
        assert e.wait(60) is True and e.wait() is True
    finally:
        flux.REVINE_S = vechi
    P, _C = proces_mic(dosar())
    f = P.flux
    f.kr, creat = None, []
    Vechi = fluxuri.Flux
    fluxuri.Flux = lambda *a: creat.append(a) or types.SimpleNamespace(start=lambda: None, oprire=None)
    try:
        f.dupa_binance = {}
        f.porneste(incalzire=False)
    finally:
        fluxuri.Flux = Vechi
    assert len(creat) == 1 and isinstance(f.kr.oprire, flux._Oprire) and flux.REVINE_S <= 10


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


def test_finantare_socotita():
    """O piață lăsată pe dinafară pentru finanțarea ei: intră numai semnalul care a scăzut deja finanțarea; cu spread mare sau din alt motiv nu intră nici el. Finanțarea se plătește oricum în cont."""
    L = Lume(1, jucatori=(Proba,))
    p, ex = L.piete["PF_AUSD"], L.ex
    p.afara = "finanțare -0,30% pe oră"
    ex.primeste([op(L)], L.t)
    p.afara = "spread 120 pb, peste pragul de 60"
    ex.primeste([op(L, finantare_socotita=True)], L.t)
    p.afara = "finanțare -0,30% pe oră"
    pune(p, {9900: 50.0}, {10050: 50.0})
    ex.primeste([op(L, finantare_socotita=True)], L.t)
    assert ex.refuzate == {"piață ieșită din comun": 3} and not ex.vii
    L.pret("PF_AUSD", 100.0)
    p.finantare_ora = -0.003
    ex.primeste([op(L, sens=-1, finantare_socotita=True)], L.t)
    L.pana(65_000)
    r = L.casa.jucatori["proba"].rez[-1]
    assert not ex.vii and r["motiv"] == "orizont" and L.cont.poz[("proba", "PF_AUSD")].finantare < 0, r


def test_stop_departe():
    """Când vânzătorii își retrag ofertele, mijlocul sare, dar nimeni nu cumpără mai sus: un SHORT cu stopul „departe” rămâne; cel obișnuit iese. Când urcă și cumpărătorii, ies amândoi. La LONG, în oglindă."""
    for s in (1, -1):
        for unde, ramane in (("mijloc", False), ("departe", True)):
            L = Lume(1, jucatori=(Proba,))
            p, ex, j = L.piete["PF_AUSD"], L.ex, L.casa.jucatori["proba"]
            ex.primeste([op(L, sens=s, orizont_s=600, stop_pb=100.0, stop_pe=unde)], L.t)
            L.pana(1000)
            assert len(ex.vii) == 1
            pune(p, *(({9995: 50.0}, {11000: 50.0}) if s < 0 else ({9000: 50.0}, {10005: 50.0})))
            L.casa.carte("PF_AUSD", L.t)
            L.pana(1000)
            assert bool(ex.vii) is ramane, (s, unde)
            L.pret("PF_AUSD", 100.0 - 1.2 * s)
            L.pana(2000)
            assert not ex.vii and j.rez[-1]["motiv"] == "stop"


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


def test_plafonul_intreg():
    """Expunerea adunată (plasa pe amândouă părțile plus ceilalți) nu trece de 5 × contul: ordinele unei părți încap mereu în ce mai e liber, iar cu plasa goală nu se taie nimic."""
    class Mare(Proba):
        id, nume = "mare", "Mare"

        def cerere(self):
            return {"jucator": "mare", "brut_usd": 36000.0, "castig_zi_usd": 20.0, "pierdere_soc_usd": 1000.0}
    L = Lume(20, jucatori=[Mare])
    pl, c, pf = PlasaMare(L.piete, ".", {"marime": marimi()[3]}), L.cont, list(L.piete)
    L.casa.adauga(pl)
    M = pl.motor
    for q in pf:
        M.la_eveniment(dict(piata=q, t=L.t, fel="marime", S=20.0, sigma=10.0, baza=0.0))
        M.la_eveniment(dict(piata=q, t=L.t, fel="binance", pret=100.0))
        M.la_eveniment(dict(cotatie_ev(q, L.t + 1, 9995, 10005, 0.01)))
    pl.condu(dict.fromkeys(pf, 1.0), dict.fromkeys(pf, 1.0), {B: pf, S: pf[::-1]})
    L.casa.minut(L.t)
    loc = dict(L.casa.loc)
    c.umplere("mare", pf[0], 1, 100.0, loc["mare"] / 100.0, L.t, 0, 0.0)
    ordine = lambda k: sum(M.alocat[k].values())
    L.casa.minut(L.t)
    pl.aloca()
    assert ordine(B) == ordine(S) and egal(ordine(B), min(15000.0, loc["plasa"]))      # zi obișnuită: locul întreg pe fiecare parte
    # valuri pe amândouă părțile: tot ce se poate cumpăra se cumpără, apoi tot ce se poate vinde se vinde, de mai multe ori
    for tura in range(3):
        for k, sens in ((B, 1), (S, -1)):
            L.casa.minut(L.t)
            pl.aloca()
            for q, usd in list(M.alocat[k].items()):
                if M.P[q].poz * sens >= 0:
                    c.umplere("plasa", q, sens, 100.0, usd / 100.0, L.t, 0, 0.0)
                    M.P[q].poz += sens * usd / 100.0
                    M.ocupate[q] = M.P[q]
            e = c.expunere()
            assert e["brut"] <= 5 * c.valoare + 1, (tura, k, e)
    st = M.stoc_parte()
    assert st[B] > 13000 and 1000 < st[S] < 2000 and e["brut"] > 49900                # partea plină întâi rămâne întreagă; a doua primește numai ce mai încape
    L.casa.minut(L.t)
    assert L.casa.loc["mare"] + st[B] + st[S] <= 50001 and L.casa.loc_liber("mare") < 1
    c.umplere("mare", pf[0], -1, 100.0, loc["mare"] / 100.0, L.t, 0, 0.0)            # celălalt a ieșit: la întoarcere are voie numai cât lasă plasa liber
    L.casa.minut(L.t)
    assert egal(L.casa.loc["mare"], min(loc["mare"], 50000 - st[B] - st[S]), 1e-6)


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
    assert abs(v[2]["usd_la_60"] - 0.2 * s["cont"]["valoare"]) <= 10 and v[0]["usd_la_60"] < v[4]["usd_la_60"]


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
    assert P.casa.cont.viata == 1 and P.casa.cont.net_cant["PF_AUSD"] == 10 and P.comenzi["viata_noua"] == 6, "contul nu se mai resetează: poziția rămâne, cererea se refuză o singură dată"
    assert P.casa.cont.general and "PF_BUSD" not in pl.motor.inchise and P.prudent.cont.viata == 1
    scrie(indrazneala=5, viata_noua=6, pornit=False)
    os.utime(f, ns=(0, _nr[0] * 10**9 + (scrie.n - 2) * 1_000_000))      # aceeași oră ca la scrierea dinainte: se vede după mărime
    treci()
    assert not P.casa.deschide and not pl.pornit and ecran.ecranul(P, C.t)["stare"] == "oprit"
    P.inchide()
    P, C2 = proces_mic(d, ora=C.t)                           # după repornire comenzile rămân, iar cererea refuzată nu se repetă
    assert P.comenzi["viata_noua"] == 6 and P.casa.cont.viata == 1 and P.casa.indrazneala == 5 and not P.casa.deschide
    P.secunda(C2.t + 1000)
    assert P.casa.cont.viata == 1 and not P.erori
    P.inchide()


def test_contul_nu_se_reseteaza():
    """Hotărârea lui Cosmin din 27.12.2026: nicio comandă nu mai resetează contul cât nu s-a golit, cu nicio sumă. Golit, pornește din nou singur, cu 10.000 USD."""
    d = dosar()
    f = d / "dirijor" / "comenzi.json"
    f.parent.mkdir()
    n = [0]

    def scrie(**k):
        n[0] += 1
        f.write_text(json.dumps({"versiune": 1, "curajos": {"pornit": True, "indrazneala": 3, **k}}), encoding="utf-8")
        os.utime(f, ns=(time.time_ns(), 1_700_000_000 * 10**9 + n[0] * 1_000_000_000))
    scrie(viata_noua=0)
    P, C = proces_mic(d, capital=10000.0)
    c = P.casa.cont

    def treci(s=6):
        for _ in range(s):
            C.t += 1000
            P.secunda(C.t)
    treci()
    c.umplere("proba", "PF_AUSD", 1, 100.0, 10.0, C.t, 0, 0.0)
    for k in (dict(viata_noua=1), dict(viata_noua=2, capital_viata=50000), dict(viata_noua=7, capital_viata=10000)):
        scrie(**k)
        treci()
        assert c.viata == 1 and c.capital == 10000 and c.net_cant == {"PF_AUSD": 10.0} and P.comenzi["viata_noua"] == k["viata_noua"], k
    P.reg.scrie()
    assert P.reg.c.execute("SELECT COUNT(*) FROM evenimente WHERE text LIKE '%nu se mai resetează%'").fetchone()[0] == 3 and not P.reg.c.execute("SELECT * FROM vieti").fetchall()
    c.umplere("proba", "PF_AUSD", -1, 100.0, 10.0, C.t, 0, 0.0)
    c.umplere("proba", "PF_AUSD", 1, 100.0, 95.0, C.t, 0, 0.0)
    c.umplere("proba", "PF_AUSD", -1, 1.0, 95.0, C.t, 0, 0.0)      # rămân sub 1.000 USD: contul e golit
    assert c.evalueaza() < c.golit == 1000
    treci(70)
    assert P.reg.c.execute("SELECT COUNT(*) FROM vieti").fetchone()[0] <= 1
    P.reg.scrie()
    (m,), = P.reg.c.execute("SELECT motiv FROM vieti WHERE cont='curajos'").fetchall()
    assert "a zecea parte" in m and c.viata == 2 and c.capital == 10000 == c.valoare and not P.erori, (m, c.viata, c.valoare, list(P.erori))
    P.inchide()


def test_ziua():
    """Ziua contului se încheie la miezul nopții României, aceeași pe tot ecranul; ziua studiului (brațele, volumele, alegerea pe 14 zile), la 00:00 UTC. Niciuna nu se încheie de două ori; șansele plasei
    se corectează cu ce a ieșit."""
    d, miez = dosar(), calendar.timegm((2026, 12, 29, 0, 0, 0)) * 1000
    miez_ro = miez - 2 * 3600000
    P, C = proces_mic(d, ora=miez_ro - 120000)
    P.minut(C.t)
    a, k1 = "PF_AUSD", P.brate[1.0]
    assert P.zi == P.zi_cont == P.alegere_zi == "2026-12-28" and not P.batran.motor.k_parte[B][a]

    def ecrane():
        """Ce arată cele două fișiere pentru „azi”: contul și Drumul."""
        P.casa.cont.evalueaza()
        P.scrie(C.t)
        c, D = (json.loads((P.dosar / n).read_text(encoding="utf-8")) for n in ("stare.json", "parcurs.json"))
        assert c["cont"]["zi"] == D["zi"] == c["zile"][-1]["zi"] and c["cont"]["tranzactii_azi"] == D["azi"]["facute"] == c["zile"][-1]["tranzactii"] == sum(j["tranzactii_azi"] for j in c["jucatori"])
        return D["zi"], c["cont"]["tranzactii_azi"], D["azi"]["iesite"], c["cont"]["net_azi"]
    ecrane()
    k1.umplere(a, 1, 100.0, 10.0, C.t, 0, False)
    k1.motor.P[a].poz = 10.0
    P.casa.cont.umplere("plasa", a, 1, 100.0, 10.0, C.t, 0, MAKER)
    assert ecrane() == ("2026-12-28", 1, 0, -0.2)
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
    v, q = P.casa.cont.evalueaza(), P.reg.c.execute
    # 00:00 la București: contul și Drumul o iau de la zero, brațele nu
    C.t = miez_ro
    P.minut(C.t)
    P.minut(C.t + 60000)
    P.reg.scrie()
    r = q("SELECT jucator, net, tranzactii, valoare FROM zile WHERE zi='2026-12-28' AND cont='curajos' ORDER BY jucator").fetchall()
    assert [x[0] for x in r] == ["*", "plasa"] and egal(r[0][1], v - 10000) and egal(r[1][1], v - 10000) and r[0][2] == r[1][2] == 1 and egal(r[0][3], v)
    assert ecrane() == ("2026-12-29", 0, 0, 0.0) and P.zi == P.alegere_zi == "2026-12-28" and not q("SELECT COUNT(*) FROM zile_umbre WHERE cont='k1'").fetchone()[0]
    C.t += 3600000
    P.casa.cont.umplere("plasa", a, -1, 101.0, 10.0, C.t, 0, MAKER)
    assert ecrane() == ("2026-12-29", 1, 1, -0.2)            # câștigul de 10 USD era deja în ziua dinainte, la marcaj; azi e numai comisionul
    # 00:00 UTC: ziua brațelor, volumele, alegerea; pe ecran, aceeași zi ca până acum
    C.t = miez
    P.minut(C.t)
    P.minut(C.t + 60000)
    P.reg.scrie()
    assert ecrane() == ("2026-12-29", 1, 1, -0.2)
    r = q("SELECT net, umpleri FROM zile_umbre WHERE zi='2026-12-28' AND cont='k1'").fetchall()
    assert len(r) == 1 and egal(r[0][0], 10 * 1.0 - 1000 * MAKER) and r[0][1] == 1 and k1.net_azi(a) == 0
    assert [x[0] for x in q("SELECT text FROM evenimente WHERE fel='zi' ORDER BY t")] == ["s-a încheiat ziua 2026-12-28, ora României", "s-a încheiat ziua 2026-12-28 UTC a brațelor"]
    assert egal(P.piete[a].adv, (13e9 + 2e9) / 14) and egal(P.cota[a], 0.05 * P.piete[a].adv)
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
    assert P.reg.c.execute("SELECT COUNT(*) FROM evenimente WHERE fel='zi'").fetchone()[0] == 2 and P.zi == P.zi_cont == "2026-12-29" and ecrane()[:3] == ("2026-12-29", 1, 1) and not P.erori
    # starea scrisă de varianta dinainte are numai ziua UTC: la 00:30, ora României, ziua contului se încheie o dată
    P.scrie(C.t)
    g = P.reg.ia("general")
    del g["zi_cont"]
    P.reg.pune("general", g)
    P.reg.inchide()
    P, C = proces_mic(d, ora=miez + 86400000 - 5400000)
    assert P.zi == P.zi_cont == "2026-12-29"
    P.minut(C.t)
    assert P.zi == "2026-12-29" and P.zi_cont == "2026-12-30" and ecrane()[:2] == ("2026-12-30", 0) and P.reg.c.execute("SELECT COUNT(*) FROM zile WHERE zi='2026-12-29' AND cont='curajos' AND jucator='*'").fetchone()[0] == 1 and not P.erori
    P.inchide()


def test_miezul_noptii():
    """Fluxul adevărat trece de 00:00 UTC cu umpleri ale brațelor deja judecate: ziua se încheie, starea ajunge pe disc și după aceea, iar șansele învățate sunt numere obișnuite. Un număr numpy scăpat într-o
    stare ar face să pice orice scriere, la nesfârșit."""
    F, d = Flux(), dosar()
    miez = calendar.timegm((2026, 12, 29, 0, 0, 0)) * 1000
    dt = miez - F.t0 - 55 * 60000
    dt -= dt % 60000
    F.t0, F.t1, F.L = F.t0 + dt, F.t1 + dt, [(x[0] + dt, *x[1:]) for x in F.L]
    C = CeasFals(F.t0)
    P = gazda(d, F, C)
    reia(P, F, C, pana_la=miez + 3 * 60000)
    P.scrie(C.t)
    g, q = P.reg.ia("general"), P.reg.c.execute
    assert not P.erori and P.zi == "2026-12-29" and g["zi"] == P.zi and g["viu_la"] == C.t and P.sanse and all(type(x) is int for v in P.sanse.values() for x in v), (list(P.erori), P.sanse)
    assert {(pf, k): v for pf, k, v in g["sanse"]} == P.sanse and q("SELECT COUNT(*), SUM(umpleri) FROM zile_umbre WHERE zi='2026-12-28'").fetchone()[1] > 5 and json.loads((P.dosar / "stare.json").read_text(encoding="utf-8"))["scris_la"] == C.t // 1000
    v = P.casa.cont.valoare
    P.inchide()
    P = gazda(d, F, C)
    assert egal(P.casa.cont.evalueaza(), v) and P.zi == "2026-12-29"
    # plasa de siguranță: și un număr numpy uitat undeva se scrie
    P.reg.pune("proba", {"a": np.int64(3), "b": [np.float32(0.5), np.bool_(True)], "c": np.arange(3)})
    assert P.reg.ia("proba") == {"a": 3, "b": [0.5, True], "c": [0, 1, 2]}
    P._fisier("proba.json", {"a": np.int64(3)})
    assert (P.dosar / "proba.json").read_text(encoding="utf-8") == '{"a":3}' and not P.erori
    try:
        P.reg.pune("proba", {"a": object()})
        raise AssertionError("trebuia să arunce")
    except TypeError:
        pass
    P.inchide()


# ================= clipa umplerii =================
def test_clipe():
    """La fiecare umplere a plasei mari și a Bătrânului: registrul, Binance și tranzacțiile din jur, exact cum le vede un martor separat, de la 10 s înainte la 120 s după; nimic lipsă, nimic de două ori."""
    F = Flux()
    C, d = CeasFals(F.t0), dosar()
    P = Proces(d / "curajos", piete=piete(F), ceas=C, lim=LIM, jucatori=(), prudent=False)
    ales = dict.fromkeys(P.piete, 0.3)
    al = (ales, ales, {B: list(ales), S: list(ales)}, {}, {})
    P._cine_conduce = lambda t: (P.casa.jucatori["plasa"].condu(*al), P.batran.condu(*al))
    martor, tranz, bate0, tr0 = {}, [], P.bate, P.tranzactie

    def bate(t):
        bate0(t)
        g = t // 250
        for pf, p in P.piete.items():
            c = p.carte
            martor.setdefault((pf, g), (c.bb, c.b[c.bb], c.ba, c.a[c.ba], p.pb) if c.buna else (0, 0.0, 0, 0.0, p.pb))

    def tranzactie(p, t, cumparare, P_, q, ora=None, fel=None):
        tranz.append((p.simbol, t, 1 if cumparare else -1, P_, q))
        tr0(p, t, cumparare, P_, q, ora, fel)
    P.bate, P.tranzactie = bate, tranzactie
    reia(P, F, C)
    P.reg.scrie()
    mele = {(cine, pf, t, sens, round(q, 6)) for cine, pf, t, sens, q in P.reg.c.execute("SELECT 'plasa', piata, t, sens, cant FROM umpleri WHERE jucator='plasa' UNION ALL SELECT cont, piata, t, sens, cant FROM umpleri_umbre WHERE cont='batranul'")}
    P.inchide()
    L = [x for f in sorted((P.dosar / "clipe").glob("*.jsonl.gz")) for x in clipe.citeste(f)]
    assert not P.erori and {f.name for f in (P.dosar / "clipe").iterdir()} == {"2026-11-04.jsonl.gz", "README.md"} and P.clipe.scrise == len(L) > 5
    U = [(u["cine"], x["piata"], u["t"], u["sens"], round(u["cant"], 6)) for x in L for u in x["umpleri"]]
    assert len(U) == len(set(U)) and {(a, b, t, s) for a, b, t, s, _q in U} == {(a, b, t, s) for a, b, t, s, _q in mele} and {u[0] for u in U} == {"plasa", "batranul"} and len(U) > 20
    for x in L:
        pf, g0, n, u = x["piata"], x["t0"] // 250, x["n"], x["umpleri"]
        assert x["dt"] == 250 and n == len(x["kc"]) == len(x["qv"]) == len(x["bin"]) and x["pas"] == P.piete[pf].pas
        assert u[0]["t"] - x["t0"] >= min(9750, u[0]["t"] - F.t0 - 500) and ("taiata" in x or n * 250 + x["t0"] >= u[-1]["t"] + 120000)
        for i in range(n):
            m = martor.get((pf, g0 + i))
            if m is None:                                    # bucla a sărit peste pasul acesta: ține starea dinainte
                m = martor.get((pf, max(g for q, g in martor if q == pf and g < g0 + i)))
            assert (x["kc"][i], x["kv"][i]) == (m[0], m[2]) and egal(x["qc"][i], m[1], 1e-4) and egal(x["qv"][i], m[3], 1e-4) and (x["bin"][i] is None) == (m[4] is None) and (m[4] is None or abs(x["bin"][i] * x["pas"] - m[4]) <= x["pas"] / 100), (pf, i)
        a, b = u[0]["t"] - 10000, (g0 + n) * 250
        assert [(t, s, P_, float(f"{q:.6g}")) for q_, t, s, P_, q in tranz if q_ == pf and a <= t < b - 250] == [(x["t0"] + y[0], *y[2:]) for y in x["tr"] if x["t0"] + y[0] < b - 250]
        for y in u:
            j = (y["t"] - x["t0"]) // 250
            assert 0 <= j < n and y["cum"] in ("trecut", "la rând", "atins", "luat") and (y["k"] == 0.3) == (not y["inchide"]) and y["corect"] and y["S"] > 0 and y["sigma"] > 0
    assert any(u["inchide"] for x in L for u in x["umpleri"]) and any(len(x["umpleri"]) > 1 for x in L)
    # limita pe zi, pasul schimbat, o greșeală aici care nu ajunge la cont, un rând neterminat
    P, C = proces_mic(dosar(), 2)
    pf, p = "PF_AUSD", P.piete["PF_AUSD"]
    um = lambda sens=1, q=2.0: (setattr(C, "t", C.t + 250), P.bate(C.t), P.casa.cont.umplere("plasa", pf, sens, 100.0, q, C.t, 1, MAKER))
    for i in range(8):
        C.t += 250
        P.bate(C.t)
    for dt, q in ((-12000, 1.0), (-9500, 2.0), (-6000, 3.0), (-100, 4.0)):
        P.tranzactie(p, C.t + dt, False, 9995, q, C.t + dt - 40)
    um()
    assert [x[4] for x in P.clipe.ferestre[pf]["tr"]] == [2.0, 3.0, 4.0]      # ultimele zece secunde
    assert P.clipe.ferestre[pf]["pana"] == C.t // 250 + 480 and len(P.clipe.ferestre[pf]["s"]) == 9
    P.casa.cont.umplere("directia", pf, 1, 100.0, 1.0, C.t, 1, MAKER)      # numai ale plasei
    for _ in range(479):
        C.t += 250
        P.bate(C.t)
    assert pf in P.clipe.ferestre and len(P.clipe.ferestre[pf]["u"]) == 1
    C.t += 250
    P.bate(C.t)
    assert not P.clipe.ferestre
    um(-1)
    C.t += 1500                                              # bucla a stat 1,5 s
    P.bate(C.t)
    assert len(P.clipe.ferestre[pf]["s"]) == 41 + 6
    P.pas_schimbat(p, C.t)
    assert not P.clipe.ferestre and not P.clipe.inel[pf]
    P.clipe.inel[pf] = None
    n = P.casa.cont.nr
    C.t += 250
    P.bate(C.t)
    P.clipe.inel[pf] = clipe.deque(maxlen=41)
    assert "clipe" in P.erori[-1] and P.casa.cont.nr == n
    um()
    C.t += 700000
    um()                                                     # peste 10 minute: altă fereastră
    P.clipe.fir.submit(lambda: None).result(10)
    f = next((P.dosar / "clipe").glob("*.gz"))
    L = list(clipe.citeste(f))
    assert [(len(x["umpleri"]), x.get("taiata")) for x in L] == [(1, None), (1, "pas de preț nou"), (1, None)] and L[0]["n"] == 489 and L[1]["umpleri"][0]["inchide"] == 1 and L[0]["umpleri"][0]["inchide"] == 0
    b = f.read_bytes()
    f.write_bytes(b[:-40])                                   # oprire bruscă în mijlocul scrisului, apoi se scrie mai departe
    P.inchide()
    assert len(list(clipe.citeste(f))) == 3 and list(clipe.citeste(f))[-1]["taiata"] == "oprire"
    vechi, clipe.LIMITA_ZI = clipe.LIMITA_ZI, f.stat().st_size + 10
    try:
        P, C = proces_mic(P.dosar.parent, 2)
        for _ in range(3):
            um()
        P.inchide()
        assert P.clipe.lasate == 1 and len(list(clipe.citeste(f))) == 3
    finally:
        clipe.LIMITA_ZI = vechi


# ================= oracolul =================
def test_oracol():
    """Locul cititorilor: fără niciunul, jucătorul nu există; un fel nou de semnal joacă întâi 30 de tranzacții mici la probă; pe plus și cu dovadă intră în contul mare; pe minus se întoarce; fiecare fel separat."""
    class Fals(cititori.Cititor):
        id, nume = "fals", "Cititorul fals"

        def __init__(self, *a):
            super().__init__(*a)
            self.de_dat, self.rez, self.stricat = [], [], False

        def la_secunda(self, t):
            if self.stricat:
                raise ValueError("stricat")
            o, self.de_dat = self.de_dat, []
            self.citite += len(o)
            self.ultima_la = t // 1000 if o else self.ultima_la
            return o

        def rezultat(self, op, rez):
            self.rez.append((op.fel, rez["motiv"], rez["net_pb"]))

        def stare(self):
            return {"n": len(self.rez)}

    d, g0, pf = dosar(), cititori.gaseste, "PF_AUSD"

    def porneste():
        C = CeasFals(T0)
        pi = {pf: piata(pf), "PF_BUSD": piata("PF_BUSD")}
        P = Proces(d / "curajos", piete=pi, ceas=C, jucatori=("oracol",), brate=False)
        P.flux.k_sus = True
        for p in pi.values():
            p.S_studiu, p.S, p.sigma, p.baza = 20.0, 20.0, 10.0, 0.0
            P.marimi(p, C.t)
        return P, C
    cititori.gaseste = lambda eroare: []                     # cititorii adevărați au testele lor
    P, C = porneste()
    assert "oracol" not in P.casa.jucatori and len(P.case) == 2 and not P.erori
    P.inchide()
    try:
        cititori.gaseste = lambda eroare: [Fals]
        P, C = porneste()
        O, k = P.casa.jucatori["oracol"], P.casa
        c, proba = O.cititori[0], O.proba
        assert O.ecran()["text"] == "Citește o sursă: Cititorul fals. Încă niciun semnal."
        assert P.case[-1] is proba and proba.id == "oracol_proba" and type(O).la_eveniment is Jucator.la_eveniment

        def bate(ms=1000):
            for _ in range(int(ms // 250)):
                C.t += 250
                P.inainte(C.t)
                if C.t % 1000 == 0:
                    for q in P.case:
                        q.secunda(C.t)

        def muta(pret):
            p, m = P.piete[pf], round(pret * 100)
            p.marcaj, p.t_marcaj = pret, C.t
            pune(p, {m - 5 - i: 50.0 for i in range(30)}, {m + 5 + i: 50.0 for i in range(30)})
            P.carte(p, C.t)

        def joaca(fel, iese, n=1, **a):
            """n semnale LONG; prețul merge apoi la țintă sau la stop."""
            for _ in range(n):
                c.de_dat = [c.semnal(fel, pf, 1, C.t, 65.0, 100.0, 80.0, 3600, "un anunț de listare", **a)]
                bate(2000)
                muta(101.3 if iese else 98.9)
                bate(3000)
                muta(100.0)
                bate(1000)
                for q in P.case:
                    q.bursa.consum.clear()                   # ca și cum ar fi trecut un minut
        s = c.semnal("listare", pf, 1, C.t, 65.0, 100.0, 80.0, 3600, "x")
        assert s.fel == "fals.listare" and s.cheie == "oracol:fals.listare" and egal(s.mu_pb, 37.0) and egal(convingere.siguranta(s.mu_pb, s.sd_pb, 1.0, s.stop_pb, s.tinta_pb), 0.65) and s.jucator == "oracol"
        # 29 la probă: 20 pe plus, 9 pe minus; contul mare nu se mișcă
        joaca("listare", True, 20)
        joaca("listare", False, 9)
        f = O.feluri["fals.listare"]
        assert f["unde"] == "proba" and f["n"] == len(f["proba"]) == 29 and f["iesit"] == 20 and egal(f["zis"], 29 * 65.0) and not k.cont.poz and proba.cont.nr >= 58 and {x[1] for x in c.rez} == {"tinta", "stop"}
        usd = [r[3] for r in proba.reg.c.execute("SELECT cont, jucator, piata, usd FROM oportunitati")] or [x[9] for x in proba.reg.randuri["oportunitati"]]
        assert len(usd) == 29 and all(195 < u < 205 for u in usd)
        P.parcurs("scrie", C.t)
        D = json.loads((P.dosar / "parcurs.json").read_text(encoding="utf-8"))
        x = D["drumuri"][0]
        assert x["stare"] == "refuzata" and x["afla"] == {"t": x["t"], "text": "un anunț de listare", "sursa": "fals"} and x["hotaraste"]["nu"].startswith("semnal de fel nou: se verifică întâi pe sume mici (") and D["surse"][-1]["id"] == "fals" and D["surse"][-1]["azi"] == 29
        # repornire la mijloc: numărătoarea continuă
        for q in P.case:
            q.murdar = True
        P.scrie(C.t)
        P.reg.inchide()
        t = C.t
        P, C = porneste()
        C.t = t
        O, k = P.casa.jucatori["oracol"], P.casa
        c, proba = O.cititori[0], O.proba
        assert O.feluri["fals.listare"] == f
        # a 30-a: trece, iar următorul semnal ajunge în contul mare, cu suma din `hotaraste` și cu siguranța corectată
        joaca("listare", True)
        f = O.feluri["fals.listare"]
        assert f["unde"] == "cont" and oracol._t(f["proba"]) > 1 and [x for x in P.reg.randuri["evenimente"] if x[1] == "oracol"][-1][2] == "fals.listare: a trecut proba, intră în contul mare"
        n = proba.cont.nr
        joaca("listare", True)
        assert [r[9] <= 10010 for r in P.reg.randuri["oportunitati"] if r[0] == "curajos"] == [True] and f["n_cont"] == 1 and f["net_cont"] > 0      # în contul mare, la început cel mult 1× contul
        assert proba.cont.nr == n and k.cont.nr == 2 and k.cont.inchideri == 1 and f["cont"] == [c.rez[-1][2]] or egal(f["cont"][0], c.rez[-1][2], 0.01)
        assert "oracol:fals.listare" in k.calibrare.j and "oracol" not in k.calibrare.j and k.jucatori["oracol"].ecran()["semnale"][0]["unde"] == "contul mare"
        # alt fel de semnal al aceluiași cititor o ia de la zero, iar unul care iese pe minus nu trece niciodată
        joaca("zvon", False, 31)
        assert O.feluri["fals.zvon"]["unde"] == "proba" and O.feluri["fals.zvon"]["n"] == 31 and k.cont.inchideri == 1
        # în contul mare, ultimele 30 pe minus: înapoi la probă
        joaca("listare", False, 29)
        f = O.feluri["fals.listare"]
        assert f["unde"] == "proba" and f["proba"] == [] and len(f["cont"]) == f["n_cont"] == 30 and f["net_cont"] < 0 and f["n"] == 60 and k.cont.inchideri == 30 and k.cont.viata == 1, f
        # trece proba din nou: în contul mare o ia de la 1×
        joaca("listare", True, 30)
        f = O.feluri["fals.listare"]
        assert f["unde"] == "cont" and f["n_cont"] == 0 and f["net_cont"] == 0.0 and O.plafon_fel("fals.listare") == 1.0 and k.cont.inchideri == 30
        # un semnal nepotrivit și un cititor stricat: se notează, contul merge
        c.de_dat = ["nimic", c.semnal("x", "PF_NICIUNA", 1, C.t, 60.0, 50.0, 50.0, 60, "x")]
        bate()
        assert P.n_erori == 2
        c.stricat = True
        bate(25000)
        assert "fals" in O.opriti and "oracol" not in k.opriti and P.n_erori == 22
        e = ecran.ecranul(P, C.t)
        j = next(x for x in e["jucatori"] if x["id"] == "oracol")
        assert j["text"].startswith("Citește o sursă: Cititorul fals.") and {x["fel"]: x["n"] for x in j["semnale"]}["fals.zvon"] == 31
        P.inchide()
    finally:
        cititori.gaseste = g0


def test_plafonul_felului():
    """Un fel nou de semnal ține la un loc cel mult 1× contul la primele 30 de tranzacții din contul mare, 2× până la 100, apoi regula obișnuită; pe minus, 1× oricâte ar avea. Toate felurile cu plafon țin
    împreună cel mult 2×. Semnalele venite în aceeași secundă nu trec nici împreună de plafoane, iar suma e mereu cât duce piața."""
    class Fals(cititori.Cititor):
        id, nume, de_dat = "fals", "Fals", ()

        def la_secunda(self, t):
            o, self.de_dat = self.de_dat, ()
            return o
    A = [f"PF_{x}USD" for x in "ABCD"]

    def lume(n_cont, net):
        L = Lume(4)
        O = oracol.Oracol(L.piete, ".", {}, [Fals])
        L.casa.adauga(O)
        O.feluri["fals.x"] = {**oracol.FEL, "unde": "cont", "proba": [60.0, 40.0] * 15, "cont": [], "n_cont": n_cont, "net_cont": net}
        L.nu, c = [], O.cititori[0]
        L.casa.povesti = lambda ce, *a: L.nu.append(a[1]) if ce == "refuz" else None

        def cere(*pf, sens=1, **k):
            c.de_dat = [c.semnal("x", q, sens, L.t, 70.0, 100.0, 60.0, 3600, "x", **k) for q in pf]
            L.casa.secunda(L.t)
            return [round(x.h["usd"]) for x in L.ex.vii.values()]
        return L, O, cere
    plin = "un fel de semnal nedovedit încă ține la un loc cel mult 1× contul, iar locul e plin"
    L, O, cere = lume(0, 0.0)
    assert cere(*A) == [10000] and L.nu == [plin] * 3        # patru semnale deodată: primul ia tot locul
    L.pana(2000)
    assert 9900 < L.cont.expunere()["brut"] <= 10050 and cere(A[1]) == [10000] and len(L.nu) == 4
    L.pret(A[0], 101.5)                                      # ținta: poziția se închide, locul se eliberează
    L.pana(2000)
    assert not L.ex.vii and O.feluri["fals.x"]["n_cont"] == 1 and O.feluri["fals.x"]["net_cont"] > 90 and len(cere(A[1])) == 1
    L, O, cere = lume(29, 900.0)
    assert cere(A[0], usd_max=6000.0) == [6000]
    L.pana(2000)
    x = cere(*A[1:])
    assert len(x) == 2 and 9900 < sum(x) <= 10010 and L.nu == [plin] * 2
    for n, net, cat in ((30, 500.0, 20000), (99, 0.1, 20000), (30, -5.0, 10000), (99, 0.0, 10000), (100, -5.0, 10000), (5000, 0.0, 10000), (100, 0.1, 50000)):
        L, O, cere = lume(n, net)
        x = cere(*A)
        assert x[0] == cat and sum(x) <= cat + 1, (n, net, x)
        assert O.ecran()["semnale"][0]["cel_mult_ori_contul"] == {10000: 1.0, 20000: 2.0, 50000: None}[cat]
    # mai multe feluri deodată: cele nedovedite (noi sau pe minus) țin împreună cel mult 2× contul, oricâte ar fi și oricând ar veni; un fel dovedit nu e atins de ele
    F = [f"PF_{chr(65 + i)}USD" for i in range(12)]
    impreuna = "felurile de semnale nedovedite încă țin împreună cel mult 2× contul, iar locul e plin"

    def feluri(*L_):
        L = Lume(12)
        O = oracol.Oracol(L.piete, ".", {}, [Fals])
        L.casa.adauga(O)
        L.nu = []
        L.casa.povesti = lambda ce, *a: L.nu.append(a[1]) if ce == "refuz" else None
        for i, (n_cont, net) in enumerate(L_):
            O.feluri[f"fals.r{i}"] = {**oracol.FEL, "unde": "cont", "proba": [60.0, 40.0] * 15, "cont": [], "n_cont": n_cont, "net_cont": net}

        def cere(*nr, **k):
            O.cititori[0].de_dat = [O.cititori[0].semnal(f"r{i}", F[i], 1, L.t, 70.0, 100.0, 60.0, 3600, "x", **k) for i in nr]
            L.casa.secunda(L.t)
            return {x.op.fel[6:]: round(x.h["usd"]) for x in L.ex.vii.values()}
        return L, cere
    L, cere = feluri(*[(0, 0.0)] * 12)
    x = cere(*range(12))
    assert x == {"0": 10000, "1": 10000} and L.nu == [impreuna] * 10
    L.pana(2000)
    assert cere(5) == x and 19800 < L.cont.expunere()["brut"] <= 20100      # și după ce s-au umplut
    L.pret(F[0], 101.5)
    L.pana(2000)
    assert set(cere(5)) == {"1", "5"}                        # s-a eliberat un loc
    L, cere = feluri((0, 0.0), (99, 50.0), (400, -5.0), (100, 5.0), (400, 900.0))
    assert cere(0, usd_max=4000.0) == {"0": 4000} and cere(1) == {"0": 4000, "1": 16000} and cere(2) == {"0": 4000, "1": 16000} and L.nu == [impreuna]
    x = cere(3)
    assert x["3"] == 30000 and cere(4) == x                  # cel dovedit ia restul până la plafonul contului (5×)
    L, cere = feluri((400, 900.0), (0, 0.0), (400, -1.0), (0, 0.0))
    assert cere(0, usd_max=25000.0) == {"0": 25000} and cere(1, 2, 3) == {"0": 25000, "1": 10000, "2": 10000} and L.nu == [impreuna]      # ce ține cel dovedit nu ocupă locul lor
    # cât duce piața: partea mai subțire a registrului, la intrare ca și la ieșire, și 1% din volumul pe zi
    for sens, jos, sus in ((1, 50.0, 3.0), (-1, 50.0, 3.0), (1, 3.0, 50.0), (-1, 3.0, 50.0)):
        L, O, cere = lume(100, 1.0)
        pune(L.piete[A[0]], {9995 - i: jos for i in range(60)}, {10005 + i: sus for i in range(60)})
        x = cere(A[0], sens=sens)                            # până la jumătate din câștigul așteptat, adică 26 pb: 26 de trepte de un cent sub 99,95 sau peste 100,05
        assert egal(x[0], sum(3.0 * (99.95 - 0.01 * i if jos < sus else 100.05 + 0.01 * i) for i in range(26 if jos < sus else 27)), 1e-3) and L.ex.vii[1].h["taiat_de"] == "lichiditate", (sens, jos, x)
        L, O, cere = lume(100, 1.0)
        L.piete[A[0]].adv = 150000.0
        assert cere(A[0], sens=sens) == [1500]
    L, O, cere = lume(0, 0.0)
    pune(L.piete[A[0]], {9995: 50.0}, {10005: 0.05})
    assert cere(A[0]) == [] and L.nu == ["piața e prea subțire"]
    # orice jucător: ce s-a cerut în aceeași secundă ocupă loc sub plafonul contului (5×)
    L = Lume(4, jucatori=[Proba])
    L.ex.primeste([op(L, mu=600.0, sd=800.0, piata=q, usd_max=20000.0) for q in A], L.t)
    x = [t.h["usd"] for t in L.ex.vii.values()]
    assert len(x) == 3 and egal(sum(x), 50000.0, 1e-6), x


# ================= piețele adăugate pe viu =================
class LegaturaFalsa:
    """Ține minte la ce ne-am abonat, ca să se vadă că pornesc și se opresc toate cele trei fluxuri ale unei piețe."""
    sus = True

    def __init__(self):
        self.abonat = {}

    def trimite(self, d):
        for pf in d.get("product_ids") or ():
            (self.abonat.setdefault(pf, set()).add if d["event"] == "subscribe" else self.abonat.get(pf, set()).discard)(d["feed"])
        return True

    def opreste(self):
        pass


class BinanceFals:
    """Legătura cu Binance: ține minte ce s-a cerut, adresa și de câte ori a fost tăiată."""
    def __init__(self):
        self.url, self.sus, self.cereri, self.taieturi, self.ultima_eroare = "", True, [], [], ""

    def trimite(self, d):
        if self.sus:
            self.cereri.append(d)
        return self.sus

    def rupe(self, motiv):
        self.taieturi.append(motiv)

    def opreste(self):
        pass


def bursa_falsa(**volum):
    """(instrumentele, tickerele) publice pentru PF_<nume>USD, cu volumul pe zi dat."""
    I = [{"symbol": f"PF_{n}USD", "tickSize": 0.01, "contractValueTradePrecision": 2, "tradeable": True, **FISA} for n in volum]
    return I, [{"symbol": f"PF_{n}USD", "volumeQuote": v, "bid": 99.95, "ask": 100.05, "markPrice": 100.0, "fundingRate": 0.02} for n, v in volum.items()]


def lume_vie(d, clase=(), n=2, preturi=None, ora=T0, **k):
    """Procesul întreg, pe `n` piețe false de la pornire (cu `piete=None` și `get`: pe cele de la bursa falsă), cu o legătură falsă și cu mesaje adevărate pentru oricare piață."""
    C, g0 = CeasFals(ora), cititori.gaseste
    pi = {f"PF_{chr(65 + i)}USD": piata(f"PF_{chr(65 + i)}USD") for i in range(n)}
    cititori.gaseste = lambda eroare: list(clase)
    try:
        P = Proces(d / "curajos", piete=k.pop("piete", pi), ceas=C, lim=LIM, jucatori=("oracol",), **k)
    finally:
        cititori.gaseste = g0
    f, seq, cerute = P.flux, [0], []
    f.kr, f.rest, f.cere_lista = LegaturaFalsa(), True, lambda t: cerute.append(t)
    f.bi, f.url_b, f.cere_perechi, f._porneste_ajutor = BinanceFals(), "wss://binance.fals", lambda: None, lambda *a, **k: None      # nicio citire și nicio legătură adevărată
    f.t_ajutor = f.t_instr = ora
    f.mesaj(("K", None, "sus", ""), C.t)

    def vin(pf, pret=100.0, cant=50.0, rata=0.0, volum=1e6):
        seq[0] += 1000
        m = round(pret * 100)
        f.mesaj(("K", json.dumps({"feed": "book_snapshot", "product_id": pf, "timestamp": C.t, "seq": seq[0], "bids": [{"price": (m - 5 - i) / 100, "qty": cant} for i in range(30)],
                                  "asks": [{"price": (m + 5 + i) / 100, "qty": cant} for i in range(30)]})), C.t)
        f.mesaj(("K", json.dumps({"feed": "ticker", "product_id": pf, "markPrice": pret, "relative_funding_rate": rata, "volumeQuote": volum})), C.t)
        f.goleste_schimbarile(C.t)

    def bate(ms, pas=250):
        for _ in range(int(ms // pas)):
            C.t += pas
            f.bate(C.t)
    for pf in list(P.piete):
        p = P.piete[pf]
        p.sigma, p.baza, p.S_studiu, p.S = 10.0, 0.0, 20.0, 20.0
        vin(pf, (preturi or {}).get(pf, 100.0))
    return P, C, types.SimpleNamespace(vin=vin, bate=bate, cerute=cerute, lista=lambda **v: f.mesaj(("I", *bursa_falsa(**v)), C.t))


class CititorFals(cititori.Cititor):
    id, nume = "fals", "Cititorul fals"

    def __init__(self, *a):
        super().__init__(*a)
        self.de_dat, self.rez = [], []

    def la_secunda(self, t):
        o, self.de_dat = self.de_dat, []
        return o

    def rezultat(self, op, rez):
        self.rez.append((op.piata, rez["motiv"], rez["usd"]))


def test_piata_libera():
    """O piață se poate scoate numai când nimeni nu mai are nimic pe ea: poziție, ordin care stă, mesaj pe drum, tranzacție, țintă, braț de urmărit."""
    L = Lume(2, jucatori=[Proba])
    k, b, pf = L.casa, L.bursa, "PF_AUSD"
    assert k.libera(pf) and k.libera("PF_BUSD")
    b.asteapta(L.t, ("proba", pf, "B"), "proba", pf, B, 9900, 1.0)
    assert not k.libera(pf) and k.libera("PF_BUSD")          # numai pe drum
    L.pana(300)
    assert not b.pe_drum and not k.libera(pf)                # stă la bursă
    b.anuleaza(L.t, ("proba", pf, "B"), "proba", pf, B)
    L.pana(300)
    assert k.libera(pf)
    L.cont.umplere("proba", pf, 1, 100.0, 1.0, L.t, 0, 0.0)
    assert not k.libera(pf)
    L.cont.umplere("proba", pf, -1, 100.0, 1.0, L.t, 0, 0.0)
    assert k.libera(pf)
    L.ex.vii[1] = types.SimpleNamespace(op=types.SimpleNamespace(piata=pf))
    assert not k.libera(pf)
    L.ex.vii.clear()
    L.ex.primeste([Tinta("proba", pf, 500.0, L.t)], L.t)
    assert not k.libera(pf) and k.libera("PF_BUSD")
    P, C, V = lume_vie(dosar(), brate=False, prudent=False)
    V.lista(NOUA=3e5)
    assert P.libera("PF_NOUAUSD")
    P.deblocari = types.SimpleNamespace(poz={"x": {"q": {"PF_NOUAUSD": -1.0}}}, murdar=False, secunda=lambda t: None, se_vede=lambda: False, stare=dict)
    V.lista(NOUA=1.0)
    V.bate(120000, 1000)
    assert not P.libera("PF_NOUAUSD") and "PF_NOUAUSD" in P.piete
    P.deblocari.poz.clear()
    V.bate(61000, 1000)
    assert "PF_NOUAUSD" not in P.piete and not P.erori
    P.inchide()


def in_contul_mare(P, C, L, pf, usd=None, orizont_s=600):
    """Un fel de semnal care a trecut proba deschide LONG pe `pf`, la 100, cu ținta la 1% și stopul la 0,8%; întoarce (contul, tranzacția)."""
    O, k = P.casa.jucatori["oracol"], P.casa
    O.feluri["fals.x"] = {**oracol.FEL, "unde": "cont", "proba": [60.0, 40.0] * 15, "cont": []}
    L.vin(pf)
    L.bate(1000)
    O.cititori[0].de_dat = [O.cititori[0].semnal("x", pf, 1, C.t, 65.0, 100.0, 80.0, orizont_s, "probă", usd_max=usd)]
    L.bate(3000)
    x = next(iter(k.executant.vii.values()), None)
    assert x is not None and x.op.piata == pf and x.cant == k.cont.poz[("oracol", pf)].cant > 0, (P.piete[pf].motiv, k.executant.refuzate, list(P.erori))
    return k, x


def test_piata_suspendata():
    """Cât bursa ține piața suspendată, sau cât nu mai vine nimic de pe ea, contul nu vinde din registrul înghețat: stă la marcaj, nu trimite nimic, iar la redeschidere iese la prețul de atunci. Nici
    închiderea forțată nu ia banii din registrul acela. După o repornire stopul se păzește de la primul registru bun, fără să aștepte istoria pieței."""
    A, B_, N = "PF_AUSD", "PF_BUSD", "PF_NOUAUSD"

    def lume():
        P, C, L = lume_vie(dosar(), [CititorFals])
        P.piete[A].calculeaza = P.piete[B_].calculeaza = lambda: None      # piețele de la pornire își țin mărimile, ca și cum ar avea istorie
        L.lista(A=9e6, B=9e6, NOUA=9e6)
        L.bate(1000)

        def tick(pf, marcaj, **k):
            P.flux.mesaj(("K", json.dumps({"feed": "ticker", "product_id": pf, "markPrice": marcaj, "relative_funding_rate": 0.0, "volumeQuote": 9e6, **k})), C.t)
        return P, C, L, tick
    for pf, cum in ((A, {"suspended": True}), (N, {"suspended": True}), (N, {"post_only": True})):
        P, C, L, tick = lume()
        k, x = in_contul_mare(P, C, L, pf)
        b, p, cant = k.bursa, P.piete[pf], x.cant
        assert 9900 < cant * x.mediu < 10100 and x.loc in b.viu
        tick(pf, 100.0)
        tick(pf, 70.0, **cum)
        assert p.suspendata and p.marcaj == 100.0            # marcajul de 70 se crede abia de la al doilea ticker, suspendarea de la primul
        n = b.n["imediat"]
        for _ in range(240):                                 # 20 de minute: trece și de orizont, și de stop
            tick(pf, 70.0, **cum)
            L.vin(B_)
            L.bate(5000, 1000)
        assert x.cant == cant and b.n["imediat"] == n and p.motiv == "piața e suspendată" and p.carte.buna and p.mijloc == 100.0 and 6950 < k.cont.evalueaza() < 7030, (pf, k.cont.valoare)
        # un ordin care ajunge acum e refuzat, nici cel imediat nu ia nimic; ce stătea la bursă rămâne
        r = b.n["respinse"]
        b.asteapta(C.t, ("z", pf, B), "z", pf, B, 9000, 1.0)
        b.imediat(C.t, ("z", pf, "i"), "z", pf, S, 1.0)
        L.bate(500)
        assert b.n["respinse"] == r + 1 and ("z", pf, B) not in b.viu and b.n["nimic_de_luat"] == 1 and x.loc in b.viu and ("z", pf) not in k.cont.poz
        # se redeschide la 70: întâi vine tickerul, iar cât registrul e tot cel de dinainte nu se vinde
        tick(pf, 70.0, suspended=False)
        L.bate(5000)
        assert x.cant == cant and not p.suspendata and p.inghetata
        L.vin(pf, 70.0)
        L.bate(5000)
        P.reg.scrie()
        pret, motiv = P.reg.c.execute("SELECT u.pret, o.motiv FROM umpleri u, oportunitati o WHERE u.cont='curajos' AND o.cont='curajos' AND u.sens=-1").fetchall()[-1]
        assert not k.executant.vii and k.cont.poz[("oracol", pf)].cant == 0 and 69.5 < pret < 70 and motiv in ("stop", "orizont") and 6900 < k.cont.evalueaza() < 7000 and not P.erori, (pret, motiv, list(P.erori))
        P.inchide()
    # viață nouă cerută cât piața e suspendată: poziția se încheie la marcaj, nu la prețul de dinainte
    P, C, L, tick = lume()
    k, x = in_contul_mare(P, C, L, N)
    cant = x.cant
    for _ in range(3):
        tick(N, 70.0, suspended=True)
        L.bate(1000)
    v = k.cont.evalueaza()
    k.sfarsit(C.t, "cerut")
    P.reg.scrie()
    final, = P.reg.c.execute("SELECT final FROM vieti WHERE cont='curajos'").fetchone()
    assert egal(final, v - cant * 70 * (P.piete[N].S * 1e-4 + (1 - P.piete[N].S * 1e-4) * TAKER), 1e-3) and k.cont.viata == 2 and k.cont.valoare == 10000, (v, final)
    P.inchide()
    # numai piața asta tace, celelalte merg: după două minute registrul ei nu mai e de crezut
    P, C, L, tick = lume()
    P.flux.lim = {**P.flux.lim, "marcaj_vechi_ms": 120000}
    k, x = in_contul_mare(P, C, L, N)
    p = P.piete[N]
    for _ in range(140):
        L.vin(A)
        L.vin(B_)
        L.bate(5000, 1000)
    assert x.cant and p.tacuta and p.inghetata and p.motiv == "piața tace" and p.carte.buna and not P.piete[A].tacuta and P.piete[A].date_bune
    L.vin(N, 100.4)
    L.bate(3000)
    P.reg.scrie()
    assert not k.executant.vii and 100.2 < P.reg.c.execute("SELECT pret FROM umpleri WHERE cont='curajos' ORDER BY nr DESC").fetchone()[0] < 100.4      # iese la orizont, la prețul de acum
    # tickerul tace, dar registrul se mișcă: prețul e viu, deci se poate ieși
    k, x = in_contul_mare(P, C, L, N)
    c = p.carte
    for i in range(140):
        L.vin(A)
        P.flux.mesaj(("K", json.dumps({"feed": "book", "product_id": N, "side": "buy", "seq": c.seq + 1, "price": 99.5, "qty": 1.0 + i % 2, "timestamp": C.t})), C.t)
        L.bate(5000, 1000)
    assert p.motiv == "marcaj vechi" and not p.tacuta and not k.executant.vii and not P.erori
    P.inchide()
    # repornire: piața abia își adună istoria, dar registrul ei e bun, deci stopul și orizontul merg
    for pret, orizont_s, asteapta, motiv in ((99.0, 36000, 2000, "stop"), (99.9, 90, 30000, "orizont")):
        d, bursa = dosar(), lambda **v: lambda url, _t=0: dict(zip(("instruments", "tickers"), bursa_falsa(A=9e6, B=9e6, **v)))
        P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa())
        L.lista(A=9e6, B=9e6, NOUA=9e6)
        in_contul_mare(P, C, L, N, orizont_s=orizont_s)
        P.inchide()
        P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa(NOUA=9e6), ora=C.t + 60000)
        k = P.casa
        L.bate(1000)
        assert P.piete[N].sigma is None and len(k.executant.vii) == 1
        L.vin(N, pret)
        L.bate(asteapta)
        P.reg.scrie()
        assert not k.executant.vii and P.piete[N].motiv == "încălzire" and P.reg.c.execute("SELECT motiv FROM oportunitati WHERE cont='curajos'").fetchall() == [(motiv,)] and not P.erori
        P.inchide()


def test_oaspetele_la_repornire():
    """O poziție pe o piață adăugată din mers trece peste o repornire, și fără internet. Un contract scos de bursă, cât procesul stă sau cât merge, se încheie la ultimul preț știut, cu comision, cu rânduri
    în registru și cu un eveniment, o singură dată; unul numai suspendat rămâne. O listă ciuntită nu scoate nimic."""
    N, merge = "PF_NOUAUSD", [True]

    def bursa(vol, **k):
        def get(url, _t=0):
            if not merge[0]:
                raise OSError("fără internet")
            I, T = bursa_falsa(**vol)
            return {"instruments": [{**x, **k} if x["symbol"] == N else x for x in I], "tickers": T}
        return get

    def fisele(P):
        return {x["symbol"]: x for x in json.loads((P.dosar / "fise.json").read_text(encoding="utf-8"))["instruments"]}

    def incepe(orizont_s=36000):
        d = dosar()
        P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa(dict(A=9e6, B=9e6)))
        assert set(P.piete) == set(fisele(P)) == {"PF_AUSD", "PF_BUSD"}
        L.lista(A=9e6, B=9e6, NOUA=4e5)
        assert N in fisele(P)
        k, x = in_contul_mare(P, C, L, N, orizont_s=orizont_s)
        assert egal(x.cant * x.mediu, 4002, 0.01)             # 1% din volumul pe zi
        return d, P, C, L, k, x

    def randuri(P, *tabele):
        P.reg.scrie()
        return [P.reg.c.execute(f"SELECT COUNT(*) FROM {t} WHERE cont='curajos'").fetchone()[0] for t in tabele]
    TABELE = ("umpleri", "tranzactii", "pozitii_inchise", "oportunitati")
    # una cerută de un cititor ajunge și ea pe disc, chiar în secunda în care intră
    P, C, L = lume_vie(dosar(), [CititorFals], piete=None, get=bursa(dict(A=9e6, B=9e6, MICA=2e4)))
    P.casa.jucatori["oracol"].cititori[0].vreau("PF_MICAUSD", C.t, C.t + 60000)
    L.bate(1000)
    assert "PF_MICAUSD" in P.piete and "PF_MICAUSD" in fisele(P)
    P.inchide()
    # fără internet, chiar dacă bursa n-o mai arăta la ultima privire: fișa rămâne pe disc cât e poziția
    d, P, C, L, k, x = incepe()
    L.lista(A=9e6, B=9e6)
    L.bate(2000)
    assert N in fisele(P) and N in P.piete
    cant, v = x.cant, k.cont.evalueaza()
    P.inchide()
    merge[0] = False
    P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa({}), ora=C.t + 8 * 3600000)
    k = P.casa
    assert not P.cu_fise and k.cont.poz[("oracol", N)].cant == cant and egal(k.cont.evalueaza(), v) and len(k.executant.vii) == 1 and P.piete[N].marja(1.0) == (0.1, 0.05) and randuri(P, *TABELE) == [1, 1, 0, 0]
    assert fisele(P)[N]["marginSchedules"] == FISA["marginSchedules"]
    P.inchide()
    # numai suspendată: rămâne, și fără să se vândă ceva
    merge[0] = True
    P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa(dict(A=9e6, B=9e6, NOUA=4e5), tradeable=False), ora=C.t + 60000)
    assert P.casa.cont.poz[("oracol", N)].cant == cant and P.casa.executant.vii
    P.inchide()
    P = Proces(d / "curajos", ceas=CeasFals(C.t), lim=LIM, jucatori=(), get=bursa(dict(A=9e6, B=9e6, NOUA=4e5), tradeable=False))
    assert P.piete[N].suspendata and not P.piete["PF_AUSD"].suspendata
    P.reg.inchide()
    # bursa a scos contractul cât procesul era oprit
    P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa(dict(A=9e6, B=9e6)), ora=C.t + 60000)
    k, O = P.casa, P.casa.jucatori["oracol"]
    pret = 100 * (1 - 20e-4)
    assert N not in P.piete and k.cont.poz[("oracol", N)].cant == 0 and egal(k.cont.evalueaza(), v - cant * (100 - pret) - cant * pret * TAKER, 1e-9) and not k.cont.net_cant and not k.executant.vii and not k.bursa.viu and not k.bursa.pe_drum
    assert randuri(P, *TABELE) == [2, 2, 1, 1] and O.feluri["fals.x"]["n_cont"] == 1 and O.feluri["fals.x"]["net_cont"] < -25 and O.cititori[0].rez[-1][:2] == (N, "scoasa")
    q = P.reg.c.execute
    assert egal(q("SELECT comision FROM umpleri ORDER BY nr DESC").fetchone()[0], cant * pret * TAKER) and q("SELECT motiv FROM oportunitati").fetchone() == ("scoasa",)
    assert [t for t, in q("SELECT text FROM evenimente WHERE fel='piete' ORDER BY rowid")][-1] == f"curajos: bursa nu mai are {N}; ce țineam pe ea s-a încheiat, cu comision, la ultimul preț știut, 99.8"
    assert k.ultimele[-1]["ce"] == "închide" and egal(sum(r[0] for r in q("SELECT net FROM tranzactii WHERE ce='închide'")), k.cont.valoare - 10000, 1e-7)
    L.bate(2000)
    D = json.loads((P.dosar / "parcurs.json").read_text(encoding="utf-8"))
    y, = D["drumuri"]
    assert (y["piata"], y["stare"], y["iese"]["text"], y["iese"]["net_usd"]) == ("NOUA", "inchisa", "vândut", round(k.cont.valoare - 10000, 2)) and y["iese"]["durata_s"] > 8 * 3600 and D["azi"]["iesite"] == 1 and D["azi"]["facute"] == k.cont.nr_tranz == 2 and not P.erori
    P.inchide()
    P, C, L = lume_vie(d, [CititorFals], piete=None, get=bursa(dict(A=9e6, B=9e6)), ora=C.t + 60000)
    assert randuri(P, *TABELE) == [2, 2, 1, 1] and not P.erori      # o singură dată
    P.inchide()
    # cât procesul merge: lipsește din listă și tace de zece minute
    d, P, C, L, k, x = incepe()
    pl, cant = k.jucatori["plasa"], x.cant
    for q in P.case[:2]:
        q.cont.umplere("plasa", "PF_BUSD", 1, 100.0, 10.0, C.t, 0, MAKER)
        y = q.jucatori["plasa"].motor.ocupate["PF_BUSD"] = q.jucatori["plasa"].motor.P["PF_BUSD"]
        y.poz, y.t_poz = 10.0, C.t
    L.bate(700000, 1000)
    L.lista(NOUA=4e5, C=1.0, D=1.0)                          # listă ciuntită: niciuna din piețele de la pornire
    assert k.cont.poz[("plasa", "PF_BUSD")].cant == 10 and x.cant == cant
    L.vin("PF_AUSD")
    L.vin(N)
    L.lista(A=9e6)                                           # NOUA abia a dat un preț; B tace demult
    assert x.cant == cant and k.cont.poz[("plasa", "PF_BUSD")].cant == 0 == P.prudent.cont.poz[("plasa", "PF_BUSD")].cant and pl.motor.P["PF_BUSD"].poz == 0 and not pl.motor.ocupate and "PF_BUSD" in P.piete
    L.bate(610000, 1000)
    assert x.cant == cant and P.piete[N].suspendata          # suspendată de când lipsește, dar încă ținută
    L.lista(A=9e6)
    assert x.cant == 0 and not k.executant.vii and k.cont.poz[("oracol", N)].cant == 0 and randuri(P, *TABELE) == [4, 4, 2, 1] and not k.cont.net_cant
    L.bate(61000, 1000)
    assert N not in P.piete and N not in fisele(P) and not P.erori
    P.inchide()


def test_piete_vii():
    """O piață intră și iese fără repornire: din oră în oră după volum, sau la cererea unui cititor, între orele lui. Iese numai când nu mai e nimic pe ea. Plasa, brațele și creierele nu o văd."""
    d = dosar()
    P, C, L = lume_vie(d, [CititorFals])
    c, k, kr, V = P.casa.jucatori["oracol"].cititori[0], P.casa, P.flux.kr, P.lista_vie
    N, M = "PF_NOUAUSD", "PF_MICAUSD"

    def ev():
        P.reg.scrie()
        return [x[0] for x in P.reg.c.execute("SELECT text FROM evenimente WHERE fel='piete' ORDER BY rowid")]
    L.bate(2000)
    # lista de la bursă: intră numai cea cu volum; cititorul vede tot ce e la bursă
    L.lista(A=9e6, B=9e6, NOUA=4e5, MICA=2e4)
    assert set(P.piete) == {"PF_AUSD", "PF_BUSD", N} and kr.abonat[N] == {"ticker", "trade", "book"} and set(P.fixe) == {"PF_AUSD", "PF_BUSD"} and P.umbre_pf[N] == ()
    assert c.la_bursa is V.la_bursa and c.la_bursa[M] == {"volum_usd": 2e4, "finantare_ora": 0.0002, "spread_pb": 10.0, "categorie": ""}
    p = P.piete[N]
    assert not p.date_bune and p.oaspete and p.adv == 4e5 and p.binance is None and p.marja(1.0) == (0.1, 0.05) and egal(p.S, 10.0, 1e-6)
    L.bate(1000)
    L.vin(N)
    L.bate(1000)
    assert p.date_bune and p.sigma is None                   # nu are nevoie de istorie ca să meargă
    # un semnal joacă pe ea, la probă, cu regulile obișnuite; o tranzacție publică pe ea nu supără pe nimeni
    P.flux.mesaj(("K", json.dumps({"feed": "trade", "product_id": N, "side": "sell", "type": "fill", "seq": 1, "time": C.t, "qty": 1.0, "price": 98.0})), C.t)
    c.de_dat = [c.semnal("x", N, 1, C.t, 65.0, 100.0, 80.0, 600, "probă")]
    L.bate(2000)
    proba = P.casa.jucatori["oracol"].proba
    assert egal(proba.cont.poz[("oracol", N)].cant, 2.0, 0.01) and not P.erori
    # volumul scade: cât are poziție și ordin de ieșire pe ea, nu iese
    L.lista(A=9e6, B=9e6, NOUA=1e4, MICA=2e4)
    L.bate(180000)
    assert N in P.piete and not proba.libera(N) and k.libera(N)
    L.vin(N, 101.2)
    L.bate(2000)
    assert c.rez[-1][:2] == (N, "tinta")
    bani, valoare = proba.cont.poz[("oracol", N)].bani, proba.cont.evalueaza()
    L.bate(61000)
    assert N not in P.piete and kr.abonat[N] == set() and N not in P.umbre_pf and all(N not in q.bursa.asezate and N not in q.cont.ord for q in P.case) and not V.oaspeti
    P.flux.mesaj(("K", json.dumps({"feed": "book", "product_id": N, "side": "buy", "seq": 9, "price": 1.0, "qty": 1.0, "timestamp": C.t})), C.t)      # mesaje întârziate
    P.flux.mesaj(("K", json.dumps({"feed": "trade", "product_id": N, "side": "sell", "type": "fill", "seq": 2, "time": C.t, "qty": 1.0, "price": 98.0})), C.t)
    P.flux.mesaj(("R", (N, {}, None)), C.t)
    proba.cont.evalueaza()
    assert proba.cont.valoare == valoare and proba.cont.poz[("oracol", N)].bani == bani and bani > 0 and not P.erori
    P.scrie(C.t)
    s = json.loads((P.dosar / "stare.json").read_text(encoding="utf-8"))
    assert s["date"]["piete_urmarite"] == 2 and s["date"]["oaspeti"] == {"locuri": 40, "acum": []} and ev() == \
        [f"intră {N}, s-a încins; volum pe zi: 400.000 USD", f"iese {N}"]
    # la cerere: cu un minut înainte de ora cerută, oricât de mic e volumul; rămâne până la capătul cererii
    a, b = C.t + 600000, C.t + 1200000
    c.vreau(M, a, b)
    L.bate(a - 61000 - C.t, 1000)
    assert M not in P.piete
    L.bate(2000)
    pm = P.piete[M]
    assert V.oaspeti[M]["de_ce"] == "Cititorul fals" and ecran.ecranul(P, C.t)["date"]["oaspeti"]["acum"][0]["piata"] == M
    L.bate(b - 1000 - C.t, 1000)
    assert P.piete[M] is pm                                  # tot timpul aceeași, nu scoasă și adusă înapoi
    L.bate(62000, 1000)
    assert M not in P.piete and not c.cerute
    # un contract care abia se listează: se caută din minut în minut, apoi intră singur
    X = "PF_LISTATAUSD"
    c.vreau(X, C.t, C.t + 3600000)
    n = len(L.cerute)
    L.bate(5000)
    assert len(L.cerute) > n and X not in P.piete and "la bursă nu e" in ev()[-1]
    L.lista(A=9e6, B=9e6, NOUA=1e4, MICA=2e4, LISTATA=0.0)
    L.bate(1000)
    assert X in P.piete and sum("la bursă nu e" in x for x in ev()) == 1
    # legătura cade și revine: abonarea se face pentru toate piețele de acum; o piață poate intra și cât e ruptă
    f = P.flux
    f.mesaj(("K", None, "jos", "închis"), C.t)
    kr2 = LegaturaFalsa()
    L.lista(A=9e6, B=9e6, NOUA=5e5, MICA=2e4, LISTATA=0.0)
    assert N in P.piete and k.bursa.rupte.keys() == set(P.piete)
    f._aboneaza(kr2)
    assert kr2.abonat == {pf: {"ticker", "trade", "book"} for pf in P.piete}
    f.mesaj(("K", None, "sus", ""), C.t)
    for pf in list(P.piete):
        L.vin(pf)
    L.bate(12000)
    assert f.gol is None and not k.bursa.rupte and all(p.date_bune for p in P.piete.values()) and not P.erori
    # o piață iese în mijlocul lămuririi unei pauze: pauza se încheie oricum
    L.bate(59000 - C.t % 60000, 1000)
    f.mesaj(("K", None, "jos", "închis"), C.t)
    f.mesaj(("K", None, "sus", ""), C.t)
    L.vin(N)
    f.mesaj(("K", json.dumps({"feed": "trade_snapshot", "product_id": N, "trades": []})), C.t)
    assert f.gol["gata"] == {N}
    L.lista(A=9e6, B=9e6, NOUA=1.0, MICA=2e4, LISTATA=0.0)
    L.bate(2000)
    assert N not in P.piete and f.gol
    for pf in list(P.piete):
        L.vin(pf)
    L.bate(12000)
    assert f.gol is None and not P.erori
    # volumul la zi (din el iese cât se poate lua dintr-o piață); moneda din fișa noastră își are și perechea de pe Binance
    L.lista(A=9e6, B=9e6, NOUA=5e5, MICA=2e4, LISTATA=0.0, XMR=3e5)
    L.lista(A=9e6, B=9e6, NOUA=7e5, MICA=2e4, LISTATA=0.0, XMR=2e5)
    assert P.piete[N].adv == 7e5 and P.piete["PF_XMRUSD"].adv == 2e5 and P.piete["PF_XMRUSD"].binance == "XMRUSDT" and P.piete[N].binance is None
    # schimbarea pasului, minutul, ziua și ora nouă merg cu oaspeți cu tot
    P.pas_schimbat(P.piete[N], C.t)
    P.reper_schimbat(P.piete[N])
    P.minut(C.t + 60000)
    P._zi_noua(C.t + 60000, "2026-12-29")
    assert N not in P.trecut_brate and N not in P.alegere[0] and not P.erori
    P.inchide()


def test_piete_vii_locuri():
    """Sunt cel mult 40 de oaspeți: după volum intră cele mai mari; o cerere scoate pe cel mai mic necerut, dacă e liber; cu toate locurile ocupate de cereri nu mai intră nimeni."""
    P, C, L = lume_vie(dosar(), [CititorFals], brate=False, prudent=False)
    c, V = P.casa.jucatori["oracol"].cititori[0], P.lista_vie
    v = {f"V{i}": 2e5 + 1000 * i for i in range(50)}
    L.lista(**v, CERUTA=10.0, ALTA=5.0)
    assert len(V.oaspeti) == 40 and "PF_V49USD" in P.piete and "PF_V9USD" not in P.piete
    for pf in V.oaspeti:
        L.vin(pf)
    P.casa.cont.umplere("oracol", "PF_V10USD", 1, 100.0, 1.0, C.t, 0, 0.0)      # cel mai mic e ocupat: iese următorul
    c.vreau("PF_CERUTAUSD", C.t, C.t + 10**7)
    L.bate(1000)
    assert "PF_CERUTAUSD" in P.piete and "PF_V11USD" not in P.piete and "PF_V10USD" in P.piete and len(V.oaspeti) == 40
    for pf in list(V.oaspeti):
        c.vreau(pf, C.t, C.t + 10**7)
    c.vreau("PF_ALTAUSD", C.t, C.t + 10**7)
    L.bate(3000)
    assert "PF_ALTAUSD" not in P.piete and len(V.oaspeti) == 40 and not P.erori
    # repornire: poziția de pe un oaspete nu se pierde; piața ei e de acum una obișnuită
    d = P.dosar.parent
    P.casa.murdar = True
    P.inchide()
    I, T = bursa_falsa(**v, A=9e6, CERUTA=10.0)
    I[-1]["symbol"], T[-1]["symbol"] = "PF_CERUTAUSD", "PF_CERUTAUSD"
    T[[x["symbol"] for x in T].index("PF_V10USD")]["volumeQuote"] = 1.0
    P = Proces(d / "curajos", ceas=C, get=lambda url, _t=0: {"instruments": I} if url.endswith("instruments") else {"tickers": T}, jucatori=(), brate=False, prudent=False)
    assert "PF_V10USD" in P.fixe and egal(P.casa.cont.poz[("oracol", "PF_V10USD")].cant, 1.0) and "PF_CERUTAUSD" not in P.piete and P.lista_vie.la_bursa["PF_V49USD"]["volum_usd"] == 249000.0 and not P.erori
    P.inchide()


def test_perechi_vii():
    """O piață adăugată din mers își ia prețul și de pe Binance: perechea din fișa noastră sau găsită după nume, cu prețul drept dovadă; se cere pe legătura deschisă, trece pe ea după un minut bun și e în
    adresa următoarei legări. Fără confirmare de la Binance, legătura se reface, rar. La ieșire se renunță la ea."""
    pereche = lambda pf, m, **k: piete_vii.perechea(pf, m, {a: b for a, b in k.items()})
    assert pereche("PF_NOUAUSD", 100.0, NOUAUSDT=101.0) == ("NOUAUSDT", 1.0) and pereche("PF_NOUAUSD", 100.0, NOUAUSDT=104.0) is None and pereche("PF_NOUAUSD", 100.0, ALTAUSDT=100.0) is None
    assert pereche("PF_BABAUSD", 0.002, BABAUSDT=7.0, **{"1000BABAUSDT": 2.01}) == ("1000BABAUSDT", 1000.0) and pereche("PF_BABAUSD", 2e-6, **{"1MBABAUSDT": 1.99}) == ("1MBABAUSDT", 1e6)
    assert pereche("PF_XBTUSD", 9e4, BTCUSDT=9.01e4) == ("BTCUSDT", 1.0) and pereche("PF_ACMEXUSD", 50.0, ACMEUSDT=50.1) == ("ACMEUSDT", 1.0) and pereche("PF_AVAXUSD", 20.0, AVAUSDT=0.5, AVAXUSDT=20.1) == ("AVAXUSDT", 1.0)
    d = dosar()
    P, C, L = lume_vie(d, [CititorFals], brate=False, prudent=False)
    f, bi, N, PE = P.flux, P.flux.bi, "PF_NOUAUSD", "PF_PEPEUSD"
    reci, preturi = [], []
    f._porneste_ajutor, f.cere_perechi = lambda x=(), **k: reci.append(list(x)), lambda: preturi.append(C.t)
    b = lambda d: f.mesaj(("B", json.dumps(d)), C.t)
    f.mesaj(("B", None, "sus", ""), C.t)

    def binance(simbol, pret, n=1):
        for _ in range(n):
            b({"stream": simbol.lower() + "@aggTrade", "data": {"e": "aggTrade", "s": simbol, "p": str(pret), "q": "1", "T": C.t}})
        f.goleste_schimbarile(C.t)
    # din fișa noastră: PEPE stă pe Binance câte 1000 într-una
    L.lista(A=9e6, B=9e6, NOUA=4e5, PEPE=4e6)
    p, q = P.piete[PE], P.piete[N]
    assert p.oaspete and (p.binance, p.scara) == ("1000PEPEUSDT", 1000.0) and q.binance is None and bi.url == "wss://binance.fals?streams=1000pepeusdt@aggTrade"
    L.bate(3000)
    assert bi.cereri == [{"method": "SUBSCRIBE", "params": ["1000pepeusdt@aggTrade"], "id": 1}] and reci == [[PE]]
    b({"result": None, "id": 1})
    L.vin(PE, 0.5)
    m0 = C.t // 60000 - 240
    f.mesaj(("R", (PE, {m0 + i: 0.5 * (1 + 0.001 * (i % 2)) for i in range(240)}, {m0 + i: 500.0 * (1 + 0.001 * (i % 2)) for i in range(240)})), C.t)
    assert not p.cu_binance and p.ab_binance.sigma() and abs(p.baza_binance()) < 1e-6
    for _ in range(200):
        L.vin(PE, 0.5)
        binance("1000PEPEUSDT", 501.0, 3)
        L.bate(1000)
    assert p.cu_binance and egal(p.pb, 0.501) and egal(p.reper(), 0.501) and p.date_bune and len(bi.cereri) == 1 and not bi.taieturi and not P.erori
    # necunoscută: se caută din zece în zece minute după nume și preț, apoi e ținută minte
    assert len(preturi) == 1
    L.vin(N, 100.0)
    f.mesaj(("P", {"1000NOUAUSDT": 100500.0, "BTCUSDT": 9e4}), C.t)
    assert (q.binance, q.scara) == ("1000NOUAUSDT", 1000.0) and P.reg.ia("perechi") == {N: ["1000NOUAUSDT", 1000.0]} and bi.url.endswith("?streams=1000nouausdt@aggTrade/1000pepeusdt@aggTrade")
    L.bate(2000)
    assert bi.cereri[-1] == {"method": "SUBSCRIBE", "params": ["1000nouausdt@aggTrade"], "id": 2} and reci[-1] == [N]
    b({"result": None, "id": 2})
    binance("1000NOUAUSDT", 100400.0)
    assert egal(q.pb, 100.4)
    P.piete["PF_AUSD"].t_marcaj = C.t
    f.mesaj(("P", {"AUSDT": 100.1}), C.t)                    # una de la pornire: perechea e pentru pornirea următoare
    assert P.piete["PF_AUSD"].binance is None and P.reg.ia("perechi")["PF_AUSD"] == ["AUSDT", 1.0]
    L.bate(610000, 1000)
    assert len(preturi) == 2                                 # PF_BUSD tot nu are
    # legătura cade și revine: adresa le are pe toate, iar cele din mers se cer încă o dată
    f.mesaj(("B", None, "jos", "închis"), C.t)
    assert not p.cu_binance and p.pb is None
    f.mesaj(("B", None, "sus", ""), C.t)
    L.bate(1000)
    assert bi.cereri[-1]["params"] == ["1000nouausdt@aggTrade", "1000pepeusdt@aggTrade"] and bi.cereri[-1]["id"] == 3
    b({"result": None, "id": 3})
    # iese: se renunță la ea, iar mesajele întârziate nu supără pe nimeni; revine cu tot cu pereche, fără altă căutare
    L.lista(A=9e6, B=9e6, NOUA=1.0, PEPE=4e6)
    L.bate(61000, 1000)
    assert N not in P.piete and bi.cereri[-1] == {"method": "UNSUBSCRIBE", "params": ["1000nouausdt@aggTrade"], "id": 4} and bi.url.endswith("?streams=1000pepeusdt@aggTrade") and "1000NOUAUSDT" not in f.dupa_binance
    binance("1000NOUAUSDT", 1e5)
    b({"result": None, "id": 4})
    L.lista(A=9e6, B=9e6, NOUA=4e5, PEPE=4e6)
    L.bate(1000)
    assert P.piete[N].binance == "1000NOUAUSDT" and P.piete[N] is not q and bi.cereri[-1] == {"method": "SUBSCRIBE", "params": ["1000nouausdt@aggTrade"], "id": 5}
    # Binance nu confirmă: după zece secunde legătura se reface, o dată; mai departe nu se mai cere din mers, iar tăieturile sunt rare
    L.bate(9000, 1000)
    assert not bi.taieturi
    L.bate(3000, 1000)
    assert bi.taieturi == ["perechi noi"] and not f.b_pe_viu
    f.mesaj(("B", None, "jos", "perechi noi"), C.t)
    f.mesaj(("B", None, "sus", ""), C.t)
    n = len(bi.cereri)
    L.lista(A=9e6, B=9e6, NOUA=4e5, PEPE=4e6, XMR=4e6)
    L.bate(60000, 1000)
    assert len(bi.cereri) == n and len(bi.taieturi) == 1 and "xmrusdt@aggTrade" in bi.url
    L.bate(600000, 1000)
    assert len(bi.taieturi) == 2 and not f.b_noi and not P.erori
    P.inchide()
    # o eroare de la Binance se notează; dacă e la o abonare, tot refacerea legăturii rămâne
    for raspuns in ({"code": 2, "msg": "Invalid request"}, {"error": {"code": 2, "msg": "Invalid request"}, "id": 1}):
        P, C, L = lume_vie(dosar(), [CititorFals], brate=False, prudent=False)
        f = P.flux
        f.mesaj(("B", None, "sus", ""), C.t)
        L.lista(A=9e6, B=9e6, PEPE=4e6)
        L.bate(1000)
        f.mesaj(("B", json.dumps(raspuns)), C.t)
        assert not f.b_pe_viu and P.n_erori == 1 and "Invalid request" in P.erori[0]
        L.bate(1000)
        assert f.bi.taieturi == ["perechi noi"]
        P.inchide()
    # citirea de la Binance, prin firul ei
    P, C, L = lume_vie(dosar(), brate=False, prudent=False)
    f = P.flux
    f.get_test = lambda url: [{"symbol": "NOUAUSDT", "markPrice": "100.50000000", "indexPrice": "100.4"}, {"symbol": "BTCUSDT", "markPrice": "90000.1"}] if url == "https://fapi.binance.com/fapi/v1/premiumIndex" else 1 / 0
    FluxViu.cere_perechi(f)
    f._fir_perechi.join(5)
    while (it := f.coada.get(timeout=5))[0] != "P":
        pass
    assert it == ("P", {"NOUAUSDT": 100.5, "BTCUSDT": 90000.1})
    P.inchide()
    # la pornirea următoare perechile găsite sunt în fișa pieței
    U = univers(*bursa_falsa(NOUA=5e5, A=5e5, XMR=5e5), perechi={N: ["NOUAUSDT", 1.0], "PF_XMRUSD": ["ALTCEVA", 1.0]})
    assert U[N].binance == "NOUAUSDT" and U["PF_AUSD"].binance is None and U["PF_XMRUSD"].binance == "XMRUSDT"


def test_perechi_retea():
    """Aceeași cale prin legături adevărate, cu un server de pe acest calculator în locul Binance: abonarea din mers aduce prețuri; o legătură refăcută, căzută sau tăiată de noi, le cere pe toate prin adresă."""
    import websocket
    adrese, cereri, raspunde = [], [], [True]

    def la_mesaj(c, m):
        cereri.append(m)
        if raspunde[0]:
            Server.trimite(c, {"result": None, "id": m["id"]})
            for x in m["params"]:
                Server.trimite(c, {"stream": x, "data": {"e": "aggTrade", "s": x.split("@")[0].upper(), "p": "500", "q": "1", "T": int(time.time() * 1000)}})
    k = Server(la_mesaj)
    P, C, L = lume_vie(dosar(), brate=False, prudent=False)
    f = P.flux
    f.dupa_binance["BTCUSDT"] = P.piete["PF_AUSD"]
    f.bi = fluxuri.flux_binance(f.coada, ["BTCUSDT"], f.url_b, creeaza=lambda url: adrese.append(url) or websocket.create_connection(k.url, timeout=15, enable_multithread=True))
    f.bi.start()

    def pana_cand(gata, s=20, pas=100):
        sf = time.monotonic() + s
        while not gata():
            assert time.monotonic() < sf, (adrese, cereri, f.b_noi, list(P.erori))
            C.t += pas
            while not f.coada.empty():
                f.mesaj(f.coada.get(), C.t)
            f.goleste_schimbarile(C.t)
            f.bate(C.t)
            time.sleep(.01)
    pana_cand(lambda: f.b_sus)
    L.lista(A=9e6, B=9e6, PEPE=4e6)
    pana_cand(lambda: P.piete["PF_PEPEUSD"].pb)
    assert P.piete["PF_PEPEUSD"].pb == 0.5 and f.b_cerere is None and [x["params"] for x in cereri] == [["1000pepeusdt@aggTrade"]] and adrese == ["wss://binance.fals?streams=btcusdt@aggTrade"]
    k.leg[-1].shutdown(2)                                    # legătura cade
    pana_cand(lambda: len(adrese) == 2 and f.b_sus and P.piete["PF_PEPEUSD"].pb)
    assert adrese[1] == "wss://binance.fals?streams=1000pepeusdt@aggTrade/btcusdt@aggTrade"
    raspunde[0] = False
    L.lista(A=9e6, B=9e6, PEPE=4e6, XMR=4e6)
    pana_cand(lambda: len(adrese) == 3 and f.b_sus, pas=200)
    assert adrese[2] == "wss://binance.fals?streams=1000pepeusdt@aggTrade/btcusdt@aggTrade/xmrusdt@aggTrade" and not f.b_pe_viu and not f.b_noi and not P.erori
    f.bi.opreste()
    f.bi.join(10)
    k.inchide()
    P.inchide()


def test_cereri_stricate():
    """O cerere scrisă greșit de un cititor se notează și se uită; mii de piețe care nu există nu umplu registrul și nu costă nimic."""
    P, C, L = lume_vie(dosar(), [CititorFals], brate=False, prudent=False)
    c = P.casa.jucatori["oracol"].cititori[0]
    for i, v in enumerate(("mereu", None, (1, 2, 3), ("azi", "mâine"), 7)):
        c.cerute[f"PF_STRICATA{i}USD"] = v
    c.cerute["PF_MICAUSD"] = (C.t, C.t + 3600000)
    L.lista(A=9e6, B=9e6, MICA=2e4)
    L.bate(2000)
    assert "PF_MICAUSD" in P.piete and list(c.cerute) == ["PF_MICAUSD"] and P.n_erori == 5 and all("cerere nepotrivită" in e for e in P.erori)
    c.cerute.update({f"PF_X{i}USD": (C.t, C.t + 10**9) for i in range(3000)})
    n = len(L.cerute)
    L.bate(60000, 1000)
    P.reg.scrie()
    assert len(L.cerute) == n + 60 and P.reg.c.execute("SELECT COUNT(*) FROM evenimente WHERE fel='piete'").fetchone()[0] <= 45 and P.n_erori == 5
    P.inchide()


def test_piete_vii_la_intamplare(samanta=7, pasi=700):
    """Șase ore de întâmplări amestecate (piețe care intră și ies, semnale, căderi de preț, legături rupte, reporniri): nicio eroare, banii ies la cent, nicio piață cu poziție sau ordin nu dispare."""
    rg, d = random.Random(samanta), dosar()
    nume = [f"N{i}" for i in range(12)]
    P, C, L = lume_vie(d, [CititorFals], brate=False)
    PROBE = {"intrate": 0, "iesite": 0, "tranzactii": 0}
    pret = dict.fromkeys(["A", "B", *nume], 100.0)
    sus = True

    def verifica():
        for k in P.case:
            c = k.cont
            c.evalueaza()
            assert egal(c.valoare - c.intrat, sum(c.net_total(j) for j in {q[0] for q in c.poz} | set(c.vechi)), 1e-9)
            assert {pf for (_j, pf), x in c.poz.items() if x.cant} | {o.pf for o in k.bursa.viu.values()} | {m.pf for q in k.bursa.pe_drum.values() for m in q} <= set(P.piete)
            assert set(k.bursa.asezate) == set(P.piete) and set(k.bursa.rupte) <= set(P.piete)
        assert set(P.umbre_pf) == set(P.piete) and set(P.lista_vie.oaspeti) == set(P.piete) - set(P.fixe) and {pf for pf, x in P.flux.kr.abonat.items() if x} >= set(P.lista_vie.oaspeti)
        assert not P.erori, list(P.erori)
    for pas in range(pasi):
        c = P.casa.jucatori["oracol"].cititori[0]
        z = rg.random()
        inainte = set(P.piete)
        if z < 0.10:
            L.lista(A=9e6, B=9e6, **{n: rg.choice((1e3, 2e4, 6e4, 2e5, 9e5)) for n in nume})
        elif z < 0.16:
            c.vreau(f"PF_{rg.choice(nume)}USD", C.t + rg.randrange(0, 600000), C.t + rg.randrange(60000, 1800000))
        elif z < 0.50 and sus:
            pf = rg.choice(list(P.piete))
            c.de_dat = [c.semnal(rg.choice("xy"), pf, rg.choice((1, -1)), C.t, 65.0, rg.uniform(30, 200), rg.uniform(30, 200), rg.uniform(20, 900), "probă", **({"n_dovezi": 200, "t_sursa": 4.0} if rg.random() < .5 else {}))]
        elif z < 0.53:
            P.flux.mesaj(("K", None, "jos" if sus else "sus", "închis"), C.t)
            sus = not sus
        elif z < 0.535:
            PROBE["tranzactii"] += P.casa.jucatori["oracol"].proba.cont.nr
            for k in P.case:
                k.murdar = True
            pi, vechi = {pf: P.piete[pf] for pf in P.piete}, {k.id: round(k.cont.evalueaza(), 6) for k in P.case}
            t = C.t
            P.inchide()
            P, C2, L2 = lume_vie(d, [CititorFals], brate=False, preturi={pf: p.marcaj for pf, p in pi.items() if p.marcaj}, piete={pf: piata(pf, p.marcaj or 100.0) for pf, p in pi.items() if pf in ("PF_AUSD", "PF_BUSD") or any(x.cant for k in P.case for (_j, q), x in k.cont.poz.items() if q == pf)})
            C2.t, C, L, sus = t, C2, L2, True
            assert {k.id: round(k.cont.evalueaza(), 6) for k in P.case} == vechi
            P.casa.jucatori["oracol"].feluri["fals.x"] = {**oracol.FEL, "unde": "cont", "proba": [50.0, 60.0] * 15, "cont": []}
        if sus:
            for pf in rg.sample(list(P.piete), min(5, len(P.piete))) + [q for q in P.piete if not P.piete[q].carte.ok]:
                n = pf[3:-3]
                pret[n] = max(pret[n] * (1 + rg.gauss(0, 0.004)), 5.0)
                L.vin(pf, pret[n], rg.choice((0.5, 5.0, 50.0)), rg.uniform(-1e-4, 1e-4))
        L.bate(rg.choice((1000, 5000, 15000, 30000)), 500)
        acum = set(P.piete)
        PROBE["intrate"] += len(acum - inainte)
        PROBE["iesite"] += len(inainte - acum)
        if pas % 5 == 0:
            verifica()
    verifica()
    PROBE["tranzactii"] += P.casa.jucatori["oracol"].proba.cont.nr
    assert PROBE["intrate"] > 40 and PROBE["iesite"] > 30 and PROBE["tranzactii"] > 100, (PROBE, P.casa.cont.nr)
    P.inchide()
    return f"{PROBE['intrate']} intrări, {PROBE['iesite']} ieșiri, {PROBE['tranzactii'] + P.casa.cont.nr} umpleri"


# ================= contractele abia listate =================
def test_contracte_noi():
    """Contractele abia listate: stins, numai li se ține minte ora. Aprins: intră în flux fără prag de volum, patru ore li se măsoară spreadul, apoi stau ordine la k0 până la șapte zile, sub plafonul lor;
    30 de zile rămân în flux; trec peste repornire."""
    H, N = 3600000, "PF_NOUTAUSD"
    lista = lambda **v: bursa_falsa(A=9e6, B=9e6, **v)
    assert noi.regula()["stare"] == "stins" and noi.regula()["minute_spread"] == 240

    def cu(stare, d):
        """Procesul pe două piețe vechi, cu noi.json așa cum l-ar scrie verdictul."""
        v, r = proces.regula_noi, {**noi.regula(), "stare": stare, "k0": 2.0, "usd_pe_ordin": 500, "usd_pe_piata": 1500, "usd_pe_parte": 1200}
        proces.regula_noi = lambda: r
        try:
            P, C, L = lume_vie(d, brate=False, prudent=False)
        finally:
            proces.regula_noi = v
        L.simboluri = []
        P.flux.cere_simboluri = lambda: L.simboluri.append(C.t)
        L.da = lambda **v: P.flux.mesaj(("I", *lista(**v)), C.t)
        return P, C, L

    def ore(P, C, L, n, volum=1e6):
        """n ore, cu registru și ticker pe minut la toate piețele; contractul nou se mișcă puțin, deci are abatere pe minut."""
        for i in range(round(n * 60)):
            for q in ("PF_AUSD", "PF_BUSD"):
                L.vin(q)
            L.vin(N, 100.0 * (1 + 1e-3 * (i % 2)), volum=volum)
            L.bate(60000, 20000)
        for _ in range(3):                                   # apoi stă pe loc: motorul își pune la loc ordinul retras după mișcare
            L.vin(N, 100.0 * (1 + 1e-3 * (i % 2)), volum=volum)
            L.bate(5000)
    # stins: se ține minte ora, dar nu intră nicăieri
    P, C, L = cu("stins", dosar())
    L.da()
    L.bate(120000, 1000)
    L.da(NOUTA=10.0)
    L.bate(120000, 1000)
    V = P.lista_vie
    assert N not in P.piete and not L.simboluri and P.noi is None and "noi" not in P.casa.jucatori and T0 <= V.listate[N] <= C.t and set(V.noi(C.t)) == {N} and P.reg.ia("contracte")[N] == V.listate[N] and V.listate["PF_AUSD"] == 0
    P.inchide()
    # data scrisă de bursă: la prima privire din viața contului și după o repornire; un contract vechi care numai lipsise din listă nu e nou; o pornire fără internet nu îi face pe toți noi
    zi, iso = 86400000, lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t // 1000))

    def fise(**de_la):
        I, T = lista(**dict.fromkeys(de_la, 10.0))
        for x in I[2:]:
            x["openingDate"] = iso(de_la[x["symbol"][3:-3]])
        return I, T
    raspuns, merge, d = [fise(VECHE=T0 - 90 * zi, RECENTA=T0 - 3 * zi)], [True], dosar()

    def get(url, _t=0):
        if not merge[0]:
            raise OSError("fără internet")
        return dict(zip(("instruments", "tickers"), raspuns[0]))
    pornit = lambda t: Proces(d / "curajos", ceas=CeasFals(t), get=get, jucatori=(), brate=False, prudent=False)
    merge[0] = False
    P = pornit(T0)
    assert not P.lista_vie.listate                           # nimic văzut încă
    P.inchide()
    merge[0] = True
    P = pornit(T0)
    V = P.lista_vie
    assert V.listate["PF_VECHEUSD"] == T0 - 90 * zi and set(V.noi(T0)) == {"PF_RECENTAUSD"} and set(V.noi(T0, zile=2)) == set()
    t = T0 + 3600000
    P.flux.mesaj(("I", *fise(VECHE=T0 - 90 * zi, RECENTA=T0 - 3 * zi, LIPSISE=T0 - 60 * zi, ACUM=T0 + 1800000, ZIUA=T0 - 10 * 3600000)), t)
    assert set(V.noi(t)) == {"PF_RECENTAUSD", "PF_ACUMUSD", "PF_ZIUAUSD"} and V.listate["PF_ACUMUSD"] == T0 + 1800000 and V.listate["PF_ZIUAUSD"] == T0 and V.listate["PF_LIPSISEUSD"] == T0 - 60 * zi
    P.inchide()
    raspuns[0] = fise(VECHE=T0 - 90 * zi, CAT_AM_LIPSIT=T0 + 5 * zi)
    P = pornit(T0 + 6 * zi)                                  # aplicația a stat cinci zile
    assert set(P.lista_vie.noi(T0 + 6 * zi)) == {"PF_CAT_AM_LIPSITUSD"} and P.lista_vie.listate["PF_CAT_AM_LIPSITUSD"] == T0 + 5 * zi and not P.erori
    P.inchide()
    # umbra: contract nou, volum aproape zero
    d = dosar()
    P, C, L = cu("umbra", d)
    k, V = P.noi, P.lista_vie
    j = k.jucatori["noi"]
    M = j.motor
    L.da()
    L.bate(120000, 1000)
    assert len(L.simboluri) >= 2 and not M.P and P.case[-1] is k
    n = len(L.cerute)
    P.flux.mesaj(("N", ["PF_AUSD", "PF_BUSD", "FI_XBTUSD_270326"]), C.t)      # nimic nou
    assert len(L.cerute) == n
    P.flux.mesaj(("N", ["PF_AUSD", "PF_BUSD", N]), C.t)      # simbol necunoscut: se cere lista întreagă, dar nu din nou în următoarele cinci minute
    P.flux.t_lista = C.t
    P.flux.mesaj(("N", [N]), C.t + 60000)
    assert len(L.cerute) == n + 1
    L.da(NOUTA=3000.0)
    t0 = V.listate[N]
    L.bate(2000)
    assert N in P.piete and P.piete[N].oaspete and V.oaspeti[N]["de_ce"] == "contract nou" and 0 <= C.t - t0 < 130000
    ore(P, C, L, 3.9)
    assert N in M.P and N in M.inchise and not k.bursa.viu and len(P.piete[N].spread) < 240 and "pe 1 se măsoară întâi spreadul" in j.ecran()["text"]
    ore(P, C, L, 0.3)
    p = P.piete[N]
    o = {x.parte: x for x in k.bursa.viu.values()}
    assert set(o) == {B, S} and N not in M.inchise and egal(p.S, 10.0, 0.02) and p.sigma > 1
    # lățimea k0: jumătate de spread plus două abateri sub prețul corect; suma: 500 USD; plafonul pe parte e al lor
    F, w = p.corect, p.S / 2 + 2 * p.sigma
    assert abs(o[B].P * p.pas / (F * (1 - w * 1e-4)) - 1) < 25e-4 and egal(o[B].rest * F, 500.0, 0.02) and j.plafon_parte == 1200 and M.cota[N] == 0.05 * 1e6
    assert not P.casa.bursa.viu and not P.casa.cont.poz       # contul mare nu are nimic pe ea
    # un val o umple; banii sunt ai contului lor
    P.flux.mesaj(("K", json.dumps({"feed": "trade", "product_id": N, "side": "sell", "type": "fill", "seq": 1, "time": C.t, "qty": 1000.0, "price": 90.0})), C.t)
    x = k.cont.poz[("noi", N)]
    assert egal(x.cant * x.mediu, 500.0, 0.03) and M.P[N].poz == x.cant and not P.casa.cont.poz
    P.scrie(C.t)
    u = [y for y in json.loads((P.dosar / "stare.json").read_text(encoding="utf-8"))["umbre"] if y["id"] == "noi"][0]
    assert u["nume"] == "Contractele noi" and u["umpleri"] == 1 and u["text"].startswith("Contracte listate de curând: unul urmărit; stau ordine pe 1")
    # repornire: ora listării, poziția și măsurătoarea spreadului rămân; piața e de acum una obișnuită (pe ea încep să măsoare și brațele)
    P._fisier("spreaduri.json", {"t": C.t, "piete": {pf: list(q.spread) for pf, q in P.piete.items()}})
    L.da(NOUTA=3000.0, ALTA=5.0)
    k.murdar = True
    P.inchide()
    I, T = lista(NOUTA=3000.0, ALTA=5.0)
    v, r2 = proces.regula_noi, P.noi_regula
    din_nou = lambda: Proces(d / "curajos", ceas=CeasFals(C.t + 60000), get=lambda url, _t=0: {"instruments": I} if url.endswith("instruments") else {"tickers": T}, jucatori=(), brate=False, prudent=False)
    P = din_nou()                                            # stins între timp: cel fără poziție nu mai are ce căuta în flux
    assert "PF_ALTAUSD" not in P.piete and N in P.piete and P.noi is None and not P.erori
    P.inchide()
    proces.regula_noi = lambda: r2
    try:
        P = din_nou()
    finally:
        proces.regula_noi = v
    j2 = P.noi.jucatori["noi"]
    assert "PF_ALTAUSD" in P.fixe and N in P.fixe and not P.piete[N].oaspete and P.lista_vie.listate[N] == t0 and egal(j2.motor.P[N].poz, x.cant) and len(P.piete[N].spread) >= 240 and egal(P.noi.cont.poz[("noi", N)].cant, x.cant) and not P.erori
    P.inchide()
    # cota de 5% din media zilelor încheiate de la listare; după șapte zile numai închide; după treizeci iese din flux, dacă volumul e mic
    P, C, L = cu("umbra", dosar())
    k, V = P.noi, P.lista_vie
    j = k.jucatori["noi"]
    M = j.motor
    L.da()
    L.bate(61000, 1000)
    L.da(NOUTA=3000.0)
    ore(P, C, L, 4.2, volum=40000.0)
    assert len(k.bursa.viu) == 2 and M.cota[N] == 2000.0 and j.volume[N] == []
    V.listate[N] = C.t - 24 * H
    ore(P, C, L, 0.05, volum=80000.0)
    V.listate[N] = C.t - 2 * 24 * H
    ore(P, C, L, 0.05, volum=20000.0)
    assert j.volume[N] == [80000, 20000] and M.cota[N] == 2500.0
    V.listate[N] = C.t - 7 * 24 * H + 30000
    ore(P, C, L, 0.1)
    assert N in M.inchise and not k.bursa.viu and N in P.piete
    V.listate[N] = C.t - 30 * 24 * H
    L.da(NOUTA=3000.0)
    L.bate(130000, 1000)
    assert N not in P.piete
    L.bate(61000, 1000)
    assert N not in M.P and not P.erori, list(P.erori)
    P.inchide()
    # în contul curajos: jucător lângă plasa mare, cu locul lui la împărțire; o piață oprită din comenzi nu mai are ordine
    P, C, L = cu("cont", dosar())
    L.da()
    L.bate(61000, 1000)
    L.da(NOUTA=3000.0)
    ore(P, C, L, 4.2)
    assert P.noi is None and {x.jucator for x in P.casa.bursa.viu.values()} == {"noi"} and 0 < P.casa.loc["noi"] <= 1200 and len(P.casa.bursa.viu) == 2 and P.casa.jucatori["plasa"].motor.P.keys() == {"PF_AUSD", "PF_BUSD"}
    P.casa.piete_oprite = frozenset({N})
    ore(P, C, L, 0.05)
    assert not P.casa.bursa.viu and not P.erori
    P.inchide()


# ================= gemenii =================
def test_gemenii():
    """Brațul GLDX–XAU: regula din studiu, literă cu literă; hotărăște la 5 minute, execută din registrul viu în secunda următoare; bani la cent; stop, −300 pb adunat, spread, termen, repornire."""
    assert hashlib.sha256((RAD / "pariuai/curajos/gemeni_semnal.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == "958406d3f9576d259d6854dd72f8c82268598d2d29b82fd624b4d8d4d7a81cb9"
    reg = Registru(dosar())
    a, b = piata("PF_GLDXUSD", 400.0, 5.0), piata("PF_XAUUSD", 4000.0, 1.0)
    P5, t = 300000, [T0 - T0 % 300000 + 1000]
    G = gemeni.Gemenii({p.simbol: p for p in (a, b)}, reg)
    rg = random.Random(1)

    def pret(p, x, cant=5.0, larg=5):
        p.marcaj, m = x, round(x * 100)
        pune(p, {m - larg - i: cant for i in range(30)}, {m + larg + i: cant for i in range(30)})

    def probe(n, abatere=0.0, ora=None):
        """n probe la 5 minute; aurul stă, GLDX e cu `abatere` pb peste, plus un zgomot de ±2 pb. Două secunde după fiecare probă."""
        for _ in range(n):
            t[0] += P5
            pret(a, 400.0 * math.exp(1e-4 * (abatere + rg.uniform(-2, 2))))
            for d in (0, 1000, 2000):
                G.secunda(t[0] + d)
    G.secunda(t[0])
    probe(287)
    assert len(G.probe) == 287 and G.poz is None and "strânge prețuri: 287 din 288" in G.ecran(t[0])["text"] and G.ecran(t[0])["zile"] == 1.0
    probe(300)
    assert len(G.probe) == 587 and G.n == 0 and G.poz is None and "așteaptă să se depărteze" in G.ecran(t[0])["text"]
    probe(20)
    assert len(G.probe) == 589                               # 49 de ore
    # GLDX sare cu 80 pb peste: vinde GLDX, cumpără XAU; prețurile sunt cele din registru, nu mijlocul
    probe(1, 80.0)
    z = G.poz
    qa = int(2500 / a.mijloc * 100 + 1e-6) / 100             # 6,2 bucăți: cinci la cel mai bun preț, restul la nivelul următor
    assert z["p"] == -1 and egal(z["q"][0], -qa) and egal(z["q"][1], 0.62) and z["t"] - z["t_semnal"] == 1000 and egal(z["pret"][0], (5 * a.bid + (qa - 5) * (a.bid - 0.01)) / qa) and egal(z["pret"][1], 4000.05) and G.umpleri == 2
    com = (abs(z["q"][0]) * z["pret"][0] + z["q"][1] * z["pret"][1]) * TAKER
    assert egal(z["com"], com) and "ține SHORT GLDX și LONG XAU, câte 2.500 USD" in G.ecran(t[0])["text"] and egal(G.net(), z["q"][0] * (a.marcaj - z["pret"][0]) + z["q"][1] * (4000.0 - z["pret"][1]) - com, 1e-6)
    a.finantare_ora = 1e-4                                   # SHORT primește finanțarea: 1 pb pe oră din piciorul lui
    probe(12, 80.0)
    assert egal(G.poz["fin"], 2500 * 1e-4 * 1.0, 0.03) and G.poz is not None
    # repornire cu poziția deschisă
    reg.pune("gemenii", json.loads(json.dumps(G.stare())))
    G2 = gemeni.Gemenii({p.simbol: p for p in (a, b)}, reg)
    assert G2.stare() == json.loads(json.dumps(G.stare()))
    G = G2
    G.secunda(t[0] + 3000)
    a.finantare_ora = 0.0
    G.rate = [[], []]
    # se apropie, dar spreadul e peste 100 pb: semnalul de ieșire așteaptă registrul bun
    probe(1, -1.0)
    assert G.poz is None and G.n == 1 and G.castigate == 1 and G.cerere is None
    reg.scrie()
    r = reg.c.execute("SELECT * FROM gemeni").fetchone()
    net = z["q"][0] * (r[10] - r[8]) + z["q"][1] * (r[11] - r[9]) - r[12] + r[13]
    assert r[0] == 1 and r[4] == -1 and r[16] == "tinta" and egal(r[14], net, 1e-6) and egal(r[15], 4 * net, 1e-6) and egal(G.bani, 1000 + net, 1e-9) and egal(G.adunat_pb, 4 * net, 1e-6) and net > 10
    # spread peste 100 pb la execuție: semnalul așteaptă, iar după o oră intrarea se lasă
    probe(1)
    t[0] += P5
    pret(a, 400.0 * math.exp(-60e-4))
    G.secunda(t[0])
    assert G.cerere["ce"] == "intră" and G.cerere["p"] == 1
    pret(a, a.marcaj, larg=250)
    n = len(G.probe)
    for i in range(1, 3600, 7):
        G.secunda(t[0] + i * 1000)
    assert G.poz is None and G.cerere and len(G.probe) == n  # nici probe nu se iau cu spreadul acela
    G.secunda(t[0] + 3602000)
    assert G.cerere is None
    # registrul nu duce suma: nu se execută până nu o duce
    t[0] += 14 * P5
    pret(a, 400.0 * math.exp(-60e-4), cant=0.01)
    G.secunda(t[0])
    G.secunda(t[0] + 1000)
    assert G.cerere and G.poz is None
    pret(a, a.marcaj)
    G.secunda(t[0] + 2000)
    assert G.poz["p"] == 1 and G.poz["q"][0] > 0
    # stop: peste 150 pb (sau de trei ori câștigul așteptat) împotrivă; apoi 48 de ore de pauză
    st = G.poz["stop_pb"]
    assert st >= 150
    probe(1, -62.0 - st - 5)
    assert G.poz is None and G.n == 2 and G.pauza > t[0] + 47 * 3600000 and "stă 48 de ore" in G.ecran(t[0])["text"] and G.adunat_pb < -100
    probe(10, 90.0)
    assert G.n == 2 and G.poz is None and G.cerere is None
    # la −300 pb adunat se oprește de tot
    G.pauza, G.adunat_pb = 0, -200.0
    probe(560)
    probe(1, 60.0)
    assert G.poz and G.poz["p"] == -1
    probe(1, 60.0 + G.poz["stop_pb"] + 5)
    assert re.match(r"s-a oprit singur la −[34]\d\d pb", G.oprit or "") and "se oprește la −300 pb" in G.ecran(t[0])["text"]
    G.pauza = 0
    probe(560)
    probe(1, 60.0)
    assert G.poz is None and G.cerere is None
    # după 31.03.2027 nu mai intră
    G.oprit, t[0] = None, gemeni.ULTIMA_ZI - 100 * P5 - P5 // 2
    G.probe = [[(t[0] - i * P5) // 1000, math.log(0.1) + 1e-4 * rg.uniform(-2, 2)] for i in range(560, 0, -1)]
    t[0] = gemeni.ULTIMA_ZI
    probe(1, 60.0)
    assert G.poz is None and G.cerere is None and "s-a încheiat pe 31 martie 2027" in G.ecran(t[0])["text"]
    assert gemeni.Gemenii({}, reg).ecran(t[0])["id"] == "gemenii"
    P, C = proces_mic(dosar(), 1)
    P.gemenii.secunda(C.t)
    assert ecran.ecranul(P, C.t)["umbre"][-1]["nume"] == "Gemenii" and not P.erori
    P.inchide()


# ================= drumul creierului =================
def test_parcurs():
    """`parcurs.json`: de la informație la învățătură. Pe fluxul adevărat, în forma din contract; la „nu” scrie motivul; trece peste repornire și peste miezul nopții României; o greșeală nu atinge contul."""
    CHEI = {"id": int, "piata": str, "jucator": str, "t": int, "afla": dict, "intelege": dict, "hotaraste": dict, "stare": str}
    citeste = lambda P: json.loads((P.dosar / "parcurs.json").read_text(encoding="utf-8"))

    def verifica(D):
        assert set(D) == {"versiune", "scris_la", "zi", "azi", "surse", "acum", "drumuri"} and set(D["azi"]) == {"aflate", "intelese", "hotarate", "facute", "iesite", "iesite_plus", "invatate"} and len(D["drumuri"]) <= 60
        assert set(D["acum"]) <= {"afla", "intelege", "hotaraste", "face", "iese", "invata"} and all(isinstance(x, str) and x and "PF_" not in x for x in D["acum"].values())
        assert [x["t"] for x in D["drumuri"]] == sorted((x["t"] for x in D["drumuri"]), reverse=True) and len({x["id"] for x in D["drumuri"]}) == len(D["drumuri"]) and sum(x["stare"] == "refuzata" for x in D["drumuri"]) <= 15
        for x in D["drumuri"]:
            assert all(isinstance(x[k], v) for k, v in CHEI.items()) and not [k for k in x if k[0] == "_" or k == "pf"] and x["stare"] in ("deschisa", "inchisa", "refuzata")
            assert x["afla"]["text"] and x["afla"]["sursa"] in ("kraken", "cont_ai", "proba") and x["intelege"]["sens"] in ("LONG", "SHORT") and all("PF_" not in str(v) for v in x.values())
            assert (bool(x["hotaraste"]["nu"]), "face" in x) == (x["stare"] == "refuzata", x["stare"] != "refuzata") and ("iese" in x) == (x["stare"] == "inchisa")
        return D
    F = Flux()
    C, d = CeasFals(F.t0), dosar()
    P = Proces(d / "curajos", piete=piete(F), ceas=C, lim=LIM, jucatori=(), brate=False, prudent=False)
    ales = dict.fromkeys(P.piete, 0.3)
    P._cine_conduce = lambda t: P.casa.jucatori["plasa"].condu(ales, ales, {B: list(ales), S: list(ales)})
    reia(P, F, C)
    P.scrie(C.t)
    D, c = verifica(citeste(P)), P.casa.cont
    a, inch, nu = D["azi"], [x for x in D["drumuri"] if x["stare"] == "inchisa"], [x for x in D["drumuri"] if x["stare"] == "refuzata"]
    n = P.flux.n
    assert not P.erori and a["aflate"] == n["registru"] + n["tranzactii"] + n["ticker"] + n["binance"] and a["facute"] == c.nr_tranz > 5 and a["iesite"] == c.inchideri and a["iesite_plus"] == c.castigatoare and a["intelese"] > 100
    assert a["hotarate"] >= P.casa.bursa.n["asteapta"] and len(inch) == c.inchideri >= 2 and nu and egal(sum(x["iese"]["net_usd"] for x in inch), P.reg.c.execute("SELECT SUM(net) FROM pozitii_inchise").fetchone()[0], 0.02)
    x = inch[0]
    assert re.fullmatch(r"(o vânzare|o cumpărare) grăbită a împins prețul cu 0,\d+% (sub|peste) cel corect", x["afla"]["text"]) and x["creier"] == "Bătrânul" and x["intelege"]["tine_s"] == 14400 and "din cont); tot contul e la levier" in x["hotaraste"]["text"]
    assert re.fullmatch(r"(cumpărat|vândut) [\d.,]+ (FET|MON) la 0,\d+", x["face"]["text"]) and re.fullmatch(r"(vândut|cumpărat înapoi) la 0,\d+", x["iese"]["text"]), x
    assert abs(x["iese"]["durata_s"] - x["iese"]["t"] + x["t"]) <= 1 and [q["id"] for q in D["surse"]] == ["kraken", "binance"]
    # repornire: numărătorile și poveștile continuă, id-urile nu se repetă; o poziție deschisă își găsește drumul la ieșire
    pf = "PF_FETUSD"
    p = P.piete[pf]
    if not c.poz[("plasa", pf)].cant:
        c.umplere("plasa", pf, 1, p.ask, 1000.0, C.t, 1, MAKER, {"siguranta_pct": 61.0, "risc_pb": 100.0, "levier": 1.2, "orizont_s": 14400, "de_ce": "probă"})
    q = c.poz[("plasa", pf)].cant
    P.inchide()
    P2 = Proces(d / "curajos", piete=piete(F), ceas=C, lim=LIM, jucatori=(), brate=False, prudent=False)
    assert P2.parcurs.azi["aflate"] == a["aflate"] and ("plasa", pf) in P2.parcurs.deschise
    c2, C.t = P2.casa.cont, C.t + 5000
    c2.umplere("plasa", pf, -1 if q > 0 else 1, 0.2, abs(q), C.t, 1, MAKER)
    P2.scrie(C.t)
    D2 = verifica(citeste(P2))
    x = next(x for x in D2["drumuri"] if "iese" in x and x["iese"]["t"] == C.t // 1000)
    assert x["stare"] == "inchisa" and x["iese"]["text"].endswith("la 0,2") and D2["azi"]["facute"] == a["facute"] + (D2["azi"]["iesite"] - a["iesite"]) + (len(D2["drumuri"]) - len(D["drumuri"])) and max(y["id"] for y in D2["drumuri"]) >= max(y["id"] for y in D["drumuri"])
    # siguranța învățată: treapta ei, cu câte au ieșit pe plus
    for i, (s, pret) in enumerate(((62.0, 0.21), (63.0, 0.21), (64.0, 0.19))):
        C.t += 3000
        c2.umplere("plasa", pf, 1, 0.2, 5000.0, C.t, 1, MAKER, {"siguranta_pct": s})
        C.t += 2400000
        c2.umplere("plasa", pf, -1, pret, 5000.0, C.t, 1, MAKER)
    P2.scrie(C.t)
    D3 = verifica(citeste(P2))
    assert D3["drumuri"][0]["invata"]["text"] == D3["acum"]["invata"] and re.fullmatch(r"la siguranță 60–65%: \d+ din 100 pe plus, din \d+", D3["acum"]["invata"]) and D3["acum"]["iese"] == "FET: −50,40 USD după 40 de minute" and D3["azi"]["invatate"] >= 1
    # la „nu” se scrie motivul adevărat; aceeași poveste nu se adună
    k, pl = P2.casa, P2.casa.jucatori["plasa"]
    p = P2.piete[pf]
    p.date_bune, p.S, p.sigma, p.baza, p.afara, p.pb, p.marcaj, p.cu_binance = True, 20.0, 10.0, 0.0, None, None, 0.2, False
    x = pl.motor.P[pf]
    x.bid, x.ask, x.S, x.sigma, x.bin, x.poz = 0.1999, 0.2001, 20.0, 10.0, 0.2, 0.0
    tranz = lambda: (setattr(C, "t", C.t + 61000), P2.parcurs("tranzactie", p, C.t, False, round(0.199 / p.pas)))
    motive = []

    def nu_():
        tranz()
        motive.append(P2.parcurs.nu[-1]["hotaraste"]["nu"])
    pl.motor.k_parte = {B: {pf: None}, S: {}}
    n0 = len(P2.parcurs.nu)
    nu_()
    pl.motor.k_parte[B][pf] = 5.0
    pl.motor.alocat = {B: {}, S: {}}
    nu_()
    k.bursa.viu[("plasa", pf, B)] = types.SimpleNamespace(P=round(0.198 / p.pas))
    nu_()
    k.bursa.viu[("plasa", pf, B)].P = round(0.199 / p.pas)
    nu_()
    p.S = 3.0
    nu_()
    k.deschide = False
    nu_()
    del k.bursa.viu[("plasa", pf, B)]
    assert motive == ["aici câștigul din trecut nu acoperă costurile și riscul", "nu mai e loc: banii stau pe piețe care aduc mai mult", "așteaptă un preț mai bun, la 1% de cel corect", "la același preț stăteau alții înaintea noastră",
                      "diferența dintre cumpărare și vânzare e prea mică pentru costuri", "contul e oprit din comenzi"] and len(P2.parcurs.nu) <= n0 + 1 and not P2.erori
    P2.casa.adauga(Proba(P2.piete, ".", {}))
    P2.casa.executant.primeste([Oportunitate("proba", pf, 1, C.t, 60.0, 80.0, orizont_s=60, stop_pb=50.0, de_ce="un anunț de listare")], C.t)
    assert P2.parcurs.nu[-1]["afla"]["text"] == "un anunț de listare" and P2.parcurs.nu[-1]["hotaraste"]["nu"] == "oprit din comenzi"
    # miezul nopții la București: 22:00 UTC iarna; numerele se schimbă odată cu ziua contului, nu după ceasul lor
    miez = calendar.timegm((2026, 11, 4, 22, 0, 0)) * 1000
    P2.parcurs.scrie(miez + 5000)
    assert citeste(P2)["azi"]["facute"] > 0 and citeste(P2)["zi"] == P2.zi_cont == "2026-11-04"
    P2._zi_noua_cont(miez, "2026-11-05")
    D = verifica(citeste(P2))
    assert D["zi"] == "2026-11-05" and not any(D["azi"].values()) and D["surse"][0]["azi"] == 0 and D["drumuri"] and (P2.dosar / "parcurs.json").stat().st_size < 120000
    P2.parcurs.drumuri.append({"id": "stricat"})
    P2.scrie(C.t)
    assert len(P2.erori) == 1 and "parcurs" in P2.erori[0] and json.loads((P2.dosar / "stare.json").read_text(encoding="utf-8"))["scris_la"] == C.t // 1000
    P2.reg.inchide()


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

        def calculeaza(self, model, X, piete=None):
            assert X.shape[1:] == (2, intrari.D) and np.isfinite(X).all() and len(piete) == len(X)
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
        P.inv.fir.submit(lambda: None).result(10)
        v = json.loads((d / "curajos" / "neuroni.json").read_text("utf-8"))
        assert v["creiere"] == {} and v["text"] == "Creierele încep să hotărască după o oră de date: mai sunt 2 minute." and v["conduce"] == "batran" and len(v["piete"]) == 4, v["text"]
        minute(3)
        ada = P.inv.creiere["ada-1"].umbra
        assert P.conduce["creier"] == "ada-1" and P.n_erori == 1 and set(pl.motor.k_parte[B].values()) == {1.0} and set(pl.motor.k_parte[S].values()) == {None} and set(ada.motor.k_parte[B].values()) == {1.0}, (P.conduce, list(P.erori), pl.motor.k_parte, ada.motor.k_parte)
        assert set(P.inv.creiere["bob-1"].umbra.motor.k_parte[B].values()) == {2.0} and pl.ordinea[B][0] == "PF_DUSD" and not P.prudent.jucatori["plasa"].motor.k_parte[B]["PF_AUSD"]
        def vedere():                                        # creierul la vedere: exact hotărârile umbrelor din minutul acesta, scrise din firul ajutător
            P.inv.fir.submit(lambda: None).result(10)
            return json.loads((d / "curajos" / "neuroni.json").read_text("utf-8"))
        v = vedere()
        assert v["t"] == C.t // 60000 * 60 and v["conduce"] == "ada-1" and v["piete"] == P.inv.simboluri and v["text"] is None and not v["motive"] and set(v["creiere"]) == {"ada-1", "bob-1"}, v
        for i, x in v["creiere"].items():
            u = P.inv.creiere[i].umbra.motor
            assert x["k"] == P.inv.creiere[i].k.ravel().tolist() and x["usd"] == [round(u.q_parte[p].get(pf, 0)) for pf in v["piete"] for p in (B, S)] and sum(x["usd"]) > 0
        x = pl.motor.P["PF_DUSD"]
        x.bin, x.poz = 100.0, 25.0                           # ține deja 2.500 USD acolo: pe piața aceea mai încap 500
        pl.motor.ocupate["PF_DUSD"] = x
        minute(1)
        assert egal(pl.motor.q_parte[B]["PF_DUSD"], 500.0) and egal(pl.motor.q_parte[B]["PF_AUSD"], 1000.0)
        P.inchise.add("PF_AUSD")                             # o piață închisă acum nu primește ordine de intrare
        pl.motor.inchise.add("PF_AUSD")
        minute(1)
        assert pl.motor.k_parte[B]["PF_AUSD"] is None and ada.motor.k_parte[B]["PF_AUSD"] is None and not P.inv.bune[0]
        v = vedere()
        assert list(v["motive"]) == ["PF_AUSD"] and v["creiere"]["ada-1"]["k"][:2] == [-1, -1]
        P.inchise.clear()
        pl.motor.inchise.clear()
        P.comenzi["campion"] = "bob-1"
        minute(1)
        assert P.conduce["creier"] == "bob-1"
        P.comenzi["campion"] = "batranul"
        minute(1)
        assert P.conduce["creier"] is None and set(pl.motor.k_parte[B].values()) == {None}
        assert vedere()["conduce"] == "batran"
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
    # bursa întreagă oprită chiar la pornire (întreținere): piețele rămân, suspendate; una singură oprită nu intră
    U = univers([{**x, "tradeable": False} for x in I], T)
    assert studiate | {"PF_NOUAUSD"} <= set(U) and all(p.suspendata for p in U.values())
    P = Proces(dosar() / "curajos", piete={}, ceas=CeasFals(T0), jucatori=(), brate=False)      # și fără nicio piață procesul merge
    P.minut(T0)
    P.secunda(T0 + 1000)
    assert not P.erori
    P.inchide()
    U = univers()
    assert len(U) == 68 and U["PF_XMRUSD"].marja(1.0) == (0.1, 0.05)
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
    (d / "curajos" / "fise.json").unlink()                   # nici fișele nu mai sunt: poziția se încheie la ultimul preț știut, cu spread și comision, iar banii nu dispar
    P = Proces(d / "curajos", ceas=CeasFals(T0 + 120000), get=get, jucatori=())
    c = P.casa.cont
    assert "PF_NOUAUSD" not in P.piete and c.poz[("plasa", "PF_NOUAUSD")].cant == 0 and egal(c.valoare, 10000 - 1000 * (1 + MAKER) + 100 * 11 * 0.998 * (1 - TAKER))
    P.inchide()


def test_sursele():
    """Nicio cale de trimis ordine, nicio cheie; fără promisiuni în texte."""
    for f in sorted((RAD / "pariuai" / "curajos").rglob("*.py")):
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


def test_garda():
    """Un proces blocat se vede: la pornire sau în mers, în jurnal scrie unde a rămas fiecare fir; paznicul din motor avertizează și îl repornește. Nicio citire de la pornire nu așteaptă fără termen."""
    def ruleaza(cod):
        p = subprocess.run([sys.executable, "-X", "utf8", "-c", "import time\nfrom pariuai.curajos.garda import Garda\n" + cod], cwd=str(RAD), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    d = dosar()
    # blocat la pornire: ultimul pas, apoi funcția în care stă, de mai multe ori
    cod, t = ruleaza("g = Garda(limita_s=.4)\ng.pas('citesc ceva')\ndef unde_a_ramas():\n    time.sleep(1.5)\nunde_a_ramas()")
    assert cod == 0 and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d pornire \+0\.\d s: citesc ceva\r?\n", t) and t.count("Timeout") >= 2 and "unde_a_ramas" in t, t
    # o pornire înceată, dar care înaintează: fiecare pas dă semn de viață și ia limita de la capăt
    cod, t = ruleaza(f"g = Garda({str(d)!r}, 1.2)\nfor i in range(5):\n    g.pas(f'pasul {{i}}')\n    print('SCRIE', g.viu.read_text(encoding='utf-8'), flush=True)\n    time.sleep(.5)")
    assert cod == 0 and "Timeout" not in t and [x[6:].strip() for x in t.splitlines() if x.startswith("SCRIE")] == [f"pornire: pasul {i}" for i in range(5)], t
    # merge: semnele țin garda în frâu, iar fișierul de viață se scrie; apoi bucla se blochează și se vede
    cod, t = ruleaza(f"g = Garda({str(d)!r}, .6)\nfor _ in range(15):\n    g.semn()\n    time.sleep(.1)\nprint('PANA AICI', flush=True)\ndef bucla_blocata():\n    time.sleep(1.2)\nbucla_blocata()\ng.gata()\ntime.sleep(.8)")
    a, b = t.split("PANA AICI")
    assert cod == 0 and a.count("bucla merge") == 1 and "Timeout" not in a and "bucla_blocata" in b and int((d / "proces.viu").read_text()) > 1e9, t
    # termenul unei citiri
    assert garda.cu_termen(lambda: 7, 5) == 7
    for f, fel in ((lambda: time.sleep(60), TimeoutError), (lambda: 1 / 0, ZeroDivisionError)):
        t0 = time.monotonic()
        try:
            garda.cu_termen(f, 0.2)
            raise AssertionError("trebuia să arunce")
        except fel:
            assert time.monotonic() - t0 < 30
    vechi, proces.TERMEN_PIETE_S = proces.TERMEN_PIETE_S, 0.3
    try:
        t0 = time.monotonic()
        P = Proces(dosar() / "curajos", ceas=CeasFals(T0), get=lambda url, _t=0: time.sleep(60), jucatori=())      # bursa nu răspunde deloc: se pornește cu lista de pe disc
        assert time.monotonic() - t0 < 40 and len(P.piete) == 68 and not P.cu_fise and P.n_erori == 2 and "TimeoutError" in P.erori[0], list(P.erori)
        P.inchide()
    finally:
        proces.TERMEN_PIETE_S = vechi
    # paznicul: un proces mut se vede, apoi se repornește; unul care dă semn nu se atinge
    d = dosar()
    (d / curajos.STEAG).write_text("da", encoding="utf-8")

    def paznic(cod, cat, dupa_ce=None):
        note, stop, n = [], threading.Event(), [0]

        def porneste(rad, dos):
            n[0] += 1
            return subprocess.Popen([sys.executable, "-c", cod], stdin=subprocess.PIPE)
        fir = threading.Thread(target=curajos.supravegheaza, args=(d, d, stop, note.append, porneste, (.05,), .05), kwargs={"tacere": (40, 80)}, daemon=True)
        fir.start()
        t0 = time.time()
        while time.time() - t0 < cat and not (dupa_ce and dupa_ce(n[0], note)):
            time.sleep(.02)
        stop.set()
        fir.join(30)
        assert not fir.is_alive()
        return n[0], note
    asculta = "import os, sys, threading, time\nthreading.Thread(target=lambda: (os.read(0, 1), os._exit(0)), daemon=True).start()\n"
    bate = f"open({str(d / 'proces.viu')!r}, 'w').write(str(time.time())); time.sleep(.1)\n"
    n, note = paznic(asculta + "time.sleep(60)", 60, lambda n, note: n >= 2)
    assert n >= 2 and "a pornit, dar nu merge încă" in note[0] and "proces.log" in note[0] and "îl opresc și îl pornesc din nou" in note[1] and "s-a oprit" in note[2], note
    n, note = paznic(asculta + "while True:\n    " + bate, 6)
    assert n == 1 and not note, note
    n, note = paznic(asculta + "for i in range(12):\n    " + bate + "time.sleep(60)", 60, lambda n, note: note)
    assert n == 1 and "nu mai dă semn" in note[0], note


def test_paznicul_rabda():
    """Un proces care tace se repornește de cel mult două ori la rând, apoi e lăsat în pace și se scrie de ce; o pornire înceată, dar care dă semn la fiecare pas, nu se atinge. Cu procesul și ceasul în mâna
    testului și cu limitele adevărate: o privire la 2 secunde, avertisment la 90 de secunde de tăcere, repornire la 5 minute."""
    class Copil:
        """Un proces fals: trăiește până i se închide conducta."""
        def __init__(self, t):
            self.t0, self.returncode, self.stdin = t, None, types.SimpleNamespace(close=lambda: setattr(self, "returncode", 0))

        def poll(self):
            return self.returncode

        def wait(self, _s=None):
            return self.returncode

    def ruleaza(semnul, cat_s):
        """semnul(a câta pornire, vârsta procesului în secunde) -> ce scrie el în `proces.viu` acum, sau None. Întoarce (de câte ori a fost pornit, ce s-a notat)."""
        d, L, copii, note = dosar(), types.SimpleNamespace(t=1000.0, scrieri=0), [], []
        (d / curajos.STEAG).write_text("da", encoding="utf-8")

        def treci(s):
            L.t += s
            x = semnul(len(copii), L.t - copii[-1].t0) if copii and copii[-1].returncode is None else None
            if x is not None:
                L.scrieri += 1
                (d / "proces.viu").write_text(x, encoding="utf-8")
                os.utime(d / "proces.viu", ns=(0, 10**18 + L.scrieri * 10**9))
        oprire = types.SimpleNamespace(is_set=lambda: L.t > 1000 + cat_s, wait=treci)
        curajos.supravegheaza(d, d, oprire, lambda m: note.append((round(L.t - 1000), m)), lambda r, x: copii.append(Copil(L.t)) or copii[-1], acum=lambda: L.t)
        return len(copii), note
    # se blochează de fiecare dată la același pas al pornirii
    n, note = ruleaza(lambda n, varsta: "pornire: citesc ceva mare" if varsta < 3 else None, 3600)
    assert n == 3 and [("îl pornesc din nou" in m, "în pace" in m) for _t, m in note if "300 s" in m] == [(True, False), (True, False), (False, True)], note
    assert "de 90 s (ultimul pas al pornirii: citesc ceva mare); unde a rămas scrie în curajos/proces.log" in note[0][1] and 85 < note[0][0] < 100 and 295 < note[1][0] < 310
    assert "deși l-am repornit de 2 ori la rând; îl las în pace" in note[-1][1] and "proces.log" in note[-1][1] and note[-1][0] < 1000
    # pornește în 20 de minute, cu un pas la fiecare 80 de secunde: nimeni nu-l atinge
    n, note = ruleaza(lambda n, varsta: f"pornire: pasul {varsta // 80:.0f}" if varsta < 1200 and varsta % 80 < 2 else "1798452000" if varsta >= 1200 and varsta % 5 < 2 else None, 2400)
    assert (n, note) == (1, []), note
    # o pornire de 11 minute, blocată mereu la capăt: pașii pornirii nu șterg numărătoarea, numai bucla
    n, note = ruleaza(lambda n, varsta: f"pornire: pasul {varsta // 80:.0f}" if varsta < 660 and varsta % 80 < 2 else None, 3600)
    assert n == 3 and "în pace" in note[-1][1] and "ultimul pas al pornirii: pasul 8" in note[-1][1], (n, note[-1])
    # merge câte 11 minute și tace: numărătoarea o ia de la capăt, deci se repornește mereu
    n, note = ruleaza(lambda n, varsta: "1798452000" if varsta < 660 and varsta % 5 < 2 else None, 5400)
    assert n >= 5 and not any("în pace" in m for _t, m in note) and all("nu mai dă semn" in m or "s-a oprit" in m for _t, m in note), (n, note[:4])
    # merge câte 8 minute: nu ajunge ca să se șteargă numărătoarea
    n, note = ruleaza(lambda n, varsta: "1798452000" if varsta < 480 and varsta % 5 < 2 else None, 3000)
    assert n == 3 and "în pace" in note[-1][1]
    # lăsat în pace, pornește până la urmă și merge; dacă apoi tace din nou, paznicul îl repornește
    n, note = ruleaza(lambda n, varsta: None if n < 3 or varsta < 2400 else "1798452000" if varsta < 3600 and varsta % 5 < 2 else None, 5000)
    assert n >= 4 and [m for _t, m in note if "în pace" in m] and "îl pornesc din nou" in [m for t, m in note if t > 4300 and "300 s" in m][0], note


def test_disc_plin():
    """Cât registrul nu se poate scrie (disc plin, bază blocată), bucla trăiește și dă semn, deci paznicul nu omoară procesul; când se poate din nou, ajunge pe disc tot ce s-a întâmplat, o singură dată."""
    d, semne, picate, a = dosar(), [], 0, "PF_AUSD"
    P, C, L = lume_vie(d, [CititorFals])
    P.garda, bun = types.SimpleNamespace(semn=lambda: semne.append(C.t)), P.reg.scrie
    L.bate(6000)

    def plin(*_a, **_k):
        raise sqlite3.OperationalError("database or disk is full")
    P.reg.scrie = plin
    n = len(semne)
    P.casa.cont.umplere("oracol", a, 1, 100.0, 10.0, C.t, 0, MAKER)
    u = P.brate[1.0]
    u.umplere(a, 1, 100.0, 10.0, C.t, 0, False)
    u.motor.P[a].poz, u.stoc[a].murdar = 10.0, True
    for _ in range(60):
        C.t += 1000
        try:
            P.flux.bate(C.t)
        except sqlite3.OperationalError:
            picate += 1
    assert len(semne) - n == 12 and picate == 12
    P.reg.scrie = bun
    L.bate(6000)
    q = P.reg.c.execute
    assert q("SELECT COUNT(*), SUM(cant) FROM umpleri").fetchone() == (1, 10.0) and q("SELECT COUNT(*) FROM umpleri_umbre").fetchone()[0] == 1 and q("SELECT poz FROM stoc WHERE cont='k1' AND piata=?", (a,)).fetchone() == (10.0,)
    assert [v[:3] for v in P.reg.ia("casa_curajos")["cont"]["poz"]] == [["oracol", a, 10.0]] and P.reg.ia("gemenii") is not None
    P.inchide()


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
        while time.time() - t < 180 and not (d / "curajos" / "stare.json").exists() and p.poll() is None:
            time.sleep(.05)
        scrisa = (d / "curajos" / "stare.json").exists()     # înainte de a închide conducta: altfel un proces blocat la pornire ar părea bun
        from pariuai.plasa.__main__ import Lacat
        lacat = Lacat(d / "curajos" / "lacat")
        tine = not lacat.incuie()
        lacat.f.close()
        p.stdin.close()
        cod, iesire = p.wait(15), p.stdout.read().decode("utf-8", "replace")
        p.stdout.close()
        assert scrisa and cod == 0 and tine and "Traceback" not in iesire and ("reluat" if tura else "de la zero") in iesire, iesire
        assert [x.split(": ", 1)[1] for x in iesire.splitlines() if " pornire +" in x] == ["lacătul e al meu; încarc modulele", "module încărcate; deschid registrul", "registrul e deschis; cer lista piețelor",
                                                                                              "68 piețe, din fișele păstrate: bursa nu a răspuns; fac conturile și jucătorii", "conturile sunt gata; reiau starea scrisă",
                                                                                              "starea e reluată; încarc creierele", "creierele sunt încărcate; pornesc legăturile", "legăturile au pornit", "bucla merge"], iesire
        assert "Timeout" not in iesire and time.time() - int((d / "curajos" / "proces.viu").read_text()) < 60
        s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
        assert s["stare"] in ("incalzire", "asteapta_date") and s["date"]["piete_urmarite"] == 68 and s["cont"]["valoare"] == 10000 and s["viata"]["nr"] == 1
    k.inchide()
    c = sqlite3.connect(d / "curajos" / "curajos.db")
    assert [r[0] for r in c.execute("SELECT fel FROM evenimente WHERE fel IN ('pornire','stop') ORDER BY t, rowid")] == ["pornire", "stop"] * 2
    c.close()


# ================= tranzacțiile lui Claude =================
class LumeClaude(Lume):
    """Lumea mică, cu jucătorul Claude și cu fișierul Dirijorului în mâna testului."""
    def __init__(self, n=3, **k):
        super().__init__(n, **k)
        self.d, self.volume, self.nr, self.scris = dosar(), {}, 0, {"versiune": 1, "deschide": [], "inchide": []}
        (self.d / "dirijor").mkdir()
        self.f = self.d / "dirijor" / "tranzactii.json"
        self.pune_jucatorul()

    def pune_jucatorul(self):
        self.cl = claude.Claude(self.piete, self.d / "curajos", {"date": self.d, "la_bursa": self.volume})
        self.cl.ceas_pc = lambda: self.t / 1000
        self.casa.adauga(self.cl)

    def hot(self, pf="PF_AUSD", sens="LONG", vechime=0.0, **k):
        self.nr += 1
        return {"id": f"h{self.nr}", "t": self.t / 1000 - vechime, "piata": pf, "sens": sens, "usd": 3000, "stop_pct": 2, "tinta_pct": 4, "orizont_ore": 24, "incredere": 0.6, "motiv": "probă", **k}

    def text(self, b: bytes, dt=4000):
        self.f.write_bytes(b)
        _nr[0] += 1
        os.utime(self.f, ns=(10**18, 10**18 + _nr[0] * 10**7))      # fiecare scriere, cu ora ei, oricât de rar ar bate ceasul fișierelor
        self.pana(dt)

    def cere(self, *h, inchide=(), dt=4000):
        """Ca Dirijorul: ce era în fișier rămâne, ce e nou se adaugă."""
        self.scris["deschide"] += h
        for pf in inchide:
            self.nr += 1
            self.scris["inchide"].append({"id": f"i{self.nr}", "t": self.t / 1000, "piata": pf})
        self.text(json.dumps(self.scris).encode(), dt)
        return self.vii()

    def vii(self):
        return self.ex.ale_lui("claude")

    def nu(self):
        """De ce s-a refuzat ultima."""
        return self.cl.refuzuri[-1]["de_ce"] if self.cl.refuzuri else None


def test_claude_forma():
    """Limitele care nu depind de piață."""
    bun = {"piata": "PF_AUSD", "sens": "long", "usd": 1500, "stop_pct": 0.8, "tinta_pct": 0.96, "orizont_ore": 2, "incredere": 0, "motiv": " a  trecut\nde medie "}
    o, nu = CLIM.forma(bun)
    assert nu is None and o == {"piata": "PF_AUSD", "sens": "LONG", "usd": 1500.0, "stop_pct": 0.8, "tinta_pct": 0.96, "orizont_ore": 2.0, "incredere": 0.0, "motiv": "a trecut de medie"}
    assert CLIM.forma({**bun, "usd": 10000, "stop_pct": 8, "tinta_pct": 9.6, "orizont_ore": 120, "incredere": 1})[1] is None
    for schimb, cuvant in (({"usd": 1499}, "suma"), ({"usd": 10001}, "suma"), ({"stop_pct": 0.79}, "stopul"), ({"stop_pct": 8.01, "tinta_pct": 12}, "stopul"), ({"stop_pct": 2, "tinta_pct": 2.39}, "ținta"), ({"tinta_pct": 51}, "ținta"),
                           ({"orizont_ore": 1.9}, "orizontul"), ({"orizont_ore": 121}, "orizontul"), ({"incredere": 1.01}, "încrederea"), ({"incredere": -0.1}, "încrederea"), ({"sens": "sus"}, "sensul"), ({"piata": None}, "piața"),
                           ({"usd": "3000"}, "usd"), ({"usd": True}, "usd"), ({"stop_pct": float("nan")}, "stop_pct"), ({"tinta_pct": float("inf")}, "tinta_pct"), ({"orizont_ore": None}, "orizont_ore"), ({"motiv": "  "}, "motivul")):
        o, nu = CLIM.forma({**bun, **schimb})
        assert o is None and cuvant in nu, (schimb, nu)
    assert CLIM.forma("x")[0] is None and len(CLIM.forma({**bun, "motiv": "a" * 500})[0]["motiv"]) == 160
    assert (CLIM.MAX_DESCHISE, CLIM.TOTAL_MAX, CLIM.PIERDERE_MAX, CLIM.PIERDERE_ZI, CLIM.LEVIER_MAX, CLIM.DIN_VOLUM, CLIM.SPREAD_MAX_PB, CLIM.VECHI_S, CLIM.ODATA) == (8, 60000, 250, 1000, 10, 0.01, 25, 600, 3)
    assert CLIM.dupa_cont(10000) == (5000, 24000, 150, 500) and CLIM.dupa_cont(50000) == CLIM.dupa_cont(25000) == (10000, 60000, 250, 1000) and CLIM.dupa_cont(-3) == (0, 0, 0, 0)


def test_claude_deschide_si_inchide():
    L = LumeClaude(4)
    x = L.cere(L.hot())["PF_AUSD"]
    assert x.stare == "ține" and abs(x.usd - 3000) < 1.01 and egal(x.mediu, 100.05) and egal(x.comision, x.usd * TAKER) and x.op.stop_pb == 200 and x.op.tinta_pb == 400 and x.op.orizont_s == 86400 and x.op.de_ce == "probă"
    assert 1 <= x.h["levier"] <= 10 and x.h["siguranta_pct"] == 60 and L.bursa.viu[x.loc].inchide      # intrare la piață, cu comisionul obișnuit; ținta stă la bursă
    # aceeași hotărâre nu se execută de două ori, oricât s-ar rescrie fișierul; aceeași piață nu se deschide de două ori
    L.cere()
    assert len(L.vii()) == 1 and not L.cl.refuzuri
    assert len(L.cere(L.hot(sens="SHORT"))) == 1 and L.nu() == "ai deja o poziție pe piața asta"
    # stopul
    L.pret("PF_AUSD", 98.0)
    L.pana(2000)
    r = L.cl.inchise[-1]
    assert not L.vii() and r["iesire"] == "stop" and -80 < r["net"] < -60 and egal(r["net"], round(L.cont.net(("claude", "PF_AUSD")), 2), 1e-3) and r["sens"] == "LONG" and r["levier"] == x.h["levier"]
    # ținta, la SHORT
    L.pret("PF_AUSD", 100.0)
    L.cere(L.hot(sens="SHORT"))
    L.bursa.tranzactie("PF_AUSD", L.t, False, 9500, 1000.0)
    assert L.cl.inchise[-1]["iesire"] == "tinta" and 110 < L.cl.inchise[-1]["net"] < 120
    # termenul
    L.cere(L.hot("PF_BUSD", orizont_ore=2))
    L.t += 7_200_000
    L.pana(2000)
    assert L.cl.inchise[-1]["iesire"] == "orizont" and not L.vii()
    # ieșirea cerută; o piață unde nu are nimic; întoarcerea în același răspuns
    L.cere(L.hot("PF_BUSD"), L.hot("PF_CUSD"))
    L.cere(inchide=["PF_BUSD", "PF_DUSD"])
    assert set(L.vii()) == {"PF_CUSD"} and L.cl.inchise[-1]["iesire"] == "cerut" and L.cl.inchise[-1]["piata"] == "PF_BUSD" and L.nu() == "nu ai nicio poziție pe piața asta"
    assert L.vii()["PF_CUSD"].op.sens == 1
    L.cere(L.hot("PF_CUSD", "SHORT"), inchide=["PF_CUSD"], dt=6000)
    assert L.vii()["PF_CUSD"].op.sens == -1 and L.cl.inchise[-1]["sens"] == "LONG" and len(L.cl.refuzuri) == 2
    # patru întregi pe minus sau pe plus: socoteala lui e suma lor
    S = L.cl.soc
    assert S["n"] == len(L.cl.inchise) == 5 and abs(S["usd"] - sum(q["net"] for q in L.cl.inchise)) < 0.05 and S["sens"]["LONG"][0] == 4 and S["sens"]["SHORT"][:2] == [1, 1] and S["clase"]["monede"][0] == 5 and not L.erori
    # o ieșire pe o piață suspendată se dă când se redeschide
    L.piete["PF_CUSD"].suspendata = True
    L.cere(inchide=["PF_CUSD"])
    assert L.vii()["PF_CUSD"].stare == "iese"
    L.piete["PF_CUSD"].suspendata = False
    L.pana(3000)
    assert not L.vii() and L.cl.inchise[-1]["iesire"] == "cerut"


def test_claude_castigul_minim():
    """La țintă, o poziție trebuie să aducă cel puțin 20 USD după costuri. Pragul numai refuză intrări: nu atinge ce e deschis și nu mărește nimic."""
    L = LumeClaude(3)
    assert not L.cere(L.hot(usd=1500, stop_pct=1.0, tinta_pct=1.2)) and L.nu() == "la țintă ar aduce numai 15 USD după costuri, sub 20", L.nu()
    x = L.cere(L.hot(usd=1500, stop_pct=1.0, tinta_pct=1.6))["PF_AUSD"]
    assert abs(x.usd - 1500) < 1.01 and x.op.tinta_pb == 160 and len(L.cl.refuzuri) == 1
    assert egal(CLIM.castig_la_tinta(4000, 3, 20), 112) and egal(CLIM.castig_la_tinta(4000, 3, -5), 120)
    x = L.cere(L.hot("PF_BUSD", "SHORT", usd=3000, stop_pct=1.0, tinta_pct=1.2))      # aceeași mișcare mică, pe o sumă mai mare, trece
    assert "PF_BUSD" in x and not L.erori


def test_claude_iesirea_inceputa():
    """Stopul atins chiar înainte de o repornire se duce la capăt, chiar dacă prețul s-a întors între timp."""
    L = LumeClaude(2)
    L.cere(L.hot(), L.hot("PF_BUSD"))
    L.pret("PF_AUSD", 97.9)
    assert L.vii()["PF_AUSD"].stare == "iese" and L.vii()["PF_BUSD"].stare == "ține"
    d = json.loads(json.dumps(L.casa.stare()))
    assert {v["op"]["piata"]: v["iese"] for v in d["executant"]["vii"]} == {"PF_AUSD": "stop", "PF_BUSD": None}
    for cu in (True, False):
        N = LumeClaude(2)                                    # prețul e din nou 100
        N.t, N.d, N.f, N.scris, N.nr = L.t, L.d, L.f, L.scris, L.nr
        N.casa.jucatori.clear()
        N.pune_jucatorul()
        N.casa.reia(d if cu else {**d, "executant": {**d["executant"], "vii": [{k: x for k, x in v.items() if k != "iese"} for v in d["executant"]["vii"]]}}, N.t)
        N.pana(5000)
        assert set(N.vii()) == ({"PF_BUSD"} if cu else {"PF_AUSD", "PF_BUSD"}) and not N.erori      # starea scrisă de versiunea dinainte, fără câmp, se citește ca până acum
        if cu:
            assert N.cl.inchise[-1]["iesire"] == "stop" and N.cl.inchise[-1]["piata"] == "PF_AUSD" and abs(N.cont.poz[("claude", "PF_AUSD")].cant) < 1e-9


def test_claude_limitele_vii():
    """Limitele care depind de piață, de cont și de ceas: suma se taie sau tranzacția se refuză, cu motivul."""
    L = LumeClaude(12)
    # cel mult 150 USD la stop, cu comisioane și spread
    x = L.cere(L.hot(usd=5000, stop_pct=5, tinta_pct=8))["PF_AUSD"]
    L.pret("PF_AUSD", 95.04)
    L.pana(2000)
    assert 2800 < x.usd < 3000 and L.cl.inchise[-1]["iesire"] == "stop" and -151 < L.cl.inchise[-1]["net"] < -140, L.cl.inchise[-1]
    # cel mult 1% din volumul pe 24 de ore; sub 1.500 USD nu se mai intră; fără volum știut, nici atât
    L.volume.update(PF_BUSD={"volum_usd": 2e5}, PF_CUSD={"volum_usd": 1.49e5})
    assert egal(L.cere(L.hot("PF_BUSD"), L.hot("PF_CUSD"))["PF_BUSD"].h["usd"], 2000.0) and "PF_CUSD" not in L.vii() and L.nu().startswith("piața e prea mică") and L.cl.trimise["h2"]["taiat"] == "1% din volumul pieței"
    L.piete["PF_CUSD"].adv = 0
    L.volume.clear()
    assert "PF_CUSD" not in L.cere(L.hot("PF_CUSD")) and L.nu() == "nu se știe volumul pieței"
    L.piete["PF_CUSD"].adv = 1e9
    # spreadul: se mai așteaptă, cel mult zece minute de la hotărâre
    pune(L.piete["PF_CUSD"], {9980 - i: 50.0 for i in range(30)}, {10020 + i: 50.0 for i in range(30)})
    n = len(L.cl.refuzuri)
    assert "PF_CUSD" not in L.cere(L.hot("PF_CUSD")) and len(L.cl.refuzuri) == n and "spreadul era de 40 pb" in L.cl.ecran()["asteapta"][0]["de_ce"]
    L.pret("PF_CUSD", 100.0)
    L.pana(1000)
    assert "PF_CUSD" in L.vii() and not L.cl.asteapta
    L.piete["PF_DUSD"].date_bune = False
    L.cere(L.hot("PF_DUSD"))
    L.t += 600_000
    L.pana(1000)
    assert L.nu() == "nu s-a putut deschide în 10 minute: nu veneau date bune de pe piața asta" and not L.cl.asteapta
    L.piete["PF_DUSD"].date_bune = True
    # vechi, din viitor, fără oră, pe o piață necunoscută, pe una oprită de Cosmin
    for h, de_ce in ((L.hot("PF_DUSD", vechime=601), "hotărârea era mai veche de 10 minute"), (L.hot("PF_DUSD", vechime=-900), "ora ei e în viitor"), (L.hot("PF_DUSD", t="acum"), "nu are oră"), (L.hot("PF_NUEUSD"), "piața nu e printre cele urmărite de cont")):
        assert "PF_DUSD" not in L.cere(h) and L.nu() == de_ce, (h, L.nu())
    n = len(L.cl.refuzuri)
    assert "PF_DUSD" not in L.cere(L.hot("PF_DUSD", vechime=8000)) and len(L.cl.refuzuri) == n      # de acum două ore: nici nu se mai pomenește
    L.casa.piete_oprite = frozenset(["PF_DUSD"])
    assert "PF_DUSD" not in L.cere(L.hot("PF_DUSD")) and L.nu() == "oprit din comenzi"
    L.casa.piete_oprite = frozenset()
    assert "PF_DUSD" in L.cere(L.hot("PF_DUSD", vechime=590))
    # cel mult 24.000 USD la un loc: a șaptea se taie la ce mai încape, a opta nu mai are loc
    assert set(L.vii()) == {"PF_BUSD", "PF_CUSD", "PF_DUSD"}
    L.cere(L.hot("PF_EUSD", usd=5000), L.hot("PF_FUSD", usd=5000), L.hot("PF_GUSD", usd=3000))
    n = len(L.cl.refuzuri)
    L.cere(L.hot("PF_HUSD", usd=5000), L.hot("PF_IUSD", usd=1500))
    assert len(L.vii()) == 7 and 2990 < L.vii()["PF_HUSD"].h["usd"] < 3010 and L.cl.trimise[f"h{L.nr - 1}"]["taiat"] == "plafonul de 24.000 USD la un loc" and sum(x.usd for x in L.vii().values()) <= 24001
    assert len(L.cl.refuzuri) == n + 1 and "din 24.000 USD; mai încap" in L.nu(), L.nu()
    # cel mult 8 deschise
    M = LumeClaude(10, capital=50000.0)
    M.cere(*(M.hot(f"PF_{c}USD", usd=1500) for c in "ABCDEFGHI"))
    assert len(M.vii()) == 8 and M.nu() == "ai deja 8 poziții deschise, cât e voie" and M.cl.ecran()["loc"]["pozitii"] == 8
    # contul întreg aproape plin, sau marja pieței mare: se taie, iar sub 1.500 USD se refuză
    for loc, marja, usd in ((3500, 0.1, 3500), (1400, 0.1, None)):
        K = LumeClaude(1)
        K.casa.loc["claude"], K.piete["PF_AUSD"].tabel_ue = loc, [(0.0, marja, marja / 2)]
        K.cere(K.hot(usd=5000))
        assert egal(K.vii()["PF_AUSD"].h["usd"], usd, 1e-3) if usd else not K.vii() and K.nu() == "contul întreg e aproape plin: mai încap 1.400 USD", (K.vii(), K.nu())
    K = LumeClaude(1, capital=1050.0)                        # un cont aproape golit nu mai poate duce nici cea mai mică poziție
    K.cere(K.hot(usd=5000))
    assert not K.vii() and K.nu().startswith("contul a rămas prea mic"), K.nu()
    assert not L.erori and not M.erori and not K.erori


def test_claude_levierul():
    """Îl alege codul: stop aproape, levier mai mare; niciodată peste 10 și niciodată peste ce dă bursa pe piața aceea."""
    L = LumeClaude(4, capital=50000.0)
    L.piete["PF_CUSD"].tabel_ue = [(0.0, 0.5, 0.25)]
    L.casa.indrazneala, L.cont.general = 5, True              # nici treapta cea mai îndrăzneață nu trece de tabelul european
    v = L.cere(L.hot(stop_pct=0.8, tinta_pct=1), L.hot("PF_BUSD", usd=1500, stop_pct=8, tinta_pct=10), L.hot("PF_CUSD", stop_pct=0.8, tinta_pct=1))
    a, b, c = (v[f"PF_{q}USD"].h["levier"] for q in "ABC")
    assert a == 10 and 1 <= b < 4 and c <= 2, (a, b, c)


def test_claude_ziua_rea():
    """După −500 USD într-o zi nu mai deschide până a doua zi, chiar dacă pozițiile își revin."""
    L = LumeClaude(7)
    L.cere(*(L.hot(f"PF_{c}USD", usd=4000, stop_pct=3.5, tinta_pct=6) for c in "ABCDE"))
    assert len(L.vii()) == 5
    for c in "ABCDE":
        L.pret(f"PF_{c}USD", 97.2)
    L.pana(2000)
    assert len(L.vii()) == 5 and L.cl.net_azi() < -500 and L.cl.ecran()["loc"]["oprit_azi"] and "nu mai deschide până mâine" in L.cl.ecran()["text"]
    for c in "ABCDE":
        L.pret(f"PF_{c}USD", 101.0)
    assert "PF_FUSD" not in L.cere(L.hot("PF_FUSD")) and L.cl.net_azi() > 0 and L.nu() == "azi ai ajuns la −500 USD; deschizi din nou mâine"
    L.t += 16 * 3_600_000                                    # 10:00 UTC → a doua zi, 04:00 la București
    L.pana(1000)
    assert "PF_FUSD" in L.cere(L.hot("PF_FUSD")) and not L.cl.ecran()["loc"]["oprit_azi"] and abs(L.cl.net_azi()) < 20 and not L.erori


def test_claude_fisierul_stricat():
    """Un fișier stricat nu oprește nimic, nu deschide nimic și se spune o singură dată; următorul bun se citește."""
    L = LumeClaude(2)
    L.cere(L.hot())
    for b in (b"", b"{", b"[1, 2]", b"null", "ă".encode("utf-16"), b'{"deschide": 5, "inchide": "x"}', b'{"deschide": [1, null, {"piata": "PF_BUSD"}, {"id": 7}], "inchide": [{"id": "z"}]}'):
        L.text(b)
        assert set(L.vii()) == {"PF_AUSD"} and not L.cl.asteapta, b
    assert 1 <= len(L.erori) <= 6 and all("nu se poate citi" in str(e) for _u, e in L.erori) and L.cl.id not in L.casa.opriti
    n = len(L.erori)
    L.text(b"{", 30000)
    assert len(L.erori) == n + 1                              # citit o dată, nu din două în două secunde
    assert set(L.cere(L.hot("PF_BUSD"))) == {"PF_AUSD", "PF_BUSD"}
    L.f.unlink()
    L.pana(4000)
    assert len(L.vii()) == 2


def test_claude_martorul():
    """Aceeași piață, clipă, stop și țintă, sensul tras la sorți din numărul hotărârii; diferența se vede după fiecare închidere."""
    zar = lambda i: 1 if random.Random(f"martor {i}").random() < 0.5 else -1
    assert 430 < sum(zar(i) > 0 for i in range(900)) < 470
    la_fel, invers = (next(f"m{i}" for i in range(99) if zar(f"m{i}") == s) for s in (1, -1))
    L = LumeClaude(3)
    # sorții dau celălalt sens: Claude pierde la stop, martorul merge mai departe până la ținta lui
    x = L.cere(L.hot(id=invers))["PF_AUSD"]
    m = L.cl.martori[invers]
    assert m["sens"] == -1 and egal(m["pret"], 99.95, 1e-5) and egal(m["usd"], x.usd) and (m["stop_pb"], m["tinta_pb"], m["pana_la"]) == (200, 400, x.t_expira)
    L.pret("PF_AUSD", 97.9)
    L.pana(2000)
    r = L.cl.inchise[-1]
    assert r["net"] < -60 and r["martor"] == {"sens": "SHORT", "net": None, "iesire": None} and L.cl.soc["martor"][0] == 0 and L.cl.ecran()["inchise"][0]["martor"]["acum"] > 50
    L.pret("PF_AUSD", 95.9)
    L.pana(1000)
    r = L.cl.inchise[-1]
    asteptat = x.usd * 0.04 - x.usd * TAKER - x.usd * 0.96 * MAKER
    assert r["martor"]["iesire"] == "tinta" and abs(r["martor"]["net"] - asteptat) < 0.02 and L.cl.soc["martor"] == [1, pytest_aprox(r["net"]), pytest_aprox(r["martor"]["net"])] and not L.cl.martori
    # sorții dau sensul lui: e chiar tranzacția lui, la cent
    L.cere(L.hot("PF_BUSD", id=la_fel))
    L.pret("PF_BUSD", 98.0)
    L.pana(2000)
    r = L.cl.inchise[-1]
    assert r["iesire"] == "stop" and r["martor"] == {"sens": "LONG", "net": r["net"], "iesire": "stop"} and L.cl.soc["martor"][0] == 2
    # dacă iese el mai devreme, martorul rămâne până la stopul, ținta sau termenul lui
    L.cere(L.hot("PF_CUSD", id=la_fel + "x" if zar(la_fel + "x") == 1 else next(f"n{i}" for i in range(99) if zar(f"n{i}") == 1), orizont_ore=2))
    L.cere(inchide=["PF_CUSD"])
    assert L.cl.inchise[-1]["iesire"] == "cerut" and L.cl.inchise[-1]["martor"]["net"] is None and len(L.cl.martori) == 1
    L.piete["PF_CUSD"].finantare_ora = 1e-4                  # și martorul plătește finanțarea
    L.cl.la_minut(L.t)
    assert egal(next(iter(L.cl.martori.values()))["fin"], -L.cl.inchise[-1]["usd"] * 1e-4 / 60, 1e-3)
    L.t += 7_200_000
    L.pana(1000)
    assert L.cl.inchise[-1]["martor"]["iesire"] == "orizont" and L.cl.soc["martor"][0] == 3 and not L.erori
    # viața contului s-a încheiat: perechea nu se numără
    L.cere(L.hot(id=invers + "y"))
    L.casa.sfarsit(L.t, "cerut")
    assert L.cl.inchise[-1]["iesire"] == "viata" and L.cl.inchise[-1]["martor"] is None and not L.cl.martori and L.cl.soc["martor"][0] == 3 and L.cl.soc["n"] == 4


def pytest_aprox(v, e=0.006):
    """Un număr egal cu v până la rotunjirea la cent."""
    return type("Aprox", (), {"__eq__": lambda _s, x: abs(x - v) <= e, "__hash__": None})()


def test_claude_repornirea():
    """Pozițiile, numerele hotărârilor, martorii și ziua rea trec prin oprire; o versiune mai veche a programului citește și ea starea."""
    L = LumeClaude(3)
    L.cere(L.hot(), L.hot("PF_BUSD", "SHORT"))
    L.piete["PF_CUSD"].date_bune = False
    L.cere(L.hot("PF_CUSD"))
    L.cl.zi["oprit"] = True
    d = json.loads(json.dumps(L.casa.stare()))
    vechi = {f.name for f in dataclasses.fields(Oportunitate)} - set(Oportunitate.NOI)
    assert all(set(v["op"]) == vechi for v in d["executant"]["vii"])
    N = LumeClaude(3)
    N.t, N.d, N.f, N.scris, N.nr = L.t, L.d, L.f, L.scris, L.nr
    N.casa.jucatori.clear()
    N.pune_jucatorul()
    N.casa.reia(d, N.t)
    N.pana(5000)
    assert set(N.vii()) == {"PF_AUSD", "PF_BUSD"} and {x.op.id for x in N.vii().values()} == {"h1", "h2"} and N.vii()["PF_AUSD"].op.hotarat["usd"] == 3000 and set(N.cl.martori) == {"h1", "h2"} and N.cl.zi["oprit"]
    assert N.nu() == "azi ai ajuns la −500 USD; deschizi din nou mâine" and N.cl.refuzuri[-1]["piata"] == "PF_CUSD"      # cea care aștepta
    assert not N.erori and egal(N.cont.net_total("claude"), L.cont.net_total("claude"), 1e-6)


def test_claude_pe_hartie():
    """După 20 de tranzacții cu bani pe minus și sub martor, cele noi merg pe hârtie: aceleași limite, prețuri și ieșiri, contul nu se mișcă. Banii se întorc numai cu dovada scrisă dinainte."""
    assert (CLIM.PIERDE_N, CLIM.HARTIE_N, CLIM.HARTIE_ZILE, CLIM.HARTIE_T) == (20, 40, 7, 1.3)
    from pariuai.dirijor import elev
    assert (elev.HARTIE_N, elev.HARTIE_ZILE, elev.HARTIE_T) == (40, 7, 1.3)      # același drum ca al elevului
    assert CLIM.pierde(20, -1, -5, 3) and not CLIM.pierde(19, -900, -500, 3) and not CLIM.pierde(40, 5, -5, 3) and not CLIM.pierde(40, -5, -5, -9)
    Z = 86400
    P = lambda n, a, b: [[1000 + i, a + (i % 3 - 1), b + (i % 2)] for i in range(n)]
    d = CLIM.dovada(P(40, 6, 0), 1000, 1000 + 7 * Z)
    assert d["trece"] and d["n"] == 40 and d["zile"] == 7 and d["t"] > 1.3 and d["net"] > d["martor"]
    assert not CLIM.dovada(P(39, 6, 0), 1000, 1000 + 9 * Z)["trece"] and not CLIM.dovada(P(40, 6, 0), 1000, 1000 + 6.9 * Z)["trece"] and not CLIM.dovada(P(40, -1, -5), 1000, 1000 + 9 * Z)["trece"]
    assert not CLIM.dovada(P(40, 3, 5), 1000, 1000 + 9 * Z)["trece"] and not CLIM.dovada([[1000 + i, 40 * (-1) ** i + 1, 0] for i in range(40)], 1000, 1000 + 9 * Z)["trece"] and CLIM.dovada([], 1000, 1000) == {"n": 0, "zile": 0.0, "plus": 0, "net": 0, "martor": 0, "t": 0.0, "trece": False}
    assert CLIM.dovada(P(40, 6, 0), 1020, 1020 + 9 * Z)["n"] == 20      # ce a fost înainte de trecerea pe hârtie nu se numără

    L = LumeClaude(4)
    L.cere(L.hot("PF_DUSD"))                                 # cu bani, dinainte
    spuse = []
    L.casa.reg.eveniment = lambda t, fel, text: spuse.append((fel, text))
    L.cl.soc.update(n=26, plus=6, usd=-800.0, martor=[10, -400.0, -9.0])
    L.casa.minut(L.t)
    assert L.cl.fara_bani == {"de_la": L.cl.fara_bani["de_la"], "n": 26, "plus": 6, "usd": -800.0} and spuse == [("claude", "Claude lucrează de acum pe hârtie. Cu bani a încheiat 26 de tranzacții, 6 pe plus, −800 USD, mai slab decât aceleași tranzacții cu sensul tras la sorți.")]
    x0, comis = L.vii()["PF_DUSD"], L.cont.net_total("claude")
    L.cere(L.hot(), L.hot("PF_BUSD", "SHORT"))
    assert set(L.vii()) == {"PF_DUSD"} and {v["piata"]: v["sens"] for v in L.cl.hartii.values()} == {"PF_AUSD": 1, "PF_BUSD": -1} and L.vii()["PF_DUSD"] is x0 and abs(L.cont.net_total("claude") - comis) < 0.05 and not L.cl.trimise.get("h2")
    h = next(v for v in L.cl.hartii.values() if v["piata"] == "PF_AUSD")
    assert egal(h["pret"], 100.05) and h["usd"] == 3000 and L.cl.martori["h2"]["pret"] in (100.05, 99.95)      # la prețul de cumpărare, ca o intrare adevărată
    E = L.cl.ecran()
    assert E["hartie"]["n"] == 0 and E["hartie"]["trebuie"] == 40 and E["hartie"]["cu_bani"] == {"n": 26, "plus": 6, "usd": -800.0} and E["text"].startswith("Lucrează pe hârtie, fără bani din cont.") and "cu bani mai sunt 3.000 USD, o poziție de dinainte" in E["text"].replace("2.999", "3.000"), E["text"]
    assert [bool(p.get("hartie")) for p in sorted(E["pozitii"], key=lambda p: p["piata"])] == [True, True, False] and E["loc"]["pozitii"] == 3 and 8990 < E["loc"]["usd"] < 9010 and 2990 < E["loc"]["cu_bani_usd"] < 3010
    q = next(p for p in E["pozitii"] if p["piata"] == "PF_AUSD")
    assert -6.1 < q["net"] < -5.9 and q["stop"] == 98.049 and q["tinta"] == 104.052 and q["levier"] is None      # intrarea, ieșirea și spreadul se plătesc și pe hârtie
    # aceleași refuzuri: a doua poziție pe aceeași piață, plafonul de poziții, suma
    L.cere(L.hot(sens="SHORT"))
    assert L.nu() == "ai deja o poziție pe piața asta"
    # stopul, ținta la SHORT, ieșirea cerută
    n0, usd0 = L.cl.soc["n"], L.cl.soc["usd"]
    L.pret("PF_AUSD", 97.9)
    L.pana(2000)
    r = L.cl.inchise[-1]
    assert r["hartie"] and r["iesire"] == "stop" and r["piata"] == "PF_AUSD" and -72 < r["net"] < -66 and "h2" not in L.cl.hartii
    L.pret("PF_BUSD", 95.9)
    L.pana(2000)
    r = L.cl.inchise[-1]
    assert r["hartie"] and r["iesire"] == "tinta" and r["sens"] == "SHORT" and 116 < r["net"] < 119 and L.cl.soc["n"] == n0 and L.cl.soc["usd"] == usd0 and egal(L.cl.net_hartie, sum(x["net"] for x in L.cl.inchise if x.get("hartie")), 0.02)
    L.cere(L.hot("PF_CUSD"))
    L.cere(inchide=["PF_CUSD"])
    r = L.cl.inchise[-1]
    assert r["hartie"] and r["iesire"] == "cerut" and r["piata"] == "PF_CUSD" and not L.cl.hartii and egal(r["net"], L.cl._net_martor({"usd": 3000, "sens": 1, "pret": 100.05, "fin": 0}, 99.95, TAKER), 0.02)
    # poziția veche, cu bani, se închide după regulile ei și se numără la bani
    L.cere(inchide=["PF_DUSD"])
    assert not L.vii() and L.cl.soc["n"] == n0 + 1 and not L.cl.inchise[-1].get("hartie")
    # elevul rămâne cu bani și se ține aparte
    L.cere({**L.hot("PF_CUSD", usd=1500), "id": "elev-7"})
    assert set(L.vii()) == {"PF_CUSD"} and not L.cl.hartii and "elev-7" not in L.cl.martori
    n1 = L.cl.soc["n"]
    L.cere(inchide=["PF_CUSD"])
    assert L.cl.soc["n"] == n1 and L.cl.al_elevului[0] == 1 and L.cl.al_elevului[2] < 0 and L.cl.ecran()["socoteala"]["elev"][0] == 1
    # pierderea maximă pe zi e și pe hârtie, dar nu îl oprește pe elev
    L.cl.net_hartie -= 700
    L.pana(1000)
    L.cere(L.hot("PF_CUSD"))
    assert L.nu() == "azi ai ajuns la −500 USD; deschizi din nou mâine" and L.cl.ecran()["loc"]["oprit_azi"] and L.cl.ecran()["loc"]["azi_usd"] < -600
    L.cere({**L.hot("PF_CUSD", usd=1500), "id": "elev-8"})
    assert set(L.vii()) == {"PF_CUSD"}
    # repornirea și o viață nouă nu pierd nimic de pe hârtie
    L.cl.zi["oprit_hartie"] = False
    L.cl.zi["hartie0"] = L.cl.net_hartie
    L.cere(L.hot("PF_BUSD"))
    s = json.loads(json.dumps(L.casa.stare()))
    N = LumeClaude(4)
    N.t, N.d, N.f, N.scris, N.nr = L.t, L.d, L.f, L.scris, L.nr
    N.casa.jucatori.clear()
    N.pune_jucatorul()
    N.casa.reia(s, N.t)
    N.pret("PF_BUSD", 95.9)                                  # prețul de dinaintea opririi
    N.pana(3000)
    assert N.cl.fara_bani == L.cl.fara_bani and set(N.cl.hartii) == set(L.cl.hartii) != set() and N.cl.net_hartie == L.cl.net_hartie and N.cl.al_elevului == L.cl.al_elevului and not N.erori
    N.cl.viata_noua(N.t)
    assert set(N.cl.hartii) == set(L.cl.hartii) and set(N.cl.martori) >= set(N.cl.hartii)
    # dovada: 40 de perechi, 7 zile, pe plus, peste martor → tranzacțiile noi au din nou bani, iar judecata pornește de la zero
    t0 = L.cl.fara_bani["de_la"] = L.t // 1000 - 8 * 86400
    L.cl.perechi = [[t0 + i, 6 + i % 3, i % 2] for i in range(40)]
    L.casa.minut(L.t)
    assert L.cl.fara_bani is None and L.cl.soc_bani["n"] == L.cl.soc["n"] and "dreptul la bani" in spuse[-1][1] and L.cl.ecran()["hartie"] is None
    L.cere(L.hot("PF_AUSD"))
    assert "PF_AUSD" in L.vii() and not L.erori
    L.casa.minut(L.t)
    assert L.cl.fara_bani is None                            # pierderile vechi nu îl trimit înapoi


def test_claude_in_proces():
    """Drumul întreg, cu amândouă capetele adevărate: contul scrie tabelul, Dirijorul trece hotărârea în fișier, contul o deschide, iar Claude o vede în raport."""
    from pariuai.dirijor import trader
    from pariuai.dirijor.baza import Baza
    assert "claude" in proces.JUCATORI
    d = dosar()
    P, C = proces_mic(d)
    P._jucatori_din_module(("claude",))
    j, p = P.casa.jucatori["claude"], P.piete["PF_BUSD"]
    j.ceas_pc = lambda: C.t / 1000
    j.la_bursa = {"PF_BUSD": {"volum_usd": 3e6, "categorie": "xStocks"}, "PF_CUSD": {"volum_usd": 9e4}}
    p.finantare_ora = 1e-5
    ora = lambda: next(r[3] for r in j.tabel() if r[0] == "PF_BUSD")
    assert ora() is None                                     # nici lumânări, nici o oră de prețuri
    p.incalzeste({m: 100.0 for m in range(1000, 1060)}, None)
    p.ora_pret.extend([101.0] * 3)                           # la trei minute după pornire se știe deja cât s-a mișcat într-o oră, din lumânări
    assert ora() == 1.0
    p.ora_pret.clear()
    p.ora_pret.extend([100.0] * 60 + [101.0])
    P.casa.minut(C.t)
    B = Baza(d / "dirijor")
    nota = trader.primeste(B, d, {"tranzactii": [{"piata": "A", "sens": "LONG", "usd": 2000, "stop_pct": 2, "tinta_pct": 3, "orizont_ore": 5, "incredere": 0.55, "motiv": "urcă pe volum"}, {"piata": "Q"}], "inchide": []}, C.t / 1000)
    assert nota == ["tranzacție: A LONG 2.000 USD", "tranzacție refuzată, Q: piața nu e în tabel"] and trader.scrie(B, d / "dirijor", C.t / 1000)
    for _ in range(4):
        C.t += 1000
        P.casa.bursa.pana_la(C.t)
        P.casa.secunda(C.t)
    P.casa.minut(C.t)
    P.scrie(C.t)
    t = json.loads((d / "curajos" / "piete_acum.json").read_text(encoding="utf-8"))
    R = {r[0]: dict(zip(t["coloane"], r)) for r in t["randuri"]}
    assert t["scris_la"] == C.t // 1000 and set(R) == set(P.piete) and R["PF_BUSD"] == {"piata": "PF_BUSD", "clasa": "actiuni", "pret": 100.0, "h1_pct": 1.0, "volum_usd": 3e6, "spread_pb": 10.0, "finantare_zi_pct": 0.024, "directia_usd": None, "se_poate": 1}
    assert R["PF_CUSD"]["se_poate"] == 0 and R["PF_AUSD"]["h1_pct"] is None      # volum prea mic; încă nu e o oră de prețuri
    s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
    c = next(x for x in s["jucatori"] if x["id"] == "claude")
    q = c["pozitii"][0]
    assert q["piata"] == "PF_AUSD" and q["sens"] == "LONG" and 1998 <= q["usd"] <= 2000 and q["motiv"] == "urcă pe volum" and egal(q["stop"], 98.049) and egal(q["tinta"], 103.0515) and q["net"] < 0 and q["levier"] <= 10 and 1999 <= c["loc"]["usd"] <= 2001
    assert any(x["jucator"] == "claude" and x["piata"] == "PF_AUSD" for x in s["pozitii"]) and set(s["intregi"]) == {"masura", "mari", "mici"} and not P.erori, list(P.erori)
    x = trader.capitole({"curajos": s}, B, None, d, C.t / 1000)
    assert "Loc: 1 din 8 poziții, 2.000 din 24.000 USD" in x and "- A LONG 1.999 USD, " in x and "stop la 2,0% (−40 USD), țintă la 3,0% (+60)" in x and "„urcă pe volum”" in x and "- Q: piața nu e în tabel." in x and "### Companii\nB|100,0|+1,0|" in x, x
    B.inchide()
    P.inchide()


def test_intregi():
    """Umplerile parțiale se strâng într-o tranzacție întreagă; cele sub 1 USD, la un loc, pe zi; după repornire și la prima pornire, din registru, aceeași listă."""
    L = Lume(3, jucatori=[Proba])
    c, I = L.cont, L.casa.intregi
    u = lambda pf, sens, pret, cant, **i: c.umplere("proba", pf, sens, pret, cant, L.t, 2, 0.0, {"de_ce": "valul", "levier": 3.0, "siguranta_pct": 60.0, **i})
    u("PF_AUSD", 1, 100.0, 4.0)
    u("PF_AUSD", 1, 99.0, 6.0)
    u("PF_AUSD", -1, 101.0, 3.0)
    assert not I.mari and not I.mici
    L.t += 60000
    u("PF_AUSD", -1, 102.0, 12.0)                            # închide și trece pe partea cealaltă: de aici începe alta
    a, = I.mari
    assert a == {"piata": "PF_AUSD", "sens": "LONG", "jucator": "proba", "usd": 994.0, "net": 23.0, "deschisa_la": T0 // 1000, "inchisa_la": T0 // 1000 + 60, "buc": 4, "levier": 3.0, "siguranta_pct": 60.0, "de_ce": "valul"}
    L.t += 1000
    u("PF_AUSD", 1, 101.9, 5.0)
    u("PF_BUSD", 1, 100.0, 1.0)
    u("PF_BUSD", -1, 100.4, 1.0)
    u("PF_CUSD", -1, 100.0, 2.0)                             # rămâne deschisă
    e = I.ecran(L.t)
    assert len(e["mari"]) == 1 and e["mici"]["n"] == 2 and e["mici"]["umpleri"] == 4 and egal(e["mici"]["net"], 0.9) and [x["sens"] for x in e["mici"]["lista"]] == ["LONG", "SHORT"] and e["mici"]["ale"] == ["proba"] and e["mici"]["lista"][1]["usd"] == 510.0
    m = e["masura"]                                          # cât aduce o poziție încheiată: aici un câștig de 23 USD și două rezultate mici
    assert m["taiate"] == 0 and len(m["ale"]) == 1 and m["ale"][0]["id"] == "proba" and (m["ale"][0]["n"], m["ale"][0]["plus"]) == (3, 3) and m["ale"][0]["praguri"] == [[20, 1, 0], [50, 0, 0], [100, 0, 0]] and m["ale"][0]["obisnuit"] < 1 and m["toate"]["n"] == 3 and m["toate"]["sub_1"] == 2 and m["toate"]["castig"] > 0 and m["toate"]["pierdere"] is None, m
    N = intregi.Intregi()
    N.reia(json.loads(json.dumps(I.stare())), None, "curajos")
    assert N.ecran(L.t) == e and N.vii == I.vii
    L.reg.scrie()
    N = intregi.Intregi()
    N.reia(None, L.reg.c, "curajos")
    g = N.ecran(L.t)
    assert g["masura"] == e["masura"], (g["masura"], e["masura"])
    assert g["mici"]["n"] == 2 and egal(g["mici"]["net"], 0.9) and {k: v for k, v in g["mari"][0].items() if k not in ("levier", "de_ce", "usd", "buc")} == {k: v for k, v in e["mari"][0].items() if k not in ("levier", "de_ce", "usd", "buc")} and g["mari"][0]["de_ce"] == "valul"
    assert I.ecran(L.t + 86400000)["mici"] == {"umpleri": 0, "n": 0, "net": 0.0, "ale": [], "lista": []}
    d = json.loads(json.dumps(I.stare()))                    # o poziție deschisă înainte să existe lista: la repornire, suma și motivul ei vin din registru
    d["mari"][0].update(usd=None, levier=None, de_ce="", buc=2)
    N = intregi.Intregi()
    N.reia(d, L.reg.c, "curajos")
    v = json.loads(json.dumps(I.stare()))                    # starea scrisă de versiunea dinainte, fără măsură: se socotește din registru
    v.pop("masura"), v.pop("taiate")
    K = intregi.Intregi()
    K.reia(v, L.reg.c, "curajos")
    assert K.ecran(L.t)["masura"] == e["masura"] and len(K.mari) == 1
    # o viață nouă cerută taie poziția rămasă: nu intră în măsură, nici pe viu, nici din registru; o golire adevărată intră
    from pariuai.curajos.casa import VIATA
    assert VIATA["cerut"].startswith(intregi.CERUTA) and not VIATA["golit"].startswith(intregi.CERUTA)
    L.casa.sfarsit(L.t, "cerut")
    assert I.ecran(L.t)["masura"] == {**e["masura"], "taiate": 1} and not I.taiem
    u("PF_AUSD", 1, 100.0, 4.0)
    L.casa.sfarsit(L.t, "golit")
    s = I.ecran(L.t)["masura"]
    assert s["taiate"] == 1 and s["ale"][0]["n"] == 4
    L.reg.scrie()
    K = intregi.Intregi()
    K.reia(None, L.reg.c, "curajos")
    assert K.ecran(L.t)["masura"] == s, (K.ecran(L.t)["masura"], s)
    assert N.mari[0]["usd"] == g["mari"][0]["usd"] > 900 and (N.mari[0]["buc"], N.mari[0]["de_ce"], N.mari[0]["levier"]) == (g["mari"][0]["buc"], g["mari"][0]["de_ce"], g["mari"][0]["levier"]), (N.mari[0], g["mari"][0])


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
