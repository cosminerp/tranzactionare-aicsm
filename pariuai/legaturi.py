"""Legăturile dintre capitolele AI-ului, într-un singur loc.

Fiecare capitol are module proprii și comunică cu celelalte NUMAI prin contractele de mai jos: funcții cu parametri numiți,
tabele cu coloane fixe, fișiere JSON cu chei fixe, rute HTTP și cheile citite de panou. Un update modifică un capitol;
contractele lui rămân aceleași sau se schimbă aici, explicit, iar `tests/test_legaturi.py` (rulat de supraveghetor înaintea
oricărei instalări) verifică faptic fiecare legătură: funcția există cu parametrii declarați, tabelul are coloanele, fișierul
produs de capitolul-sursă conține cheile pe care le citește capitolul-destinație (inclusiv panoul). O legătură ruptă oprește
instalarea, înainte să ajungă la stație.

Capitolele (ordinea fluxului):
  1. cotatii      — fluxul de prețuri și alegerea cotației pe pereche
  2. observator   — secunda, minutul, etichetele, învățarea online, execuția virtuală, fișele
  3. model        — trăsăturile, modelele, evaluatorul imuabil
  4. generatii    — termenele de 6 h, candidații, versiunile, promovarea
  5. stiri        — instantaneul versionat și metodele de text
  6. continuare   — politica de după 6 h (M25 v2, M10, M13)
  7. voci         — contribuția vocilor în bani (M49)
  8. verificari   — reconciliere, registrul metodelor
  9. companie     — pornirea, cadența, fișierele de stare
 10. panou        — rutele HTTP și ce citește pagina
"""

CAPITOLE = {
    "cotatii": ["pariuai.wsfeed", "pariuai.cotatii_m26"],
    "observator": ["pariuai.observator_m26"],
    "model": ["pariuai.model_m26"],
    "generatii": ["pariuai.generatii_m26"],
    "stiri": ["pariuai.stiri_m26"],
    "continuare": ["pariuai.continuare_m25"],
    "voci": ["pariuai.voci_m49"],
    "verificari": ["pariuai.verificare_m26", "pariuai.metode_m26", "pariuai.raport_m26"],
    "companie": ["pariuai.companie_m26"],
    "panou": ["pariuai.monitor", "pariuai/static/monitor.js", "pariuai.web", "pariuai/static/m26.js", "pariuai/static/m24.js"],
}

# (capitol-sursă, capitol-destinație, modul, funcție, parametrii obligatorii în ordine)
FUNCTII = [
    ("cotatii", "companie", "pariuai.wsfeed", "TickerFeed.snapshot", ["self", "consumator"]),
    ("cotatii", "companie", "pariuai.wsfeed", "TickerFeed.ia_tranzactii", ["self"]),
    ("cotatii", "companie", "pariuai.wsfeed", "TickerFeed.dezechilibru_carte", ["self", "n"]),
    ("cotatii", "companie", "pariuai.wsfeed", "TickerFeed.set_carte", ["self", "ids"]),
    ("cotatii", "motor", "pariuai.cotatii_m26", "alege", ["rest", "ws", "acum", "varsta_flux_s"]),
    ("observator", "companie", "pariuai.observator_m26", "Observator.pas", ["self", "tickers", "acum", "tranzactii", "carte"]),
    ("observator", "companie", "pariuai.observator_m26", "Observator.stare", ["self"]),
    ("observator", "companie", "pariuai.observator_m26", "Observator.revizuieste_finantare", ["self", "acum_s"]),
    ("observator", "generatii", "pariuai.observator_m26", "Observator.inlocuieste_campion", ["self", "model", "versiune", "parinte", "motiv"]),
    ("model", "observator", "pariuai.model_m26", "prezice", ["m", "F", "spread_pb"]),
    ("model", "observator", "pariuai.model_m26", "actualizeaza", ["m", "F", "miscare", "prag"]),
    ("model", "observator", "pariuai.model_m26", "alegere", ["out"]),
    ("model", "generatii", "pariuai.model_m26", "antreneaza_lot", ["cfg", "F", "miscare", "prag"]),
    ("model", "generatii", "pariuai.model_m26", "valideaza_config", ["cfg"]),
    ("model", "generatii", "pariuai.model_m26", "scoruri", ["out", "cls", "miscare"]),
    ("generatii", "companie", "pariuai.generatii_m26", "Generatii.ciclu", ["self", "acum_s", "intarziere_p99_s"]),
    ("generatii", "companie", "pariuai.generatii_m26", "Generatii.raport", ["self"]),
    ("stiri", "companie", "pariuai.stiri_m26", "actualizeaza", ["memorie_db", "dosar", "acum_ms"]),
    ("stiri", "observator", "pariuai.stiri_m26", "vector", ["dosar", "acum_ms"]),
    ("stiri", "continuare", "pariuai.stiri_m26", "numara", ["dosar", "simbol", "de_la", "pana_la"]),
    ("stiri", "companie", "pariuai.stiri_m26", "studiu_durata", ["memorie_db", "dosar", "acum_ms"]),
    ("continuare", "motor", "pariuai.continuare_m25", "ciclu", ["registru", "dosar", "finantare", "acum_ms", "stiri"]),
    ("continuare", "panou", "pariuai.continuare_m25", "raport", ["dosar"]),
    ("voci", "companie", "pariuai.voci_m49", "calculeaza", ["memorie_db", "zile", "acum_ms"]),
    ("verificari", "companie", "pariuai.verificare_m26", "verifica", ["memorie_db", "simulare_json", "acum_ms"]),
    ("verificari", "companie", "pariuai.metode_m26", "registru", ["activitate", "acum"]),
    ("verificari", "companie", "pariuai.raport_m26", "complet", ["dosar"]),
    ("companie", "panou", "pariuai.companie_m26", "stare_api", ["dosar"]),
]

# tabele: (fișier relativ la dosarul capitolului, tabel, coloane obligatorii)
TABELE = {
    "observator_zi": [
        ("prognoza", ["minut", "versiune", "simboluri_v", "emis_la", "feature_hash", "f_forma", "f", "o_forma", "o", "alegere", "motiv", "prag", "calitate"]),
        ("eticheta", ["minut", "label_end", "label_available_at", "forma", "blob"]),
        ("scor_minut", ["minut", "versiune", "cohorta", "n", "brier", "ll", "bu", "bu_baza", "saltur", "alarme_false", "ratate", "prinse"]),
        ("economic", ["forecast_id", "revizie", "simbol", "emitted_at", "first_executable_at", "label_end", "iesire_la", "alegere",
                      "net_long", "net_short", "net_ales", "r60", "finantare", "costs", "data_quality", "version_id", "disponibil_la"]),
        ("episod", ["id", "minut", "simbol", "tip", "cauza", "ipoteze", "corp"]),
        ("alerta", ["episode_id", "t", "simbol", "scor", "sens", "mid", "prag", "componente", "p_continuare"]),
    ],
    "generatii": [
        ("candidat", ["id", "parinte", "nascut", "config", "cfg_hash", "stare", "motiv", "tip", "expira", "schimbat", "ipoteza", "inchis", "ore_calcul"]),
        ("versiune", ["version_id", "cand_id", "parent_id", "slot", "model", "sha", "creat", "n_antrenare"]),
        ("scor", ["cand_id", "minut", "n", "brier", "ll", "bu", "net_est", "n_alese"]),
        ("generatie", ["slot", "rulat_la", "corp"]),
    ],
    "continuare": [
        ("decizie2", ["k", "t_dec", "scris", "exec_ts", "corp", "sha"]),
        ("executie2", ["k", "ts", "corp"]),
        ("rezultat_rev", ["k", "revizie", "sha_initial", "disponibil_la", "motiv", "versiune", "corp", "sha"]),
        ("model2", ["versiune", "antrenat_la", "corp", "sha", "folosite"]),
    ],
}

# cheile pe care le CITEȘTE destinația din ce produce sursa (dicționarele de stare / raport)
CHEI = {
    "observator.stare -> panou(m26.js)": ["piete", "catalog_v", "secunde_cu_date_ultimul_minut", "p95_ms", "p99_ms", "intarziere_p99_s",
                                          "minut_ms", "secunde_ratate", "prag_alerta_sesiune", "alerte", "prognoze_in_asteptare",
                                          "executii_virtuale_in_curs", "versiune", "actualizari_online", "ultima_invatare", "octeti_azi",
                                          "restaurat_din", "cursor"],
    "companie.stare -> panou(m26.js)": ["sursa", "flux", "cotatii", "urmatorul_termen", "scris_la", "erori"],
    "raport_m26.complet -> panou(m26.js)": ["calitate", "economic", "episoade", "reactie"],
    "raport_m26.episoade -> panou(m26.js)": ["tipuri", "ipoteze", "ratate"],
    "generatii.raport -> panou(m26.js)": ["candidati", "generatii", "variante_incercate"],
    "generatii.candidat -> panou(m26.js)": ["id", "tip", "stare", "schimbat", "exemple", "brier", "net_estimat_pb", "motiv", "ipoteza"],
    "continuare.raport -> panou(m24.js)": ["versiune", "decizii", "decizii_tardive", "rezultate", "stari", "revizii", "brate",
                                            "brate_negative_la_decizie", "brate_retro", "model", "ultimele_decizii", "verdict", "nota"],
    "continuare.decizie -> panou(m24.js)": ["decizie_ts", "simbol", "sens", "latent_pb", "pastreaza", "m10", "m13", "la_timp",
                                             "executie_ts", "stiri"],
    "continuare.brat -> panou(m24.js)": ["n", "net", "fara_5_zile_proprii", "cost_plus_50", "pierdere_extrema", "net_la_1000_usd_ore"],
    "voci.calculeaza -> panou(m26.js)": ["voci"],
    "voci.voce -> panou(m26.js)": ["usd", "eroare_standard_usd", "decizii_schimbate", "net_cu", "net_fara"],
    "metode.registru -> panou(m26.js)": ["id", "nume", "stare", "modul", "motiv"],
}

RUTE = {"/api/monitor/puls": "monitor.Monitor.puls", "/api/monitor/piete": "monitor.Monitor.piete",
        "/api/m26": "companie_m26.stare_api", "/api/m25": "date/m25/stare_m25.json"}

# fișierele de stare scrise de companie și citite de /api/m26
FISIERE = {"stare": "stare_m26.json", "raport": "raport_m26.json", "generatii": "generatii_raport.json",
           "voci": "voci_m49.json", "studiu_stiri": "studiu_stiri.json"}
