"""Verdictul probei, după protocolul scris înainte de pornire. Rulează singur, în alt proces, o dată pe zi după 00:00 UTC (`python -m pariuai.plasa.verdict --dosar date/plasa`):
întâi trece zilele încheiate prin simulatorul studiului, apoi socotește criteriile și scrie `verdict.json`. Citește registrul probei, nu îl schimbă."""
from __future__ import annotations

import argparse
import calendar
import json
import math
import os
import sys
import time
from pathlib import Path

from . import comparatie
from .protocol import incarca
from .registru import citire


def nw(x, L=3):
    """Media și t, cu erori Newey-West pe 3 zile (ca în studiu)."""
    n = len(x)
    if n < 5:
        return (sum(x) / n if n else 0.0), None
    m = sum(x) / n
    e = [a - m for a in x]
    v = sum(a * a for a in e) / n
    for i in range(1, L + 1):
        v += 2 * (1 - i / (L + 1)) * sum(a * b for a, b in zip(e[i:], e[:-i])) / n
    return m, m / math.sqrt(max(v, 1e-18) / n)


def pe_intrari(umpleri, marcaje) -> list:
    """Câștigul fiecărei intrări, în ordinea lor: ieșirile se împart primei intrări rămase deschise (FIFO), pe fiecare piață; ce e încă deschis se evaluează la marcaj.
    umpleri: (piata, sens, pret, cant, comision) în ordinea timpului. Suma = netul fără finanțare."""
    o, deschise = [], {}
    for pf, sens, pret, cant, com in umpleri:
        coada, rest, fee = deschise.setdefault(pf, []), cant, com / cant if cant else 0.0
        while rest > 1e-12 and coada and coada[0][1] != sens:
            i = coada[0]
            q = min(rest, i[3])
            o[i[0]] += i[1] * (pret - i[2]) * q - fee * q
            i[3] -= q
            rest -= q
            if i[3] <= 1e-12:
                coada.pop(0)
        if rest > 1e-12:
            o.append(-fee * rest)
            coada.append([len(o) - 1, sens, pret, rest])
    for pf, coada in deschise.items():
        for i, sens, pret, q in coada:
            o[i] += sens * ((marcaje.get(pf) or pret) - pret) * q
    return o


def socoteste(reg, sim, prot: dict, pana_la: str | None = None) -> dict:
    """Toate criteriile, din registru. `pana_la`: prima zi care nu intră (implicit: ziua de azi, neîncheiată)."""
    V, L = prot["verdict"], prot["limite"]
    pana_la = pana_la or time.strftime("%Y-%m-%d", time.gmtime())
    num = json.loads((reg.execute("SELECT valoare FROM stare WHERE cheie='numaratoare'").fetchone() or ["null"])[0]) or {"nr": 1, "de_la": 0}
    de_la = time.strftime("%Y-%m-%d", time.gmtime(num["de_la"] / 1000))      # numai zilele numărătorii de acum; cele dinainte rămân în bază, la conturile cu „@”
    aco = {r[0]: r[1] for r in reg.execute("SELECT zi, 1.0 * SUM(ms_total - ms_fara_date) / COUNT(*) / 86400000.0 FROM acoperire WHERE zi<? AND zi>=? GROUP BY zi", (pana_la, de_la))}
    zile = sorted(aco)
    bune = [z for z in zile if aco[z] >= V["zi_buna_acoperire"]]
    nb = len(bune)
    marcaje = (json.loads((reg.execute("SELECT valoare FROM stare WHERE cheie='general'").fetchone() or ["{}"])[0]) or {}).get("marcaje") or {}
    sim_zile = {r[0] for r in sim.execute("SELECT DISTINCT zi FROM sim_zile")} if sim is not None else set()
    w = reg.execute("SELECT COALESCE(SUM(valuri),0), COALESCE(SUM(valuri_la_cel_mai_bun),0), COALESCE(SUM(valuri_abatere_pb),0) FROM acoperire WHERE zi<? AND zi>=?", (pana_la, de_la)).fetchone()
    R = {"valuri": {"numar": w[0], "la_cel_mai_bun_pret_pct": round(100 * w[1] / w[0], 1) if w[0] else None, "abatere_medie_pb": round(w[2] / w[0], 2) if w[0] else None},
         "zile": len(zile), "zile_bune": nb, "acoperire_medie": round(sum(aco.values()) / len(aco), 3) if aco else None, "conturi": {}}
    for cont in ("cont", "des"):                             # hotărăște numai „cont”; „des” se arată alături, ca să se vadă cât costă limita de mesaje
        net = dict(reg.execute("SELECT zi, SUM(net) FROM zile WHERE cont=? AND zi<? GROUP BY zi", (cont, pana_la)).fetchall())
        x = [net.get(z, 0.0) for z in zile]
        m, t = nw(x)
        pp = sorted(((r[0], r[1]) for r in reg.execute("SELECT piata, SUM(net) FROM zile WHERE cont=? AND zi<? GROUP BY piata", (cont, pana_la))), key=lambda a: -a[1])
        total = sum(x)
        sf = calendar.timegm(time.strptime(pana_la, "%Y-%m-%d")) * 1000
        I = pe_intrari([tuple(r) for r in reg.execute("SELECT piata, sens, pret, cant, comision FROM umpleri WHERE cont=? AND t<? ORDER BY nr", (cont, sf))], marcaje)
        jum = (sum(I[0::2]), sum(I[1::2]))
        fara2 = total - sum(max(v, 0.0) for _p, v in pp[:2])
        a = comparatie.asemanare(reg, sim, [z for z in zile if z in sim_zile], cont) if sim is not None else {}
        st = json.loads((reg.execute("SELECT valoare FROM stare WHERE cheie=?", ("cont_" + cont,)).fetchone() or ["{}"])[0])
        f = reg.execute("SELECT COALESCE(SUM(mesaje),0), COALESCE(SUM(ferestre),0), COALESCE(SUM(peste),0), COALESCE(SUM(lot_peste),0), COALESCE(MAX(max_10s),0), COALESCE(MAX(lot_max_10s),0) FROM ore WHERE cont=?", (cont,)).fetchone()
        c = {}

        def pune(nume, trece, valoare, prag):
            c[nume] = {"trece": bool(trece), "valoare": valoare, "prag": prag}
        pune("net pe zi pe plus", m > 0, round(m, 3), "> 0 USD")
        pune("dovada (t pe zile)", t is not None and t >= V["t_minim"], None if t is None else round(t, 2), f"≥ {V['t_minim']:g}")
        pune("pe plus cu fiecare jumătate din umpleri", min(jum) > 0, [round(v, 2) for v in jum], "amândouă > 0 USD")
        pune("pe plus fără cele mai bune 2 piețe", fara2 > 0, round(fara2, 2), "> 0 USD")
        A = V["asemanare"]
        ok = bool(a) and a["raport_suma"] is not None and A["raport_suma"][0] <= a["raport_suma"] <= A["raport_suma"][1] and (a["regasite_live"] or 0) >= A["regasite_live"] \
            and (a["raport_net"] is None or a["raport_net"] >= A["raport_net"])
        pune("umplerile seamănă cu simulatorul studiului", ok, {k: a.get(k) for k in ("raport_suma", "regasite_live", "raport_net")} if a else None,
             f"suma intrărilor {A['raport_suma'][0]:g}–{A['raport_suma'][1]:g} din simulator, regăsite ≥ {A['regasite_live']:g}, net ≥ {A['raport_net']:g} din simulator")
        pune("neoprit de limita de pierdere", not st.get("oprit"), (st.get("oprit") or {}).get("motiv"), f"−{L['oprire_pct']:g}%")
        k3 = sorted(x)
        R["conturi"][cont] = {"net_total_usd": round(total, 2), "net_usd_zi": round(m, 3), "t": None if t is None else round(t, 2), "zile_pe_plus_pct": round(100 * sum(v > 0 for v in x) / len(x)) if x else None,
                              "cea_mai_rea_zi_usd": round(min(x), 2) if x else None, "fara_cele_mai_bune_3_zile_usd": round(sum(k3[:-3]), 2) if len(k3) > 3 else None, "piete": len(pp), "cele_mai_bune": [[p, round(v, 2)] for p, v in pp[:3]],
                              "umpleri": len(I), "mesaje": {"total": f[0], "ferestre_10s": f[1], "peste_limita_separat": f[2], "peste_limita_in_loturi": f[3], "max_10s_separat": f[4], "max_10s_in_loturi": f[5]},
                              "asemanare": a, "criterii": c}
    C = R["conturi"]["cont"]
    pica = [n for n, v in C["criterii"].items() if not v["trece"]]
    if nb < V["intermediar_zile"]:
        h, txt = "prea devreme", f"{nb} zile bune din {V['intermediar_zile']} pentru primul verdict"
    elif nb < V["final_zile"]:
        h = "intermediar: pe minus" if C["net_usd_zi"] <= 0 else "intermediar: pe drumul bun" if (C["t"] or 0) >= V["t_intermediar"] else "intermediar: încă neclar"
        txt = f"după {nb} zile bune: {C['net_usd_zi']:.2f} USD pe zi (t {C['t'] or 0:.1f}); nu se schimbă nimic până la {V['final_zile']}"
    else:
        h = "nu trece" if pica else "trece"
        txt = f"după {nb} zile bune: {C['net_usd_zi']:.2f} USD pe zi (t {C['t'] or 0:.1f})" + (f"; nu trece la: {', '.join(pica)}" if pica else "; toate criteriile sunt îndeplinite")
    # fiecare pornire își scrie amprenta protocolului: dacă a fost înlocuit pe parcurs, verdictul o spune
    amp = []
    for (x,) in reg.execute("SELECT text FROM evenimente WHERE fel='pornire' AND t>=? ORDER BY t", (num["de_la"],)):
        try:
            v = json.loads(x).get("protocol")
        except ValueError:
            v = None
        if v and v not in amp:
            amp.append(v)
    R["protocoale"], R["numaratoare"] = amp, num["nr"]
    if len(amp) > 1:
        txt += f"; atenție: protocolul a fost schimbat pe parcurs ({len(amp)} versiuni, vezi `abateri`)"
    R.update(hotarare=h, text=txt, protocol=prot.get("amprenta"), facut_la=int(time.time()))
    return R


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--pana-la", help="prima zi care nu intră (AAAA-LL-ZZ); implicit ziua de azi, UTC")
    a = a.parse_args(argv)
    if os.name != "nt":
        os.nice(10)
    dosar, prot = Path(a.dosar), incarca()
    reg = citire(dosar)
    num = json.loads((reg.execute("SELECT valoare FROM stare WHERE cheie='numaratoare'").fetchone() or ["null"])[0]) or {"nr": 1, "de_la": 0}
    sim = comparatie.deschide(dosar, num["nr"])
    azi = a.pana_la or time.strftime("%Y-%m-%d", time.gmtime())
    facute = {r[0] for r in sim.execute("SELECT DISTINCT zi FROM sim_zile")}
    for (zi,) in reg.execute("SELECT DISTINCT zi FROM acoperire WHERE zi<? AND zi>=? ORDER BY zi", (azi, time.strftime("%Y-%m-%d", time.gmtime(num["de_la"] / 1000)))).fetchall():
        if zi not in facute:
            t0 = time.time()
            n = comparatie.ziua(dosar, zi, reg, sim, num["de_la"])
            print(f"simulatorul studiului, {zi}: {len(n)} piețe, {sum(n.values()):.2f} USD, {time.time() - t0:.0f} s", flush=True)
    R = socoteste(reg, sim, prot, azi)
    f = dosar / "verdict.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    for i in range(8):
        try:
            os.replace(tmp, f)
            break
        except PermissionError:                              # Windows: cineva citește fișierul chiar acum
            time.sleep(0.1 * (i + 1))
    reg.close()
    sim.close()
    print(R["hotarare"], "|", R["text"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
