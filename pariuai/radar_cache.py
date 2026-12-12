"""[RADAR] r34 — cache „servește valoarea de acum, reface în fundal” pentru blocurile grele ale radarului (numai citire).

De ce (măsurat pe stație, 12.12 11:55–12:05 UTC): pagina cere blocurile radarului o dată la 120 s, dar cache-ul lor era de 60 s,
deci FIECARE cerere refăcea calculul pe drumul cererii: `/api/radar/urmeaza_control` 8,5 s, `/api/radar/carduri` 6,3 s,
`/api/radar/invata` 5,2 s, `/api/radar/traseu` 4,4 s, `/api/radar/arbore` 4,1 s, `/api/radar/organizare` 4,0 s — blocul
aștepta, iar serverul (același proces cu motorul) era ținut ocupat ~15 minute pe oră de o singură fereastră deschisă.

Regula (numai pentru citiri; nu schimbă nicio cifră, nicio decizie, nimic din date\\):
- vârsta < `proaspat`: se servește valoarea din memorie;
- `proaspat` ≤ vârsta < `maxim`: se servește valoarea din memorie IMEDIAT și se pornește O SINGURĂ refacere în fundal
  (un fir pe cheie; o eroare în fundal păstrează valoarea veche și se notează);
- fără valoare sau vârsta ≥ `maxim` (ori `fundal=False`, de ex. o fișă deschisă de clic): calcul pe loc, ca înainte.
Vârsta se numără de la ÎNCEPUTUL calculului (valoarea arată starea de atunci). `stare()` dă, pe fiecare cheie, câte calcule,
câte servite din memorie, câte refaceri în fundal, durata și ultima eroare — ruta `/api/radar/cache`.
"""
import threading
import time

VERSIUNE = "radar-cache-1"


class CacheRadar:
    def __init__(self, maxim_chei=64, ceas=time.time):
        self._d = {}                     # cheie -> (t_inceput_calcul, valoare)
        self._st = {}                    # cheie -> statistici
        self._lucru = set()              # chei cu refacere în fundal în curs
        self._fire = []
        self._lock = threading.Lock()
        self.maxim_chei = int(maxim_chei)
        self.ceas = ceas

    # ---------- intern ----------
    def _stat(self, cheie):
        st = self._st.get(cheie)
        if st is None:
            st = self._st[cheie] = {"proaspat": 0, "vechi": 0, "sincron": 0, "fundal": 0, "calcule": 0,
                                    "durata_total": 0.0, "durata_ultima": None, "eroare": None, "t_eroare": None,
                                    "proaspat_s": None, "maxim_s": None}
        return st

    def _pune(self, cheie, t0, v, durata):
        with self._lock:
            self._d[cheie] = (t0, v)
            st = self._stat(cheie)
            st["calcule"] += 1
            st["durata_total"] += durata
            st["durata_ultima"] = durata
            st["eroare"] = None
            if len(self._d) > self.maxim_chei:              # se scot cele mai vechi, nu tot cache-ul
                for k, _ in sorted(self._d.items(), key=lambda kv: kv[1][0])[:len(self._d) - self.maxim_chei]:
                    if k != cheie:
                        self._d.pop(k, None)

    def _calc(self, cheie, fn):
        t0 = self.ceas()
        p0 = time.perf_counter()
        v = fn()
        self._pune(cheie, t0, v, time.perf_counter() - p0)
        return v

    def _fundal(self, cheie, fn):
        try:
            self._calc(cheie, fn)
        except Exception as e:                                     # noqa: BLE001 — valoarea veche rămâne
            with self._lock:
                st = self._stat(cheie)
                st["eroare"] = str(e)[:200]
                st["t_eroare"] = self.ceas()
        finally:
            with self._lock:
                self._lucru.discard(cheie)

    # ---------- public ----------
    def get(self, cheie, fn, proaspat=60.0, maxim=1800.0, fundal=True):
        acum = self.ceas()
        with self._lock:
            t, v = self._d.get(cheie, (0.0, None))
            st = self._stat(cheie)
            st["proaspat_s"], st["maxim_s"] = proaspat, maxim
            varsta = acum - t
            if v is not None and varsta < proaspat:
                st["proaspat"] += 1
                return v
            porneste = False
            if v is not None and fundal and varsta < maxim:
                st["vechi"] += 1
                if cheie not in self._lucru:
                    self._lucru.add(cheie)
                    st["fundal"] += 1
                    porneste = True
            else:
                st["sincron"] += 1
        if v is not None and fundal and varsta < maxim:
            if porneste:
                fir = threading.Thread(target=self._fundal, args=(cheie, fn), daemon=True, name="radar-cache")
                with self._lock:
                    self._fire = [f for f in self._fire if f.is_alive()] + [fir]
                fir.start()
            return v
        return self._calc(cheie, fn)

    def varsta(self, cheie):
        with self._lock:
            t, v = self._d.get(cheie, (0.0, None))
        return None if v is None else self.ceas() - t

    def asteapta(self, timp=30.0):
        """Așteaptă refacerile în fundal (testele: niciun fir rămas deschis pe bazele temporare)."""
        with self._lock:
            fire = list(self._fire)
        for f in fire:
            f.join(timp)
        return all(not f.is_alive() for f in fire)

    def stare(self):
        acum = self.ceas()
        with self._lock:
            chei = []
            for k, st in self._st.items():
                t, v = self._d.get(k, (0.0, None))
                cereri = st["proaspat"] + st["vechi"] + st["sincron"]
                chei.append({
                    "cheie": "/".join(str(x) for x in (k if isinstance(k, tuple) else (k,))),
                    "in_memorie": v is not None,
                    "varsta_s": None if v is None else round(acum - t, 1),
                    "proaspat_s": st["proaspat_s"], "maxim_s": st["maxim_s"],
                    "cereri": cereri,
                    "servite_din_memorie": st["proaspat"] + st["vechi"],
                    "servite_vechi_cu_refacere": st["vechi"],
                    "calcul_pe_loc": st["sincron"],
                    "refaceri_in_fundal": st["fundal"],
                    "in_lucru": k in self._lucru,
                    "calcule": st["calcule"],
                    "durata_ultima_s": None if st["durata_ultima"] is None else round(st["durata_ultima"], 3),
                    "durata_medie_s": round(st["durata_total"] / st["calcule"], 3) if st["calcule"] else None,
                    "eroare": st["eroare"],
                })
        chei.sort(key=lambda r: r["cheie"])
        cereri = sum(r["cereri"] for r in chei)
        pe_loc = sum(r["calcul_pe_loc"] for r in chei)
        return {"versiune": VERSIUNE, "acum": int(acum * 1000), "chei": chei, "cereri": cereri,
                "servite_din_memorie": cereri - pe_loc, "calcul_pe_loc": pe_loc,
                "secunde_de_calcul": round(sum((r["durata_medie_s"] or 0) * r["calcule"] for r in chei), 1)}
