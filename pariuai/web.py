"""Interfața locală: http://127.0.0.1:8765"""
import json
import threading
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from . import config

STATIC = Path(__file__).parent / "static"


def clean(x):
    """JSON valid: NaN/infinit devin null (altfel browserul nu poate citi răspunsul)."""
    import math
    if isinstance(x, float):
        return None if (math.isnan(x) or math.isinf(x)) else x
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if hasattr(x, "item"):
        try:
            return clean(x.item())
        except Exception:
            return str(x)
    return x


def poarta_real_trecuta(engine) -> bool:
    """Banii reali cer un verdict pozitiv explicit. Eroarea, lipsa sau un răspuns ambiguu țin poarta închisă."""
    try:
        verdict = engine.gate_real()
    except Exception:
        return False
    return isinstance(verdict, dict) and verdict.get("trecut") is True


def create_app(engine) -> FastAPI:
    app = FastAPI(title="Pariu AI")
    from . import web_cache, calcul_simulare
    web_cache.instaleaza(app)   # 12.12.2026: pagina se încarcă instant; calculele grele rulează pe rând, în fundal

    # [RADAR] r32: pagina și fișierele ei cu „Cache-Control: no-cache” — după o actualizare instalată de supraveghetor, browserul ia
    # versiunea nouă (fără antet, păstra din cache istoric.js vechi lângă index.html nou: pe stație, 12.12 06:40, fișa fără blocul nou).
    FARA_CACHE = {"Cache-Control": "no-cache"}

    def _json_fisier(path):
        """Fișierele de stare JSON se citesc întregi în memorie (nu FileResponse): pe Windows, un fișier înlocuit atomic în timpul
        transmiterii putea da un corp gol (15.12: /api/m25 servea 0 octeți din memoria web), care apoi era păstrat."""
        for _ in range(3):
            try:
                corp = path.read_bytes()
                if corp:
                    return Response(content=corp, media_type="application/json", headers=FARA_CACHE)
            except OSError:
                pass
            time.sleep(0.05)
        return JSONResponse({"stare": "fișier indisponibil momentan"}, status_code=503, headers=FARA_CACHE)

    from .monitor import Monitor
    monitor = Monitor(engine)

    def _interfata_noua() -> bool:
        """Steagul INTERFATA_AI („1” = prima pagină e interfața Contului AI), citit la fiecare cerere: revenirea e instantanee, fără repornire.
        Cel din folderul de date are întâietate. Cel din rădăcină contează numai la instalarea reală, ca SIMULARE_M31: testele rulate de
        supraveghetor pe stație folosesc date temporare și trebuie să vadă aceeași pagină, oricum ar fi steagul."""
        locuri = [config.DATA_DIR] + ([config.ROOT] if config.DATA_DIR == config.ROOT / "date" else [])
        for loc in locuri:
            try:                                   # orice editor de Windows l-ar fi scris: cu BOM, cu CRLF sau UTF-16 (PowerShell)
                return (loc / "INTERFATA_AI").read_bytes().strip(b"\xef\xbb\xbf\xff\xfe\x00 \r\n\t") == b"1" and (STATIC / "ai" / "ai.html").is_file()
            except OSError:
                continue
        return False

    @app.get("/")
    def monitor_ui():
        return FileResponse(STATIC / "ai" / "ai.html" if _interfata_noua() else STATIC / "monitor.html", headers=FARA_CACHE)

    @app.get("/arhiva")
    def arhiva():
        """Pagina de dinaintea Contului AI, întreagă, cu toate adresele ei #…; în plus are numai legătura înapoi, când prima pagină e cea nouă."""
        html = (STATIC / "monitor.html").read_bytes()
        if _interfata_noua():
            html = html.replace(b"<aside>", '<aside><a class="mode" href="/" style="flex:none;align-self:center;margin:12px 0 4px;padding:6px 14px">‹ Înapoi la Contul AI</a>'.encode(), 1)
        return Response(html, media_type="text/html", headers=FARA_CACHE)

    def _stare_scrisa(cale):
        """Starea scrisă atomic de un proces separat. Numai citirea fișierului: fără bază de date, fără calcule; fără fișier = „nepornit”."""
        if not cale.is_file():
            return JSONResponse({"stare": "nepornit"}, headers=FARA_CACHE)
        r = _json_fisier(cale)
        if b"NaN" in r.body or b"Infinity" in r.body:   # json.dumps le scrie așa, dar browserul nu le poate citi
            r = JSONResponse(clean(json.loads(r.body)), headers=FARA_CACHE)
        return r

    @app.get("/api/cont-ai")
    def cont_ai():  # Contul AI (pariuai/cont_ai)
        return _stare_scrisa(config.DATA_DIR / "cont_ai" / "stare.json")

    @app.get("/api/plasa")
    def plasa():  # „Plasa adâncă”, exercițiu cu bani virtuali
        return _stare_scrisa(config.DATA_DIR / "plasa" / "stare.json")

    @app.get("/api/curajos")
    def curajos():  # Contul curajos: bani virtuali, risc mare, mărime și levier după convingere (pariuai/curajos)
        return _stare_scrisa(config.DATA_DIR / "curajos" / "stare.json")

    @app.get("/api/creiere")
    def creiere():  # Fabrica de creiere: rețele care se antrenează și nasc altele (pariuai/creiere)
        return _stare_scrisa(config.DATA_DIR / "creiere" / "stare.json")

    @app.get("/api/creiere/neuroni")
    def creiere_neuroni():  # Creierul la vedere: intrările ultimului minut și ce a ales fiecare creier viu (scris de pariuai/curajos)
        from .creiere.neuroni import raspuns_minut
        return Response(raspuns_minut(config.DATA_DIR / "curajos"), media_type="application/json", headers=FARA_CACHE)

    @app.get("/api/creiere/retea")
    def creiere_retea(request: Request, id: str = ""):  # greutățile adevărate ale unui creier: se cer o dată, apoi răspunde 304
        from .creiere.neuroni import raspuns_retea
        cod, corp, antete = raspuns_retea(config.DATA_DIR / "creiere", id, request.headers.get("if-none-match"))
        return Response(corp, status_code=cod, media_type="application/json", headers={**FARA_CACHE, **antete})

    @app.get("/api/straturi")
    def straturi():  # Creierul în straturi: harta creierelor, starea fiecăruia și cât a avut dreptate pe viu (scrisă de pariuai/straturi)
        return _stare_scrisa(config.DATA_DIR / "straturi" / "stare.json")

    @app.get("/api/geometrie")
    def geometrie():  # Creierul geometric: formele proaspete, desenate, examenele lui și ce a ieșit pe viu (scrisă de pariuai/geometrie)
        return _stare_scrisa(config.DATA_DIR / "geometrie" / "stare.json")

    @app.get("/api/lectii")
    def lectii():  # Lecțiile de fiecare minut: ce a prezis, ce a ieșit și cât a învățat (scrisă de pariuai/lectii)
        return _stare_scrisa(config.DATA_DIR / "lectii" / "stare.json")

    @app.get("/api/analist")
    def analist():  # ce a învățat din toate tranzacțiile posibile, lansate sau nu (scrisă de pariuai/analist)
        return _stare_scrisa(config.DATA_DIR / "analist" / "stare.json")

    @app.get("/lectii")
    def lectii_pagina():  # pagina întreagă a lecțiilor, așa cum o scrie procesul lor
        try:
            corp = (config.DATA_DIR / "lectii" / "Cum_invata_Pascal.html").read_bytes()
        except OSError:
            corp = '<!doctype html><html lang="ro"><meta charset="utf-8"><title>Lecțiile | Pascal</title><body style="font:16px system-ui;margin:40px">Lecțiile nu au început încă. <a href="/#creier">Înapoi la Creier</a></body></html>'.encode("utf-8")
        return Response(corp, media_type="text/html; charset=utf-8", headers=FARA_CACHE)

    @app.get("/api/straturi/minut")
    def straturi_minut(id: str = ""):  # ce spune fiecare creier în minutul acesta; cu id: intrările unui simț, ca pagina să refacă socoteala
        from .straturi.ecran import raspuns_minut as rm
        cod, corp = rm(config.DATA_DIR / "straturi", id)
        return Response(corp, status_code=cod, media_type="application/json", headers=FARA_CACHE)

    @app.get("/api/straturi/retea")
    def straturi_retea(request: Request, id: str = ""):  # greutățile unui creier din straturi: se cer o dată, apoi răspunde 304
        from .straturi.ecran import raspuns_retea as rr
        cod, corp, antete = rr(config.DATA_DIR / "straturi", id, request.headers.get("if-none-match"))
        return Response(corp, status_code=cod, media_type="application/json", headers={**FARA_CACHE, **antete})

    @app.get("/api/parcurs")
    def parcurs():  # „Drumul”: ce a aflat, a înțeles, a hotărât, a făcut și a învățat contul curajos (scris de pariuai/curajos)
        return _stare_scrisa(config.DATA_DIR / "curajos" / "parcurs.json")

    @app.get("/api/oracol")
    def oracol():  # Colectorul: toate informațiile publice, într-un singur loc, cu ora la care le-am aflat (pariuai/oracol)
        return _stare_scrisa(config.DATA_DIR / "oracol" / "stare.json")

    @app.get("/api/scoala")
    def scoala():  # Școala: carnetul de note al agenților încercați și examenele care urmează (pariuai/scoala)
        from .scoala import stare as starea_scolii
        return JSONResponse(starea_scolii(config.DATA_DIR), headers=FARA_CACHE)

    @app.get("/api/bursa")
    def bursa():  # contul „Bursa”, pe hârtie: fonduri din toate clasele, o hotărâre pe zi (pariuai/bursa)
        return _stare_scrisa(config.DATA_DIR / "bursa" / "stare.json")

    @app.get("/api/atelier")
    def atelier():  # Atelierul: simulările cerute de Claude și calculate aici (pariuai/atelier)
        return _stare_scrisa(config.DATA_DIR / "atelier" / "stare.json")

    try:                                         # Dirijorul: discuția cu Claude, hotărâri, idei, mânerele lui Cosmin (singurele rute noi care scriu)
        from .dirijor.rute import rute as rute_dirijor
        rute_dirijor(app, engine)
    except Exception as ex:  # noqa: BLE001 — fără dirijor, restul aplicației merge neschimbat
        motiv = f"{type(ex).__name__}: {str(ex)[:160]}"

        @app.get("/api/dirijor")
        def dirijor_lipsa():
            return JSONResponse({"stare": "nepornit", "motiv": motiv}, headers=FARA_CACHE)

    @app.get("/api/laborator")
    def laborator_lunar():  # tabelul metodă × clasă de piețe, scris de laborator lângă aplicație (AITrading_lucru/laborator)
        from .company.lucrari import radacina
        return _stare_scrisa(radacina() / "laborator" / "stare.json")

    @app.get("/api/monitor/studiu")
    def studiu_m31():
        from .studiu_m31 import vedere
        return JSONResponse(clean(vedere(engine)), headers={"Cache-Control": "no-store"})

    from .alocare_m32 import EDITIE, portofoliu as raport_portofoliu

    @app.get("/api/monitor/portofoliu")
    def monitor_portofoliu():
        if not calcul_simulare.disponibil(engine):
            return JSONResponse({"eroare": "Disponibil numai în simularea locală"}, 403)
        d = getattr(engine, "_raport_m32", None)
        if not d or time.time()-d["ts"]>30:
            d = raport_portofoliu(engine)
        return JSONResponse(clean(d), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/puls")
    def monitor_puls():
        p = dict(monitor.puls())
        p["editie"] = EDITIE
        p["alocare"] = getattr(engine, "alocare_m32", {})
        obs = getattr(getattr(engine, "_m26", None), "obs", None)
        rapid = getattr(getattr(obs, "rapid", None), "stare", {})
        p["rapid"] = {k:v for k,v in rapid.items() if k != "prognoze"}
        p["rapid"]["exemple"] = dict(list(rapid.get("prognoze", {}).items())[:3])
        studiu = getattr(engine, "studiu", None)
        if studiu:
            s = studiu.stare
            p["cercetare31"] = dict(istorice=s.get("istorice"), analizate=s.get("analizate"),
                                   ora=s.get("ora"), tendinte=s.get("tendinte"), motive=s.get("motive"),
                                   procesate=s.get("procesate"), catalog=len(s.get("piete", [])),
                                   bare=studiu.arhiva.get("bare"), runda=studiu.gpu.get("runda"),
                                   stare=studiu.gpu.get("stare"), ciclu=studiu.gpu.get("ciclu"))
        return JSONResponse(p, headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/statistici")
    def monitor_statistici():
        """Statisticile primei pagini (direcția pe zile, vocile acum vs. ieri, rezultatul și capitalul pe zile, eroarea M26)."""
        from . import statistici_monitor
        return JSONResponse(statistici_monitor.raspuns(engine, config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/lectii")
    def monitor_lectii():
        """[M30] Fiecare tranzacție închisă privită din toate unghiurile + lecțiile adunate (numai citire)."""
        from . import lectii_tranzactii
        return JSONResponse(lectii_tranzactii.raspuns(engine.store.path), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/trend")
    def monitor_trend():
        """[M38] Portofoliul de trend: registru prospectiv separat, numai citire din istoricul de prețuri; nu trimite ordine."""
        from . import trend_m38
        return JSONResponse(trend_m38.raspuns(engine.store.path, config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/finantare")
    def monitor_finantare():
        """Încasarea finanțării v2 (mandatul „Tipare” 21.12): NUMAI citire din registru; scrie firul pornit de motor. Nu trimite ordine."""
        from . import finantare_v2
        return JSONResponse(finantare_v2.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/selectie")
    def monitor_selectie():
        """Selecția intrărilor A / B / C și copia de stop (mandatul „Tipare” §3): NUMAI citire a rezultatului scris de firul motorului."""
        from . import selectie_m43
        return JSONResponse(selectie_m43.raspuns(config.DATA_DIR, config.ROOT / "SELECTIE_M43"), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/selectie_net")
    def monitor_selectie_net():
        """M43-net (mandatul R07/Net §1): selecția pe netul contabil al episodului. NUMAI citire a rezultatului scris de firul motorului."""
        from . import selectie_m43_net
        return JSONResponse(selectie_m43_net.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/laborator")
    def monitor_laborator():
        """Laboratorul virtual (R07 orar, portofolii virtuale pe cotații reale): NUMAI citire a rezumatului scris de firul motorului."""
        from . import laborator_virtual
        return JSONResponse(laborator_virtual.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/oglinda")
    def monitor_oglinda():
        """Laboratorul-oglindă (martorul înghețat, B, A / A_mic / stop 1,25× pe intrările principale): NUMAI citire a rezumatului scris de fir."""
        from . import laborator_oglinda
        return JSONResponse(laborator_oglinda.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/oportunitati")
    def monitor_oportunitati():
        """Registrul oportunităților: toate oportunitățile dinaintea alegerii, cu variantele imediat / limită / numerar și levierul automat (numai citire)."""
        from . import registru_oportunitati
        return JSONResponse(registru_oportunitati.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/plan_pv")
    def monitor_plan_pv():
        """Planul P+V 2 × 2 (moment × direcție): numai citire a rezumatului; fără rezultate până la termen."""
        from . import plan_pv
        return JSONResponse(plan_pv.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/ce_merita")
    def monitor_ce_merita():
        """„Ce merită tranzacționat?”: NUMAI citește rezumatele studiilor (laborator, oglindă, finanțare, M43-net); verdict cu regulă fixă, fără promovare."""
        from . import ce_merita
        return JSONResponse(ce_merita.raspuns(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/vwap")
    def monitor_vwap():
        """[M39] Registrul „VWAP + trend, stop și țintă fixe”: simulare separată, numai citire; nu trimite ordine."""
        from . import vwap_m39
        return JSONResponse(vwap_m39.raspuns(engine.store.path, config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/scalp")
    def monitor_scalp(perioada: str = "azi", de_la: str = "", pana_la: str = "", simbol: str = "", directie: str = "", fel: str = "taker"):
        """[TAI-SCALP-01] Pagina „Scalping”: registrul de predicții cu rezultate întârziate. Simulare, numai citire; nu trimite ordine."""
        from . import scalp_registru
        def _nr(x):
            try: return float(x) if x else None
            except ValueError: return None
        return JSONResponse(scalp_registru.raspuns(config.DATA_DIR, config.ROOT, perioada=perioada, de_la=_nr(de_la), pana_la=_nr(pana_la), simbol=simbol[:40],
                                                   directie=directie, fel=fel), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/scalp_rezultate")
    def monitor_scalp_rezultate():
        """[TAI-SCALP-01] Catalogul regulilor și rezultatele măsurate (fișier fix, făcut din studiile din cercetare/scalp)."""
        f = STATIC / "scalp_rezultate.json"
        return FileResponse(f, media_type="application/json", headers={"Cache-Control": "no-store"}) if f.is_file() else JSONResponse({"eroare": "lipsește scalp_rezultate.json"}, 404)

    @app.get("/api/monitor/astra")
    def monitor_astra():
        """[ASTRA 02] Pagina „Astra”: starea legăturii cu GPT-6.3 Astra. Numai citire; niciun apel extern; nimic din cheie."""
        from . import astra_m41
        return JSONResponse(astra_m41.raspuns(config.DATA_DIR, config.DOAR_SIMULARE, config.ROOT), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/decizii")
    def monitor_astra_decizii(perioada: str = "72h", simbol: str = "", sens: str = "", dezacord: str = "", birou: str = "", motiv: str = "",
                              maturitate: str = "", rezultat: str = "", pagina: str = "1", marime: str = "50"):
        """[ASTRA 02 §9] Tabelul deciziilor (TAI vs Astra), filtrat și paginat. Numai citire."""
        from . import astra_pagina
        f = {"perioada": perioada[:4], "simbol": simbol[:30], "sens": sens[:12], "dezacord": dezacord[:2], "birou": birou[:20], "motiv": motiv[:60],
             "maturitate": maturitate[:20], "rezultat": rezultat[:6]}
        return JSONResponse(astra_pagina.decizii(config.DATA_DIR, f, pagina, marime), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/caz")
    def monitor_astra_caz(id: str = ""):
        """[ASTRA 02 §9] Cronologia unui caz: dovezi, decizii, execuție virtuală, rezultat. Numai citire."""
        from . import astra_pagina
        return JSONResponse(astra_pagina.caz(config.DATA_DIR, id[:120]), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/birouri")
    def monitor_astra_birouri():
        from . import astra_pagina
        return JSONResponse(astra_pagina.birouri(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/rezultate")
    def monitor_astra_rezultate():
        from . import astra_pagina
        return JSONResponse(astra_pagina.rezultate(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/rezultate_cazuri")
    def monitor_astra_rezultate_cazuri(varianta: str = "A", pagina: str = "1", marime: str = "50"):
        from . import astra_pagina
        return JSONResponse(astra_pagina.rezultate_cazuri(config.DATA_DIR, varianta[:10], pagina, marime), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/astra/sistem")
    def monitor_astra_sistem():
        from . import astra_pagina
        return JSONResponse(astra_pagina.sistem(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.post("/api/astra/cheie")
    async def astra_cheie_pune(req: Request):
        """[ASTRA 02] Primește cheia OpenAI din câmpul mascat și o păstrează criptat (DPAPI). Nu o jurnalizează și nu o întoarce."""
        from . import astra_cheie, astra_m41
        if (req.client.host if req.client else "") not in ("127.0.0.1", "::1", "localhost"):
            return JSONResponse({"eroare": "numai de pe acest calculator"}, 403)
        try:
            body = await req.json()
            astra_cheie.salveaza(config.DATA_DIR, body.get("cheie") if isinstance(body, dict) else None)
        except ValueError as e:
            return JSONResponse({"eroare": f"Cheia nu a fost salvată: {e}."}, 400)
        except Exception as e:  # noqa: BLE001 — mesajul nu conține cheia
            return JSONResponse({"eroare": f"Cheia nu a putut fi protejată: {type(e).__name__}."}, 500)
        return JSONResponse(astra_m41.stare(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.delete("/api/astra/cheie")
    def astra_cheie_sterge(req: Request):
        """[ASTRA 02] Șterge cheia păstrată pe stație."""
        from . import astra_cheie, astra_m41
        if (req.client.host if req.client else "") not in ("127.0.0.1", "::1", "localhost"):
            return JSONResponse({"eroare": "numai de pe acest calculator"}, 403)
        astra_cheie.sterge(config.DATA_DIR)
        return JSONResponse(astra_m41.stare(config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/viu")
    def monitor_viu():
        """[M40] Rețeaua vie: surse → rețele neuronale → voci → decizie → poziții, plus graficele pozițiilor. Numai citire."""
        from . import viu_m40
        return JSONResponse(viu_m40.raspuns(engine.store.path, config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/retea")
    def monitor_retea():
        """Rețelele neuronale („ora”, „minut”): structura desenabilă, importanța intrărilor și evoluția (neuroni, IC)."""
        from . import vizual_monitor
        return JSONResponse(vizual_monitor.retea(config.DATA_DIR, engine.store.path), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/organigrama")
    def monitor_organigrama():
        """Cifrele vii ale organigramei (voci, observator, generații, portofoliu, spot, cercetare)."""
        from . import vizual_monitor
        return JSONResponse(vizual_monitor.organigrama(engine, config.DATA_DIR), headers={"Cache-Control": "no-store"})

    @app.get("/api/monitor/piete")
    def monitor_piete():
        return JSONResponse(monitor.piete(), headers={"Cache-Control": "no-store"})

    @app.get("/clasic")
    def index():
        return FileResponse(STATIC / "index.html", headers=FARA_CACHE)

    @app.get("/api/m24/control")
    def m24_control():
        path = config.DATA_DIR / "m24" / "control.json"
        if not path.is_file():
            return JSONResponse({"stare": "în așteptare"}, headers=FARA_CACHE)
        return _json_fisier(path)

    @app.get("/api/marime_ai")
    def marime_ai_api():
        """[AI] mărimea pozițiilor decisă de AI: factorul curent, motivul și cifrele pe care s-a bazat."""
        from . import marime_ai
        return JSONResponse(marime_ai.stare_api(engine, config.DATA_DIR), headers=FARA_CACHE)

    @app.get("/api/m25")
    def m25():
        """[M25] politica de continuare după 6 h (brațe, generații, ultimele decizii)."""
        path = config.DATA_DIR / "m25" / "stare_m25.json"
        if not path.is_file():
            return JSONResponse({"stare": "în așteptare"}, headers=FARA_CACHE)
        return _json_fisier(path)

    @app.get("/api/m26")
    def m26():
        """[M26] ciclul 60 → 60: fluxul la secundă, prognoze, etichete, episoade, generații, voci, metode, verificări."""
        from .companie_m26 import stare_api
        return JSONResponse(stare_api(config.DATA_DIR / "m26"), headers=FARA_CACHE)

    @app.get("/api/spot")
    def spot_api():
        """[M27] departamentul spot: stare în timp real (din motor) sau ultimul raport orar (legături, conducere)."""
        co = getattr(engine, "_m26", None)
        dep = getattr(co, "spot", None) if co is not None else None
        d = {}
        try:
            d = json.loads((config.DATA_DIR / "m26_spot" / "stare_spot.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
        if dep is not None:
            d.update(dep.stare())
            d["sursa"] = "motor"
        return JSONResponse(d or {"activ": False, "nota": "departamentul spot nu rulează încă"}, headers=FARA_CACHE)

    @app.get("/api/m24/{fisier}")
    def m24_fisier(fisier: str):
        """[M24] stare (verificare, sănătate, progres, afișaj), agenti (registrul unic), conturi (închideri zilnice, componente, reintrări)."""
        nume = {"stare": "stare_m24.json", "agenti": "agenti.json", "conturi": "conturi.json", "ipoteza": "ipoteza_m24.json"}.get(fisier)
        if nume is None:
            return JSONResponse({"stare": "necunoscut"}, status_code=404, headers=FARA_CACHE)
        path = config.DATA_DIR / "m24" / nume
        if not path.is_file():
            return JSONResponse({"stare": "în așteptare"}, headers=FARA_CACHE)
        return _json_fisier(path)

    @app.get("/api/m24")
    def m24():
        from . import invata_m24
        try:
            return JSONResponse(clean(invata_m24.raport(config.DATA_DIR / "m24")), headers=FARA_CACHE)
        except Exception as exc:
            return JSONResponse({"stare": "eroare de citire M24", "tip": type(exc).__name__, "live": False},
                                status_code=503, headers=FARA_CACHE)

    @app.get("/api/stare")
    def stare():
        snap = engine.snapshot()
        snap["poarta_real"] = engine.gate_real()
        return JSONResponse(clean(snap))

    # ---------- panoul nou (ca la Radar BVB) ----------
    from . import panou
    from . import radar_familii

    def _safe(fn, *a):
        try:
            return JSONResponse(clean(fn(*a)))
        except Exception as e:  # o eroare într-o secțiune nu blochează restul panoului
            return JSONResponse({"eroare": str(e)[:300]}, 500)

    @app.get("/api/radar")
    def radar():
        return _safe(radar_familii.radar_complet, engine)  # radarul + cele 7 familii din protocol, în pb

    # Navigarea de la cardurile de sus până la banii care le explică (pariuai/istoric.py): numai citire, o fotografie
    @app.get("/api/istoric")
    def istoric(filtru: str = "start", pagina: int = 0, pe_pagina: int = 50):
        from . import istoric as ist
        if filtru not in ist.FILTRE:
            return JSONResponse({"eroare": "filtru necunoscut"}, 400)
        return _safe(lambda: ist.citeste(engine.store.path, engine.broker.mode, filtru, pagina, pe_pagina, ist.instantaneu(engine)))

    @app.get("/api/istoric/pozitie/{tid}")
    def istoric_fisa(tid: int, mod: str = None):
        from . import istoric as ist
        if mod and mod != engine.broker.mode:
            return JSONResponse({"eroare": "mod schimbat"}, 409)
        return _safe(lambda: ist.fisa(engine.store.path, engine.broker.mode, tid, ist.instantaneu(engine)))

    @app.get("/api/istoric/sursa")
    def istoric_sursa(cheie: str, filtru: str = "azi", de_la: int = None, pagina: int = 0, mod: str = None):
        from . import istoric as ist
        if mod and mod != engine.broker.mode:
            return JSONResponse({"eroare": "mod schimbat"}, 409)
        return _safe(lambda: ist.sursa(engine.store.path, engine.broker.mode, cheie, filtru, de_la, pagina))

    @app.get("/api/istoric/{tid}")
    def istoric_detalii(tid: int, inceput: int, sfarsit: int, mod: str):
        from . import istoric as ist
        if mod != engine.broker.mode:
            return JSONResponse({"eroare": "mod schimbat"}, 409)
        return _safe(ist.detalii, engine.store.path, mod, tid, inceput, sfarsit)

    @app.get("/api/capital")
    def capital():
        if calcul_simulare.disponibil(engine):
            return _safe(calcul_simulare.ruleaza, engine, "capital")
        return _safe(panou.capital, engine)

    @app.get("/api/pnl")
    def pnl():  # [CONT] P0.2: situația P&L pe zi/săptămână din registrul contabil (cache 60 s)
        if calcul_simulare.disponibil(engine):
            return _safe(calcul_simulare.ruleaza, engine, "pnl")
        from . import contabilitate_pnl
        return _safe(contabilitate_pnl.situatie, engine.store, engine.paper.mode, engine.s.get("capital_simulare", 10000.0))

    @app.get("/api/pnl_lab")
    def pnl_lab():  # [CONT] M10: laboratorul pe aceeași bază (net cu comisionul de intrare, selecția fără factorul BTC)
        if calcul_simulare.disponibil(engine):
            return _safe(calcul_simulare.ruleaza, engine, "pnl_lab")
        from . import contabilitate_lab
        return _safe(contabilitate_lab.situatie_lab, engine.store, engine.paper.mode)

    @app.get("/api/piata")
    def piata(s: str):
        return _safe(radar_familii.piata_completa, engine, s)

    @app.get("/api/stiri")
    def stiri(q: str = "", s: str = "", n: int = 120):
        return _safe(panou.stiri, engine, q, s, max(1, min(int(n), 500)))

    from . import stiri_miscari

    @app.get("/api/miscari")
    def miscari(ore: int = 72):  # [ȘTIRI] U6: ce a mișcat piața (mișcările > 2σ pe 6 h și ce le explică; cache 5 min)
        if calcul_simulare.disponibil(engine):
            return _safe(lambda: calcul_simulare.ruleaza(engine, "miscari", ore=max(6, min(int(ore), 168)), clase=engine.classes()))
        return _safe(stiri_miscari.raport, engine.store, None, max(6, min(int(ore), 168)), stiri_miscari.VOL_MIN,
                     stiri_miscari.PRAG_Z, engine.classes())

    @app.get("/api/evenimente")
    def evenimente(zile: int = 14):  # [ȘTIRI] B15: reacția anormală după știre față de controale (numai citire; cache 10 min)
        if calcul_simulare.disponibil(engine):
            return _safe(lambda: calcul_simulare.ruleaza(engine, "evenimente", zile=max(1, min(int(zile), 30)), clase=engine.classes()))
        from . import stiri_eveniment
        return _safe(stiri_eveniment.raport, engine.store, None, max(1, min(int(zile), 30)), engine.classes())

    from . import radar_probabilitate
    _prob_cache = {}

    def _probabilitate():
        """Tabelul vechi (beculețe numărate, informativ) + probabilitatea măsurată după costuri pe beculețele radarului.
        Măsura se recalculează cel mult o dată la 5 minute (cazurile noi apar o dată pe oră, la verificarea de după 6 h)."""
        if calcul_simulare.disponibil(engine):
            return calcul_simulare.ruleaza(engine, "probabilitate")
        Q = panou.confluence(engine)
        t, M = _prob_cache.get("m", (0.0, None))
        if M is None or time.time() - t > 300:
            try:
                M = radar_probabilitate.masura(engine.store)
            except Exception as e:  # tabelul vechi rămâne vizibil chiar dacă măsura nu se poate calcula
                M = {"eroare": str(e)[:200], "n": 0}
            _prob_cache["m"] = (time.time(), M)
        Q["masura"] = M
        return Q

    @app.get("/api/probabilitate")
    def probabilitate():
        return _safe(_probabilitate)

    from . import radar_tranzactii
    _trz_cache = {}

    def _tranzactii():
        """[RADAR] U4: tranzacțiile din ultimele 24 h (inclusiv „învățare”), cu motivul și verdictul fiecărei voci,
        plus direcția corectă pe 24 h a fiecărei voci (recalculată cel mult o dată pe minut; se schimbă o dată pe oră)."""
        b = getattr(engine, "broker", None)
        mod = getattr(b, "mode", None) or (getattr(engine, "s", None) or {}).get("mod", "simulare")
        preturi = dict(getattr(engine, "prices", None) or {})
        if mod == "simulare" and calcul_simulare.disponibil(engine):
            limite = {k: engine.s[k] for k in ("risc_pe_tranzactie_pct", "levier_global") if k in engine.s}
            T = calcul_simulare.ruleaza(engine, "tranzactii", preturi=preturi, limite=limite)
        else:
            T = radar_tranzactii.tranzactii_azi(engine.store, mod, preturi=preturi,
                                                setari=dict(getattr(engine, "s", None) or {}))
        t, D = _trz_cache.get("d", (0.0, None))
        if D is None or time.time() - t > 60:
            try:
                D = (calcul_simulare.ruleaza(engine, "directie") if calcul_simulare.disponibil(engine)
                     else radar_tranzactii.directie_voci(engine.store))
            except Exception as e:  # tranzacțiile rămân vizibile chiar dacă direcția nu se poate calcula
                D = {"eroare": str(e)[:200], "n": 0, "voci": []}
            _trz_cache["d"] = (time.time(), D)
        T["directie"] = D
        return T

    @app.get("/api/tranzactii")
    def tranzactii():
        return _safe(_tranzactii)

    from . import radar_laborator
    _lab_cache = {}

    def _laborator():
        """[RADAR] clasamentul laboratorului după costuri: pb pe tranzacție închisă (pe mijloc), față de controlul grupului,
        plus contul principal (peste prag / „învățare”) din registrul contabil. Recalculat cel mult o dată pe minut."""
        t, v = _lab_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        lab = getattr(engine, "lab", None)
        try:
            strat = (engine._lab_view() or {}).get("strategii") or []
        except Exception:
            strat = []
        b = getattr(engine, "broker", None)
        mod = getattr(b, "mode", None) or (getattr(engine, "s", None) or {}).get("mod", "simulare")
        cap = float((getattr(engine, "s", None) or {}).get("capital_simulare", 10000.0))
        stari = getattr(lab, "state", None) or {}
        if mod == "simulare" and calcul_simulare.disponibil(engine):
            # Raportul folosește doar numărul pozițiilor, nu identitatea acestora.
            sumar = {k: {"pos": [None] * len(a.get("pos") or {}), "m8_de_la": a.get("m8_de_la")}
                     for k, a in list(stari.items()) if isinstance(a, dict)}
            campuri = ("id", "nume", "zile", "rezultat_pct", "validare")
            scurt = [{k: s.get(k) for k in campuri} for s in strat]
            v = calcul_simulare.ruleaza(engine, "laborator", strategii=scurt, stari=sumar)
        else:
            v = radar_laborator.clasament(engine.store, strat, stari, mod, cap)
        _lab_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/laborator")
    def laborator():
        return _safe(_laborator)

    from . import radar_retea
    _ret_cache = {}

    def _retea():
        """[RADAR] R4: rețeaua care crește singură — neuronii în timp, încercările păstrate/aruncate, IC-urile, prezicerile de
        acum, ce s-a întâmplat cu cele de acum 6 h și verificarea lor în bani pe piețele tranzacționabile. Doar citește
        memoria; recalculat cel mult o dată pe minut (rețeaua face un pas pe oră)."""
        t, v = _ret_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        v = (calcul_simulare.ruleaza(engine, "retea") if calcul_simulare.disponibil(engine)
             else radar_retea.raport(engine.store))
        _ret_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/retea")
    def retea():
        return _safe(_retea)

    from . import radar_generatii
    _gen_cache = {}

    def _generatii():
        """[RADAR] M11: generațiile care concurează — generația existentă, candidații (umbre), experții și comparatorii
        simpli și aleatori, pe aceleași bare și cu aceleași costuri. Doar citește memoria; recalculat cel mult o dată la
        5 minute (barele noi se verifică o dată pe oră)."""
        t, v = _gen_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 300:
            return v
        v = (calcul_simulare.ruleaza(engine, "generatii") if calcul_simulare.disponibil(engine)
             else radar_generatii.raport(engine.store))
        _gen_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/generatii")
    def generatii():
        return _safe(_generatii)

    from . import radar_companie
    _comp_cache = {}

    _bloc_companie = threading.Lock()
    def _companie():
        # Cererile simultane din panou și din raportul CEO împart același calcul.
        with _bloc_companie:
            return _companie_unica()

    def _companie_unica():
        """[RADAR] K5: panoul companiei, numai din registrele ei (comp_*), numai citite: total față de generația existentă
        și aleator, organigrama cu starea și rezultatul fiecărui birou, ideile ultimei bare cu ce au făcut CIO și CRO.
        Recalculat cel mult o dată pe minut (compania face un ciclu pe oră)."""
        t, v = _comp_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        v = (calcul_simulare.ruleaza(engine, "companie") if calcul_simulare.disponibil(engine)
             else radar_companie.raport(engine.store))
        _comp_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/companie")
    def companie():
        return _safe(_companie)

    from . import radar_birou
    _bir_cache = {}

    def _birou(d: str = ""):
        """[RADAR] pagina biroului (MANDAT_COMPANIE §11): pe fiecare birou, cât din net e direcție (brut), cât e cost și
        cât e selecție față de piețele lui; piețele biroului, pozițiile lui. Doar citește; cel mult o dată pe minut."""
        k = "".join(ch for ch in str(d or "").upper() if ch.isalnum())[:4]
        t, v = _bir_cache.get(k, (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        v = (calcul_simulare.ruleaza(engine, "birou", desk=k) if calcul_simulare.disponibil(engine)
             else radar_birou.pagina(engine.store, k or None))
        if len(_bir_cache) > 40:
            _bir_cache.clear()
        _bir_cache[k] = (time.time(), v)
        return v

    @app.get("/api/birou")
    def birou(d: str = ""):
        return _safe(_birou, d)

    from . import radar_ceo
    _ceo_cache = {}

    _bloc_ceo = threading.Lock()
    def _ceo():
        with _bloc_ceo:
            return _ceo_unic()

    def _ceo_unic():
        """[RADAR] pagina CEO (MANDAT_COMPANIE §11): scăderea, costurile, executate față de evaluate, expunerea, riscul,
        poarta pe cohorta primară, birourile, problemele, experimentele și vârsta fiecărui registru. Numai citire
        (conexiune read-only); cel mult o dată pe minut. Din setări ia numai cele 5 câmpuri de risc (nicio cheie)."""
        t, v = _ceo_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        b = getattr(engine, "broker", None)
        s = getattr(engine, "s", None) or {}
        mod = getattr(b, "mode", None) or s.get("mod", "simulare")
        setari = {k: s.get(k) for k in radar_ceo.CAMPURI_SETARI}
        poz = [{"simbol": k, **p} for k, p in (getattr(b, "positions", None) or {}).items()]
        try:
            comp = _companie()
        except Exception:
            comp = None
        stare = dict(getattr(engine, "state", None) or {})
        acoperire = dict(getattr(b, "hedges", None) or {})
        preturi = dict(getattr(engine, "prices", None) or {})
        if mod == "simulare" and calcul_simulare.disponibil(engine):
            v = calcul_simulare.ruleaza(engine, "ceo", limite=setari, preturi=preturi,
                stare={k: stare.get(k) for k in ("capital_inceput_zi", "maxim_simulare")},
                pozitii=[{k: p.get(k) for k in ("simbol", "side", "size", "entry", "stop")} for p in poz],
                acoperire={s: {k: h.get(k) for k in ("entry", "units")} for s, h in acoperire.items()})
            v["birouri"] = radar_ceo._birouri(comp)
        else:
            v = radar_ceo.pagina(engine.store.path, mod, setari, stare, poz, acoperire, preturi, comp)
        v["supraveghetor"] = radar_ceo.citeste_supraveghetor(Path(engine.store.path).parent / "supraveghetor.json")
        _ceo_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/ceo")
    def ceo():
        return _safe(_ceo)

    _cv_cache = {}

    def _ceo_vedere():
        """[RADAR] prima vedere a paginii CEO (MANDAT_04 §6): contul primar, contul virtual al firmei și experimentele pe
        cohorte × cât avem / ce risc / ce a adăugat AI față de regula simplă / cât a costat execuția, cu contul, modul,
        perioada și ora fiecărei valori; limitele efective, workerul, controlul DB = API. Numai citire (read-only); comparația
        generațiilor e cea deja calculată de panou (nu se recalculează aici). Din setări: numai limitele (nicio cheie). Cache 60 s."""
        from . import radar_ceo_vedere
        t, v = _cv_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        s = getattr(engine, "s", None) or {}
        b = getattr(engine, "broker", None)
        gen = _gen_cache.get("v", (0.0, None))[1]
        v = radar_ceo_vedere.vedere(engine.store.path, getattr(b, "mode", None) or s.get("mod", "simulare"), _ceo(),
                                    gen, {k: s.get(k) for k in radar_ceo_vedere.CAMPURI_LIMITE})
        _cv_cache["v"] = (time.time() - (50 if gen is None else 0), v)   # fără generații încă: se reface după 10 s
        return v

    @app.get("/api/ceo/vedere")
    def ceo_vedere():
        return _safe(_ceo_vedere)

    _ci_cache = {}

    def _ceo_poz():
        b = getattr(engine, "broker", None)
        s = getattr(engine, "s", None) or {}
        return (getattr(b, "mode", None) or s.get("mod", "simulare"),
                {k: dict(p) for k, p in list((getattr(b, "positions", None) or {}).items())})

    @app.get("/api/ceo/instrumente")
    def ceo_instrumente():
        """[RADAR] P5 partea a doua (MANDAT_04 §6): instrumentele pe care se poate da clic în pagina CEO (pozițiile primare,
        tranșele firmei, pozițiile coord-g1, activitatea din 48 h) și costul așteptat față de cel obținut, pe cauze. Numai
        citire (read-only); din broker doar pozițiile. Cache 60 s."""
        from . import radar_ceo_instrument

        def f():
            t, v = _ci_cache.get("v", (0.0, None))
            if v is not None and time.time() - t < 60:
                return v
            mod, poz = _ceo_poz()
            v = (calcul_simulare.ruleaza(engine, "instrumente", simboluri=list(poz))
                 if mod == "simulare" and calcul_simulare.disponibil(engine)
                 else radar_ceo_instrument.lista(engine.store.path, mod, poz))
            _ci_cache["v"] = (time.time(), v)
            return v
        return _safe(f)

    @app.get("/api/ceo/instrument")
    def ceo_instrument(symbol: str, ts: int | None = None):
        """[RADAR] clic pe un instrument: cine a propus, de ce au fost reduse / compensate ideile, poziția înainte și după,
        costul așteptat, cel obținut și explicația diferenței — firma, contul primar și cohortele, separat. Numai citire."""
        from . import radar_ceo_instrument
        mod, poz = _ceo_poz()
        return _safe(lambda: radar_ceo_instrument.fisa(engine.store.path, symbol, mod, ts, poz))

    _cb_cache = {}

    @app.get("/api/ceo/birouri")
    def ceo_birouri():
        """[RADAR] P5 partea a treia + N7 (MANDAT_04 §6): birourile pe care se poate da clic în pagina CEO, cu încercările
        academiei pe stări, cea mai bună diferență scrisă față de martor și verdictul specialistului. Numai citire. Cache 60 s."""
        from . import radar_ceo_birou

        def f():
            t, v = _cb_cache.get("v", (0.0, None))
            if v is not None and time.time() - t < 60:
                return v
            v = radar_ceo_birou.lista(engine.store.path)
            _cb_cache["v"] = (time.time(), v)
            return v
        return _safe(f)

    @app.get("/api/ceo/birou")
    def ceo_birou(desk: str):
        """[RADAR] clic pe un birou: ultima ipoteză, martorul, zilele prospective mature, decizia de promovare / respingere;
        pe fiecare rol ce variantă conduce, avantajul față de martor și campion, incertitudinea, ultima reantrenare, ce
        lipsește și următoarea evaluare; specialistul biroului din examenul firmei. Numai citire (read-only), fără chei."""
        from . import radar_ceo_birou
        return _safe(lambda: radar_ceo_birou.fisa(engine.store.path, desk))

    _cd_cache = {}

    @app.get("/api/ceo/dominanta")
    def ceo_dominanta():
        """[RADAR] S6 (MANDATUL 06 §5): poziția dominantă a fiecărui cont (primar, firma: candidatul, firma: regula simplă):
        recomandarea → ținta CIO → reducerea CRO → execuția → poziția, ponderea în noționalul brut, pierderea la stop cu
        costuri (sau, fără stop, costul ieșirii și scenariul de 2σ) și controlul DB = API. Numai citire; din broker doar
        pozițiile și prețurile. Cache 30 s."""
        from . import radar_dominanta

        def f():
            t, v = _cd_cache.get("v", (0.0, None))
            if v is not None and time.time() - t < 30:
                return v
            mod, poz = _ceo_poz()
            v = radar_dominanta.fisa(engine.store.path, mod, poz, dict(getattr(engine, "prices", None) or {}))
            _cd_cache["v"] = (time.time(), v)
            return v
        return _safe(f)

    @app.get("/api/pozitii")
    def pozitii():
        """[RADAR] pagina pozițiilor (MANDAT_COMPANIE §11): pe fiecare poziție deschisă, teza la intrare și acum, ce s-a
        schimbat, stopul, P&L-ul și regula de ieșire a motorului, plus controlul regulii pe ieșirile reale. Numai citire
        (conexiune read-only); din setări ia doar pragul, timpii de ținere și urmărirea stopului (nicio cheie)."""
        from . import radar_pozitii
        b = getattr(engine, "broker", None)
        s = getattr(engine, "s", None) or {}
        poz = {k: dict(p) for k, p in list((getattr(b, "positions", None) or {}).items())}
        setari = {k: s.get(k) for k in ("prag_semnal", "tinere_max_bare", "orizont_bare", "urmarire_k")}
        return _safe(radar_pozitii.pagina, engine.store.path, getattr(b, "mode", None) or s.get("mod", "simulare"), poz,
                     dict(getattr(engine, "prices", None) or {}), setari, None, int(getattr(engine, "bar_ms", 3_600_000)))

    _ctl_cache = {}

    def _control():
        """[RADAR] pagina CRO / CFO / Audit (MANDAT_COMPANIE §11): controale, alerte, veto, reconciliere, blocaje,
        incidente, status validare, numai din registre (conexiune read-only). Poarta vine din `Engine.gate_real` (cache
        60 s); din starea motorului citește doar pauza și oprirea. Nicio cheie. Cache 30 s."""
        from . import radar_control
        t, v = _ctl_cache.get("v", (0.0, None))
        if v is not None and time.time() - t < 30:
            return v
        s = getattr(engine, "s", None) or {}
        b = getattr(engine, "broker", None)
        try:
            poarta = engine.gate_real()
        except Exception:  # fără poartă: pagina o arată lipsă, restul rămâne
            poarta = None
        mod = getattr(b, "mode", None) or s.get("mod", "simulare")
        stare = dict(getattr(engine, "state", None) or {})
        if mod == "simulare" and calcul_simulare.disponibil(engine):
            rezumat = {k: poarta.get(k) for k in ("trecut","verificari","cohorta","cat_mai_lipseste")} if poarta else None
            v = calcul_simulare.ruleaza(engine, "control", poarta=rezumat,
                    stare={k:stare.get(k) for k in ("oprit_total","pauza_pana_la")})
        else:
            v = radar_control.pagina(engine.store.path, mod, poarta, stare, Path(engine.store.path).parent / "supraveghetor.json")
        _ctl_cache["v"] = (time.time(), v)
        return v

    @app.get("/api/control")
    def control_pagina():
        return _safe(_control)

    # Academia companiei: numai citire (conexiune read-only, fără creare de tabele); același as_of în toate răspunsurile
    from .company import academy_read

    @app.get("/api/academie")
    def academie():
        return _safe(lambda: academy_read.sumar(engine.store.path))

    @app.get("/api/academie/birou/{desk}")
    def academie_birou(desk: str):
        return _safe(lambda: academy_read.birou(engine.store.path, desk))

    @app.get("/api/academie/analist/{analyst_id}")
    def academie_analist(analyst_id: str):
        return _safe(lambda: academy_read.analist(engine.store.path, analyst_id))

    @app.get("/api/academie/decizie/{desk}")
    def academie_decizie(desk: str):
        return _safe(lambda: academy_read.decizie(engine.store.path, desk))

    # [Mandat 30 h] fișele deciziilor și relațiile observate din companie: numai citire
    from . import citire_separata
    from .company import fise_decizii

    @app.get("/api/decizii")
    def decizii_lista(sursa: str = "birou", ore: int = 24, birou: str = "", sens: str = "", versiune: str = "", tip: str = "", maturitate: str = "",
                      motiv: str = "", instrument: str = "", q: str = "", pagina: int = 0, pe_pagina: int = 50):
        return _safe(lambda: citire_separata.cere("lista", engine.store.path, sursa, ore, birou, sens, versiune, tip, maturitate, motiv, instrument, q, pagina, pe_pagina))

    @app.get("/api/decizii/fisa")
    def decizii_fisa(id: str, la: str = ""):
        return _safe(lambda: fise_decizii.fisa(engine.store.path, id, la or None))

    @app.get("/api/decizii/prognoze")
    def decizii_prognoze():  # Direcția calculată + M26 față de poziții (cererea din 23.12), numai citire
        return _safe(lambda: citire_separata.cere("prognoze", config.DATA_DIR, engine.store.path))

    @app.get("/api/decizii/lent")
    def decizii_lent():  # portofoliul virtual de trend săptămânal: numai citirea rezumatului
        from . import directia_lenta
        return _safe(lambda: directia_lenta.raspuns(config.DATA_DIR))

    @app.get("/api/decizii/model")
    def decizii_model():  # modelul antrenat, în probă cu bani virtuali: numai citirea rezumatului
        from . import model_zilnic
        return _safe(lambda: model_zilnic.raspuns(config.DATA_DIR))

    @app.get("/api/decizii/grafic")
    def decizii_grafic(pereche: str = "", interval: str = "1d"):  # figurile trasate și nivelurile calculate, din lumânări publice; informativ
        from . import grafic
        return _safe(lambda: grafic.grafic(pereche, interval))

    @app.get("/api/decizii/relatii")
    def decizii_relatii(ore: int = 24):
        return _safe(lambda: citire_separata.cere("relatii", engine.store.path, max(1, min(ore, 72))))

    @app.get("/api/firma")
    def firma():  # conturile virtuale ale firmei (company/positions.py), numai citire
        from .company import positions
        return _safe(lambda: positions.sumar(engine.store.path))

    @app.get("/api/statie")
    def statie_sumar():  # măsurătorile stației (company/statie.py), numai citire
        from .company import statie

        def f():
            d = statie.sumar(engine.store.path)
            try:
                from . import contabilitate_performanta as cp
                d["performanta_24h"] = cp.raport(engine.store, ore=24)
            except Exception as e:  # noqa: BLE001
                d["performanta_24h"] = {"eroare": repr(e)[:200]}
            return d
        return _safe(f)

    @app.get("/api/lucrari")
    def lucrari_stare():  # executantul de lucrări (company/lucrari.py), numai citire
        from .company import lucrari
        return _safe(lambda: lucrari.stare())

    @app.get("/api/urmeaza")
    def urmeaza_sumar(n: int = 40):  # „Cine urmează?” (company/urmeaza.py), numai citire
        from .company import urmeaza
        return _safe(lambda: urmeaza.sumar(engine.store.path, n=max(1, min(int(n), 200))))

    @app.get("/api/urmeaza/actiuni")
    def urmeaza_actiuni_sumar(n: int = 20):  # [AI] U5 partea 2 (mandatul 05): familia acțiunilor tokenizate pe sesiunea SUA (urmeaza-act-1), numai citire
        from .company import urmeaza_actiuni
        return _safe(lambda: urmeaza_actiuni.sumar(engine.store.path, n=max(1, min(int(n), 200))))

    @app.get("/api/voci")
    def voci_grupare_sumar(live: int = 0):  # [AI] vocile redundante grupate (protocol C.4, M13 §3), numai citire; influență pe ordine zero
        from . import voci_grupare
        return _safe(lambda: voci_grupare.sumar(engine.store.path, live=bool(live)))

    @app.get("/api/factor_comun")
    def factor_comun_sumar(live: int = 0):  # [AI] M4: nivelul comun (direcția) separat de selecție, numai citire; influență pe ordine zero
        from . import factor_comun
        return _safe(lambda: factor_comun.sumar(engine.store.path, live=bool(live)))

    @app.get("/api/urmeaza/eveniment")
    def urmeaza_eveniment(id: str):
        from .company import urmeaza
        return _safe(lambda: urmeaza.eveniment(engine.store.path, id))

    @app.get("/api/generatia")
    def generatia_sumar():  # prima generație de specialiști (company/generatia.py, mandatul 09), numai citire
        from .company import generatia
        return _safe(lambda: generatia.sumar_db(engine.store.path))

    @app.get("/api/organizatie")
    def organizatie_api(reluare: int = 0):  # [AI] M4 (08 §2): stările candidaților (propus … arhivat), examenul pe zile, istoricul; numai citire
        from .company import organizatie
        if calcul_simulare.disponibil(engine):
            return _safe(lambda: calcul_simulare.ruleaza(engine, "organizatie", reluare=bool(reluare)))
        return _safe(lambda: organizatie.stare_db(engine.store.path, reluare=bool(reluare)))

    @app.get("/api/neuronal")
    def neuronal_api():  # [AI] S4 (06 §2): profilul rețelelor pe etape, backendul ales pe sarcină, lucrarea pe placă; numai citire
        from . import neuronal_backend as nb
        def f():
            d = nb.raport(engine.store.path)
            rad, rap = nb.dosare(engine.store.path)
            d["ic"] = nb.stare_ic()
            d["placa"] = nb.citeste_banc(rap) or None
            return d
        return _safe(f)

    @app.get("/api/generatia/eveniment")
    def generatia_eveniment(id: str = ""):
        from .company import generatia
        return _safe(lambda: generatia.eveniment_db(engine.store.path, id or None))

    @app.get("/api/autonomie")
    def autonomie_sumar():  # mandatul 10: politica, deciziile, lecțiile, incidentele, verificarea (company/invatare.py), numai citire
        from .company import invatare
        return _safe(lambda: invatare.sumar_db(engine.store.path))

    @app.get("/api/autonomie/inregistrari")
    def autonomie_inregistrari(tip: str, id: str = ""):
        from .company import invatare
        return _safe(lambda: invatare.inregistrari_db(engine.store.path, tip, id))

    @app.get("/api/ciclu")
    def ciclu_ultimul(cale: str = "bara"):  # mandatul 11 §1: ultimul ciclu de decizie, cu prima cauză a fiecărui simbol
        from . import ciclu
        from .company import urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'cicluri'").fetchone() is None:
                    return {"exista": False, "mesaj": "niciun ciclu înregistrat încă (primul după instalare)"}
                return ciclu.ultimul(con, cale or None)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/recensamant")
    def recensamant_api(bara: int | None = None, cauza: str = "", stare: str = ""):  # mandatul 12 §1: cine lipsește din 200
        from .company import recensamant, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return recensamant.citeste(con, bara, cauza or None, stare or None)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/influenta")
    def influenta_api():  # mandatul 12 §3: nivelul exact al influenței, politica pol-acad, examenul, duplicatele
        from .company import influenta, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return influenta.sumar(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/receptie")
    def receptie_api():  # mandatul 12 §6: prima pagină a recepției, cu cele trei verdicte separate
        from .company import lucrari, receptie, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return receptie.sumar(con, rad=lucrari.radacina())
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/trasabilitate")
    def trasabilitate_api(tip: str = "", id: str = ""):  # mandatul 12 §5: traseul integral al unei știri și al unui impuls
        from .company import trasabilitate, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                if tip == "stire":
                    return trasabilitate.stire(con, id or None)
                if tip == "impuls":
                    return trasabilitate.impuls(con, id or None)
                return trasabilitate.sumar(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/examen_zilnic")
    def examen_zilnic_api():  # examenul zilnic al minții: voci × orizonturi după costuri, ieșirile tranzacțiilor
        from .company import examen_zilnic, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return examen_zilnic.ultimul(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/m15")
    def m15_api(lista: str = ""):  # mandatul 15 §8: cifrele esențiale pe Start; `lista` = lista filtrată pentru apăsare
        from .company import urmeaza
        from .company import reanaliza
        from . import catalog_kraken, portofoliu_m15

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                b = engine.broker
                eq = float(b.equity(engine.prices))
                cap0 = float(engine.s.get("capital_simulare") or 0)
                zi0 = float(engine.state.get("capital_inceput_zi") or eq)
                ex = lambda n: con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None  # noqa: E731
                inchise = con.execute("SELECT COUNT(*) FROM trades WHERE mode = ? AND exit_ts IS NOT NULL", (b.mode,)).fetchone()[0]
                # [M17 §1] „de la pornire” = de la pornirea aplicației (6.12, capital 10.000); separat: de la activarea profilului
                eq_profil = None
                try:
                    from . import raport_astazi
                    t_prof = con.execute("SELECT MIN(ts) FROM m15_stare").fetchone()[0] if ex("m15_stare") else None
                    if t_prof:
                        eq_profil = raport_astazi._equity(con, int(t_prof))[1]
                except Exception:  # noqa: BLE001
                    eq_profil = None
                out = {"profil_m15": bool(engine._profil_m15()), "pozitii_deschise": len(b.positions), "tinta": portofoliu_m15.TINTA,
                       "inchise": inchise, "net_azi_usd": round(eq - zi0, 2), "net_de_la_pornire_usd": round(eq - cap0, 2),
                       "net_de_la_profil_usd": round(eq - float(eq_profil), 2) if eq_profil else None,
                       "catalog": catalog_kraken.stare(con) if ex("kr_versiuni") else {"stare": "încă nicio citire"},
                       "portofoliu": portofoliu_m15.raport(con) if ex("m15_stare") else {"stare": "încă nicio rulare"},
                       "reanaliza": reanaliza.raport(con) if ex("rean_cazuri") else {"stare": "încă nimic reanalizat"},
                       "ajustari_m16": {"pe_actiune": dict(con.execute("SELECT actiune, COUNT(*) FROM m16_episoade GROUP BY actiune").fetchall()),
                                        "efecte_usd": {a: round(s or 0, 2) for a, s in con.execute(
                                            "SELECT actiune, SUM(efect_usd) FROM m16_efecte GROUP BY actiune").fetchall()} if ex("m16_efecte") else {}}
                       if ex("m16_episoade") else {"stare": "încă nicio reevaluare"}}
                if lista == "pozitii":
                    out["lista"] = [{"simbol": k, "sens": p["side"], "risc_usd": round(float(p.get("risk_usd") or 0), 2),
                                     "notional": round(float(p.get("notional") or 0), 2), "de_ce": str(p.get("why") or "")[:200]}
                                    for k, p in b.positions.items()]
                elif lista in ("pierdere", "zero", "castig", "castig_peste_risc", "in_reconciliere") and ex("rean_cazuri"):
                    out["lista"] = [dict(zip(["trade_id", "simbol", "net_usd", "verdict", "stare"], r)) for r in con.execute(
                        "SELECT trade_id, simbol, net_usd, verdict, stare FROM rean_cazuri WHERE activ = 1 AND clasa = ? ORDER BY ts_iesire DESC LIMIT 200",
                        (lista,))]
                return out
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/m17")
    def m17_api():  # [M17] portofoliile paralele, modelul economic și verdictul (numai citire)
        from .company import urmeaza
        from . import politici_m17, model_economic

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                mids = {k: float(v.get("mid") or v.get("last") or 0) for k, v in (engine.tickers or {}).items() if v}
                ex = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm17_model'").fetchone() is not None
                return {"politici": politici_m17.raport(con, mids), "model": model_economic.ultimul(con) if ex else None}
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/m18")
    def m18_api():  # [M18] verdictul pe capitalul la lichidare, statistici, rotația contului principal, modelul de amplitudine
        from .company import urmeaza
        from . import politici_m17, amplitudine_m18, audit_m18

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                o = {"versiune": politici_m17.VERSIUNE}
                try:
                    o["verdict"] = politici_m17.verdict_capital(con)
                except Exception as ex:  # noqa: BLE001
                    o["verdict"] = {"stare": f"eroare: {ex}"}
                o["politici"] = {}
                ex = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm17_cont'").fetchone() is not None
                if ex:
                    for pol, cap0, creat in con.execute("SELECT politica, capital0, creat FROM m17_cont").fetchall():
                        r = con.execute("SELECT capital_lichidare, complet, deschise, ts FROM m18_capital WHERE politica = ? ORDER BY ts DESC LIMIT 1",
                                        (pol,)).fetchone() if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm18_capital'").fetchone() else None
                        x = {"de_la": creat, "capital_lichidare": round(r[0], 2) if r else None, "variatie_lichidare_usd": round(r[0] - cap0, 2) if r else None,
                             "complet": bool(r[1]) if r else None, "deschise": r[2] if r else None, "la": r[3] if r else None}
                        x.update(politici_m17.statistici_inchise(con, pol))
                        o["politici"][pol] = x
                try:
                    o["rotatie_principal"] = audit_m18.rotatii(con)
                except Exception as ex2:  # noqa: BLE001
                    o["rotatie_principal"] = {"eroare": str(ex2)}
                try:   # [M19 §2] contribuția sensului față de monedă, ferestrele fără niciun sens profitabil, frecvența egalităților
                    from . import audit_m19
                    o["surse_rezultat"] = audit_m19.surse(con)
                    if not (o["surse_rezultat"].get("grupe") or {}).get("toate"):
                        # informativ: intrările până la 60 min după bară (scenariul pornește de la închiderea barei, nu de la intrare)
                        rx = audit_m19.surse(con, 0, 3_600_000)
                        rx["nota"] = "INFORMATIV, nu verdict: intrări până la 60 min după bară; " + rx.get("nota", "")
                        o["surse_rezultat_informativ_60min"] = rx
                except Exception as ex4:  # noqa: BLE001
                    o["surse_rezultat"] = {"stare": f"indisponibil: {ex4}"}
                try:
                    import json as _json
                    sv = _json.loads((config.DATA_DIR / "supraveghetor.json").read_text(encoding="utf-8"))
                    o["versiune_proces"] = {"cod": sv.get("cod"), "versiune_buna": sv.get("versiune_buna"),
                                            "ultima_bara": engine.last_bar_ts}
                except Exception:  # noqa: BLE001
                    o["versiune_proces"] = {"ultima_bara": getattr(engine, "last_bar_ts", None)}
                try:   # [M18 §7 / M19 §4] colectorul Kraken, studiul știri → piețe legate, evaluarea Chronos-2 (fișiere, nu bază)
                    import json as _j2
                    from .company import lucrari as _lu
                    f1 = config.DATA_DIR / "kraken" / "colector_ultima_rulare.json"
                    f2 = config.DATA_DIR / "studiu_stiri_m19.json"
                    f3 = _lu.radacina() / "modele" / "rezultate_chronos_eval.json" if hasattr(_lu, "radacina") else None
                    o["cercetare"] = {"colector_kraken": _j2.loads(f1.read_text(encoding="utf-8")) if f1.exists() else {"stare": "încă nu a rulat"},
                                      "studiu_stiri": _j2.loads(f2.read_text(encoding="utf-8")) if f2.exists() else {"stare": "încă nu a rulat"},
                                      "chronos": ({k: v for k, v in _j2.loads(f3.read_text(encoding="utf-8")).items() if k != "pe_simbol"}
                                                  if f3 is not None and f3.exists() else {"stare": "evaluarea rulează sau nu a rulat"})}
                except Exception as ex5:  # noqa: BLE001
                    o["cercetare"] = {"stare": f"indisponibil: {ex5}"}
                try:
                    o["amplitudine"] = amplitudine_m18.raport(con)
                except Exception as ex3:  # noqa: BLE001
                    o["amplitudine"] = {"stare": f"indisponibil: {ex3}"}
                return o
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/m20")
    def m20_api():  # [M20] cercetarea automată, cronologia deciziilor, modelul înghețat, versiunea efectivă — fișiere + citire
        from .company import urmeaza
        from . import cronologie_m20, model_economic, cercetare_m20
        import json as _j

        def f():
            o = {"versiune_cercetare": cercetare_m20.VERSIUNE, "model_economic": model_economic.VERSIUNE}
            fr = config.DATA_DIR / "m20" / "cercetare_m20.json"
            if fr.exists():
                c = _j.loads(fr.read_text(encoding="utf-8"))
                for h in (c.get("piata") or {}).values():
                    if isinstance(h, dict):
                        h.pop("episoade", None)
                for h in (c.get("reluare_dupa_inghetare") or {}).values():
                    if isinstance(h, dict):
                        h.pop("episoade", None)
                o["cercetare"] = c
            else:
                o["cercetare"] = {"stare": "prima rulare zilnică nu s-a încheiat încă"}
            con = urmeaza._ro(engine.store.path)
            try:
                try:
                    r = (calcul_simulare.ruleaza(engine, "cronologie") if calcul_simulare.disponibil(engine)
                         else cronologie_m20.raport(con))
                    r.pop("_episoade", None)
                    o["cronologie"] = r
                except Exception as ex:  # noqa: BLE001
                    o["cronologie"] = {"stare": f"indisponibil: {ex}"}
                try:
                    row = con.execute("SELECT MAX(ts) FROM candles WHERE ts <= ?", (int(time.time() * 1000) - 3_600_000,)).fetchone()
                    o["ultima_ora_completa"] = row[0] + 3_600_000 if row and row[0] else None
                except Exception:  # noqa: BLE001
                    o["ultima_ora_completa"] = None
            finally:
                con.close()
            try:
                sv = _j.loads((config.DATA_DIR / "supraveghetor.json").read_text(encoding="utf-8"))
                o["sha_efectiv"] = sv.get("cod")
            except Exception:  # noqa: BLE001
                o["sha_efectiv"] = None
            return o
        return _safe(f)

    @app.get("/api/m20/episoade")
    def m20_episoade_api(q: str = "piata"):  # [M20 §6] episoadele din spatele celor cinci întrebări
        from .company import urmeaza
        from . import cronologie_m20
        import json as _j

        def f():
            if q in ("asteptare", "executie"):
                con = urmeaza._ro(engine.store.path)
                try:
                    return {"q": q, "episoade": cronologie_m20.episoade(con)}
                finally:
                    con.close()
            fr = config.DATA_DIR / "m20" / "cercetare_m20.json"
            if not fr.exists():
                return {"q": q, "episoade": [], "stare": "prima rulare zilnică nu s-a încheiat încă"}
            c = _j.loads(fr.read_text(encoding="utf-8"))
            if q == "voce":
                return {"q": q, "voci": c.get("voci"), "voce_ultima_versiune": c.get("voce_ultima_versiune"),
                        "surse": {h: p.get("contributia_fiecarei_surse_pb") for h, p in (c.get("piata") or {}).items() if isinstance(p, dict)}}
            ep, et = [], ""
            for h in ("6", "24"):
                v = (c.get("reluare_dupa_inghetare") or {}).get(h) or {}
                if v.get("episoade"):
                    ep += v["episoade"]
                    et = "reluare recalculată după înghețare (exploratorie)"
                else:
                    ep += ((c.get("piata") or {}).get(h) or {}).get("episoade") or []
                    et = et or "exploratoriu (reluare walk-forward)"
            return {"q": q, "eticheta": et, "episoade": ep}
        return _safe(f)

    @app.get("/api/m21")
    def m21_api():  # [M21] registrul prospectiv, contul virtual M21 — calculate de emitent o dată pe oră (fișier), nimic recalculat aici
        import json as _j

        def f():
            fr = config.DATA_DIR / "m21" / "stare_m21.json"
            o = _j.loads(fr.read_text(encoding="utf-8")) if fr.exists() else {"stare": "emitentul M21 pornește (prima scriere la următoarea oră fixă)"}
            o.pop("ultimele_predictii", None)
            fs = config.DATA_DIR / "m21" / "supraveghere_m21.json"
            if fs.exists():
                o["supraveghere"] = _j.loads(fs.read_text(encoding="utf-8"))      # scris la fiecare minut de supraveghetorul independent
            em = getattr(engine, "emitent_m21", None)
            o["emitent_viu"] = bool(getattr(engine, "_fir_emitent_m21", None) and engine._fir_emitent_m21.is_alive())
            if em is not None:
                o["emitent_acum"] = {k: v for k, v in em.stare.items() if k != "rezultat"}
            try:
                sv = _j.loads((config.DATA_DIR / "supraveghetor.json").read_text(encoding="utf-8"))
                o["sha_efectiv"] = sv.get("cod")
            except Exception:  # noqa: BLE001
                o["sha_efectiv"] = None
            return o
        return _safe(f)

    @app.get("/api/m21/episoade")
    def m21_episoade_api(q: str = "predictii"):  # [M21] episoadele sursă: predicțiile cu starea lor, tranzacțiile contului
        import json as _j
        import sqlite3 as _sq

        def f():
            if q in ("cont", "termene"):
                fr = config.DATA_DIR / "m21" / "stare_m21.json"
                st = _j.loads(fr.read_text(encoding="utf-8")) if fr.exists() else {}
                if q == "termene":
                    return {"q": q, "episoade": list(reversed(st.get("termene_72h") or []))}
                ref = st.get("cohorta_cont_referinta")
                fc = config.DATA_DIR / "m21" / (f"cont_{ref}.db" if ref else "cont.db")
                if not fc.exists():
                    return {"q": q, "episoade": [], "cohorta": ref}
                c = _sq.connect(f"file:{fc}?mode=ro", uri=True, timeout=5)
                try:
                    rows = c.execute("SELECT varianta, T, simbol, faza, qty, pret, mid, comision + alunecare, ts_cotatie, motiv FROM tranz21 "
                                     "ORDER BY T DESC, varianta, simbol LIMIT 400").fetchall()
                finally:
                    c.close()
                return {"q": q, "cohorta": ref, "episoade": [dict(zip(("varianta", "T", "simbol", "faza", "cantitate", "pret", "mid", "comisioane",
                                                                       "ts_cotatie", "motiv"), r)) for r in rows]}
            fr = config.DATA_DIR / "m21" / "stare_m21.json"
            o = _j.loads(fr.read_text(encoding="utf-8")) if fr.exists() else {}
            return {"q": q, "episoade": o.get("ultimele_predictii") or []}
        return _safe(f)

    @app.get("/api/m22/sume_mici")
    def m22_sume_mici_api():  # [M22 §5.1] de unde vin sumele mici: limitări pe categorie, risc la stop / nominal / marjă / P&L
        from .company import urmeaza
        from . import sume_mici_m22

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                s = {k: v for k, v in (engine.s or {}).items() if k in ("profil_m15", "levier_global", "mod")}
                return sume_mici_m22.raport(con, s)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/m22/episoade")
    def m22_episoade_api():  # [M22 §5.6] pozițiile prospective maturizate, cu evoluția orară, pentru pagina M22
        import json as _j
        import sqlite3 as _sq
        from . import durata_m22, portofoliu_m21

        def f():
            fr = config.DATA_DIR / "m21" / "registru.db"
            if not fr.exists():
                return {"rows": [], "days": [], "exc": [], "eticheta": "registrul prospectiv nu există încă"}
            ref = (portofoliu_m21.citeste_referinta(config.DATA_DIR / "m21") or {}).get("cohorta")
            c = _sq.connect(f"file:{fr}?mode=ro", uri=True, timeout=5)
            try:
                if not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'durata22'").fetchone():
                    return {"rows": [], "days": [], "exc": [], "eticheta": "încă nicio durată maturizată"}
                o = durata_m22.episoade_panou(c, ref)
            finally:
                c.close()
            o["cohorta"] = ref
            return o
        return _safe(f)

    @app.get("/api/m22/publicare")
    def m22_publicare_api():  # [M22 §5.6] publicarea zilnică automată
        import json as _j

        def f():
            fr = config.DATA_DIR / "m21" / "publicare_m22.json"
            return _j.loads(fr.read_text(encoding="utf-8")) if fr.exists() else {"zile": []}
        return _safe(f)

    @app.get("/api/executie")
    def executie_api():  # agentul de execuție: imediat / limită / numerar pe aceeași cantitate, cu rezultatele alternativelor
        from .company import urmeaza
        from . import agent_executie

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'exec_decizii'").fetchone():
                    return {"versiune": agent_executie.VERSIUNE, "decizii": [], "stare": "nicio decizie încă"}
                r = agent_executie.raport(con)
                r["invatare_marja_spread"] = bool(engine.s.get("invatare_marja_spread"))
                r["ultima_decizie_invatare"] = (engine.funnel or {}).get("invatare_decizie")
                r["motiv_invatare"] = (engine.funnel or {}).get("invatare")
                return r
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/astazi")
    def astazi_api():  # mandatul 13 §1: de unde vine fiecare dolar (două surse independente, la cent), moneda, creierele
        from .company import urmeaza
        from . import raport_astazi

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return raport_astazi.ultimul(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/azi")
    def azi_api(la: int = None, observat: float = None):  # [CONT] S7 (06 §5): la ce se referă cardul „Azi”; `la` (ms) = reconstituirea
        from . import contabilitate_azi
        return _safe(contabilitate_azi.din_motor, engine, la, observat)

    @app.get("/api/repornire")
    def repornire_api(proba: int = 0):  # [CONT] 10 §4: repornirea din checkpoint pe registrele firmei; `proba=1` = proba pe loc (copie)
        from . import contabilitate_repornire
        if not proba and calcul_simulare.disponibil(engine):
            return _safe(calcul_simulare.ruleaza, engine, "repornire")
        return _safe(contabilitate_repornire.din_motor, engine, bool(proba))

    @app.get("/api/cotatie")
    def cotatie_api(live: int = 0):  # [CONT] 10 §2: deciziile politicilor la prima cotație executabilă (minut); `live=1` = calculat acum
        from . import contabilitate_cotatie
        return _safe(contabilitate_cotatie.din_motor, engine, bool(live))

    @app.get("/api/surse")
    def surse_api():  # mandatul 12 §2: registrul surselor (acoperire, întârziere, liniștită vs căzută) și alternativele
        from .company import lucrari, surse, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return surse.registru(con, rad=lucrari.radacina())
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/organizare")
    def organizare_api():  # mandatul 12 §4: nașterile automate, birourile virtuale, departamentele, arborele
        from .company import organizare, urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return organizare.arbore(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/comparatie_m11")
    def comparatie_m11():  # mandatul 11 §4B: actual / scanare extinsă / plafon 60, la același capital
        from . import comparatie_m11 as cm
        from .company import urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return cm.raport(con)
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/ciclu/lista")
    def ciclu_lista(id: str, cauza: str = "", pagina: int = 0, pe_pagina: int = 50):
        from . import ciclu
        from .company import urmeaza

        def f():
            con = urmeaza._ro(engine.store.path)
            try:
                return ciclu.lista(con, id, cauza or None, max(0, int(pagina)), max(1, min(int(pe_pagina), 500)))
            finally:
                con.close()
        return _safe(f)

    @app.get("/api/urmeaza/relatie")
    def urmeaza_relatie(sursa: str, sens: int, tinta: str, h: int):
        from .company import urmeaza
        return _safe(lambda: urmeaza.relatie(engine.store.path, sursa, sens, tinta, h))

    @app.get("/api/radar/legatura")
    def radar_legatura(sursa: str, sens: int, tinta: str, h: int):
        """[RADAR] U4 (mandatul 05): pagina legăturii dintre două piețe — starea de acum, istoricul versiunilor, bilanțul
        față de frecvența obișnuită, episoadele favorabile lângă contraexemple și controlul DB = API. Numai citire."""
        from . import radar_urmeaza
        return _safe(lambda: radar_urmeaza.legatura(engine.store.path, sursa, int(sens), tinta, int(h)))

    @app.get("/api/radar/urmeaza_control")
    def radar_urmeaza_control(n: int = 14):
        """[RADAR] U4: controlul DB = API pentru blocul „Cine urmează?” (examenul și evenimentele, refăcute pe alt drum).
        Numai citire. r34: proaspăt 300 s, apoi servit din memorie cu refacere în fundal (radar_cache)."""
        from . import radar_urmeaza
        from .company import urmeaza
        k = max(1, min(int(n), 200))

        def _calc():
            acum = int(time.time() * 1000)
            if calcul_simulare.disponibil(engine):
                return calcul_simulare.ruleaza(engine, "urmeaza_control", acum=acum, n=k)
            api = urmeaza.sumar(engine.store.path, acum_ms=acum, n=k)
            v = radar_urmeaza.control_bloc(engine.store.path, api, acum, k)
            v["legaturi"] = radar_urmeaza.legaturi_afisate(api)
            return v
        return _safe(lambda: _m6(("ufc", k), _calc))

    # [RADAR] r34: cache „servește valoarea de acum, reface în fundal” (radar_cache.py). Pagina cere blocurile la 120 s; cu cache-ul
    # vechi de 60 s fiecare cerere refăcea calculul pe drumul ei (pe stație 4–8,5 s pe bloc). Blocurile cu date orare: proaspete
    # 300 s; „Ce învață acum” 240 s. Pe loc, ca înainte (60 s, fără valoare veche): fișele deschise de clic (agent, membru, poziție)
    # și controlul cardurilor de sus (pagina îl compară cu cardurile vii; o valoare veche ar da „≈ în schimbare” la fiecare reluare).
    from .radar_cache import CacheRadar
    _rc = CacheRadar()
    PROASPAT = {"a": 300, "o": 300, "t": 300, "ufc": 300, "dc": 300, "i": 240, "calib": 600}
    PE_LOC = ("g", "m", "d", "k")

    def _m6(cheie, fn):
        tip = cheie[0]
        return _rc.get(cheie, fn, proaspat=PROASPAT.get(tip, 60), maxim=1800, fundal=tip not in PE_LOC)

    app.state.radar_cache = _rc

    @app.get("/api/radar/cache")
    def radar_cache_stare():
        """[RADAR] r34: starea cache-ului blocurilor radarului (cereri, servite din memorie, refaceri în fundal, durate, erori)."""
        return _safe(_rc.stare)

    @app.get("/api/radar/traseu")
    def radar_traseu(cheie: str = "", alegere: str = ""):
        """[RADAR] M6 (mandatul 07 §5): traseul unei știri reale — recepția, aceeași poveste, faptul extras, cui a fost
        distribuită, ce a anticipat fiecare, ce s-a observat la termen; reușita și contraexemplul. Numai citire. Cache 60 s."""
        from . import radar_traseu
        a = alegere if alegere in ("reusita", "contraexemplu", "ultima") else ""
        return _safe(lambda: _m6(("t", cheie[:64], a), lambda: radar_traseu.traseu_db(engine.store.path, cheie[:64] or None, a or None)))

    @app.get("/api/radar/arbore")
    def radar_arbore():
        """[RADAR] M6 (mandatul 08 §5): arborele generațiilor, locurile de calcul, ipotezele în așteptare, contribuția. Numai citire."""
        from . import radar_arbore as ra
        return _safe(lambda: _m6(("a",), lambda: ra.arbore_db(engine.store.path)))

    @app.get("/api/radar/agent")
    def radar_agent(id: str):
        """[RADAR] M6: fișa unui agent (motivul nașterii, părintele, predicțiile datate, contraexemplul, efectul în USD, examenul)."""
        from . import radar_arbore as ra
        return _safe(lambda: _m6(("g", id[:40]), lambda: ra.agent_db(engine.store.path, id[:40])))

    @app.get("/api/radar/organizare")
    def radar_organizare():
        """[RADAR] M6 (mandatul 08 §5 și §2): birourile virtuale și departamentele (organizare-1) și deciziile schimbate prin
        coordonare (perechile cu / fără din inf_decizii). Numai citire. Cache 60 s."""
        from . import radar_organizare as ro
        return _safe(lambda: _m6(("o",), lambda: ro.organizare_db(engine.store.path)))

    @app.get("/api/radar/invata")
    def radar_invata():
        """[RADAR] S6 (mandatul 06 §6): „Ce învață acum” — pe fiecare flux de învățare: sarcina, dispozitivul, simbolurile,
        observațiile valide pe minut, rata golurilor, ultima prognoză matură, ultimul model comparat, următoarea rulare.
        Numai citire. Cache 60 s."""
        from . import radar_invata as ri
        return _safe(lambda: _m6(("i",), lambda: ri.invata_db(engine.store.path)))

    @app.get("/api/radar/carduri")
    def radar_carduri():
        """[RADAR] N1 (c) (mandatul 03 §1): cele patru carduri de sus (Azi, De la start, Poziții deschise, Tranzacții
        închise) și listele deschise de clic, renumărate din registre pe alt drum, între două amprente egale. Numai citire."""
        from . import radar_carduri as rk
        from . import istoric as ist

        def _api():
            snap = engine.snapshot()                                   # exact ce servește /api/stare
            inst = ist.instantaneu(engine)
            mod = engine.broker.mode
            try:
                from . import contabilitate_pnl
                pnl = (calcul_simulare.ruleaza(engine, "pnl") if calcul_simulare.disponibil(engine)
                       else contabilitate_pnl.situatie(engine.store, engine.paper.mode, engine.s.get("capital_simulare", 10000.0)))
            except Exception:                                          # noqa: BLE001
                pnl = None
            liste = {f: ist.citeste(engine.store.path, mod, f, 0, 1, inst)["total"] for f in ist.FILTRE}
            return snap, inst, pnl, liste
        return _safe(lambda: _m6(("k",), lambda: rk.verificare(engine.store.path, engine.broker.mode, _api)))

    @app.get("/api/radar/decizie/{tid}")
    def radar_decizie(tid: int, mod: str = None):
        """[RADAR] N1 (d) (mandatul 03 §1): în fișa poziției, decizia motorului legată prin ID stabil (D-<bară>-<simbol>) de
        predictions, lab_scenarii_decizie, lab_scenarii și ciclul care a deschis poziția; verificările. Numai citire, cache 60 s."""
        from . import radar_decizie as rd
        if mod and mod != engine.broker.mode:
            return JSONResponse({"eroare": "mod schimbat"}, 409)
        m = engine.broker.mode
        return _safe(lambda: _m6(("d", m, int(tid)), lambda: rd.fisa(engine.store.path, m, int(tid))))

    @app.get("/api/radar/decizie_control")
    def radar_decizie_control():
        """[RADAR] N1 (d): pe toate pozițiile modului, legăturile fișei față de aceleași legături refăcute în SQL (DB = API)."""
        from . import radar_decizie as rd
        m = engine.broker.mode
        return _safe(lambda: _m6(("dc", m), lambda: calcul_simulare.ruleaza(engine, "decizie_control")
                                if calcul_simulare.disponibil(engine) else rd.control_db(engine.store.path, m)))

    @app.get("/api/radar/calibrare")
    def radar_calibrare():
        """[RADAR] r33 (lista veche: radarul din protocol C și tabelul de probabilitate; B20 „calibrare în bani”): beculețul
        DEC în bani, în afara eșantionului — banda de 80% a netului realizat pe treapta de E_net, din cazurile mature de
        dinainte; piețele de acum cu banda lor; controlul DB = API. Numai citire. Cache 10 min (cazurile noi apar o dată pe oră),
        r34: după 10 min servit din memorie cu refacere în fundal."""
        from . import radar_calibrare as rc

        def _calc():
            try:
                dec = radar_familii.contributii(engine).reset_index()
            except Exception:                                          # noqa: BLE001 — fără piețele de acum, harta rămâne
                dec = None
            return rc.calibrare_db(engine.store.path, dec)
        try:
            v = _m6(("calib",), _calc)
        except Exception as e:                                         # noqa: BLE001
            return JSONResponse({"eroare": str(e)[:300]}, 500)
        return JSONResponse(clean(v))

    @app.get("/api/radar/membru")
    def radar_membru(id: str):
        """[RADAR] M6: fișa unui membru de birou virtual (analist|model): nașterea, deciziile cu / fără, contraexemplul, efectul, examenul."""
        from . import radar_organizare as ro
        return _safe(lambda: _m6(("m", id[:80]), lambda: ro.membru_db(engine.store.path, id[:80])))

    @app.get("/api/academie/evenimente")
    def academie_evenimente(pagina: int = 0, pe_pagina: int = 50):
        return _safe(lambda: academy_read.evenimente(engine.store.path, pagina, pe_pagina))

    @app.get("/api/academie/verificare")
    def academie_verificare():  # [RADAR] A7: sumarul /api/academie + aceleași cifre renumărate din registre, același as_of
        from . import radar_academie
        return _safe(lambda: radar_academie.verificare(engine.store.path))

    @app.get("/api/academie/lant/{desk}")
    def academie_lant(desk: str, ts: int | None = None, intrari: int = 0):
        """[RADAR] A7 partea a doua: lanțul unei decizii de birou pe orice bară (analiști → coordonator → CIO → CRO →
        rezultat), cu decizia de control refăcută din prognoze și rezultatul refăcut din etichete. Numai citire."""
        from . import radar_lant
        if calcul_simulare.disponibil(engine):
            return _safe(lambda: calcul_simulare.ruleaza(engine, "lant", desk=desk, ts=ts, intrari=bool(intrari)))
        return _safe(lambda: radar_lant.lant(engine.store.path, desk, ts, bool(intrari)))

    @app.get("/m22")
    def pagina_m22():  # [M22 §5.6] pagina duratei și pozițiilor (istoric / prospectiv / exerciții)
        return FileResponse(STATIC / "m22.html", headers=FARA_CACHE)

    @app.get("/api/m22/istoric")
    def m22_istoric_api():  # [M22] reluarea istorică a pachetului (fișier static, exploratoriu)
        return FileResponse(STATIC / "m22_istoric.json", headers=FARA_CACHE)

    @app.get("/static/ai/{nume}")
    def static_ai(nume: str):  # interfața Contului AI, cu aceleași reguli ca fișierele de mai jos
        f = (STATIC / "ai" / nume).resolve()
        if f.parent != (STATIC / "ai").resolve() or not f.is_file() or f.suffix not in (".js", ".css", ".svg", ".png"):
            return JSONResponse({"eroare": "nu există"}, 404)
        return FileResponse(f, headers=FARA_CACHE)

    @app.get("/static/{nume}")
    def static_file(nume: str):
        f = (STATIC / nume).resolve()
        if f.parent != STATIC.resolve() or not f.is_file() or f.suffix not in (".js", ".css", ".svg", ".png"):
            return JSONResponse({"eroare": "nu există"}, 404)
        return FileResponse(f, headers=FARA_CACHE)

    @app.post("/api/setari")
    async def setari(req: Request):
        body = await req.json()
        if config.DOAR_SIMULARE and (body.get("mod", "simulare") != "simulare" or any(k in body for k in config.SECRETE)):
            return JSONResponse({"eroare": "Profil exclusiv de simulare. Conturile reale sunt blocate."}, 403)
        s = config.load()
        ch = {}
        if "levier_global" in body:
            lv = int(body["levier_global"])
            if lv not in config.LEVIER_PERMIS:
                return JSONResponse({"eroare": "levier nepermis"}, 400)
            ch["levier_global"] = lv
            # plafonul global coboară automat plafoanele pe piețe care îl depășesc
            ch["levier_piete"] = {k: min(v, lv) for k, v in s.get("levier_piete", {}).items()}
        if "levier_piata" in body:
            sym, lv = body["levier_piata"].get("simbol"), body["levier_piata"].get("levier")
            lp = dict(ch.get("levier_piete", s.get("levier_piete", {})))
            if lv in (None, "", 0):
                lp.pop(sym, None)
            else:
                lp[sym] = min(int(lv), int(ch.get("levier_global", s["levier_global"])))
            ch["levier_piete"] = lp
        for k, typ in (("risc_pe_tranzactie_pct", float), ("max_pozitii", int), ("prag_semnal", float),
                       ("capital_simulare", float), ("piete", str), ("kraken_demo", bool), ("notificari", bool),
                       ("kraken_api_key", str), ("kraken_api_secret", str), ("alphavantage_key", str),
                       ("anthropic_key", str), ("stop_zilnic_pct", float), ("piramidare", bool),
                       ("acoperire_btc", bool), ("tinere_max_bare", int), ("consens_min", int), ("cost_x", float),
                       ("stop_mult", float), ("urmarire_k", float), ("pozitie_in_plus_zilnic", bool),
                       ("plafon_pozitii", int), ("piata_noua_zilnic", bool), ("strategie_noua_zilnic", bool),
                       ("promovare_automata", bool), ("invatare_marja_spread", bool), ("profil_m15", bool)):
            if k in body:
                ch[k] = typ(body[k])
        for k, lo, hi in (("consens_min", 1, 8), ("cost_x", 1.0, 5.0), ("stop_mult", 0.5, 3.0), ("urmarire_k", 0.5, 4.0),
                          ("plafon_pozitii", 1, 200)):
            if k in ch:
                ch[k] = max(lo, min(ch[k], hi))
        if "tinere_max_bare" in ch:
            ch["tinere_max_bare"] = max(6, min(ch["tinere_max_bare"], 72))
        if "max_pozitii" in ch:
            ch["max_pozitii"] = max(1, min(ch["max_pozitii"], 200))
        if "prag_semnal" in ch:
            ch["prag_semnal"] = max(0.05, min(ch["prag_semnal"], 0.95))
        if "risc_pe_tranzactie_pct" in ch:
            ch["risc_pe_tranzactie_pct"] = max(0.05, min(ch["risc_pe_tranzactie_pct"], 1.0))  # plafonul tău: 1%
        if "stop_zilnic_pct" in ch:
            ch["stop_zilnic_pct"] = max(0.5, min(ch["stop_zilnic_pct"], config.STOP_ZILNIC_MAX_SIMULARE if config.DOAR_SIMULARE
                                                 else config.STOP_ZILNIC_MAX_REAL))
        if "m15_buget_pct" in body and config.DOAR_SIMULARE:      # riscul simultan al portofoliului, numai în profilul de test
            try:
                ch["m15_buget_pct"] = max(0.5, min(float(body["m15_buget_pct"]), 10.0))
            except (TypeError, ValueError):
                return JSONResponse({"eroare": "buget de portofoliu nevalid"}, 400)
        if "stop_total_pct" in body and config.DOAR_SIMULARE:     # stopul total se schimbă de aici numai în profilul de test
            try:
                ch["stop_total_pct"] = max(1.0, min(float(body["stop_total_pct"]), config.STOP_TOTAL_MAX_SIMULARE))
            except (TypeError, ValueError):
                return JSONResponse({"eroare": "stop total nevalid"}, 400)
        if "mod" in body:
            if body["mod"] == "real":
                if not (s.get("kraken_api_key") and s.get("kraken_api_secret")):
                    return JSONResponse({"eroare": "Adaugă întâi cheile API Kraken."}, 400)
                if not poarta_real_trecuta(engine):
                    return JSONResponse({"eroare": "Dovezile obligatorii din simulare nu sunt încă îndeplinite. "
                                                   "Modul real rămâne blocat."}, 400)
            ch["mod"] = "real" if body["mod"] == "real" else "simulare"
            if ch["mod"] == "real":   # plafoanele de test nu trec niciodată pe bani reali
                ch["stop_zilnic_pct"] = min(float(ch.get("stop_zilnic_pct", s["stop_zilnic_pct"])), config.STOP_ZILNIC_MAX_REAL)
                ch["stop_total_pct"] = min(float(s["stop_total_pct"]), config.STOP_TOTAL_MAX_REAL)
                lv_real = min(int(ch.get("levier_global", s["levier_global"])), config.LEVIER_MAX_REAL)   # nici treptele de test
                ch["levier_global"] = lv_real
                ch["levier_piete"] = {k: min(int(v), lv_real) for k, v in (ch.get("levier_piete") or s.get("levier_piete", {})).items()}
        new = config.save(ch)
        engine.s = new
        if any(k in ch for k in ("kraken_api_key", "kraken_api_secret", "kraken_demo")):
            engine.ex = engine._make_exchange(); engine.live = None
            threading.Thread(target=engine.load_markets, daemon=True).start()
        if "piete" in ch:
            threading.Thread(target=engine.load_markets, daemon=True).start()
        if "mod" in ch:
            engine._live_ok = False  # la trecerea pe bani reali, întâi se verifică pozițiile de pe Kraken
            engine.say(f"Mod schimbat: {'BANI REALI' if ch['mod'] == 'real' else 'SIMULARE'}", "warn")
        return JSONResponse(config.public_view(new))

    @app.post("/api/actiune")
    async def actiune(req: Request):
        tip = (await req.json()).get("tip")
        if tip == "porneste":
            if engine.state.get("oprit_total"):
                return JSONResponse({"eroare": "Robotul e oprit de stopul total. Folosește Rearmează."}, 400)
            engine.s = config.save({"pornit": True}); engine.say("Pornit de tine.")
        elif tip == "opreste":
            engine.s = config.save({"pornit": False}); engine.say("Oprit de tine: nu mai deschide poziții noi.")
        elif tip == "inchide_tot":
            engine.close_all("închis manual")
        elif tip == "rearmeaza":
            engine.rearm()
        elif tip == "antreneaza":
            threading.Thread(target=engine.train, args=("(cerut de tine)",), daemon=True).start()
        elif tip == "reset_simulare":
            with engine._portofoliu_lock:
                engine.paper.reset(engine.s["capital_simulare"])
            engine.state.update({"maxim_simulare": engine.s["capital_simulare"], "oprit_total": False,
                                 "pauza_pana_la": None, "capital_inceput_zi": engine.s["capital_simulare"]})
            engine._save_state(); engine.say("Simulare repornită de la zero.")
        else:
            return JSONResponse({"eroare": "acțiune necunoscută"}, 400)
        return JSONResponse({"ok": True})

    from . import paza_web; paza_web.instaleaza(app)   # noqa: E702 — ultimul strat pus vede primul cererea: nicio pagină străină nu poate schimba ceva aici
    return app
