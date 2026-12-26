"""Rezerva: ce s-a oprit nu se aruncă. Fiecare lucru oprit stă aici cu cifra care l-a oprit, cu semnul care l-ar trezi și cu data când se verifică din nou.

`unde` spune cine îl verifică: „laborator” (tabelul lunar, citit singur), „umbra” (o umbră din contul curajos, citită singură), „atelier” (simulare refăcută lunar), „coordonator” (cere un studiu, deci un om
sau o echipă; la dată se amintește singur). Când semnul apare, se trezește singur: devine idee „în exercițiu”, iar Cosmin e anunțat. Claude și coordonatorul pot pune și trezi, nimeni nu poate șterge.

Lista de pornire e din studiile făcute până la 25.12.2026; cifrele sunt cele din README-urile lor, după costuri."""
from __future__ import annotations

import calendar
import json
import time

from .unelte import ZI, cate, curata, neutru, nr, ro, vorba

UNDE = ("laborator", "umbra", "atelier", "coordonator")
PAS_S = {"laborator": 31 * ZI, "umbra": ZI, "atelier": 30 * ZI, "coordonator": 90 * ZI}
ZILE_UMBRA, MAX_ISTORIC = 20, 24
_OPRITE = calendar.timegm((2026, 12, 25, 12, 0, 0))
_CLASE_TREND = ("metale", "energie", "indici", "actiuni_sua", "actiuni_asia")

def _simulare(nume, clasa, sens, ore, *conditii, piete=60, acoperire="nimic") -> dict:
    """Aceeași regulă, în limbajul atelierului: el o reface la dată. (serie, semn, prag[, față de]); o serie singură dă numai sensul. Indicii și acțiunile tokenizate se tranzacționează pe Kraken cu 100.000–500.000 USD
    pe zi: la pragul monedelor nu ar rămâne niciuna de calculat."""
    return {"simulare": {"nume": nume, "univers": {"clasa": clasa, "volum_min_usd": 100_000 if clasa in ("indici", "actiuni") else 500_000, "cel_mult_piete": piete}, "cand": [{"serie": c[0]} if len(c) == 1 else {"serie": c[0], "fata_de": c[3] if len(c) > 3 else "valoare", "op": c[1], "prag": c[2]} for c in conditii],
                         "sens": sens, "tine_ore": ore, "stop_pct": None, "tinta_pct": None, "acoperire": acoperire, "cel_mult_deodata": min(10, piete)}}


# (cod, nume, ce face, de ce s-a oprit, cifra, ce ar trezi-o, unde se verifică, cheia pentru verificarea automată, data următoare sau None)
SAMANTA = (
    ("vanator", "Vânătorul de secunde", "Când Binance sare, intră pe Kraken înainte să se miște și el.", "Kraken își mută prețul în 60–80 de milisecunde; ordinul nostru ajunge după circa 500.",
     "zero din 5.939 de sărituri mai lăsau câștig", "Un drum până la bursă de sub 75 de milisecunde în total.", "coordonator", None, None),
    ("dupa_val", "Contra valului, în câteva minute", "După un val mare de ordine sau o lichidare, pariază că prețul se întoarce.", "Valul continuă mai des decât se întoarce, oricât de repede am intra.",
     "−12 pb după val (t −3,7), −20 pb după lichidare (t −5,7)", "Luni în care prețul se întoarce după valuri mai des decât continuă.", "coordonator", None, None),
    ("gldx_xau", "Geamănul de aur: GLDX și XAU", "Vinde fondul GLDX când e mai scump decât aurul și cumpără aurul; câștigă mai ales din finanțare.", "Jumătate din tranzacții pierd, iar dovada nu ajunge.",
     "+46,9 pb pe tranzacție, t 1,9 din 2,5 cerut", "25 de tranzacții noi cu cel puțin +20 pb în medie, iar cu proba dinainte t de cel puțin 2,5.", "coordonator", None, "2027-03-31"),
    ("us100_qqqx", "Geamănul Nasdaq: US100 și QQQX", "Vinde contractul mai scump și cumpără-l pe cel mai ieftin, până se apropie.", "Numai 37% din tranzacții ies pe plus.",
     "+31,7 pb pe tranzacție, t 1,3 din 2,5 cerut", "Pe luni noi: cel puțin 60% pe plus și t de cel puțin 2,5.", "coordonator", None, None),
    ("gemeni_rest", "Ceilalți gemeni: petrol, Coreea, COIN, MSTR, SOXL cu SOXS", "Vinde geamănul scump și cumpără-l pe cel ieftin.", "Depărtarea nu se închide destul cât să acopere cele patru ordine.",
     "între −72 și +19 pb pe tranzacție", "Costuri la jumătate, sau depărtări mult mai mari decât azi.", "coordonator", None, None),
    ("kraken_okx", "Kraken față de OKX, din oră în oră", "Același contract pe două burse: cumpără unde e ieftin, vinde unde e scump.", "Diferența era dintr-un preț vechi: la ora următoare dispare.",
     "−39 pb pe tranzacție, 9% pe plus", "Diferențe de peste 42 pb, cât costă, care țin mai mult de o oră.", "coordonator", None, None),
    ("listari", "Vinde monedele abia listate", "SHORT pe monedele de 14–90 de zile, acoperit cu Bitcoin și Ethereum.", "Puține monede explodează și mănâncă tot câștigul de la celelalte.",
     "+7,3% pe an, t 0,96 din 2 cerut", "Cel puțin 10 monede potrivite deodată pe Kraken și „de propus” în laborator.", "laborator", {"casute": [["listari", "monede_mici"]]}, None),
    ("listari_long", "Cumpără la listarea pe Kraken", "LONG imediat ce o monedă apare pe Kraken.", "După listare prețul scade față de piață, nu urcă.",
     "−6,2% pe an, t −1,9", "O perioadă în care monedele abia listate bat piața luni la rând.", "coordonator", None, None),
    ("trend_traditional", "Trendul pe aur, energie, indici și acțiuni", "Cumpără ce urcă și vinde ce coboară, pe mișcarea din 1, 3 și 12 luni.", "Cine ține LONG plătește finanțare de 8–30% pe an și pierde tot câștigul.",
     "−4,6% pe an, t −2,2", "Finanțare mult mai mică la aur, petrol și indici; laboratorul trece una din clase la „de propus”.", "laborator", {"casute": [["trend", c] for c in _CLASE_TREND]}, None),
    ("noaptea", "Indicii, ținuți numai noaptea", "LONG pe indici de la închiderea bursei până la deschidere.", "Costul e de patru ori cât câștigul.",
     "+3,6 pb pe noapte la S&P 500, cost 16 pb", "Un cost dus-întors sub 3 pb.", "atelier", _simulare("Indicii, ținuți numai noaptea", "indici", "LONG", 16, ("ora", "=", 21), ("ziua", "<", 4)), None),
    ("weekend", "Contra mișcării de weekend la acțiuni", "Duminică, contra depărtării acțiunilor tokenizate de prețul de vineri.", "În proba ascunsă, depărtarea de duminică nu s-a mai întors luni.",
     "t 1,29; Sharpe 0,44 în probă", "Cel puțin 30 de weekenduri noi în care depărtarea se întoarce luni.", "atelier", _simulare("Contra mișcării de weekend la acțiuni", "actiuni", "contra", 18, ("ziua", "=", 6), ("ora", "=", 20), ("pret_abateri_24h", ">", 1), ("pret_schimbare_24h",)), None),
    ("raport_perechi", "Raportul dintre două piețe tradiționale", "Pariază că raportul dintre două prețuri revine, sau că merge mai departe.", "Pierde în amândouă felurile.",
     "−8,0% și −4,9% pe an (t −8,0 și −4,9)", "Costuri și finanțare mult mai mici pe amândouă picioarele.", "coordonator", None, None),
    ("soxl_soxs", "SOXL și SOXS vândute împreună", "Vinde amândouă fondurile cu levier pe semiconductori, care pierd din salturile zilnice.", "Rezultatul depinde mult de ziua în care le readuci la mărimi egale.",
     "+6,3% pe an, t 2,17; Sharpe 0,26 din 0,5 cerut", "Laboratorul o trece la „de propus”.", "laborator", {"casute": [["c3", "actiuni_sua"]]}, None),
    ("contra_socului", "Contra șocului", "După o zi cu mișcare neobișnuit de mare, stă 1–5 zile contra ei.", "Nici înainte de costuri nu iese pe plus.",
     "−17,5% pe an la monede, t −1,8", "Laboratorul trece una din clase la „de propus”.", "laborator", {"casute": [["revenire", c] for c in ("monede_mari", "monede_mici", *_CLASE_TREND)]}, None),
    ("revenire_relativa", "Revenirea față de piață", "Cumpără monedele rămase în urma pieței și vinde-le pe cele duse prea sus.", "Câștigul e de 5–6 pb pe dolar, exact cât costul, și vine aproape tot în prima oră.",
     "−7,5% pe an după costuri, +12,1% înainte", "Ordine care ajung în prima oră la un cost sub 2 pb pe latură.", "coordonator", None, None),
    ("perechi_monede", "Perechi de monede cu aceeași poveste", "Când două monede asemănătoare se depărtează, pariază că se apropie.", "Înainte de costuri e abia pe plus.",
     "−3,7% pe an, t −1,0", "Costuri la jumătate și un câștig de cel puțin 5% pe an înainte de ele.", "coordonator", None, None),
    ("cadere_piata", "Cumpără după o cădere a întregii piețe", "LONG 24 de ore după ce cade toată piața.", "Nu se deosebește de noroc: 91 de episoade, pe plus în 2 din 4 ani.",
     "+5,1% pe an, t 0,5; −4,7% în proba ascunsă", "Căderi noi după care piața își revine în 24 de ore mai des decât la întâmplare.", "atelier", _simulare("După o cădere a întregii piețe", "mari", "LONG", 24, ("piete_care_urca_24h", "<", 0.1), ("btc_schimbare_24h", "<", -0.05)), None),
    ("orele_21_23", "Bitcoin și Ethereum între 21 și 23 UTC", "LONG numai în cele două ore, în fiecare seară.", "Câștigul e adevărat înainte de costuri, dar costul îl depășește.",
     "+27% pe an înainte de costuri, −19% după", "Un cost sub 1 pb pe latură. Până atunci: ore bune de cumpărat ce oricum cumpărăm.", "atelier", _simulare("Bitcoin și Ethereum între 21 și 23 UTC", "mari", "LONG", 2, ("ora", "=", 21), piete=2), None),
    ("urcari_cu_volum", "Urcările cu volum mare continuă", "LONG 3 zile pe monedele care au urcat mult față de piață, cu volum mare.", "Merge numai în lunile în care urcă toată piața.",
     "+179 pb în 3 zile, t 1,6; în lunile laterale +40 pb", "Piața intră în urcare pe 30 de zile.", "atelier", _simulare("Urcările cu volum mare continuă", "mici", "LONG", 72, ("pret_schimbare_72h", ">", 0.9, "loc"), ("volum_24h_raport", ">", 3), acoperire="piata"), None),
    ("contra_multimii", "Contra mulțimii", "Când finanțarea e la extremă și pozițiile cresc, intră invers față de mulțime.", "Monedele cu finanțare foarte negativă au continuat să scadă.",
     "+1,7% pe an (t 0,1) pe Binance, −4,8% pe Kraken", "O simulare pe Kraken cu t peste prag, pe pozițiile deschise adevărate.", "atelier", _simulare("Contra mulțimii care stă LONG", "toate", "SHORT", 168, ("finantare_24h", ">", 0.95, "procent90"), ("pozitii_deschise_schimbare_7z", ">", 0.2), acoperire="btc"), None),
    ("neutru_monede", "Neutru pe monede: spot și perpetuu", "Cumpără moneda pe spot și vinde perpetuul: câștigă finanțarea, prețul nu contează.", "Spotul Kraken costă 0,40–0,80% pe ordin.",
     "1,5–2,2% pe an la BTC și ETH, sub dobânda fără risc de 4%", "Comision spot mult mai mic, sau finanțare de câteva ori mai mare la BTC și ETH.", "coordonator", None, None),
    ("moment", "Cumpără ce a urcat mai mult, vinde ce a scăzut", "Ordonează piețele după ultimele 28 de zile.", "Din 2024 nu mai aduce aproape nimic.",
     "+6,7% pe an, t 0,65; din 2024 +0,3%", "Laboratorul o trece la „de propus”.", "laborator", {"casute": [["ordonare", c] for c in ("monede_mari", "monede_mici", "actiuni_sua")]}, None),
    ("canal", "Canalul de 55 și 20 de zile", "LONG la maximul pe 55 de zile, ieșire la minimul pe 20.", "E același pariu cu trendul săptămânal pe care îl avem deja în cont.",
     "+16,3% pe an, t 1,34", "t peste 2,5 pe date noi, în luni în care trendul din cont pierde.", "coordonator", None, None),
    ("trend_btc_eth", "Trendul numai pe Bitcoin și Ethereum", "Aceeași regulă săptămânală de trend, numai pe cele două mari.", "Cea mai aproape de prag dintre stiluri, dar cu scădere de 51,5% și sprijinită pe zece săptămâni bune.",
     "+40,6% pe an, t 2,57, sub pragul corectat", "Laboratorul trece trendul pe monede mari la „de propus”.", "laborator", {"casute": [["trend_cont", "monede_mari"]]}, None),
    ("zilele_saptamanii", "Zilele bune ale săptămânii", "Cumpără în zilele care au mers în trecut, vinde în celelalte.", "Pierde și pe tot istoricul, și din 2024 încoace.",
     "−62,6% pe an, t −2,3", "Un tipar pe zile care ține doi ani la rând, după costuri.", "coordonator", None, None),
    ("linistite_agitate", "Cumpără monedele liniștite, vinde-le pe cele agitate", "LONG pe cele cu mișcări mici, SHORT pe cele cu mișcări mari.", "Pe plus, dar prea puțin sigur pentru câte variante s-au încercat.",
     "+16,0% pe an, t 1,58; din 2024 +31,8%", "t peste 2,5 pe lunile de după decembrie 2026.", "coordonator", None, None),
    ("tonul_stirilor", "Tonul știrilor", "LONG după o știre bună, SHORT după una rea.", "Circa 95% din mișcare e deja făcută când primim știrea, iar tonul e citit corect cam la jumătate din titluri.",
     "−25 până la −31 pb după costuri, din 3.217 știri", "Știri primite în câteva secunde și un ton corect la cel puțin 70% din titluri.", "coordonator", None, None),
    ("directia", "Urcă sau scade mâine, calculat", "Patru modele care calculează direcția fiecărei piețe la 1 și la 7 zile.", "Niciunul nu bate dovedit frecvența de bază.",
     "+0,23% peste frecvența de bază, t 0,8", "Intrări noi (poziții deschise, finanțare, Colectorul) care trec pragul pe un an nevăzut.", "coordonator", None, None),
)


# ce nu se poate scrie ca regulă în limbajul atelierului (perechi, două burse, secunde, știri, modele): nu se propune ca simulare
FARA_REGULA = frozenset(("vanator", "dupa_val", "gldx_xau", "us100_qqqx", "gemeni_rest", "kraken_okx", "raport_perechi", "soxl_soxs", "perechi_monede", "neutru_monede", "tonul_stirilor", "directia"))


def _data(x) -> float | None:
    """„2027-03-31” → clipa (ora 9, după ceasul calculatorului); un număr rămâne cum e."""
    if nr(x) is not None:
        return nr(x) if 1.5e9 < nr(x) < 4e9 else None
    try:
        return time.mktime((*time.strptime(x, "%Y-%m-%d")[:3], 9, 0, 0, 0, 0, -1)) if isinstance(x, str) else None
    except (ValueError, OverflowError):
        return None


def _istoric(r) -> list:
    try:
        x = json.loads(r["istoric"] or "[]")
    except ValueError:
        x = []
    return [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


def _adauga(B, r, t, text):
    B.pune("UPDATE rezerva SET istoric=? WHERE id=?", json.dumps([{"t": int(t), "text": curata(text, 300)}, *_istoric(r)][:MAX_ISTORIC], ensure_ascii=False), r["id"])


def seamana(B, t):
    """Pune în Rezervă ce lipsește din lista de pornire. Ce a fost deja trezit sau schimbat rămâne cum e; o regulă îndreptată între timp o înlocuiește pe cea veche dacă aceea nu s-a calculat sau nu a dat nicio tranzacție."""
    au = {r["cod"] for r in B.randuri("SELECT cod FROM rezerva WHERE cod IS NOT NULL")}
    lipsa = [x for x in SAMANTA if x[0] not in au]
    for cod, *_, unde, cheie, _cand in SAMANTA:              # rândurile puse înainte să existe regula lor de verificare, sau cu una mai veche și încă necalculată
        if cod in au and cheie:
            c, r = json.dumps(cheie, ensure_ascii=False), B.rand("SELECT * FROM rezerva WHERE cod=? AND stare='doarme'", cod)
            v = json.loads(r["cheie"]) if r and r["cheie"] else None
            if r and (v is None or "simulare" in v and v["simulare"] != cheie.get("simulare") and ("atelier" not in v or "nicio tranzacție" in (r["ultimul"] or ""))):
                B.pune("UPDATE rezerva SET cheie=?, unde=?, urmatoarea=? WHERE id=?", c, unde, t if unde == "atelier" else r["urmatoarea"], r["id"])
    if lipsa:
        with B:
            for cod, nume, ce, de_ce, cifra, trezire, unde, cheie, cand in lipsa:
                pune(B, max(t, _OPRITE), nume, ce, de_ce, cifra, trezire, unde, "orchestrator", cheie, _data(cand), cod=cod, oprita_la=_OPRITE)


def pune(B, t, nume, ce, de_ce=None, cifra=None, trezire=None, unde="coordonator", cine="orchestrator", cheie=None, urmatoarea=None, cod=None, idee=None, oprita_la=None) -> int | None:
    """Un lucru nou în Rezervă. Același nume, adormit deja, se aduce la zi în loc să se dubleze; o idee trezită care se oprește iar se întoarce pe rândul ei, cu istoria și cu verificarea automată pe care o avea."""
    nume, ce = vorba(nume, 90), vorba(ce, 400)
    if not nume or unde not in UNDE:
        return None
    de_ce, cifra, trezire = vorba(de_ce, 400) or None, vorba(cifra, 160) or None, vorba(trezire, 300) or None
    cheie_ = json.dumps(cheie, ensure_ascii=False) if isinstance(cheie, dict) else None
    urm = urmatoarea or t + PAS_S[unde]
    vechi = B.rand("SELECT * FROM rezerva WHERE stare='doarme' AND nume=? OR idee IS NOT NULL AND idee=? ORDER BY stare!='doarme', id DESC LIMIT 1", nume, idee)
    if vechi:
        doarme = vechi["stare"] == "doarme"
        if unde == "coordonator" and not cheie_ and vechi["cheie"]:
            unde, urm = vechi["unde"], urmatoarea or t + PAS_S[vechi["unde"]]
        B.pune("UPDATE rezerva SET stare='doarme', ce=?, de_ce_oprit=COALESCE(?,de_ce_oprit), cifra=COALESCE(?,cifra), trezire=COALESCE(?,trezire), unde=?, cheie=COALESCE(?,cheie), urmatoarea=?, verificat_la=?, oprita_la=? WHERE id=?", ce or vechi["ce"], de_ce, cifra, trezire, unde, cheie_, urm,
               vechi["verificat_la"] if doarme else t, vechi["oprita_la"] if doarme else t, vechi["id"])
        _adauga(B, vechi, t, ("Adusă la zi" if doarme else "Oprită din nou") + (f": {de_ce}" if de_ce else "."))
        return vechi["id"]
    return B.pune("INSERT INTO rezerva (cod, nume, ce, de_ce_oprit, cifra, trezire, unde, verificat_la, urmatoarea, ultimul, istoric, cheie, stare, idee, cine, oprita_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'doarme',?,?,?)", cod, nume, ce, de_ce, cifra, trezire, unde,
                  oprita_la or t, urm, None, json.dumps([{"t": int(oprita_la or t), "text": curata("Oprită" + (f": {cifra}" if cifra else "") + ".", 300)}], ensure_ascii=False), cheie_, idee, cine, oprita_la or t)


def adormita(B, id_) -> dict | None:
    return B.rand("SELECT * FROM rezerva WHERE id=? AND stare='doarme'", id_)


def trezeste(B, r, t, cine, motiv, stare_idee) -> int:
    """Iese din Rezervă și devine (sau redevine) idee. `stare_idee`: „exercitiu” când a trezit-o o cifră, „studiu” când a cerut-o cineva. Întoarce numărul ideii."""
    motiv = vorba(motiv, 500) or None
    id_ = r["idee"] if r["idee"] and B.una("SELECT 1 FROM idei WHERE id=?", r["idee"]) else B.pune("INSERT INTO idei (t, cine, titlu, text, stare, schimbat_la, vazuta) VALUES (?,?,?,?,'rezerva',?,1)", t, r["cine"] or "orchestrator", r["nume"], r["ce"], t)
    B.pune("UPDATE idei SET stare=?, motiv=?, schimbat_la=? WHERE id=?", stare_idee, motiv, t, id_)
    B.pune("UPDATE rezerva SET stare='trezita', idee=?, verificat_la=? WHERE id=?", id_, t, r["id"])
    _adauga(B, r, t, "Trezită" + (f": {motiv}" if motiv else "."))
    return id_


# ---------- verificarea automată ----------
def _laborator(r, lab) -> tuple | None:
    """(clipa, textul, trezită?, data următoare) din tabelul lunar, pentru căsuțele acestui rând."""
    vrea = {tuple(x) for x in (json.loads(r["cheie"] or "{}").get("casute") or []) if isinstance(x, list) and len(x) == 2}
    c = [x for x in (lab.get("casute") if isinstance(lab.get("casute"), list) else []) if isinstance(x, dict) and isinstance(x.get("metoda"), str) and isinstance(x.get("clasa"), str) and (x["metoda"], x["clasa"]) in vrea and not x.get("neactualizata")]
    la = nr(lab.get("la"))
    if not c or not la:
        return None
    scurt = {x["id"]: x.get("scurt") for x in (lab.get("clase") if isinstance(lab.get("clase"), list) else []) if isinstance(x, dict) and isinstance(x.get("id"), str)}
    ord_ = {"de propus": 0, "de urmărit": 1}
    c.sort(key=lambda x: (ord_.get(str(x.get("verdict")), 2), -(nr(x.get("an_pct")) or -1e9)))
    text = "; ".join(f"{curata(scurt.get(x['clasa']), 20) or x['clasa']} {ro(x.get('an_pct'), 1, True)}% în 12 luni, „{curata(x.get('verdict'), 20)}”" for x in c[:3])
    return la / 1000, "Laborator: " + text, c[0].get("verdict") == "de propus", _data(lab.get("urmatoarea"))


def _umbra(r, curajos) -> tuple | None:
    vrea = json.loads(r["cheie"] or "{}").get("umbra")
    u = next((x for x in (curajos.get("umbre") if isinstance(curajos.get("umbre"), list) else []) if isinstance(x, dict) and vrea and x.get("id") == vrea), None)
    la, zile, pe_zi, net = nr(curajos.get("scris_la")), nr((u or {}).get("zile")), nr((u or {}).get("usd_zi")), nr((u or {}).get("net_usd"))
    if u is None or not la:
        return None
    return la, f"Umbra: {ro(net, 2, True)} USD, {ro(pe_zi, 2, True)} pe zi, în {ro(zile, 0)} zile", bool((zile or 0) >= ZILE_UMBRA and (pe_zi or 0) > 0 and (net or 0) > 0), la + ZI


def verifica(B, t, lab=None, curajos=None) -> list[str]:
    """Citește ce au scris laboratorul și contul curajos despre cele adormite. Întoarce anunțurile celor trezite (deja mutate în „exercițiu”)."""
    anunturi = []
    for r in B.randuri("SELECT * FROM rezerva WHERE stare='doarme' AND unde IN ('laborator','umbra') AND cheie IS NOT NULL"):
        x = _laborator(r, lab) if r["unde"] == "laborator" and isinstance(lab, dict) else _umbra(r, curajos) if r["unde"] == "umbra" and isinstance(curajos, dict) else None
        if x is None:
            continue
        la, text, trezita, urm = x
        if la <= (r["verificat_la"] or 0) + (0 if r["unde"] == "laborator" else ZI):       # nimic măsurat după ce s-a oprit; cifra dinainte se arată o dată, dar nu trezește
            if r["ultimul"] is None:
                B.pune("UPDATE rezerva SET ultimul=?, urmatoarea=COALESCE(?,urmatoarea) WHERE id=?", text, urm, r["id"])
            continue
        with B:
            if text != r["ultimul"]:
                _adauga(B, r, la, text)
            B.pune("UPDATE rezerva SET verificat_la=?, ultimul=?, urmatoarea=? WHERE id=?", la, text, urm or t + PAS_S[r["unde"]], r["id"])
            if trezita:
                trezeste(B, B.rand("SELECT * FROM rezerva WHERE id=?", r["id"]), t, "aplicatia", text + ".", "exercitiu")
                anunturi.append(f"S-a trezit din rezervă: {r['nume']}. {text}. Trece în exercițiu; brațul cu bani virtuali îl pornește coordonatorul.")
    return anunturi


# ---------- ce se vede ----------
def lista(B) -> list[dict]:
    """Pentru ecran: cele adormite, după data verificării (cele fără dată, la urmă), apoi ultimele trezite."""
    s = lambda x: int(x) if nr(x) is not None else None
    R = B.randuri("SELECT * FROM rezerva WHERE stare='doarme' ORDER BY COALESCE(urmatoarea,9e15), id LIMIT 80") + B.randuri("SELECT * FROM rezerva WHERE stare='trezita' ORDER BY verificat_la DESC, id LIMIT 12")
    return [{"id": r["id"], "nume": r["nume"], "ce": r["ce"], "de_ce_oprit": r["de_ce_oprit"], "cifra": r["cifra"], "trezire": r["trezire"], "unde": r["unde"], "verificat_la": s(r["verificat_la"]), "urmatoarea": s(r["urmatoarea"]) if r["stare"] == "doarme" else None,
             "ultimul": r["ultimul"], "istoric": _istoric(r)[:12], "stare": r["stare"], "idee": r["idee"]} for r in R]


def pentru_claude(B, t, f, tot=True) -> list[str]:
    """Toate rândurile adormite, pe scurt (numele și ultima cifră), ca să nu propună din nou ce s-a încercat. Cu ce face și ce l-ar trezi: întâi cele care îl așteaptă (nu le verifică nimeni singur și le-a trecut data),
    apoi, cât încape, cele puse ultimele. Ordinea: cele de verificat, studiile, apoi ideile, cele mai noi întâi. `tot` False (gândirea programată): pe larg numai câteva, altele la fiecare gândire, ca în câteva
    ore să le fi văzut pe toate, fără să i le trimitem de fiecare dată."""
    R = B.randuri("SELECT * FROM rezerva WHERE stare='doarme' ORDER BY (unde='coordonator' AND urmatoarea IS NOT NULL AND urmatoarea<?) DESC, cine!='orchestrator', CASE WHEN cine='orchestrator' THEN id ELSE -id END LIMIT 400", t)
    trecuta = lambda r: r["unde"] == "coordonator" and r["urmatoarea"] and r["urmatoarea"] < t
    larg = lambda r: f"{r['ce']}" + (f" Ar trezi-o: {r['trezire']}" if r["trezire"] else "") + (" DE VERIFICAT: data a trecut." if trecuta(r) else "")
    buget, k = int((10_000 if tot else 3_800) * f), 0 if tot else 5 * (B.una("SELECT COUNT(*) FROM apeluri") or 0)
    loc = {r["id"]: (i - k) % len(R) for i, r in enumerate(R)}
    for n in (90, 60, 36, 0):                                # cât din cifră încape la toate
        pe_scurt = [f"[{r['id']}] {r['nume']}" + (f": {curata(r['ultimul'] or r['cifra'], n)}" if n and (r["ultimul"] or r["cifra"]) else "") for r in R]
        if sum(map(len, pe_scurt)) <= .75 * buget:
            break
    ramas, detalii = buget - sum(map(len, pe_scurt)), {}
    for r in sorted(R, key=lambda r: (not trecuta(r), *((-(r["oprita_la"] or 0), -r["id"]) if tot else (loc[r["id"]],)))):
        x = larg(r)
        if trecuta(r) and len(detalii) < 12 or len(x) <= ramas:
            detalii[r["id"]], ramas = x, ramas - len(x)
    o, plin = [], 0
    for r, s in zip(R, pe_scurt):
        s += ("" if s.endswith("…") else ".") + (f" {detalii[r['id']]}" if r["id"] in detalii else "")
        plin += len(s)
        if plin > 1.3 * buget and r["id"] not in detalii:
            o.append(f"Și încă {cate(len(R) - len(o), 'un rând', 'rânduri')}, mai vechi, din ideile tale.")
            break
        o.append(neutru(s))
    return o or ["Goală."]
