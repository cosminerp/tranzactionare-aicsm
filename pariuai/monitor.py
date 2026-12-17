"""Monitor local, numai citire. Fără interogări SQL, predicții noi sau apeluri la bursă."""
from __future__ import annotations

import math
import os
import shutil
import threading
import time

import numpy as np

from . import config, model_m26 as mm
from .company import statie


def _num(x, d=2):
    return round(float(x), d) if x is not None and math.isfinite(x) else None


def _pct(x):
    return _num(min(100., max(0., x)), 1)


def _integritate():
    import json
    try:
        d=json.loads((config.DATA_DIR/"integritate_m32.json").read_text(encoding="utf-8"))
        if time.time()-d["ts"]>60:
            return {"stare":"semnal vechi"}
        return {k:d.get(k) for k in ("ts","stare","prag_s","baza","verificat","varsta_s","esecuri")}
    except (OSError,ValueError,TypeError,KeyError):
        return {}


def _placa():
    """Reutilizează serviciul stației. Nu rulează un proces pentru fiecare client."""
    citire = statie.ultima_placa
    if not citire:
        return None
    t, g = citire
    return dict(ts=t, **{k: g.get(k) for k in ("model", "util", "vram_folosit_mb", "vram_total_mb", "temp")})


class Resurse:
    def __init__(self):
        self.precedent = None
        self.disc = self.disc_la = None

    def citeste(self, acum):
        i, total = statie._cpu_timpi()
        app = time.process_time()
        nuclee = os.cpu_count() or 1
        pc = proces = None
        if self.precedent:
            i0, total0, app0, t0 = self.precedent
            if 0 < acum - t0 <= 5:
                if total > total0 and i >= i0 and total0 > 0:
                    pc = _pct(100 * (1 - (i - i0) / (total - total0)))
                proces = _pct(100 * (app - app0) / ((acum - t0) * nuclee))
        self.precedent = i, total, app, acum
        liber, ram, _ = statie._memorie()
        rss = statie._ram_app_mb()  # MB zecimali
        if self.disc_la is None or acum - self.disc_la >= 30:
            try:
                self.disc = _num(shutil.disk_usage(config.DATA_DIR).free / 2**30, 1)
            except OSError:
                self.disc = None
            self.disc_la = acum
        return dict(cpu=pc, proces=proces, nuclee=nuclee, fire=threading.active_count(),
                    ram=_num(ram) if ram else None, ocupat=_num(ram - liber) if ram and liber is not None else None,
                    rss=_num(rss * 1e6 / 2**30, 3) if rss is not None else None, disc=self.disc, gpu=_placa())


def _fluxuri(e, co, obs, pasi):
    """Numai măsurători efectuate de colectori. Nu solicităm date în numele paginii."""
    sp = getattr(co, "spot", None)
    spot = getattr(sp, "obs", None)
    flux = getattr(sp, "feed", None)

    def rezumat(o, lot):
        prog = getattr(o, "monitor_prognoza", None)
        pred = prog[1] if prog and prog[1] else {}
        calitate = np.asarray(pred.get("calitate", ()))
        sens = np.asarray(pred.get("alegere", ()))
        return dict(pasi=[list(p[:3]) for p in lot], emis=pred.get("minut"),
                    prognoze=int(np.count_nonzero(calitate)), selectate=int(np.count_nonzero(sens)),
                    invatate=getattr(o, "stare_ckpt", {}).get("n_up"))

    date_spot = rezumat(spot, list(getattr(spot, "monitor_pasi", ())))
    date_spot.update(interval=getattr(sp, "interval", None), mesaj=getattr(flux, "last_msg", None),
                      reconectari=getattr(flux, "reconnects", 0), eroare=bool(getattr(sp, "eroare", None)))
    return dict(futures=rezumat(obs, pasi), spot=date_spot, stiri=getattr(co, "monitor_stiri", {}),
                minut=getattr(e, "minut33", {}).copy(), birouri=getattr(e, "birouri33", {}),
                sinteza_executie=getattr(e, "stare_sinteza", {}),
                academie=getattr(e, "stare_academie", {}),
                diagnostic=getattr(e, "diagnostic_control", {}), qwen=getattr(e, "qwen_umbra", {}), colectare=getattr(e, "_citire_stiri", {}),
                etapa=getattr(e, "_faza_motor", None))


def _sarcini(e, companie):
    lucrari = []
    for attr, titlu in (("_m17_fir", "Model economic"), ("_fir24", "Ciclu la 6 h"),
                        ("_fir_colector", "Colectare Kraken"), ("_fir_studiu_stiri", "Studiu de știri"),
                        ("_fir_emitent_m21", "Emitere de prognoze"), ("_fir_cercetare_m20", "Laborator")):
        fir = getattr(e, attr, None)
        if fir is not None and fir.is_alive():
            lucrari.append(titlu)
    if getattr(getattr(e, "lab", None), "_validare_activa", False):
        lucrari.append("Validări istorice")
    train = getattr(e, "_train_lock", None)
    if train is not None and train.locked():
        lucrari.append("Antrenare model principal")
    if getattr(e, "_kronos_busy", False):
        lucrari.append("Kronos")
    if getattr(getattr(e, "_cronometru", None), "_t_bara", None) is not None:
        lucrari.append("Analiză orară")
    fir = getattr(companie, "lucru", None)
    if fir is not None and fir.is_alive():
        lucrari.append({"m26-generatie": "Evaluare generație", "m26-ora": "Raport orar",
                        "m26-stiri": "Actualizare știri"}.get(fir.name, "Cercetare M26"))
    return lucrari


def _contributii(p):
    """Descompune liniar mediana deja emisă. Când cuantilele se intersectează,
    folosim exact proiecția care a dat mediana după sortare, ca în model_m26.prezice.
    Nu atribuim o prognoză veche versiunii antrenate ulterior.
    """
    m = p.get("monitor_model")
    if not m:  # lot restaurat de pe disc, fără parametrii de la emitere
        return None
    x = mm._X(m, p["F"])
    w = np.asarray(m["wq"])
    q = np.column_stack([x @ v for v in w])
    cap = np.argsort(q, axis=1, kind="stable")[:, 1]
    parti = x * w[cap]
    ordine = np.argsort(-np.abs(parti[:, 1:]), axis=1, kind="stable")[:, :3]
    chei = list(m["cfg"]["trasaturi"]) + ["motiv: " + str(q.get("text") or q["id"]) for q in (m["cfg"].get("motive") or [])]
    rezultat = {}
    for i in np.flatnonzero(p["calitate"]):
        mediana = p["out"][i, mm.IE["q50"]]
        if not math.isclose(parti[i].sum(), mediana, abs_tol=1e-6):
            continue
        contrib = {chei[j]: _num(parti[i, j + 1], 5) for j in ordine[i] if abs(parti[i, j + 1]) >= .00001}
        rezultat[i] = dict(factori=contrib, baza=_num(parti[i, 0], 5),
                           rest=_num(mediana - parti[i, 0] - sum(contrib.values()), 5))
    return rezultat


def _lot(lot, rezultat=None):
    if not lot or not lot[1]:
        return None
    simboluri, p = lot[:2]
    randuri = []
    contributii = _contributii(p) or {}
    for i, a in enumerate(p["alegere"]):
        r = dict(simbol=simboluri[i], sens=int(a), motiv=int(p["motiv"][i]))
        if p["calitate"][i]:
            for k in ("r5", "r15", "r60", "rv60", "spread_pb", "activ", "piata_r60", "stiri_n", "stiri_ton", "carte"):
                r[k] = _num(p["F"][i, mm.IDX[k]], 4)
            for k in ("net_long", "net_short", "q10", "q50", "q90", "p_sus_mare", "p_jos_mare", "p_rest", "p_crestere"):
                r[k] = _num(p["out"][i, mm.IE[k]], 6)
            r["prag"] = _num(p["prag"][i])
            r["mediana"] = contributii.get(i)
        if rezultat is not None:
            r["realizat"] = _num(rezultat[i])
        randuri.append(r)
    cfg = p.get("monitor_model", {}).get("cfg", {})
    return dict(ts=int(p["minut"]), versiune=p["versiune"], randuri=randuri,
                intrari=cfg.get("trasaturi"), permutat=cfg.get("lider") == "permutat")


class Monitor:
    def __init__(self, engine):
        self.e = engine
        self.resurse = Resurse()
        self.lock = threading.Lock()
        self.ultim = self.t0 = None
        self.lock_lot = threading.Lock()
        self.loturi = (None, None)
        self.date = dict(acum=None, anterior=None)

    def puls(self):
        # Rezultatul este comun tuturor ferestrelor. Niciun fir nou, niciun lacăt al motorului.
        with self.lock:
            t = time.monotonic()
            if self.t0 is not None and t - self.t0 < .8:
                return self.ultim
            e = self.e
            s, st = getattr(e, "s", {}), getattr(e, "state", {})
            co = getattr(e, "_m26", None)
            fir, obs = getattr(co, "fir", None), getattr(co, "obs", None)
            th = getattr(fir, "th", None)
            pasi = list(getattr(obs, "monitor_pasi", ()))
            prog = getattr(obs, "monitor_prognoza", None)
            nota = getattr(obs, "monitor_notare", None)
            ck = getattr(obs, "stare_ckpt", {})
            tic = getattr(getattr(e, "_cronometru", None), "_ultim_ok", None)
            try:
                res = self.resurse.citeste(t)
            except Exception:  # o eroare de driver nu ascunde activitatea AI
                res = {}
            err = getattr(fir, "eroare", None)
            self.ultim = dict(
                ts=time.time(), mod=s.get("mod"), pornit=s.get("pornit"), stop=bool(st.get("oprit_total")),
                pauza=st.get("pauza_pana_la"), etapa=(getattr(e, "progress", {}) or {}).get("etapa"),
                e2=getattr(e, "lectii_e2", {}), integritate=_integritate(), control=dict(getattr(e, "control", {})), tic=tic[0] if tic else None, activ=bool(th and th.is_alive()),
                configurat=s.get("mod") == "simulare" and s.get("cercetare_m26", True),
                eroare=type(err).__name__ if err else ("pornire M26" if not obs and getattr(e, "_m26_err", None) else None),
                sarcini=_sarcini(e, co), fluxuri=_fluxuri(e, co, obs, pasi),
                erori=[k for k in dict(getattr(co, "erori", {})) if not k.endswith("_durata_s")],
                pasi=pasi, sursa=getattr(e, "price_source", None), pc=res,
                ratate=getattr(obs, "secunde_ratate", None), versiune=ck.get("versiune"),
                alerte=getattr(obs, "alerte_noi", None), invatat=ck.get("ultima_invatare"),
                actualizari=ck.get("n_up", 0) if obs else None,
                emis=prog[1]["minut"] if prog and prog[1] else None, notat=nota[1]["minut"] if nota else None,
                ultima_bara=getattr(e, "last_bar_ts", None), invatare=self._invatare(e, co, t))
            self.t0 = t
            return self.ultim

    def _invatare(self, e, co, t):
        """[audit §6] Starea învățării în limbaj simplu, din fișierele de stare deja scrise (citite cel mult o dată la 60 s):
        ultimul termen de 6 h și ce a făcut, următorul termen, de ce așteaptă, câte versiuni noi; factorul M15 (numai simulare)."""
        c = getattr(self, "_inv_cache", None)
        if c is not None and t - c[0] < 60:
            return c[1]
        import json
        from .legaturi import FISIERE
        d = config.DATA_DIR / "m26"
        out = {}
        try:
            g = json.loads((d / FISIERE["generatii"]).read_text(encoding="utf-8"))
            u = g.get("ultimul_termen") or {}
            ant = g.get("antrenari") or {}
            out.update(termen=u.get("slot"), antrenate=sum(1 for x in ant.values() if str(x).startswith("antrenat")),
                       fara_date=sum(1 for x in ant.values() if str(x).startswith("date insuficiente")), nasteri=len([x for x in u.get("nasteri") or []
                       if x.get("rezultat") == "născut"]), asteapta=u.get("nasteri_amanate") or u.get("antrenare"),
                       concurenti=u.get("active_concurenti"), martori=u.get("active_martori"), promovari=u.get("promovari") or [],
                       antrenare_s=u.get("antrenare_s"), calculat=g.get("calculat_la"))
        except Exception:  # noqa: BLE001
            out["termen"] = None
        try:
            st = json.loads((d / FISIERE["stare"]).read_text(encoding="utf-8"))
            out.update(urmator=st.get("urmatorul_termen"), amanat=(st.get("erori") or {}).get("generatie_amanata"))
        except Exception:  # noqa: BLE001
            pass
        try:
            from . import marime_ai
            if (getattr(e, "s", {}) or {}).get("mod") == "simulare":
                m = marime_ai.stare_api(e, config.DATA_DIR)
                out["marime_m15"] = dict(k=m.get("k_aplicat"), motiv=m.get("motiv"), varsta_s=m.get("varsta_s"),
                                         bloc_nou=(m.get("bloc_nou") or {}).get("n"), sursa=m.get("sursa"))
        except Exception:  # noqa: BLE001
            pass
        try:
            sp = getattr(co, "spot", None) if co is not None else None
            if sp is not None:
                x = sp.stare()
                o = x.get("observator") or {}
                out["spot"] = dict(piete=o.get("piete"), legate=x.get("legate_de_perpetue"), invatat=o.get("actualizari_online"),
                                   interval=x.get("interval_s"), eroare=x.get("eroare") or (x.get("flux") or {}).get("eroare"),
                                   portofoliu={k: (x.get("portofoliu") or {}).get(k) for k in ("deschise", "inchise", "net_usd", "taxe_usd")}
                                   if x.get("portofoliu") else None)
        except Exception:  # noqa: BLE001
            pass
        try:
            from .company.lucrari import radacina
            rz = json.loads((radacina() / "cercetare" / "rezumat.json").read_text(encoding="utf-8"))
            cf = rz.get("configuratii") or []
            out["cercetare"] = dict(experimente=rz.get("experimente_total"), cpu_ore=rz.get("cpu_ore_total"),
                                    promitatoare=sum(1 for c in cf if str(c.get("stare", "")).startswith("promițător")),
                                    sesiune=(rz.get("ultima_sesiune") or {}).get("experimente"), calculat=rz.get("calculat_la"))
            try:
                dz = json.loads((radacina() / "cercetare" / "dozator.json").read_text(encoding="utf-8"))
                ult = (dz.get("istoric") or [{}])[-1]
                out["cercetare"].update(lucratori=dz.get("limita"), maxim=dz.get("maxim"), decizie=ult.get("motiv"))
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass
        self._inv_cache = (t, out)
        return out

    def piete(self):
        # Doar citim tablourile deja publicate. Nu ținem lacătul observatorului pe durata conversiei.
        with self.lock_lot:
            obs = getattr(getattr(self.e, "_m26", None), "obs", None)
            prog = getattr(obs, "monitor_prognoza", None)
            nota = getattr(obs, "monitor_notare", None)
            if prog is not self.loturi[0] or nota is not self.loturi[1]:
                self.date = dict(acum=_lot(prog), anterior=_lot(nota, nota[2]) if nota else None)
                self.loturi = prog, nota
            return self.date
