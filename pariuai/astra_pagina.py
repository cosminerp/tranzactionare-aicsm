"""ASTRA 02 secț. 9 — datele paginii „Astra”, pe patru secțiuni: Decizii, Birouri și lecții, Rezultate, Sistem.

Numai citire din baza proprie Astra, din fișierele ei de rezultate și din partiția M26 a zilei (pentru ultima prognoză).
Nicio cerere externă, nimic plătit, nimic din cheie. Ce nu s-a măsurat se întoarce explicit ca „nemăsurat”.
Paginare: `pagina` de la 1, `marime` 10–200.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import astra_baza

NEMASURAT = "nemăsurat"
NUME_ACT = {"LONG_SIM": "LONG", "SHORT_SIM": "SHORT", "ASTEAPTA": "așteaptă", "REFUZA": "refuză", "INDISPONIBIL": "indisponibil"}
# ce trăsături din dosar vin de la fiecare birou (după numele lor în M26)
BIROU_TRASATURI = {
    "trend": ("r1", "r5", "r15", "r60", "piata_r60"),
    "relatii": ("btc_r60", "rel_btc", "lider_r15_lag", "dispersie"),
    "revenire": ("compresie", "rv60"),
    "stiri": ("stiri_n", "stiri_ton", "anomalii_1h"),
    "ml": ("p_sus_mare", "p_jos_mare", "p_crestere", "q10", "q25", "q50", "q75", "q90", "incertitudine", "p_salt"),
    "executie": ("spread_pb", "spread_rel", "carte", "activ", "vol_rel", "cost_estimat_dus_intors_pb", "prag_miscare_mare_pb"),
    "maestri": (), "kronos": (), "istoric": (),
}
ELEV_BIROU = {"E03_trend": "trend", "E08_btc": "relatii", "E04_volatilitate": "executie", "E05_model": "ml", "E09_stiri": "stiri",
              "E01_martor": "stiri", "E02_instruit": "stiri"}


def _ro(t) -> str | None:
    return time.strftime("%d.%m %H:%M", time.gmtime(float(t) + 7200)) if t else None


def _pag(rows: list, pagina, marime) -> dict:
    try:
        pagina = max(1, int(pagina)); marime = min(200, max(10, int(marime)))
    except (TypeError, ValueError):
        pagina, marime = 1, 50
    return {"total": len(rows), "pagina": pagina, "marime": marime, "pagini": max(1, -(-len(rows) // marime)),
            "randuri": rows[(pagina - 1) * marime: pagina * marime]}


def _ultim_rezultat(c, pid: str):
    r = c.execute("SELECT stare, intrare, iesire, net_pb, net_usd, cost FROM rezultat WHERE pozitie_id=? ORDER BY revizie DESC LIMIT 1", (pid,)).fetchone()
    if not r: return None
    return {"stare": r[0], "intrare": json.loads(r[1]) if r[1] else None, "iesire": json.loads(r[2]) if r[2] else None, "net_pb": r[3], "net_usd": r[4],
            "cost": json.loads(r[5]) if r[5] else None}


def _maturitate(rz) -> str:
    if rz is None: return "fără poziție"
    s = str(rz["stare"])
    if s == "REALIZAT": return "închis"
    if s.startswith("NECUNOSCUT: poziția e deschisă"): return "deschis"
    return "necunoscut"


# ---- Decizii ------------------------------------------------------------------------------------------------------------------
def decizii(data_dir, filtre: dict, pagina=1, marime=50) -> dict:
    c = astra_baza.citire(data_dir)
    if c is None: return {"sursa": "registrul real Astra", **_pag([], pagina, marime)}
    acum = time.time(); ore = {"24h": 24, "72h": 72, "14z": 336}.get(filtre.get("perioada") or "72h", 72)
    rows = []
    try:
        for ins_id, E in c.execute("SELECT id, E FROM instantaneu WHERE E >= ? ORDER BY E DESC", (acum - ore * 3600,)).fetchall():
            cer = c.execute("SELECT id, stare, cod FROM cerere WHERE instantaneu_id=? AND furnizor != 'sintetic-1' ORDER BY creat_la LIMIT 1", (ins_id,)).fetchone()
            ast = {cid: (a, json.loads(corp) if corp else None) for cid, a, corp in c.execute("SELECT case_id, actiune, corp FROM decizie_astra WHERE cerere_id=?", (cer[0],))} if cer else {}
            for cid, sim, act, motiv in c.execute("SELECT case_id, simbol, actiune, motiv FROM decizie_locala WHERE instantaneu_id=? ORDER BY case_id", (ins_id,)):
                rz = _ultim_rezultat(c, f"{ins_id}/local/{cid}") if act in ("LONG_SIM", "SHORT_SIM") else None
                a, corp = ast.get(cid, (None, None))
                astra = NUME_ACT.get(a, a) if a else ("neîntrebat" if not cer or cer[1] == "fara_apel" else cer[1])
                dez = bool(a) and a in NUME_ACT and a != act and a != "INDISPONIBIL"
                birou = (corp or {}).get("birou_destinatar")
                rows.append({"id": f"{ins_id}|{cid}", "E": E, "ora": _ro(E), "instrument": sim, "tai": NUME_ACT.get(act, act), "astra": astra,
                             "motiv": ((corp or {}).get("argument_scurt") or motiv or (cer[2] if cer and not a else None)), "dezacord": dez, "birou": birou,
                             "pret_accesibil": (rz or {}).get("intrare", {}).get("pret") if rz and rz.get("intrare") else None,
                             "net_usd": rz["net_usd"] if rz and rz["stare"] == "REALIZAT" else None, "maturitate": _maturitate(rz)})
    finally:
        c.close()
    f = filtre
    if f.get("simbol"): rows = [r for r in rows if f["simbol"].upper() in r["instrument"].upper()]
    if f.get("sens"): rows = [r for r in rows if f["sens"] in (r["tai"], r["astra"])]
    if f.get("dezacord") in ("da", "nu"): rows = [r for r in rows if r["dezacord"] == (f["dezacord"] == "da")]
    if f.get("birou"): rows = [r for r in rows if r["birou"] == f["birou"]]
    if f.get("motiv"): rows = [r for r in rows if f["motiv"].lower() in (r["motiv"] or "").lower()]
    if f.get("maturitate"): rows = [r for r in rows if r["maturitate"] == f["maturitate"]]
    if f.get("rezultat") in ("plus", "minus", "zero"):
        rows = [r for r in rows if r["net_usd"] is not None and ((r["net_usd"] > 0) if f["rezultat"] == "plus" else (r["net_usd"] < 0) if f["rezultat"] == "minus" else r["net_usd"] == 0)]
    return {"sursa": "registrul real Astra (prospectiv)", "filtre": f, **_pag(rows, pagina, marime)}


def caz(data_dir, ident: str) -> dict:
    """Cronologia unui caz: instantaneul și dovezile, decizia locală înghețată, elevii, cererea, răspunsul Astra, ce s-a executat, rezultatul."""
    if "|" not in (ident or ""): return {"eroare": "identificator greșit"}
    ins_id, cid = ident.split("|", 1)
    c = astra_baza.citire(data_dir)
    if c is None: return {"eroare": "baza Astra lipsește"}
    try:
        r = c.execute("SELECT E, scris_la, dosar, versiune_model FROM instantaneu WHERE id=?", (ins_id,)).fetchone()
        if not r: return {"eroare": "caz inexistent"}
        E, scris, dosar, ver = r[0], r[1], json.loads(r[2]), r[3]
        cz = next((x for x in dosar["cazuri"] if x["case_id"] == cid), None)
        if cz is None: return {"eroare": "caz inexistent"}
        loc = c.execute("SELECT simbol, actiune, motiv, politica, inghetat_la FROM decizie_locala WHERE instantaneu_id=? AND case_id=?", (ins_id, cid)).fetchone()
        el = c.execute("SELECT v, ts FROM masurare WHERE k=?", (f"elevi_decizie:{ins_id}",)).fetchone()
        cer = c.execute("SELECT id, stare, cod, cost_usd, latenta_ms, creat_la, actualizat_la, consum FROM cerere WHERE instantaneu_id=? AND furnizor != 'sintetic-1' ORDER BY creat_la LIMIT 1", (ins_id,)).fetchone()
        da = c.execute("SELECT actiune, valid, motiv, corp, scris_la FROM decizie_astra WHERE cerere_id=? AND case_id=?", (cer[0], cid)).fetchone() if cer else None
        poz = []
        for pid, sens, t in c.execute("SELECT id, sens, scris_la FROM pozitie_virtuala WHERE E=? AND case_id=? AND (cerere_id=? OR cerere_id=?)",
                                      (E, cid, f"{ins_id}/local", cer[0] if cer else "-")):
            poz.append({"cine": "aplicația" if "/local/" in pid else "Astra", "sens": "LONG" if sens > 0 else "SHORT", "decis_la": _ro(t), "rezultat": _ultim_rezultat(c, pid)})
    finally:
        c.close()
    corp = json.loads(da[3]) if da and da[3] else None
    citate = set((corp or {}).get("evidence_ids") or [])
    cron = [{"ora": _ro(E), "ce": f"cohorta M26 ({ver}) — prognoza emisă la ora exactă"},
            {"ora": _ro(scris), "ce": "instantaneul validat scris; decizia aplicației înghețată: " + NUME_ACT.get(loc[1], loc[1]) + (f" ({loc[2]})" if loc[2] else "")}]
    if el: cron.append({"ora": _ro(el[1]), "ce": "elevii au decis din punctul lor de control: " + json.dumps(json.loads(el[0]).get("decizii", {}).get(cid, {}), ensure_ascii=False)})
    if cer: cron.append({"ora": _ro(cer[5]), "ce": f"Astra: {cer[1]}" + (f" — {cer[2]}" if cer[2] else "") + (f", {cer[4]} ms, {cer[3]:.4f} USD" if cer[4] and cer[3] is not None else "")})
    if da: cron.append({"ora": _ro(da[4]), "ce": "răspuns Astra: " + NUME_ACT.get(da[0], da[0]) + ("" if da[1] else f" (respins la validare: {da[2]})")})
    for p in poz:
        rz = p["rezultat"] or {}
        if rz.get("intrare"): cron.append({"ora": _ro(rz["intrare"].get("t")), "ce": f"{p['cine']} {p['sens']}: intrare la {rz['intrare'].get('pret')}"})
        if rz.get("iesire") and rz["iesire"].get("t"): cron.append({"ora": _ro(rz["iesire"]["t"]), "ce": f"{p['cine']}: ieșire la {rz['iesire'].get('pret')}, net {rz.get('net_usd')} USD"})
    return {"id": ident, "ora": _ro(E), "instrument": loc[0], "politica_locala": loc[3], "cronologie": cron,
            "dovezi": [{**d, "citata_de_astra": d["id"] in citate} for d in cz["dovezi"]], "lipsuri": cz.get("lipsuri", []),
            "astra": {"actiune": NUME_ACT.get(da[0], da[0]) if da else None, "argument": (corp or {}).get("argument_scurt"), "contraargument": (corp or {}).get("contraargument"),
                      "invalidare": (corp or {}).get("invalidation_id"), "conditie": (corp or {}).get("condition_id"), "birou": (corp or {}).get("birou_destinatar"),
                      "date_lipsa": (corp or {}).get("date_lipsa")} if da else None,
            "pozitii": poz}


# ---- Birouri și lecții --------------------------------------------------------------------------------------------------------
def birouri(data_dir) -> dict:
    from . import astra_lectii, astra_m41
    c = astra_baza.citire(data_dir); lectii, cazuri_noi = [], {}
    cl = astra_m41.clasament(data_dir) or {}; cp = astra_m41.comparatie(data_dir) or {}
    if c is not None:
        try:
            for lid, birou, creat, sursa, corp in c.execute("SELECT id, birou, creat_la, sursa, corp FROM lectie ORDER BY creat_la"):
                st = [{"ora": _ro(t), "stare": s, "motiv": m} for t, s, m in c.execute("SELECT ts, stare, motiv FROM lectie_stare WHERE lesson_id=? ORDER BY ts", (lid,))]
                x = json.loads(corp)["contract"]
                n = c.execute("SELECT COUNT(*) FROM instantaneu WHERE scris_la > ?", (creat,)).fetchone()[0]
                lectii.append({"id": lid, "birou": birou, "creata": _ro(creat), "sursa": sursa, "elev": x["agent_tinta"], "ipoteza": x["ipoteza"],
                               "exemplu": x["cazuri_pro"], "contraexemplu": x["cazuri_contra"], "ce_s_a_modificat": f"{x['operator_id']}: {x['feature_id']}",
                               "criteriu_succes": x["criteriu_succes"], "criteriu_infirmare": x["criteriu_infirmare"], "expira": x["expirare"],
                               "stari": st, "cazuri_noi_de_la_lectie": n})
        finally:
            c.close()
    mvi = cl.get("martor_vs_instruit"); var = (cp.get("variante") or {})
    elevi = {x["elev"]: x for x in cl.get("elevi", [])}
    out = []
    for b in astra_lectii.BIROURI:
        tr = BIROU_TRASATURI.get(b, ())
        ev = [e for e, bb in ELEV_BIROU.items() if bb == b]
        out.append({"birou": b, "a_furnizat": list(tr) if tr else NEMASURAT, "elevi": [{"elev": e, "nume": elevi[e]["nume"], "loc": elevi[e]["loc"], "net_usd": elevi[e]["net_usd_total"]}
                                                                                for e in ev if e in elevi],
                    "lectii": [x for x in lectii if x["birou"] == b],
                    "a_transmis": [f"lecția {x['id']} → {x['elev']}" for x in lectii if x["birou"] == b]})
    return {"sursa": "registrul real Astra + clasamentul elevilor", "birouri": out, "profesor": astra_lectii.PROFESOR,
            "cu_si_fara_lectie": {"istoric": mvi or NEMASURAT,
                                  "prospectiv": {"D_instruit_usd_pe_zi": (var.get("D") or {}).get("net_usd_pe_zi"), "D_geaman_usd_pe_zi": (var.get("D_geaman") or {}).get("net_usd_pe_zi")}}}


# ---- Rezultate ----------------------------------------------------------------------------------------------------------------
def rezultate(data_dir) -> dict:
    from . import astra_m41
    cp = astra_m41.comparatie(data_dir)
    if not cp: return {"sursa": "comparatia preînregistrată", "stare": NEMASURAT}
    cp = {k: v for k, v in cp.items() if k not in ("cazuri", "oportunitati_ultimele")}
    return {"sursa": "comparatia preînregistrată (registrul real, prospectiv)", **cp}


def rezultate_cazuri(data_dir, varianta: str, pagina=1, marime=50) -> dict:
    from . import astra_m41
    cp = astra_m41.comparatie(data_dir) or {}
    rows = list(reversed(cp.get("cazuri", [])))
    if varianta in ("A", "A2", "B", "C", "D", "D_geaman"):
        rows = [r for r in rows if isinstance(r.get(varianta), (int, float))]
    elif varianta == "refuzuri":
        rows = [r for r in rows if r.get("refuz") is not None]
    return {"varianta": varianta, **_pag(rows, pagina, marime)}


# ---- Sistem -------------------------------------------------------------------------------------------------------------------
_CPU_PROC = None
_CPU_PC = None


def _resurse() -> dict:
    """CPU și RAM: procesul aplicației separat de totalul PC. Fără măsurătoare: „nemăsurat”. GPU/VRAM: numai dacă s-ar măsura."""
    global _CPU_PROC, _CPU_PC
    o = {"cpu_proces_pct": NEMASURAT, "ram_proces_mb": NEMASURAT, "cpu_pc_pct": NEMASURAT, "ram_pc_pct": NEMASURAT, "ram_pc_total_mb": NEMASURAT,
         "gpu": NEMASURAT, "vram": NEMASURAT, "nota_gpu": "nicio măsurătoare locală; calculul lui Astra se face în cloud, nu pe placa video a stației"}
    try:
        import psutil  # type: ignore
        p = psutil.Process(os.getpid())
        o.update(cpu_proces_pct=p.cpu_percent(interval=None), ram_proces_mb=round(p.memory_info().rss / 1e6, 1), cpu_pc_pct=psutil.cpu_percent(interval=None))
        vm = psutil.virtual_memory(); o.update(ram_pc_pct=vm.percent, ram_pc_total_mb=round(vm.total / 1e6))
        return o
    except Exception:  # noqa: BLE001
        pass
    acum, cpu = time.monotonic(), time.process_time()
    if _CPU_PROC: o["cpu_proces_pct"] = round(100 * (cpu - _CPU_PROC[1]) / max(1e-6, acum - _CPU_PROC[0]) / max(1, os.cpu_count() or 1), 1)
    _CPU_PROC = (acum, cpu)
    try:
        from .sanatate_m24 import _memorie_mb
        m = _memorie_mb(); o["ram_proces_mb"] = m if m is not None else NEMASURAT
    except Exception:  # noqa: BLE001
        pass
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class MEM(ctypes.Structure):
                _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEM(); m.dwLength = ctypes.sizeof(MEM)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                o.update(ram_pc_pct=m.dwMemoryLoad, ram_pc_total_mb=round(m.ullTotalPhys / 1e6))
            idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
                f = lambda x: (x.dwHighDateTime << 32) | x.dwLowDateTime  # noqa: E731
                cur = (f(idle), f(kern), f(user))
                if _CPU_PC:
                    di, dk, du = (cur[i] - _CPU_PC[i] for i in range(3))
                    if dk + du > 0: o["cpu_pc_pct"] = round(100 * (dk + du - di) / (dk + du), 1)
                _CPU_PC = cur
        except Exception:  # noqa: BLE001
            pass
    return o


def _perc(v: list, q: float):
    if not v: return NEMASURAT
    s = sorted(v); return s[min(len(s) - 1, int(q * len(s)))]


def sistem(data_dir) -> dict:
    from . import astra_m41
    acum = time.time(); c = astra_baza.citire(data_dir); o = {"sursa": "baza Astra + procesul aplicației", "acum": acum}
    if c is not None:
        try:
            zi = astra_baza.zi_utc(acum)
            o["coada"] = {"cohorte_fara_rezultat": c.execute("SELECT COUNT(*) FROM instantaneu i WHERE NOT EXISTS (SELECT 1 FROM masurare m WHERE m.k = 'maturat:' || i.id)").fetchone()[0],
                          "pozitii_deschise": c.execute("SELECT COUNT(*) FROM pozitie_virtuala p WHERE NOT EXISTS (SELECT 1 FROM rezultat r WHERE r.pozitie_id = p.id AND r.revizie >= 1)").fetchone()[0]}
            u = c.execute("SELECT E, scris_la FROM instantaneu ORDER BY E DESC LIMIT 1").fetchone()
            o["ultima_cohorta"] = {"ora": _ro(u[0]), "scrisa": _ro(u[1])} if u else NEMASURAT
            intarz = [s - E for E, s in c.execute("SELECT E, scris_la FROM instantaneu WHERE E >= ?", (acum - 86400,))]
            o["intarziere_instantaneu_s"] = {"mediana": round(_perc(intarz, 0.5), 1) if intarz else NEMASURAT, "max": round(max(intarz), 1) if intarz else NEMASURAT}
            ore = {}
            for (t,) in c.execute("SELECT r.disponibil_la FROM rezultat r WHERE r.revizie >= 1 AND r.stare = 'REALIZAT' AND r.disponibil_la >= ?", (acum - 86400,)):
                h = _ro(t // 3600 * 3600); ore[h] = ore.get(h, 0) + 1
            o["rezultate_mature_pe_ora"] = ore or NEMASURAT
            lat = [x for (x,) in c.execute("SELECT latenta_ms FROM cerere WHERE furnizor != 'sintetic-1' AND latenta_ms IS NOT NULL")]
            o["latenta_astra_ms"] = {"p50": _perc(lat, .5), "p95": _perc(lat, .95), "p99": _perc(lat, .99), "n": len(lat)}
            o["apeluri_azi"] = dict(c.execute("SELECT stare, COUNT(*) FROM cerere WHERE zi=? AND furnizor != 'sintetic-1' GROUP BY stare", (zi,)).fetchall())
            o["erori"] = [{"ora": _ro(t), "stare": s, "cod": cod} for t, s, cod in c.execute("SELECT actualizat_la, stare, cod FROM cerere WHERE stare IN ('incert','esuat','eliberat') ORDER BY actualizat_la DESC LIMIT 10")]
            tok_i = tok_o = 0
            for (x,) in c.execute("SELECT consum FROM cerere WHERE consum IS NOT NULL AND furnizor != 'sintetic-1'"):
                try:
                    j = json.loads(x); tok_i += int(j.get("input_tokens") or 0); tok_o += int(j.get("output_tokens") or 0)
                except (ValueError, TypeError):
                    pass
            o["tokeni"] = {"intrare": tok_i, "iesire": tok_o}
            st = astra_m41.stare(data_dir); ch = astra_baza.cheltuit_azi(c, zi)
            o["buget"] = {"plafon_usd_pe_zi": st["plafon_usd_pe_zi"], "cheltuit_azi_usd": round(ch, 6), "ramas_usd": round(max(0.0, st["plafon_usd_pe_zi"] - ch), 6)}
            o["cotatii_capturate_24h"] = c.execute("SELECT COUNT(*) FROM cotatie WHERE sec >= ?", (int(acum - 86400),)).fetchone()[0]
        finally:
            c.close()
    cl = astra_m41.clasament(data_dir) or {}
    o["antrenare"] = {"ultima": cl.get("rulare"), "cazuri": cl.get("cazuri", NEMASURAT), "exemple_pe_secunda": cl.get("exemple_pe_secunda", NEMASURAT)}
    o["ultima_prognoza_m26"] = _ultima_prognoza(Path(data_dir) / "m26")
    o["resurse"] = _resurse()
    return o


def _ultima_prognoza(m26: Path):
    import sqlite3
    from contextlib import closing
    f = m26 / "zi" / f"{time.strftime('%Y-%m-%d', time.gmtime())}.db"
    if not f.exists(): return NEMASURAT
    try:
        with closing(sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=3)) as c:
            r = c.execute("SELECT MAX(minut), MAX(emis_la) FROM prognoza").fetchone()
    except sqlite3.Error:
        return NEMASURAT
    return {"minut": _ro(r[0]), "emisa": _ro(r[1]), "intarziere_s": round(time.time() - r[1], 1) if r and r[1] else NEMASURAT} if r and r[0] else NEMASURAT
