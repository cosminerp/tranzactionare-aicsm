"""Stația de învățare (mandatul 06, prima livrare): MĂSOARĂ înainte de orice intervenție. Numai citire asupra sistemului.
  • hardware: procesor, nuclee fizice/logice, RAM, disc, placa video (nvidia-smi), interpretorul Python folosit efectiv,
    PyTorch/CUDA în ACEL interpretor (probă într-un proces separat, cu prioritate scăzută și sincronizare la cronometrare);
  • la fiecare minut: CPU total și al aplicației, RAM, memorie angajată, disc, GPU (utilizare, VRAM, temperatură), fire;
  • la zece minute: primele procese după CPU consumat — aplicația separată de restul calculatorului;
  • din oră în oră: finanțarea OFICIALĂ Kraken (publică, fără chei) pentru instrumentele suspecte, alături de ce are
    aplicația în tabela `funding`. Ratele din afara limitei publicate de Kraken (±0,50 % pe oră) sunt marcate.
Nu instalează nimic, nu schimbă drivere, nu atinge contul, cheile sau setările. Colectorul GPU este independent de arhivarea la minut."""
from __future__ import annotations

import calendar
import ctypes
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

VERSIUNE = "statie-1"
PLAFON_KRAKEN = 0.005                       # ±0,50 % pe oră (documentația publică Kraken Futures)
SUSPECTE = ["IOTX/USD:USD", "NATGAS/USD:USD", "ZIG/USD:USD", "GBP/USD:USD"]
MARTORI = ["BTC/USD:USD", "ETH/USD:USD"]
URL_FUNDING = "https://futures.kraken.com/derivatives/api/v3/historical-funding-rates"
URL_INSTR = "https://futures.kraken.com/derivatives/api/v3/instruments"
REZERVA_DISC_GB = 20.0
SCHEMA = """
CREATE TABLE IF NOT EXISTS st_cheie (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE TABLE IF NOT EXISTS st_masuratori (ts INTEGER PRIMARY KEY, cpu_total REAL, cpu_app REAL, ram_liber_gb REAL, ram_total_gb REAL, angajat_gb REAL,
  ram_app_mb REAL, disc_liber_gb REAL, gpu_util REAL, vram_folosit_mb REAL, vram_total_mb REAL, gpu_temp REAL, fire INTEGER);
CREATE TABLE IF NOT EXISTS st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
"""
_pornit = threading.Lock()
_fir = None
_fir_placa = None
ultima_placa = None  # publicare atomică pentru monitor, fără apeluri nvidia-smi suplimentare
WIN = os.name == "nt"
_FARA_FEREASTRA = 0x08000000 if WIN else 0
_SUB_NORMAL = 0x00004000 if WIN else 0


def _run(cmd, timeout=25, prioritate=0):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=_FARA_FEREASTRA | prioritate)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()[-400:]
    except Exception as e:                              # noqa: BLE001
        return -1, "", repr(e)[:300]


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


def _cpu_timpi():
    """(inactiv, total) ale sistemului, în unități de 100 ns (Windows) sau jiffies (/proc/stat)."""
    if WIN:
        i, k, u = _FT(), _FT(), _FT()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        v = lambda f: (f.hi << 32) | f.lo
        return v(i), v(k) + v(u)
    try:
        with open("/proc/stat") as f:
            p = [int(x) for x in f.readline().split()[1:8]]
        return p[3] + p[4], sum(p)
    except Exception:                                   # noqa: BLE001
        return 0, 0


class _MEM(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32), ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64), ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]


def _memorie():
    """(RAM liber GB, RAM total GB, memorie angajată GB) sau None unde nu se poate citi."""
    if WIN:
        m = _MEM(); m.dwLength = ctypes.sizeof(_MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys / 2**30, m.ullTotalPhys / 2**30, (m.ullTotalPageFile - m.ullAvailPageFile) / 2**30
    try:
        with open("/proc/meminfo") as f:
            d = {l.split(":")[0]: int(l.split()[1]) for l in f}
        return d["MemAvailable"] / 2**20, d["MemTotal"] / 2**20, d.get("Committed_AS", 0) / 2**20
    except Exception:                                   # noqa: BLE001
        return None, None, None


def _ram_app_mb():
    try:
        from .. import contabilitate_performanta as cp
        return cp._ram_mb()
    except Exception:                                   # noqa: BLE001
        return None


def _gpu():
    c, o, e = _run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"], 5)
    if c != 0 or not o:
        return {"exista": False, "motiv": e or "nvidia-smi nu răspunde"}
    p = [x.strip() for x in o.splitlines()[0].split(",")]
    if len(p) != 6:
        return {"exista": False, "motiv": "răspuns GPU incomplet"}
    f = lambda x: float(x) if x.replace(".", "", 1).isdigit() else None
    return {"exista": True, "model": p[0], "driver": p[1], "vram_total_mb": f(p[2]), "vram_folosit_mb": f(p[3]), "util": f(p[4]), "temp": f(p[5])}


def _masoara_placa():
    """Un eșec nu mută ora ultimei citiri valide și nu șterge valorile."""
    global ultima_placa
    try:
        g = _gpu()
        if (g.get("exista") and 0 <= g["util"] <= 100 and g["vram_total_mb"] > 0
                and 0 <= g["vram_folosit_mb"] <= g["vram_total_mb"]):
            ultima_placa = (time.time(), g)
            return True
    except Exception:  # driver absent, date incomplete sau expirarea comenzii
        pass
    return False


def _bucla_placa(stop):
    while not stop.is_set():
        ok = _masoara_placa()
        if stop.wait(3 if ok else 10):
            return


def porneste_placa(stop):
    global _fir_placa
    with _pornit:
        if _fir_placa is None or not _fir_placa.is_alive():
            _fir_placa = threading.Thread(target=_bucla_placa, args=(stop,), name="monitor-gpu", daemon=True)
            _fir_placa.start()
        return _fir_placa


_PROBA_TORCH = r"""
import json, time, sys
o = {"python": sys.executable}
try:
    import torch
    o.update(torch=torch.__version__, cuda_compilat=torch.version.cuda, cuda=bool(torch.cuda.is_available()), fire=torch.get_num_threads())
    if o["cuda"]:
        o.update(dispozitiv=torch.cuda.get_device_name(0), capabilitate=list(torch.cuda.get_device_capability(0)), arhitecturi=torch.cuda.get_arch_list())
        try:
            x = torch.randn(2048, 2048, device="cuda"); torch.cuda.synchronize(); t = time.perf_counter()
            for _ in range(10): y = x @ x
            torch.cuda.synchronize(); o["gpu_matmul_ms"] = (time.perf_counter() - t) * 100
            o["vram_varf_mb"] = torch.cuda.max_memory_allocated() / 2**20
        except Exception as e:
            o["eroare_kernel_gpu"] = repr(e)[:300]
    x = torch.randn(2048, 2048); t = time.perf_counter()
    for _ in range(3): y = x @ x
    o["cpu_matmul_ms"] = (time.perf_counter() - t) * 1000 / 3
except ImportError as e:
    o["torch"] = None; o["motiv"] = repr(e)[:200]
except Exception as e:
    o["eroare"] = repr(e)[:300]
print("##" + json.dumps(o))
"""


def hardware() -> dict:
    """Identificarea exactă a stației (o dată la pornire). Proba PyTorch rulează în proces separat, cu prioritate scăzută."""
    h = {"versiune": VERSIUNE, "os": platform.platform(), "procesor": platform.processor(), "nuclee_logice": os.cpu_count(), "python": sys.version.split()[0],
         "executabil": sys.executable, "fire_blas_env": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
    if WIN:
        c, o, _ = _run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json -Compress"], 40)
        try:
            h["cpu"] = json.loads(o) if c == 0 else None
        except Exception:                               # noqa: BLE001
            h["cpu"] = None
    try:
        import numpy as np
        h["numpy"] = np.__version__
        try:
            from threadpoolctl import threadpool_info
            h["blas"] = [{k: x.get(k) for k in ("internal_api", "num_threads", "version")} for x in threadpool_info()]
        except Exception:                               # noqa: BLE001
            h["blas"] = "threadpoolctl lipsește"
    except Exception:                                   # noqa: BLE001
        pass
    h["gpu"] = _gpu()
    c, o, e = _run([sys.executable, "-c", _PROBA_TORCH], 180, _SUB_NORMAL)
    try:
        h["torch"] = json.loads(o.split("##")[-1])
    except Exception:                                   # noqa: BLE001
        h["torch"] = {"eroare": e or "proba nu a răspuns"}
    return h


def _procese():
    """{(nume, pid): secunde CPU cumulate} — Windows, prin PowerShell; altundeva gol."""
    if not WIN:
        return {}
    c, o, _ = _run(["powershell", "-NoProfile", "-Command", "Get-Process | Where-Object {$_.CPU -gt 1} | Select-Object Name,Id,CPU,WS | ConvertTo-Json -Compress"], 40, _SUB_NORMAL)
    try:
        d = json.loads(o)
        return {(x["Name"], x["Id"]): (float(x["CPU"] or 0), float(x["WS"] or 0) / 2**20) for x in (d if isinstance(d, list) else [d])}
    except Exception:                                   # noqa: BLE001
        return {}


def _pune(con, cheie, val, acum):
    con.execute("INSERT OR REPLACE INTO st_cheie VALUES (?,?,?)", (cheie, json.dumps(val, ensure_ascii=False, default=str), int(acum)))
    con.commit()


_BAZA_KRAKEN = {"BTC": "XBT"}              # Kraken Futures numește bitcoinul XBT (PF_XBTUSD); [CONT] S2, 11.12


def _id_kraken(simbol):
    b = simbol.split('/')[0]
    return f"PF_{_BAZA_KRAKEN.get(b, b)}USD"


def funding_oficial(con, acum, cere=None) -> dict:
    """Ratele oficiale (absolută și relativă) pentru instrumentele suspecte și doi martori, alături de tabela aplicației."""
    if cere is None:
        import requests
        cere = lambda url, params=None: requests.get(url, params=params, timeout=20).json()
    out = {"as_of": int(acum), "plafon_oficial_pe_ora": PLAFON_KRAKEN, "instrumente": {}}
    try:
        ins = {x.get("symbol"): x for x in cere(URL_INSTR).get("instruments", [])}
    except Exception as e:                              # noqa: BLE001
        ins, out["eroare_instrumente"] = {}, repr(e)[:200]
    for s in SUSPECTE + MARTORI:
        kid, d = _id_kraken(s), {}
        try:
            rates = cere(URL_FUNDING, {"symbol": kid}).get("rates", [])
            rows = []
            for r in rates:
                ts = calendar.timegm(time.strptime(r["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")) * 1000
                rows.append((s, ts, float(r["fundingRate"]), float(r["relativeFundingRate"])))
            con.executemany("INSERT OR REPLACE INTO st_funding_oficial VALUES (?,?,?,?)", rows)
            con.commit()
            cmp_ = con.execute("SELECT COUNT(*), AVG(ABS(f.rate - o.relativ)), MAX(ABS(f.rate - o.relativ)), AVG(f.rate), AVG(o.relativ), MAX(ABS(f.rate)), MAX(ABS(o.relativ)), "
                               "SUM(ABS(f.rate) > ?), SUM(ABS(o.relativ) > ?) FROM funding f JOIN st_funding_oficial o ON o.symbol = f.symbol AND o.ts = f.ts WHERE f.symbol = ?",
                               (PLAFON_KRAKEN * 1.001, PLAFON_KRAKEN * 1.001, s)).fetchone()
            d = {"ore_oficiale": len(rows), "ore_comparate": cmp_[0], "abatere_medie_pb": None if cmp_[1] is None else cmp_[1] * 1e4, "abatere_max_pb": None if cmp_[2] is None else cmp_[2] * 1e4,
                 "media_aplicatie_pb": None if cmp_[3] is None else cmp_[3] * 1e4, "media_oficial_pb": None if cmp_[4] is None else cmp_[4] * 1e4,
                 "max_aplicatie_pb": None if cmp_[5] is None else cmp_[5] * 1e4, "max_oficial_pb": None if cmp_[6] is None else cmp_[6] * 1e4,
                 "ore_aplicatie_peste_plafon": cmp_[7] or 0, "ore_oficial_peste_plafon": cmp_[8] or 0}
            i = ins.get(kid) or {}
            d["contract"] = {k: i.get(k) for k in ("symbol", "type", "contractSize", "tickSize", "contractValueTradePrecision", "maxPositionSize", "tradeable", "fundingRateCoefficient") if k in i}
        except Exception as e:                          # noqa: BLE001
            d = {"eroare": repr(e)[:200]}
        out["instrumente"][s] = d
    return out


def _bucla(db_path):
    acum = lambda: int(time.time() * 1000)

    def cu_baza(f):                                     # conexiune scurtă la fiecare scriere: fișierul nu rămâne ținut deschis
        con = sqlite3.connect(str(db_path), timeout=30)
        try:
            con.executescript(SCHEMA)
            return f(con)
        finally:
            con.close()
    try:
        h = hardware()
        cu_baza(lambda con: _pune(con, "hardware", h, acum()))
    except Exception as e:                              # noqa: BLE001
        try:
            cu_baza(lambda con: _pune(con, "eroare_hardware", repr(e)[:300], acum()))
        except Exception:                               # noqa: BLE001
            pass
    i0, t0 = _cpu_timpi()
    a0, w0 = sum(os.times()[:2]), time.time()
    p0, pt0, u_proc, u_fund = _procese(), time.time(), time.time(), 0.0
    n = os.cpu_count() or 1
    while True:
        time.sleep(60)
        try:
            i1, t1 = _cpu_timpi()
            a1, w1 = sum(os.times()[:2]), time.time()
            cpu_tot = 100 * (1 - (i1 - i0) / max(1, t1 - t0))
            cpu_app = 100 * (a1 - a0) / max(1e-6, (w1 - w0) * n)
            i0, t0, a0, w0 = i1, t1, a1, w1
            liber, total, ang = _memorie()
            if _fir_placa is None or not _fir_placa.is_alive():
                _masoara_placa()
            citire = ultima_placa
            g = citire[1] if citire and time.time() - citire[0] <= 12 else {}
            disc = shutil.disk_usage(str(Path(db_path).parent)).free / 2**30
            rand = (acum() // 60000 * 60000, cpu_tot, cpu_app, liber, total, ang, _ram_app_mb(), disc, g.get("util"), g.get("vram_folosit_mb"), g.get("vram_total_mb"),
                    g.get("temp"), threading.active_count())

            def scrie(con):
                con.execute("INSERT OR REPLACE INTO st_masuratori VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rand)
                con.execute("DELETE FROM st_masuratori WHERE ts < ?", (acum() - 14 * 86_400_000,))
                con.commit()
            cu_baza(scrie)
            if time.time() - u_proc >= 600:
                p1, pt1 = _procese(), time.time()
                d = sorted(((100 * (v[0] - p0[k][0]) / ((pt1 - pt0) * n), k[0], k[1], v[1]) for k, v in p1.items() if k in p0), reverse=True)[:10]
                top = {"interval_s": pt1 - pt0, "pid_aplicatie": os.getpid(), "top": [{"cpu_pct": round(x[0], 2), "nume": x[1], "pid": x[2], "ram_mb": round(x[3])} for x in d]}
                cu_baza(lambda con: _pune(con, "procese", top, acum()))
                p0, pt0, u_proc = p1, pt1, time.time()
            if time.time() - u_fund >= 3600:
                u_fund = time.time()
                cu_baza(lambda con: _pune(con, "funding_oficial", funding_oficial(con, acum()), acum()))
        except Exception as e:                          # noqa: BLE001
            try:
                cu_baza(lambda con: _pune(con, "eroare", repr(e)[:300], acum()))
            except Exception:                           # noqa: BLE001
                pass


def porneste(db_path):
    """Pornește firul de măsurare o singură dată pe proces (idempotent)."""
    global _fir
    with _pornit:
        if _fir is None or not _fir.is_alive():
            _fir = threading.Thread(target=_bucla, args=(db_path,), name="statie", daemon=True)
            _fir.start()
    return _fir


def sumar(db, acum_ms=None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'st_cheie'").fetchone() is None:
            return {"as_of": acum, "pornit": False, "mesaj": "Măsurarea stației nu a pornit încă."}
        ch = {k: {"valoare": json.loads(v), "scris_la": t} for k, v, t in con.execute("SELECT cheie, valoare, scris_la FROM st_cheie")}

        def fereastra(ms):
            r = con.execute("SELECT COUNT(*), AVG(cpu_total), MAX(cpu_total), AVG(cpu_app), MAX(cpu_app), MIN(ram_liber_gb), MAX(angajat_gb), MAX(ram_app_mb), MIN(disc_liber_gb), "
                            "AVG(gpu_util), MAX(gpu_util), MAX(vram_folosit_mb), MAX(gpu_temp), MAX(fire) FROM st_masuratori WHERE ts >= ?", (acum - ms,)).fetchone()
            n = ["minute", "cpu_total_mediu", "cpu_total_max", "cpu_app_mediu", "cpu_app_max", "ram_liber_min_gb", "angajat_max_gb", "ram_app_max_mb", "disc_liber_min_gb",
                 "gpu_util_mediu", "gpu_util_max", "vram_max_mb", "gpu_temp_max", "fire_max"]
            d = dict(zip(n, r))
            p = [x[0] for x in con.execute("SELECT cpu_total FROM st_masuratori WHERE ts >= ? ORDER BY 1", (acum - ms,))]
            d["cpu_total_p95"] = p[int(0.95 * (len(p) - 1))] if p else None
            return d
        ult = con.execute("SELECT * FROM st_masuratori ORDER BY ts DESC LIMIT 1").fetchone()
        col = [x[1] for x in con.execute("PRAGMA table_info(st_masuratori)")]
        disc = (ult[col.index("disc_liber_gb")] if ult else None)
        ultima_eroare = ch.get("eroare")
        reluat = bool(ultima_eroare and ult and ult[col.index("ts")] > ultima_eroare["scris_la"])
        out = {"as_of": acum, "pornit": True, "versiune": VERSIUNE, "hardware": ch.get("hardware"), "procese": ch.get("procese"), "funding_oficial": ch.get("funding_oficial"),
               "ultima_eroare": ultima_eroare, "eroare": None if reluat else ultima_eroare,
               "acum": dict(zip(col, ult)) if ult else None, "ultima_ora": fereastra(3_600_000), "ultimele_24h": fereastra(86_400_000),
               "disc": {"liber_gb": disc, "rezerva_minima_gb": REZERVA_DISC_GB, "sub_prag": (disc is not None and disc < REZERVA_DISC_GB)}}
    finally:
        con.close()
    try:                                                # [CONT] S1 (06 §6): tabelul înainte / după, separat pe minutele testelor supraveghetorului
        from .. import contabilitate_statie
        out["s1"] = contabilitate_statie.raport(db, acum_ms if acum_ms is not None else None)
    except Exception as e:                              # noqa: BLE001
        out["s1"] = {"eroare": repr(e)[:300]}
    return out
