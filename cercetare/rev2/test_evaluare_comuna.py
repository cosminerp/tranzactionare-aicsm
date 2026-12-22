"""Audit 22.12, punctul 1: aceeași tranzacție, aceleași presupuneri → același net pentru toate brațele (< 0,000001 USD); rezultatele
native reproduse (+0,299350 / −0,301040 / −0,300000 LONG; +0,300650 / −0,298960 / −0,300000 SHORT); descompunerea se închide;
un preț mai bun decât referința dă economie; umplerea parțială raportează cantitatea ratată. python cercetare/rev2/test_evaluare_comuna.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evaluare_comuna as E

CAZ = {1: (99.98, 100.00, 100.13, 100.15), -1: (100.00, 100.02, 99.85, 99.87)}


def t01_native_reproduse():
    astept = {1: (0.299350, -0.301040, -0.300000), -1: (0.300650, -0.298960, -0.300000)}
    for s, (bi, ai, bo, ao) in CAZ.items():
        r = E.trei_brate(s, 10, bi, ai, bo, ao)
        for k, v in zip(("agent_imediat", "paper_broker", "astra"), astept[s]):
            assert abs(r["nativ"][k] - v) < 1e-6, (s, k, r["nativ"][k], v)
        assert r["nativ"]["agent_imediat"] > 0 > r["nativ"]["paper_broker"]                 # semn divergent pe aceeași tranzacție
    print("OK   rezultatele native reproduse: agentul pe plus, PaperBroker și Astra pe minus, pe aceeași tranzacție")


def t02_acelasi_regim_acelasi_net():
    for s, (bi, ai, bo, ao) in CAZ.items():
        for regim in (E.REGIM_CONSERVATOR, E.REGIM_FARA_ALUNECARE):
            c = E.comparabil(s, 10, bi, ai, bo, ao, regim["comision"], regim["alunecare"])
            assert c["identitate"]
            agent = E.nativ_agent(s, 10, bi + (0 if s > 0 else -regim["alunecare"] * (bi + ai) / 2), ai + (regim["alunecare"] * (bi + ai) / 2 if s > 0 else 0),
                                  bo - (regim["alunecare"] * (bo + ao) / 2 if s > 0 else 0), ao + (0 if s > 0 else regim["alunecare"] * (bo + ao) / 2))
            broker = E.nativ_broker(s, 10, bi, ai, bo, ao, regim["comision"], regim["alunecare"])
            assert abs(agent - c["net_usd"]) < 1e-6 and abs(broker - c["net_usd"]) < 1e-6, (s, agent, broker, c["net_usd"])
        c0 = E.comparabil(s, 10, bi, ai, bo, ao, 0.0005, 0.0)
        assert abs(c0["net_usd"] - E.nativ_agent(s, 10, bi, ai, bo, ao)) < 1e-9
    print("OK   cu aceleași presupuneri, agentul, PaperBroker și evaluarea comună dau același net (diferență < 0,000001 USD)")


def t03_descompunere_cost_cu_semn_umplere():
    bi, ai, bo, ao = CAZ[1]
    c = E.comparabil(1, 10, bi, ai, bo, ao, 0.0005, 0.0003, finantare_usd=-0.02)
    d = c["descompunere"]; assert c["identitate"] and abs(sum(d.values()) - c["net_usd"]) < 1e-9 and d["finantare"] == -0.02
    assert c["cost_cu_semn_intrare"] > 0                                                    # plătim peste mijloc la intrare
    bun = E.comparabil(1, 10, bi, ai, bo, ao, 0.0005, 0.0, mijloc_decizie=100.20)            # prețul a venit în favoarea noastră până la execuție
    assert bun["cost_cu_semn_intrare"] < 0 and bun["miscare_pana_la_executie"] < 0           # economie față de referința de la decizie
    p = E.comparabil(1, 10, bi, ai, bo, ao, 0.0005, 0.0003, cantitate_executata=4)
    assert p["cantitate_ratata"] == 6 and abs(p["net_usd"] - 0.4 * (c["net_usd"] + 0.02)) < 1e-9
    print("OK   descompunerea se închide (mijloc + spread + alunecare + comisioane + finanțare = net); preț mai bun = economie; umplere parțială cu cantitatea ratată separat")


if __name__ == "__main__":
    t01_native_reproduse(); t02_acelasi_regim_acelasi_net(); t03_descompunere_cost_cu_semn_umplere()
    print("REZULTAT: TOATE OK")
