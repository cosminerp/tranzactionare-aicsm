"""M24 · §6 — recepția automată: verificarea minimă a stației (verifica_statie24), sănătatea procesului și starea afișată.

Rulat din firul M24 al motorului la fiecare ciclu (5 min) și din supraveghetorul run.py (de la următoarea repornire a lui).
Codul 2 în primele ore = acumulare de dovezi, fără reporniri. Pentru acoperire incompletă: motivul, ultima încercare, următoarea
acțiune. Ceasul UTC față de ceasul serverului (decalajul măsurat de emitentul M21), întârzierile ciclului, CPU, memoria și
ținerile lungi ale lacătului SQLite. Ora României (EET/EEST) pentru cele patru termene, cu ora de vară.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

H = 3_600_000
PAS = 6 * H


def ora_romania(ms: int) -> str:
    """EET (UTC+2) iarna, EEST (UTC+3) vara: ultima duminică din martie 01:00 UTC → ultima duminică din octombrie 01:00 UTC."""
    t = datetime.fromtimestamp(ms / 1000, timezone.utc)

    def ultima_duminica(an, luna):
        d = datetime(an, luna + 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if luna < 12 else datetime(an, 12, 31, tzinfo=timezone.utc)
        return (d - timedelta(days=(d.weekday() + 1) % 7)).replace(hour=1, minute=0, second=0, microsecond=0)
    vara = ultima_duminica(t.year, 3) <= t < ultima_duminica(t.year, 10)
    return (t + timedelta(hours=3 if vara else 2)).strftime("%H:%M") + (" EEST" if vara else " EET")


def verifica(dosar, acum_ms: int | None = None) -> dict:
    from .verifica_statie24 import check
    acum_ms = int(acum_ms or time.time() * 1000)
    try:
        r = check(Path(dosar), acum_ms)
    except Exception as ex:  # noqa: BLE001
        r = {"stare": "insuficient", "probleme": [str(ex)[:200]]}
    r["cod"] = 2 if r.get("probleme") else 0
    r["ultima_incercare"] = acum_ms
    urm = ((acum_ms // PAS) + 1) * PAS
    if r["cod"]:
        r["urmatoarea_actiune"] = ("acumulare de dovezi: următorul termen " + datetime.fromtimestamp(urm / 1000, timezone.utc).strftime("%H:%M UTC")
                                   + " (" + ora_romania(urm) + "); fără repornire")
    else:
        r["urmatoarea_actiune"] = "nimic: dovezile minime sunt observate"
    return r


_CPU_PREV = None


def _memorie_mb():
    try:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        c = PMC()
        c.cb = ctypes.sizeof(PMC)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        f = getattr(k32, "K32GetProcessMemoryInfo", None) or ctypes.WinDLL("psapi").GetProcessMemoryInfo
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        f.restype = wintypes.BOOL
        if f(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return round(c.WorkingSetSize / 1e6, 1)
    except Exception:  # noqa: BLE001
        pass
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3, 1)
    except Exception:  # noqa: BLE001
        return None


def sanatate(engine=None, dosar=None, durata_ciclu_s: float | None = None) -> dict:
    o = {"ts": int(time.time() * 1000)}
    try:
        import psutil  # type: ignore
        p = psutil.Process(os.getpid())
        o["cpu_pct"] = p.cpu_percent(interval=None)
        o["memorie_mb"] = round(p.memory_info().rss / 1e6, 1)
    except Exception:  # noqa: BLE001 — fără psutil: CPU din timpul de proces, memoria din API-ul Windows (psapi)
        global _CPU_PREV
        acum, cpu = time.monotonic(), time.process_time()
        prev = _CPU_PREV
        _CPU_PREV = (acum, cpu)
        o["cpu_pct"] = round(100.0 * (cpu - prev[1]) / max(1e-6, acum - prev[0]) / max(1, os.cpu_count() or 1), 1) if prev else None
        o["memorie_mb"] = _memorie_mb()
        o["nota_proces"] = "fără psutil: CPU = timp de proces / timp real între cicluri (toate firele, raportat la numărul de nuclee)"
    o["durata_ciclu_m24_s"] = durata_ciclu_s
    try:
        lungi = list(getattr(engine.store._lock, "lungi", []) or [])[-5:] if engine is not None else []
        o["sqlite_tineri_lungi"] = [str(x)[:160] for x in lungi]
    except Exception:  # noqa: BLE001
        o["sqlite_tineri_lungi"] = None
    try:
        from . import config
        st = json.loads((config.DATA_DIR / "m21" / "stare_m21.json").read_text(encoding="utf-8"))
        o["decalaj_ceas_server_ms"] = (st.get("emitent") or {}).get("decalaj_ceas_ms", st.get("decalaj_ceas_ms"))
    except Exception:  # noqa: BLE001
        o["decalaj_ceas_server_ms"] = None
    o["presiune"] = bool((durata_ciclu_s or 0) > 120 or (o.get("cpu_pct") or 0) > 90)
    return o


def stare_afisata(dosar, raport_m24: dict | None, agenti: dict | None, versiune_instalata: str | None) -> dict:
    """Ce vede proprietarul fără să urmărească jurnalele: versiunea, ultima antrenare, următorul termen, cazuri noi, cine a schimbat
    o decizie și cu ce efect net."""
    r = raport_m24 or {}
    gen = r.get("generatii") or []
    em = [g for g in gen if g.get("stare") in ("emis", "evaluat", "decontare în așteptare")]
    ultim = em[0] if em else None
    sch = []
    for g in gen:
        if g.get("stare") != "evaluat":
            continue
        for v, x in (g.get("voci") or {}).items():
            if x.get("schimbat"):
                sch.append({"t": g["t"], "voce": v, "efect_net_usd": round(x.get("delta") or 0, 4)})
        if len(sch) >= 10:
            break
    urm = r.get("urmator")
    return {"versiune_instalata": versiune_instalata, "ultima_antrenare": ultim.get("t") if ultim else None,
            "urmatorul_termen": urm, "urmatorul_termen_ro": ora_romania(urm) if urm else None,
            "termene_evaluate": r.get("termene"), "cazuri_noi_ultimul_ciclu": (r.get("control") or {}).get("decontate"),
            "schimbari_recente": sch, "agenti_cu_usd": (agenti or {}).get("cu_usd")}
