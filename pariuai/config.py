"""Setări Pariu AI: citite/scrise în date/setari.json, modificabile din interfață."""
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("PARIUAI_DATA", ROOT / "date"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
# Instalarea M31 păstrează registrul și modelele anterioare, dar nu deschide
# nici setările private, nici seiful. Profilul e moștenit și de lucrătorii locali.
DOAR_SIMULARE = os.environ.get("EWT_SIMULARE") == "1" or (
    DATA_DIR == ROOT / "date" and (ROOT / "SIMULARE_M31").is_file())
SETTINGS_FILE = DATA_DIR / ("simulare_m31.json" if DOAR_SIMULARE else "setari.json")

LEVIER_PERMIS = [1, 2, 3, 5, 10]

DEFAULTS = {
    # mod de lucru
    "mod": "simulare",              # "simulare" (bani virtuali, prețuri reale) sau "real"
    "pornit": True,                 # robotul tranzacționează (True) sau doar analizează (False)
    "capital_simulare": 10000.0,    # USD virtuali la pornirea simulării
    "exercitii_cu_estimare_negativa": False,   # 22.12, decizia lui Cosmin: fără intrări când estimarea proprie după costuri e negativă
    # risc
    "levier_global": 2,             # butoanele 1x/2x/3x/5x/10x
    "levier_piete": {},             # {"PF_XBTUSD": 3, ...} suprascrie levierul global
    "risc_pe_tranzactie_pct": 1.0,  # % din cont pierdut dacă se atinge stopul
    "stop_zilnic_pct": 3.0,         # oprire până a doua zi
    "stop_total_pct": 10.0,         # oprire definitivă (pierdere acceptată)
    "m15_buget_pct": 1.2,          # % din capital: riscul simultan al portofoliului M15 (se schimbă numai în profilul de test)
    "max_pozitii": 25,
    "piramidare": True,             # o adăugare la pozițiile câștigătoare deja protejate (niciodată la cele pe pierdere)
    "acoperire_btc": True,          # pozițiile crypto sunt acoperite cu o poziție opusă pe BTC (rămâne doar avantajul AI-ului)
    "tinere_max_bare": 24,          # cât ține cel mult o poziție (bare de 1 h); testat pe 4,5 luni: 24 > 12 în ambele perioade
    "consens_min": 2,               # câte voci trebuie să fie de acord
    "cost_x": 2.0,                  # mișcarea așteptată trebuie să acopere de atâtea ori costurile
    "stop_mult": 1.0,               # lățimea stopului față de cea calculată din volatilitate
    "urmarire_k": 1.5,              # cât de departe urmărește stopul prețul după ce poziția e pe câștig
    # creștere zilnică (laboratorul): la fiecare zi nouă
    "pozitie_in_plus_zilnic": True, # +1 la numărul maxim de poziții (până la plafon)
    "plafon_pozitii": 200,
    "piata_noua_zilnic": True,      # o piață nouă de studiu (aur, indici, dolar, monede spot...)
    "strategie_noua_zilnic": True,  # o strategie nouă în laborator, studiată permanent
    "promovare_automata": True,     # o strategie care bate clar producția devine noile setări
    "piete": "toate",               # "toate" / "crypto" / "actiuni"
    # creier
    "interval": "1h",
    "orizont_bare": 6,              # câte bare înainte prezice (6 x 1h)
    "reantrenare_ore": 24,
    "invatare_marja_spread": False,  # candidat simulat: marjă netă după un spread suplimentar
    "profil_m15": False,             # mandatul 15: portofoliul 10–100 și corecțiile lui, numai în simulare locală (activat pe stație)
    "prag_semnal": 0.35,            # cât de convins trebuie să fie ca să intre (0..1)
    # chei (opționale)
    "kraken_api_key": "",
    "kraken_api_secret": "",
    "kraken_demo": False,           # True = mediul demo Kraken (demo-futures.kraken.com)
    "alphavantage_key": "",         # știri istorice cu scor de sentiment
    "anthropic_key": "",            # Claude citește și clasifică știrile (opțional)
    # notificări pe telefon (aplicația gratuită ntfy, Android/iOS): te abonezi la subiectul de mai jos
    "notificari": True,
    "ntfy_subiect": "",
}

_lock = threading.Lock()
SECRETE = ("kraken_api_key", "kraken_api_secret", "alphavantage_key", "anthropic_key")


def _keyring():
    if DOAR_SIMULARE:
        return None
    try:
        import keyring
        from keyring.backends import fail
        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


STOP_ZILNIC_MAX_SIMULARE, STOP_TOTAL_MAX_SIMULARE = 10.0, 50.0   # numai profilul exclusiv de simulare
STOP_ZILNIC_MAX_REAL, STOP_TOTAL_MAX_REAL = 3.0, 10.0
# 19.12: Cosmin a cerut trepte de levier peste 3× (numai profilul de simulare; levierul efectiv îl dă certitudinea măsurată).
LEVIER_MAX_SIMULARE, LEVIER_MAX_REAL = 10, 3


def limiteaza(data):
    """Plafoane de siguranță pentru profilul public. O limită mai mică se păstrează."""
    if DOAR_SIMULARE:
        import math
        data.update(mod="simulare", notificari=False, ntfy_subiect="", kraken_demo=False,
                    pozitie_in_plus_zilnic=False, **dict.fromkeys(SECRETE, ""))
        # 18.12: Cosmin a ridicat plafoanele de pierdere ale profilului de test (numai simulare): 10% pe zi, 50% total.
        for k, limita in (("risc_pe_tranzactie_pct", 1.0), ("stop_zilnic_pct", STOP_ZILNIC_MAX_SIMULARE),
                          ("stop_total_pct", STOP_TOTAL_MAX_SIMULARE), ("levier_global", LEVIER_MAX_SIMULARE), ("max_pozitii", 100)):
            val = data.get(k)
            if not isinstance(val, (float, int)) or not math.isfinite(val) or val <= 0:
                data["pornit"] = False
                val = limita
            data[k] = min(val, limita)
        data["levier_piete"] = {k: min(v, data["levier_global"]) for k, v in data["levier_piete"].items()}
    return data


def load() -> dict:
    with _lock:
        data = dict(DEFAULTS)
        if SETTINGS_FILE.exists():
            try:
                data.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
            except Exception:
                if DOAR_SIMULARE:
                    data["pornit"] = False
        if DOAR_SIMULARE:
            if not SETTINGS_FILE.exists():
                data["pornit"] = False
            return limiteaza(data)
        if not data.get("ntfy_subiect"):
            import secrets
            data["ntfy_subiect"] = "pariuai-" + secrets.token_hex(6)  # subiect greu de ghicit, doar al tău
            try:  # păstrăm fișierul exact cum era și adăugăm doar subiectul
                raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.exists() else {}
                raw["ntfy_subiect"] = data["ntfy_subiect"]
                tmp = SETTINGS_FILE.with_suffix(".tmp")
                tmp.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, SETTINGS_FILE)
            except Exception:
                pass
        kr = _keyring()
        if kr:
            for k in SECRETE:
                try:
                    v = kr.get_password("PariuAI", k)
                    if v:
                        data[k] = v
                except Exception:
                    pass
        return data


def save(changes: dict) -> dict:
    cur = load()
    with _lock:
        for k, v in changes.items():
            if k in DEFAULTS:
                cur[k] = v
        cur["levier_global"] = int(cur["levier_global"]) if int(cur["levier_global"]) in LEVIER_PERMIS else 2
        limiteaza(cur)
        on_disk = dict(cur)
        kr = _keyring()
        if kr:  # secretele merg în seiful Windows, nu în fișier
            for k in SECRETE:
                if k in changes:
                    try:
                        kr.set_password("PariuAI", k, cur[k] or "")
                        on_disk[k] = ""
                    except Exception:
                        pass
                else:
                    on_disk[k] = "" if on_disk.get(k) and kr.get_password("PariuAI", k) else on_disk.get(k, "")
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(on_disk, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, SETTINGS_FILE)
        return cur


def public_view(s: dict) -> dict:
    """Setările fără secrete, pentru interfață."""
    out = {k: v for k, v in s.items() if "key" not in k and "secret" not in k}
    out["are_chei_kraken"] = bool(s.get("kraken_api_key") and s.get("kraken_api_secret"))
    out["are_cheie_alphavantage"] = bool(s.get("alphavantage_key"))
    out["are_cheie_anthropic"] = bool(s.get("anthropic_key"))
    return out
