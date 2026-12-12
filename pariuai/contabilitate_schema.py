"""[CONT] P0.6 — Schema datelor: fiecare tabel din `memorie.db`, fiecare coloană, unitatea ei, cine scrie și
interogările standard ale studiului orar. O singură sursă: din `TABELE` și `INTEROGARI` se generează `SCHEMA_DATE.md`
(`genereaza_md()`) și tot din ele verifică controlul C11 baza reală, la fiecare bară (`verifica()`).

C11 (în `contabilitate_controale`) raportează, doar citind:
  - tabelele și coloanele din bază care nu sunt documentate aici (un culoar a adăugat ceva fără să-l descrie);
  - coloanele documentate care au dispărut din bază (o redenumire care strică interogările altora);
  - unitatea de timp: o coloană documentată în ms care primește secunde (sau invers) ori o zi care nu e AAAA-LL-ZZ;
  - interogările standard care nu se mai compilează (EXPLAIN QUERY PLAN, fără să citească datele).
Un tabel documentat care lipsește din bază nu e excepție: unele tabele se creează abia la primul lor rând.

De ce (10.12): baza are 44 de tabele și 365 de coloane, scrise de 17 module din cinci culoare, fără nicio descriere;
în aceeași dimineață au apărut încă 8 (`comp_*`, `levier_*`, `lab_univers`), descrise și ele aici.
Timpul e în milisecunde în 43 de coloane și în secunde în 6 (`equity.ts`, `log.ts`, `models.ts`, `lab_incercari.ts`,
`lab_strategii.adaugat`, `studiu_piete.adaugat`); `trades.side` e text, `lab_tranzactii.side` e ±1; `trades.pnl` nu
are comisionul de intrare și fundingul (netul e în `jurnal_contabil`). Fiecare din ele a produs deja o eroare de studiu.
"""
import re
import sqlite3

# unitățile folosite mai jos
UNITATI = {
    "ms": "milisecunde de la 1.1.1970 UTC (epoch ms)",
    "s": "secunde de la 1.1.1970 UTC (epoch s)",
    "zi": "text AAAA-LL-ZZ, ziua UTC",
    "USD": "dolari (numerarul simulării sau al laboratorului)",
    "fracție": "0,01 = 1% (randament, spread relativ la mijloc, rată)",
    "pb": "puncte de bază: 1 pb = 0,01% = 0,0001",
    "%": "procente: −1,5 = −1,5% (pierderile și stresul contului companiei)",
    "preț": "prețul pieței, în moneda de cotare (USD)",
    "unități": "cantitate din activul de bază (contracte de 1 unitate pe Kraken Futures)",
    "-1..1": "semnal sau ton, negativ = scădere / rău",
    "±1": "latura: +1 LONG, -1 SHORT (0 = fără latură)",
    "0/1": "boolean",
    "nr": "număr întreg (numărătoare)",
    "text": "text liber",
    "json": "text JSON",
    "ore": "ore",
    "bare": "bare orare de 1 h",
    "simbol": "piața, în forma ccxt: BTC/USD:USD (perpetual Kraken) sau tickerul sursei (Yahoo, FRED)",
}
UNITATI_TIMP = {"ms": (1.0e12, 4.1e12), "s": (1.0e9, 4.1e9)}   # 2001…2100, ca să prindă confuzia ms ↔ s
RE_ZI = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ESANTION = 50


def _t(culoar, scrie, regim, cheie, scop, coloane, nota=""):
    return {"culoar": culoar, "scrie": scrie, "regim": regim, "cheie": cheie, "scop": scop,
            "coloane": coloane, "nota": nota}


# regim: append-only (nimic nu se modifică), adaugă (INSERT), upsert (INSERT OR REPLACE / IGNORE),
# actualizează (UPDATE pe rânduri existente), păstrare N zile (DELETE periodic al rândurilor vechi)
TABELE = {
    # ---------------- contabilitate și control [CONT] ----------------
    "jurnal_contabil": _t(
        "CONT", "contabilitate.RegistruContabil (apelat din broker.PaperBroker)", "append-only (declanșatoare SQLite)",
        "id", "Registrul contabil: un rând pentru fiecare mișcare de numerar. Σ suma_usd pe mod = numerarul.",
        [("id", "nr", "numărul rândului (crescător)"),
         ("ts", "ms", "momentul mișcării"),
         ("mod", "text", "simulare / real"),
         ("simbol", "simbol", "piața (NULL la capital_initial, resetare)"),
         ("tip", "text", "capital_initial, comision_intrare, comision_iesire, pnl_realizat, finantare, acoperire_pnl, "
                         "acoperire_comision, acoperire_finantare, resetare, diferenta_neexplicata"),
         ("suma_usd", "USD", "cu semn: + intră în numerar, − iese"),
         ("trade_id", "nr", "trades.id (NULL la acoperire și capital)"),
         ("nota", "text", "explicație (reconstituire, corectură)")],
        "O corectură se scrie ca rând nou, niciodată UPDATE/DELETE."),
    "reconciliere": _t(
        "CONT", "contabilitate.RegistruContabil.reconciliaza (o dată pe bară)", "adaugă", "—",
        "Reconcilierea pe bară: 10.000 + Σ registru față de numerarul brokerului.",
        [("ts", "ms", "bara (începutul ei)"), ("mod", "text", "simulare / real"),
         ("sold_registru", "USD", "Σ jurnal_contabil.suma_usd pe mod"), ("numerar", "USD", "numerarul brokerului"),
         ("abatere", "USD", "numerar − sold_registru (toleranța 0,01)"), ("inregistrari", "nr", "rânduri în registru"),
         ("ok", "0/1", "1 = abatere ≤ 0,01 USD")]),
    "reper_zi": _t(
        "CONT", "contabilitate_reper.fotografiaza (din Engine._risk_gate, la fixarea referinței zilei)",
        "append-only (declanșatoare SQLite)", "id",
        "N2: fotografia reperului zilei (`capital_inceput_zi`): ora, numerarul, ultimul rând din registru inclus în "
        "numerar și evaluarea fiecărei poziții și a acoperirii BTC la prețurile folosite de motor. Puntea „Azi” "
        "(istoric._punte) pornește de aici și se închide la cent.",
        [("id", "nr", "numărul rândului (crescător)"), ("zi", "zi", "ziua UTC a referinței"),
         ("ts", "ms", "momentul în care motorul a fixat referința"), ("mod", "text", "simulare (pe real nu se scrie)"),
         ("capital", "USD", "referința zilei = numerar + evaluare_pozitii + evaluare_acoperiri (rotunjit la cent)"),
         ("numerar", "USD", "numerarul brokerului la reper (= 10.000 + Σ jurnal_contabil până la jurnal_id_max)"),
         ("evaluare_pozitii", "USD", "Σ latura × unități × (preț de marcaj − intrare); fără preț = la intrare (0)"),
         ("evaluare_acoperiri", "USD", "Σ unități × (preț de marcaj − intrare) pe acoperirea BTC"),
         ("jurnal_id_max", "nr", "jurnal_contabil.id maxim inclus în numerar; puntea adună rândurile cu id mai mare"),
         ("pozitii", "json", "[{tip: pozitie / acoperire, symbol, trade_id, side, size / units, entry, pret, sursa_pret, "
                             "evaluare_usd}]"),
         ("motiv", "text", "zi_noua")],
        "Un rând pe zi (la prima verificare de risc a zilei UTC). După „Repornește simularea” referința se schimbă, iar "
        "puntea ignoră fotografia cu alt capital (cade pe metoda veche, cu nota ei)."),
    "executii": _t(
        "CONT", "contabilitate.RegistruContabil.executie (din broker._executie)", "append-only (declanșatoare SQLite)",
        "—", "Fiecare execuție (intrare, adăugare, ieșire, acoperire) cu mijlocul cotației din acel moment.",
        [("ts", "ms", "momentul execuției"), ("mod", "text", "simulare / real"), ("simbol", "simbol", "piața"),
         ("trade_id", "nr", "trades.id (NULL la acoperire)"),
         ("faza", "text", "intrare / adaugare / iesire / acoperire"), ("sens", "±1", "+1 cumpărare, −1 vânzare"),
         ("cantitate", "unități", "cantitatea executată"), ("pret_ref", "preț", "ultimul preț (referința)"),
         ("mijloc", "preț", "(bid + ask) / 2 folosit la execuție"),
         ("sursa_mijloc", "text", "cotatie = bid/ask real; ref = lipsă cotație, mijloc = pret_ref (înainte de 9.12 17:57)"),
         ("pret_executie", "preț", "prețul plătit / primit"), ("spread", "fracție", "(ask − bid) / mijloc"),
         ("cost_usd", "USD", "costul față de mijloc: sens × (pret_executie − mijloc) × cantitate"),
         ("cost_model_usd", "USD", "același cost față de ultimul preț: sens × (pret_executie − pret_ref) × cantitate")],
        "De la V4 (10.12, 06:03 UTC) simularea execută la mijloc × (1 ± (spread/2 + 3 pb)): cost_usd = costul modelului, "
        "mereu ≥ 0, iar cost_model_usd poate fi negativ (ultimul preț în afara cotației: RAY 06:04, −1,57 USD). Înainte, "
        "umplerea pornea de la ultimul preț: cost_model_usd era costul modelului, iar cost_usd sărea (7 din 35 sub mijloc)."),
    "controale_test": _t(
        "CONT", "contabilitate_controale.TesterControale (după fiecare reconciliere)", "upsert (zi, control)",
        "zi, control", "Testarea controalelor C0–C11: rezultatul ultimei bare din fiecare zi.",
        [("zi", "zi", "ziua testului"), ("control", "text", "C0…C11"), ("ts", "ms", "momentul testului"),
         ("nume", "text", "numele controlului"), ("populatie", "nr", "elemente testate"),
         ("exceptii", "nr", "elemente în abatere"),
         ("rezultat", "text", "eficient / deficiență / deficiență de proiectare / fără populație / dezactivat de Cosmin "
                              "(demo) / netestat"),
         ("detalii", "json", "{detalii: [...], cifra: {...}}")]),
    "performanta": _t(
        "CONT", "contabilitate_performanta.Cronometru (bucla principală, din `Engine.run`)",
        "upsert (INSERT OR IGNORE; o fereastră nu se rescrie)", "fereastra, pas",
        "A8: măsurătorile pe stație, la 10 minute: cât stau stopurile neverificate, durata pașilor buclei, "
        "latența deciziei după închiderea barei, CPU/RAM, mărimea bazei. Citit de C12.",
        [("fereastra", "ms", "începutul ferestrei de 10 minute (UTC)"),
         ("pas", "text", "bucla / stopuri / tick / bara / bara_pana_la_decizie / decizie_dupa_inchidere / tranzactionare / "
                         "stiri / stiri_rapide / reactii / proces; din 10.12 (A8 pasul 3) și etapele barei: lumanari (în "
                         "firul lor), trasaturi / voci / laborator; `bara` fără descărcarea lumânărilor"),
         ("n", "nr", "măsurători în fereastră"), ("erori", "nr", "pași încheiați cu excepție (ex. tick eșuat: Kraken 503)"),
         ("p50_ms", "nr", "mediana duratei, milisecunde (exactă pe fereastră)"),
         ("p95_ms", "nr", "percentila 95, milisecunde"), ("p99_ms", "nr", "percentila 99, milisecunde"),
         ("max_ms", "nr", "maximul, milisecunde"), ("total_ms", "nr", "suma duratelor, milisecunde"),
         ("hist", "json", "histogramă logaritmică {treaptă: număr}, 4 trepte pe dublare (±9%), de unit pe zile"),
         ("detalii", "json", "„stopuri”: {goluri: [{de_la, pana_la (s), s, pozitii, cauza, pasi_s, tick_esuate, "
                             "neexplicat_s}], prag_s}; „proces”: {cpu_pct, nuclee, ram_mb, fire, db_mb, wal_mb}"),
         ("scris_la", "ms", "momentul scrierii")],
        "Timpul ferestrei e în ms, dar `de_la` / `pana_la` din golurile din `detalii` sunt în SECUNDE (ceasul procesului)."),
    # ---------------- tranzacționare (motor și broker) ----------------
    "trades": _t(
        "AI", "broker.PaperBroker (open / close / update_stop); store.SCHEMA", "adaugă + actualizează (închidere, stop)",
        "id", "Tranzacțiile contului (simulare sau real): una pe poziție.",
        [("id", "nr", "numărul tranzacției"), ("symbol", "simbol", "piața"), ("side", "text", "long / short (text!)"),
         ("size", "unități", "cantitatea"), ("leverage", "nr", "levierul declarat"), ("entry_ts", "ms", "intrarea"),
         ("entry", "preț", "prețul de intrare (cu spread și alunecare)"), ("stop", "preț", "stopul curent"),
         ("target", "preț", "ținta (de obicei NULL)"), ("exit_ts", "ms", "ieșirea (NULL = deschisă)"),
         ("exit", "preț", "prețul de ieșire"),
         ("pnl", "USD", "P&L la închidere, FĂRĂ comisionul de intrare și fără funding (netul: jurnal_contabil)"),
         ("reason", "text", "stop-loss / timp expirat / stop de protecție a profitului / …"),
         ("mode", "text", "simulare / real"), ("why", "text", "motivul intrării ([învățare] / peste prag, E_net, voci)")],
        "Netul pe tranzacție = Σ jurnal_contabil.suma_usd WHERE trade_id = id."),
    "equity": _t(
        "AI", "engine.Engine (o dată pe minut)", "upsert (ts, mode)", "ts, mode",
        "Capitalul contului (numerar + nerealizat) în timp.",
        [("ts", "s", "momentul (SECUNDE, nu ms)"), ("mode", "text", "simulare / real"),
         ("equity", "USD", "capitalul marcat la piață")],
        "ts e în secunde: la comparația cu ms se împarte la 1000."),
    "acoperire": _t(
        "AI", "broker.PaperBroker.hedge", "adaugă", "—", "Operațiile de acoperire BTC (beta × expunere).",
        [("ts", "ms", "momentul"), ("symbol", "simbol", "BTC/USD:USD"), ("delta", "unități", "schimbarea poziției, cu semn"),
         ("price", "preț", "prețul de execuție"), ("pnl", "USD", "P&L realizat de schimbare (rotunjit la cenți)"),
         ("fee", "USD", "comisionul (rotunjit la cenți)"), ("mode", "text", "simulare / real")],
        "Sumele exacte sunt în jurnal_contabil (acoperire_pnl, acoperire_comision)."),
    "intentii": _t(
        "AI", "exchange.Exchange.place_orders (doar bani reali)", "upsert", "id",
        "Ordinele trimise pe bursă (bani reali), cu id-ul clientului, ca să nu se trimită de două ori.",
        [("id", "text", "cliOrdId"), ("ts", "ms", "trimiterea"), ("symbol", "simbol", "piața"),
         ("side", "text", "buy / sell"), ("amount", "unități", "cantitatea"), ("type", "text", "market / stop"),
         ("price", "preț", "prețul stopului (NULL la market)"), ("status", "text", "răspunsul bursei"),
         ("info", "json", "răspunsul complet")],
        "Gol pe simulare (0 rânduri)."),
    "inregistrari": _t(
        "AI", "engine.Engine (la fiecare bară, toate piețele)", "upsert; păstrare 120 de zile", "ts, symbol",
        "Fotografia pieței la fiecare bară: preț, mark, spread, funding, interes deschis, volum.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("last", "preț", "ultimul preț"), ("mark", "preț", "prețul mark"),
         ("spread", "fracție", "(ask − bid) / mijloc"), ("funding", "fracție", "rata relativă de funding pe oră"),
         ("oi", "unități", "interesul deschis"), ("vol24", "USD", "volumul pe 24 h în moneda de cotare")]),
    "funding": _t(
        "AI", "engine.Engine (istoricul de funding Kraken)", "upsert", "symbol, ts", "Istoricul ratelor de funding.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "ora de funding"),
         ("rate", "fracție", "rata relativă pe oră (+ = LONG plătește)")]),
    "candles": _t(
        "AI", "store.Store.save_candles (engine)", "upsert", "symbol, ts", "Barele de 1 h ale piețelor Kraken Futures.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "începutul barei"), ("o", "preț", "deschidere"), ("h", "preț", "maxim"),
         ("l", "preț", "minim"), ("c", "preț", "închidere (ultima tranzacție, nu mijlocul)"), ("v", "unități", "volumul")]),
    "candles_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert; păstrare 45 de zile", "symbol, ts", "Bare de 1 minut.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "începutul barei"), ("o", "preț", "deschidere"), ("h", "preț", "maxim"),
         ("l", "preț", "minim"), ("c", "preț", "închidere"), ("v", "unități", "volumul")]),
    "spread_istoric": _t(
        "AI", "cost (profilul de spread Kraken analytics)", "upsert", "symbol, ts",
        "Cotațiile bid/ask orare: baza costului de execuție în studiu și laborator.",
        [("symbol", "simbol", "piața"), ("ts", "ms", "ora"), ("bid", "preț", "cea mai bună cerere"),
         ("ask", "preț", "cea mai bună ofertă"), ("spread", "fracție", "(ask − bid) / mijloc; > 0,5 = eroare, sărit")]),
    "log": _t(
        "toate", "store.Store.log", "adaugă", "—", "Jurnalul aplicației (ce vede Cosmin în fereastră).",
        [("ts", "s", "momentul (SECUNDE)"), ("level", "text", "info / warn / error"), ("msg", "text", "mesajul")]),
    # ---------------- AI: voci, predicții, creier ----------------
    "predictions": _t(
        "AI", "brain.Brain (la fiecare bară); evaluare engine/brain", "adaugă + actualizează (evaluare); păstrare 60 de zile",
        "id", "Prezicerea fiecărei voci, pe fiecare piață și bară, apoi rezultatul real.",
        [("id", "nr", "numărul"), ("ts", "ms", "bara prezicerii"), ("symbol", "simbol", "piața"),
         ("voice", "text", "vocea (trend, revenire, relatii, stiri, maestri, ml, …, ansamblu_context)"),
         ("horizon", "bare", "orizontul (6)"), ("signal", "-1..1", "semnalul vocii"),
         ("expected", "fracție", "randamentul așteptat pe orizont"), ("price", "preț", "prețul la prezicere"),
         ("realized", "fracție", "randamentul realizat pe orizont (NULL până la evaluare)"),
         ("evaluated", "0/1", "1 = evaluată"), ("regime", "nr", "regimul pieței (0–3, −1 necunoscut)")]),
    "jurnal_ai": _t(
        "AI", "meta.MetaModel (la fiecare bară)", "upsert + actualizează (evaluare)", "ts, symbol",
        "Trăsăturile deciziei pe piață și bară (intrarea meta-modelului) și rezultatul.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("semnal", "-1..1", "semnalul final"),
         ("consens", "nr", "câte voci sunt de acord"), ("vol24", "fracție", "volatilitatea: abaterea randamentelor orare pe 24 h"),
         ("atr_pct", "fracție", "ATR(14) / preț"), ("spread", "fracție", "(ask − bid) / mijloc"),
         ("clasa_cod", "nr", "clasa activului (0 = crypto)"), ("regim", "nr", "regimul (0–3)"), ("ora", "nr", "ora UTC"),
         ("trend", "-1..1", "vocea trend"), ("revenire", "-1..1", "vocea revenire"), ("relatii", "-1..1", "vocea relații"),
         ("stiri", "-1..1", "vocea știri"), ("maestri", "-1..1", "vocea maeștri"), ("ml", "-1..1", "vocea ML"),
         ("kronos", "-1..1", "vocea Kronos (0 = neinstalat)"), ("istoric", "-1..1", "vocea istoric 15 ani"),
         ("price", "preț", "prețul la bară"), ("horizon", "bare", "orizontul"),
         ("realized", "fracție", "randamentul realizat"), ("evaluated", "0/1", "1 = evaluată")]),
    "jurnal_ai_tranzactii": _t(
        "AI", "brain (explicația fiecărei tranzacții închise)", "upsert", "trade_id",
        "De ce a câștigat / pierdut fiecare tranzacție: factor BTC, mișcarea proprie, știri, voci.",
        [("trade_id", "nr", "trades.id"), ("ts", "ms", "închiderea"), ("symbol", "simbol", "piața"),
         ("side", "text", "long / short"), ("invatare", "0/1", "1 = tranzacție de învățare"), ("ore", "ore", "durata"),
         ("miscare_pb", "pb", "mișcarea prețului pe latură"), ("sursa", "text", "mijloc / executie (de unde e măsurată mișcarea)"),
         ("btc_pb", "pb", "mișcarea BTC în aceeași fereastră"), ("beta", "nr", "beta față de BTC (336 h)"),
         ("factor_pb", "pb", "beta × BTC"), ("propriu_pb", "pb", "mișcarea − factor"),
         ("stiri_piata", "nr", "știri despre piață în fereastră"), ("stiri_macro", "nr", "știri macro în fereastră"),
         ("stire", "text", "cea mai importantă știre"), ("voci_corecte", "text", "voci cu latura corectă (listă)"),
         ("voci_gresite", "text", "voci cu latura greșită (listă)"), ("latura_corecta", "0/1", "1 = piața a mers pe latură"),
         ("pnl", "USD", "trades.pnl"), ("text", "text", "explicația pentru panou")]),
    "ponderi_decizie": _t(
        "AI", "brain (la fiecare bară)", "upsert; păstrare 60 de zile", "ts",
        "Ponderile vocilor folosite la decizia fiecărei bare (ca decizia să se poată reface exact).",
        [("ts", "ms", "bara"), ("regim", "nr", "regimul"), ("ponderi", "json", "voce → pondere"),
         ("jumatate", "0/1", "1 = ponderi înjumătățite („în dificultate”)"), ("versiune", "nr", "versiunea modelului")]),
    "retea_invatare": _t(
        "AI", "brain (alegerea pieței de învățare)", "upsert", "ts, latura, sursa",
        "Ce piață ar alege rețeaua neuronală față de E_net pentru tranzacția de învățare.",
        [("ts", "ms", "bara"), ("latura", "±1", "latura"), ("sursa", "text", "retea / e_net"),
         ("symbol", "simbol", "piața aleasă"), ("scor", "nr", "scorul (prezicerea rețelei sau E_net)"),
         ("spread", "fracție", "spreadul pieței alese"), ("eligibile", "nr", "piețe eligibile")]),
    "models": _t(
        "AI", "brain.Brain (antrenarea creierului)", "adaugă", "version", "Versiunile modelului ML și validarea lor.",
        [("version", "nr", "versiunea"), ("ts", "s", "antrenarea (SECUNDE)"), ("status", "text", "campion / …"),
         ("auc", "nr", "AUC pe validare"), ("sharpe", "nr", "Sharpe pe validare"), ("dsr", "nr", "Deflated Sharpe Ratio"),
         ("trials", "nr", "încercări numărate"), ("n_rows", "nr", "rânduri de antrenare"), ("note", "text", "rezumatul pe voci")]),
    "neuronal_istoric": _t(
        "AI", "neuronal (rețeaua pe oră)", "upsert", "ts", "Antrenarea rețelei neuronale orare și calitatea ei live.",
        [("ts", "ms", "bara"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"), ("acceptat", "0/1", "1 = folosită"),
         ("ic_validare", "nr", "IC (Spearman) pe validare"), ("ic_live_24h", "nr", "IC pe prezicerile verificate din 24 h"),
         ("n_live_24h", "nr", "preziceri verificate în 24 h"), ("directie_live_24h", "fracție", "direcția nimerită"),
         ("randuri", "nr", "rânduri de antrenare"), ("secunde", "nr", "durata antrenării, secunde")]),
    "neuronal_istoric_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert", "ts", "Ca neuronal_istoric, pentru rețeaua pe bare de 1 minut.",
        [("ts", "ms", "momentul"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"),
         ("acceptat", "0/1", "1 = folosită"), ("ic_validare", "nr", "IC pe validare"), ("ic_live_24h", "nr", "IC live 24 h"),
         ("n_live_24h", "nr", "preziceri verificate"), ("directie_live_24h", "fracție", "direcția nimerită"),
         ("randuri", "nr", "rânduri"), ("secunde", "nr", "durata, secunde")]),
    "neuronal_pred": _t(
        "AI", "neuronal (rețeaua pe oră)", "upsert + actualizează (realizat)", "ts, symbol",
        "Prezicerile rețelei orare și eticheta reală (aceeași scară ca la antrenare).",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("pred", "nr", "prezicerea (randament normalizat)"),
         ("realizat", "nr", "eticheta reală, după orizont")]),
    "neuronal_pred_1m": _t(
        "AI", "neuronal (rețeaua pe minut)", "upsert + actualizează", "ts, symbol", "Prezicerile rețelei pe minut.",
        [("ts", "ms", "momentul"), ("symbol", "simbol", "piața"), ("pred", "nr", "prezicerea"),
         ("realizat", "nr", "eticheta reală")]),
    "daily": _t(
        "AI", "istoric15.LongMemory (Yahoo, 15 ani)", "upsert", "ticker, d", "Bare zilnice pe 15 ani (memoria lungă).",
        [("ticker", "simbol", "tickerul Yahoo (BTC-USD, ^VIX, …)"), ("d", "zi", "ziua"), ("o", "preț", "deschidere"),
         ("h", "preț", "maxim"), ("l", "preț", "minim"), ("c", "preț", "închidere"), ("v", "unități", "volumul")],
        "Rar, o / h / l = 0 când sursa dă doar închiderea (3 rânduri pe 10.12): filtrați o > 0 la intervale."),
    "macro": _t(
        "AI", "istoric15.LongMemory (Fed FRED sau Yahoo)", "upsert; o serie se rescrie întreagă", "serie, d",
        "Serii macro zilnice (dolar, dobânzi, …).",
        [("serie", "text", "id-ul seriei (ex. DTWEXBGS)"), ("d", "zi", "ziua"), ("val", "nr", "valoarea, în unitatea seriei")]),
    "macro_sursa": _t(
        "AI", "istoric15.LongMemory", "upsert", "serie", "De unde vine fiecare serie macro.",
        [("serie", "text", "id-ul seriei"), ("sursa", "text", "fed / yahoo")]),
    "studiu_piete": _t(
        "AI", "universe.StudyUniverse", "upsert + actualizează", "symbol", "Piețele de studiu din afara Kraken (Yahoo).",
        [("symbol", "simbol", "tickerul"), ("sursa", "text", "yahoo / …"), ("nume", "text", "numele afișat"),
         ("adaugat", "s", "adăugarea (SECUNDE)"), ("ultima", "ms", "ultima bară descărcată"),
         ("eroare", "text", "ultima eroare (NULL = merge)")]),
    "candles_studiu": _t(
        "AI", "universe.StudyUniverse", "upsert; păstrare 400 de zile", "symbol, ts",
        "Închiderile orare ale piețelor de studiu.",
        [("symbol", "simbol", "tickerul"), ("ts", "ms", "bara"), ("c", "preț", "închiderea")]),
    # ---------------- știri [ȘTIRI] ----------------
    "news": _t(
        "STIRI", "news.NewsEngine", "upsert + actualizează (migrări)", "id",
        "Știrile legate de piețe, cu ora la care puteau fi folosite (fără viitor: avail_ts ≥ ts).",
        [("id", "text", "hash-ul știrii"), ("ts", "ms", "ora publicării"), ("title", "text", "titlul"),
         ("source", "text", "sursa"), ("url", "text", "adresa"), ("symbols", "text", "piețele legate, cu virgulă (MACRO = macro)"),
         ("sentiment", "-1..1", "tonul"), ("category", "text", "categoria"), ("importance", "fracție", "importanța 0–1"),
         ("avail_ts", "ms", "ora de la care știrea poate intra într-o decizie"), ("received_ts", "ms", "ora primirii")]),
    "reactions": _t(
        "STIRI", "news.NewsEngine (după 1, 24, 168 h)", "upsert", "news_id, symbol",
        "Reacția pieței după fiecare știre (pentru vocea știri).",
        [("news_id", "text", "news.id"), ("symbol", "simbol", "piața"), ("category", "text", "categoria știrii"),
         ("sent_sign", "±1", "semnul tonului"), ("asset_class", "text", "crypto / actiuni / traditional"),
         ("r1", "fracție", "randamentul după 1 h"), ("r24", "fracție", "după 24 h"), ("r168", "fracție", "după 168 h")]),
    "stiri_vazute": _t(
        "STIRI", "news.NewsEngine", "upsert", "id, sursa",
        "Fiecare titlu citit din fluxuri, legat sau nu de o piață (rata de legare).",
        [("id", "text", "hash-ul"), ("sursa", "text", "fluxul"), ("ts", "ms", "ora publicării"),
         ("first_seen", "ms", "prima observare"), ("titlu", "text", "titlul"), ("simboluri", "text", "piețele legate"),
         ("legata", "0/1", "1 = legată de cel puțin o piață"), ("rezumat", "text", "rezumatul din flux")]),
    "surse_stiri": _t(
        "STIRI", "news.NewsEngine", "upsert", "cheie", "Starea fiecărei surse de știri pe calculatorul lui Cosmin.",
        [("cheie", "text", "cheia sursei"), ("sursa", "text", "numele"), ("url", "text", "fluxul"),
         ("cereri", "nr", "cereri"), ("reusite", "nr", "reușite"), ("ultima_incercare", "ms", "ultima cerere"),
         ("ultima_reusita", "ms", "ultima reușită"), ("http", "nr", "codul HTTP"), ("eroare", "text", "ultima eroare"),
         ("itemi", "nr", "titluri în ultimul răspuns"), ("cea_mai_noua_pub", "ms", "cea mai nouă publicare"),
         ("ms", "nr", "durata cererii, milisecunde")]),
    # [ȘTIRI] rularea 33 (mandatul 10 §2.1): descris de culoarul Știri, pentru C11
    "surse_sanatate": _t(
        "STIRI", "news.NewsBrain (stiri_sanatate, după fiecare ciclu de colectare)", "upsert", "cheie",
        "Sănătatea fiecărei surse de știri: sănătoasă / fără noutăți / erori / blocată / retrasă, peste reporniri.",
        [("cheie", "text", "cheia sursei (ca în surse_stiri)"), ("sursa", "text", "numele"),
         ("tip", "text", "rss / yahoo / anunt_bursa / gdelt / bing"), ("activa", "0/1", "1 = în configurația de acum"),
         ("interval_s", "nr", "intervalul de citire, secunde (rotația pentru GDELT / Bing)"),
         ("stare", "text", "sanatoasa / fara_noutati / erori / blocata / retrasa / noua"), ("motiv", "text", "de ce"),
         ("erori_consecutive", "nr", "erori la rând"), ("ultima_incercare", "ms", "ultima cerere"),
         ("ultima_reusita", "ms", "ultima citire reușită (peste reporniri)"),
         ("ultima_noua", "ms", "ultima citire cu un titlu nou pentru sursă"), ("noi_ultima", "nr", "titluri noi la ultima citire"),
         ("noi_total", "nr", "titluri noi, cumulat"), ("citiri", "nr", "citiri, cumulat"),
         ("cursor_pub", "ms", "cea mai nouă oră de publicare văzută"),
         ("latenta_med_ms", "nr", "mediana (prima recepție − publicare) pe ultimele știri noi, milisecunde"),
         ("latenta_n", "nr", "câte știri intră în mediană"), ("pauza_pana", "ms", "pauza progresivă după erori (0 = fără pauză)"),
         ("goluri", "nr", "întreruperi după care niciun titlu nu se suprapune cu cursorul"),
         ("gol_de", "ms", "începutul ultimului gol (cursorul)"), ("gol_pana", "ms", "cel mai vechi titlu după gol"),
         ("eroare", "text", "ultima eroare"), ("actualizat", "ms", "ultima scriere"),
         ("prima_observare", "ms", "prima apariție a cheii în registru")]),
    "migrari": _t(
        "STIRI", "news.NewsEngine (o singură dată)", "upsert", "nume", "Migrările de date făcute deja.",
        [("nume", "text", "numele migrării"), ("ts", "ms", "momentul")]),
    # ---------------- radar [RADAR] ----------------
    "beculete": _t(
        "RADAR", "panou (la fiecare bară)", "adaugă (OR IGNORE); păstrare 120 de zile", "ts, symbol",
        "Beculețele radarului pe piață și bară.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("semnal", "-1..1", "semnalul"),
         ("verzi", "nr", "beculețe verzi"), ("rosii", "nr", "beculețe roșii"), ("lumini", "json", "voce → −1 / 0 / 1"),
         ("pret", "preț", "prețul"), ("spread", "fracție", "spreadul")]),
    # ---------------- laborator [LAB] ----------------
    "lab_strategii": _t(
        "LAB", "laborator.Laborator", "upsert + actualizează (activ)", "id", "Strategiile laboratorului.",
        [("id", "text", "id-ul"), ("nume", "text", "numele"), ("params", "json", "parametrii"),
         ("adaugat", "s", "adăugarea (SECUNDE)"), ("activ", "0/1", "1 = rulează"),
         ("sursa", "text", "productie / idee / experiment D1…D10, M8, U3 / fosta")]),
    "lab_tranzactii": _t(
        "LAB", "laborator.Laborator._close", "adaugă", "—", "Tranzacțiile închise ale fiecărei strategii (capital virtual 10.000).",
        [("strategie", "text", "lab_strategii.id"), ("symbol", "simbol", "piața"), ("side", "±1", "latura (număr!)"),
         ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"), ("ret", "fracție", "pnl / noțional"),
         ("pnl", "USD", "P&L FĂRĂ comisionul de intrare (V1; netul corect: contabilitate_lab)"),
         ("motiv", "text", "stop / timp / rebalansare / …")]),
    "lab_mijloc": _t(
        "LAB", "laborator.Laborator (umbra la mijloc)", "adaugă", "—", "Aceeași tranzacție cu umplerea la mijlocul cotației.",
        [("strategie", "text", "lab_strategii.id"), ("symbol", "simbol", "piața"), ("side", "±1", "latura"),
         ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"), ("notional", "USD", "noționalul de intrare"),
         ("pnl", "USD", "P&L cu umplerea laboratorului"), ("pnl_mijloc", "USD", "P&L cu umplerea la mijloc"),
         ("motiv", "text", "motivul ieșirii")]),
    "lab_capital": _t(
        "LAB", "laborator.Laborator", "upsert + actualizează", "strategie, zi", "Capitalul fiecărei strategii pe zi.",
        [("strategie", "text", "lab_strategii.id"), ("zi", "zi", "ziua"), ("equity", "USD", "capitalul virtual")]),
    "lab_baza": _t(
        "LAB", "laborator.Laborator (D4)", "upsert; păstrare 30 de zile", "ts, symbol", "Baza perp – index spot la fiecare bară.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("perp", "preț", "perpetualul la mijloc"),
         ("idx", "preț", "indexul spot Kraken")]),
    "lab_incercari": _t(
        "LAB", "validare (registrul încercărilor)", "upsert", "id",
        "Registrul tuturor încercărilor (numărul lor intră în Deflated Sharpe).",
        [("id", "text", "id-ul"), ("ts", "s", "înregistrarea (SECUNDE)"), ("culoar", "text", "AI / STIRI / RADAR / CONT / LAB"),
         ("experiment", "text", "D1–D10 / idee / …"), ("nume", "text", "numele"), ("set_date", "text", "setul de date"),
         ("metrica", "text", "metrica"), ("valoare", "nr", "valoarea, în unitatea metricii"), ("n", "nr", "observații"),
         ("sharpe_zi", "nr", "Sharpe zilnic"), ("zile", "nr", "zile"), ("verdict", "text", "activ / exploratoriu / slabă / nu trece Holm / retrasă / …")]),
    "lab_scenarii": _t(
        "LAB", "experiment_scenarii (M3)", "upsert", "ts, symbol, h",
        "Rezultatul brut și net pe piață, bară și orizont, la mijlocul cotației.",
        [("ts", "ms", "bara de intrare"), ("symbol", "simbol", "piața"), ("h", "bare", "orizontul"),
         ("sp0", "fracție", "spreadul la intrare"), ("sp1", "fracție", "spreadul la ieșire"), ("fund_pb", "pb", "fundingul"),
         ("brut_pb", "pb", "mișcarea mijlocului"), ("net_long_pb", "pb", "netul LONG după cost"),
         ("net_short_pb", "pb", "netul SHORT după cost")]),
    "lab_scenarii_decizie": _t(
        "LAB", "experiment_scenarii (M3)", "upsert", "ts, symbol", "Vocile și decizia reală la fiecare bară, pentru scenarii.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("mid0", "preț", "mijlocul la bară"),
         ("ansamblu", "-1..1", "semnalul ansamblului"), ("rang", "nr", "rangul AI"), ("retea", "nr", "rețeaua"),
         ("trend", "-1..1", "trend"), ("revenire", "-1..1", "revenire"), ("relatii", "-1..1", "relații"),
         ("stiri", "-1..1", "știri"), ("maestri", "-1..1", "maeștri"), ("ml", "-1..1", "ML"), ("istoric", "-1..1", "istoric"),
         ("exec_latura", "±1", "latura executată (0 = nimic)"), ("exec_invatare", "0/1", "1 = tranzacție de învățare")]),
    "studiu_pozitii": _t(
        "LAB", "laborator.Laborator (pozițiile de studiu)", "adaugă", "—",
        "Pozițiile de studiu (toate piețele, fără bani): rezultatul și trăsăturile de la intrare.",
        [("symbol", "simbol", "piața"), ("side", "±1", "latura"), ("t0", "ms", "intrarea"), ("t1", "ms", "ieșirea"),
         ("ret", "fracție", "randamentul net (umplere ± spread/2 + alunecare, 2 comisioane)"),
         ("motiv", "text", "stop / timp"), ("semnal", "-1..1", "semnalul"), ("consens", "nr", "consensul"),
         ("vol24", "fracție", "volatilitatea 24 h"), ("atr_pct", "fracție", "ATR / preț"), ("spread", "fracție", "spreadul"),
         ("clasa", "text", "crypto / actiuni / traditional"), ("regim", "nr", "regimul"), ("ora", "nr", "ora UTC"),
         ("miscare", "fracție", "mișcarea așteptată"), ("trend", "-1..1", "trend"), ("revenire", "-1..1", "revenire"),
         ("relatii", "-1..1", "relații"), ("stiri", "-1..1", "știri"), ("maestri", "-1..1", "maeștri"), ("ml", "-1..1", "ML"),
         ("kronos", "-1..1", "Kronos"), ("istoric", "-1..1", "istoric")],
        "Piețele cu spread > 5% (CHF, GBP pe 10.12) au ret mediu −12%: 6% din poziții, 36% din Σ ret."),
    # ---------------- noi în 10.12 dimineață (adăugate la P0.6 înainte de încărcare) ----------------
    "lab_univers": _t(
        "LAB", "validare_oportunitati.salveaza_univers", "adaugă (OR IGNORE)", "ts, univ",
        "Universul din care un braț putea alege la fiecare bară (comparația cu aleatorul de pe aceeași bară).",
        [("ts", "ms", "bara"), ("univ", "text", "lichid / d2 / 1m"), ("simboluri", "json", "lista piețelor")]),
    "lab_examen2": _t(
        "LAB", "validare_examen.pas (din laborator._examen_pas, o dată pe bară)", "upsert (INSERT OR REPLACE)", "trial_id",
        "A3: examenul 2 al academiei pe fiecare încercare activă: martorul rolului cu interval pereche pe blocuri de zile și "
        "Holm, martorii separați (selecție, direcție, intrare), costurile adverse 1,5× / 2×, starea ferestrei sigilate.",
        [("trial_id", "text", "încercarea (acad_trials)"), ("analyst_id", "text", "analistul"), ("model", "text", "modelul candidat"),
         ("rol", "text", "rolul"), ("versiune", "text", "examen-2"), ("amprenta", "text", "amprenta regulilor înghețate"),
         ("calculat_la", "ms", "momentul calculului"), ("pana_la", "ms", "datele citite până la"),
         ("zile_dezvoltare", "nr", "zile cu bare complete în dezvoltare (din 14)"), ("verdict", "text", "verdictul examenului 2"),
         ("rezultat", "json", "cifrele examenului")]),
    "lab_examen2_sigiliu": _t(
        "LAB", "validare_examen.pas", "append-only (INSERT OR IGNORE)", "trial_id",
        "A3: singura consultare a ferestrei finale sigilate a unei încercări (după ce dezvoltarea a trecut); nu se recalculează.",
        [("trial_id", "text", "încercarea"), ("analyst_id", "text", "analistul"), ("model", "text", "modelul"),
         ("versiune", "text", "examen-2"), ("amprenta", "text", "amprenta regulilor"), ("consultat_la", "ms", "momentul consultării"),
         ("de_la", "ms", "începutul ferestrei sigilate"), ("pana_la", "ms", "sfârșitul ferestrei sigilate"),
         ("verdict", "text", "promovabil_examen2 / respins_la_sigiliu"), ("rezultat", "json", "cifrele ferestrei sigilate")]),
    "comp_trials": _t(
        "LAB", "validare_companie.pas (din laborator._k3_pas, o dată pe bară)", "append-only (INSERT OR IGNORE)", "trial_id",
        "K3: registrul încercărilor companiei (ResearchTrial): fiecare model × birou × orizont × codul modelului × "
        "configurația, cu ipoteza, hiperparametrii, amprentele și părintele (versiunea anterioară).",
        [("trial_id", "text", "identitatea încercării (amprentă)"), ("parent_trial", "text", "încercarea anterioară a aceluiași model × birou × orizont"),
         ("model", "text", "modelul (specialist-ridge-v1, specialist-v2-h…)"), ("desk", "text", "biroul"),
         ("h", "nr", "orizontul în ore"), ("rol", "text", "campion / candidat"), ("ipoteza", "text", "ipoteza încercării"),
         ("hiperparametri", "json", "hiperparametrii și intervalele (antrenare, validare, test)"),
         ("cod_sha", "text", "amprenta codului modelului"), ("config_sha", "text", "amprenta configurației"),
         ("date_def", "text", "definiția etichetelor"), ("reguli", "text", "amprenta regulilor k3 la înregistrare"),
         ("seed", "nr", "seed-ul încercării"), ("de_la", "ms", "prima bară cu idei evaluate"),
         ("inregistrat_la", "ms", "momentul înregistrării")]),
    "comp_trial_evaluari": _t(
        "LAB", "validare_companie.pas", "append-only (INSERT OR IGNORE)", "trial_id, zi",
        "K3: fotografia zilnică a fiecărei încercări: cifrele pe birou față de martorul aleator, martorul simplu, cash și "
        "campion, cu p Holm pe tot registrul, și verdictul (nu se rescrie).",
        [("trial_id", "text", "încercarea"), ("zi", "text", "ziua UTC a fotografiei"), ("calculat_la", "ms", "momentul calculului"),
         ("de_la", "ms", "prima bară"), ("pana_la", "ms", "ultima bară"), ("zile", "nr", "zile cu bare evaluate"),
         ("bare", "nr", "bare evaluate"), ("idei", "nr", "idei cu etichetă"), ("date_sha", "text", "amprenta datelor"),
         ("metrici", "json", "cifrele încercării (k3-2: numai zilele de dezvoltare)"), ("verdict", "text", "insuficient / trece_dezvoltarea_asteapta_sigiliul / campion_cu_avantaj / campion_fara_avantaj(_la_sigiliu) / promovabil_pe_birou / respins(_la_sigiliu)"),
         ("motiv", "text", "motivul verdictului")]),
    "comp_audit": _t(
        "LAB", "validare_companie.pas", "append-only (INSERT OR IGNORE)", "zi",
        "K3: semnătura zilnică a raportului companiei (amprentele codului, datelor și regulilor + amprenta raportului); "
        "un rezultat slab nu se mai poate rescrie, iar `verifica_semnatura` arată orice modificare.",
        [("zi", "text", "ziua UTC"), ("calculat_la", "ms", "momentul semnării"), ("reguli", "text", "amprenta regulilor k3"),
         ("cod_sha", "text", "amprenta codului (modelele + evaluarea)"), ("date_sha", "text", "amprenta datelor"),
         ("raport_sha", "text", "amprenta raportului semnat"), ("n_incercari", "nr", "încercări în registru"),
         ("rezumat", "json", "raportul semnat")]),
    "comp_trial_dezvoltare": _t(
        "LAB", "validare_companie.pas (k3-2)", "append-only (INSERT OR IGNORE)", "trial_id",
        "K3 partea 2: dezvoltarea unei încercări a companiei, înghețată la prima trecere a tuturor comparațiilor; "
        "fereastra sigilată = următoarele 7 zile cu etichete de după `pana_la`.",
        [("trial_id", "text", "încercarea (comp_trials)"), ("versiune", "text", "k3-2"),
         ("reguli", "text", "amprenta regulilor k3"), ("trecut_la", "ms", "momentul primei treceri"),
         ("de_la", "ms", "începutul dezvoltării"), ("pana_la", "ms", "sfârșitul dezvoltării (începutul sigiliului)"),
         ("zile", "nr", "zile încheiate în dezvoltare"), ("bare", "nr", "bare evaluate în dezvoltare"),
         ("rezultat", "json", "cifrele dezvoltării la trecere")]),
    "comp_trial_sigiliu": _t(
        "LAB", "validare_companie.pas (k3-2)", "append-only (INSERT OR IGNORE)", "trial_id",
        "K3 partea 2: singura consultare a ferestrei sigilate a unei încercări a companiei (zilele 15–21 ale ei), "
        "după ce dezvoltarea (primele 14 zile) a trecut toate comparațiile; nu se recalculează.",
        [("trial_id", "text", "încercarea (comp_trials)"), ("versiune", "text", "k3-2"),
         ("reguli", "text", "amprenta regulilor k3"), ("consultat_la", "ms", "momentul consultării"),
         ("de_la", "ms", "începutul ferestrei sigilate"), ("pana_la", "ms", "sfârșitul ferestrei sigilate"),
         ("zile", "nr", "zile în fereastra sigilată"), ("bare", "nr", "bare evaluate în fereastra sigilată"),
         ("verdict", "text", "promovabil_pe_birou / respins_la_sigiliu / campion_cu_avantaj / campion_fara_avantaj_la_sigiliu"),
         ("rezultat", "json", "condițiile (net, aleator, simplu, campion) și cifrele ferestrei sigilate")]),
    "reg_incercari": _t(
        "LAB", "laborator._m9_pas (validare_registru.sincron)", "append-only (INSERT OR IGNORE)", "id",
        "M9: registrul comun și permanent al TUTUROR încercărilor aplicației (laborator, academie, companie, rețele, "
        "creier); N-ul lui intră în Deflated Sharpe (verdictul laboratorului și poarta U7). Nu se rescrie, nu se șterge.",
        [("id", "text", "sursa:id_local (contoarele: sursa:#k sau sursa:eE#k)"),
         ("sursa", "text", "lab / academie / companie / companie_exp / retea_1h / retea_1m / levier / creier"),
         ("culoar", "text", "culoarul sursei"), ("familie", "text", "experimentul, generația sau tabelul sursă"),
         ("nume", "text", "descrierea scurtă a încercării"), ("creat_la", "ms", "momentul încercării în sursa ei"),
         ("inregistrat_la", "ms", "momentul intrării în registrul comun"),
         ("stare", "text", "starea la înregistrare (verdict, decizie, acceptat / neacceptat / neales)"),
         ("metrica", "text", "metrica valorii, dacă sursa o are"), ("valoare", "nr", "valoarea la înregistrare")]),
    "reg_audit": _t(
        "LAB", "laborator._m9_pas (validare_registru.sincron)", "append-only (INSERT OR IGNORE)", "zi",
        "M9: fotografia zilnică a registrului comun: N pe surse, amprenta identităților și lanțul zilelor "
        "(`validare_registru.verifica` arată orice rând șters sau adăugat după fotografie).",
        [("zi", "zi", "ziua UTC (AAAA-LL-ZZ)"), ("versiune", "text", "m9-1"),
         ("calculat_la", "ms", "momentul fotografiei"), ("n_total", "nr", "încercări în registru la fotografie"),
         ("pe_sursa", "json", "încercări pe sursă"), ("ids_sha", "text", "amprenta identităților"),
         ("lant_sha", "text", "amprenta lanțului (ziua precedentă + ziua aceasta)")]),
    "lab_atributie": _t(
        "LAB", "laborator._p4_pas (validare_atributie.pas)", "append-only (INSERT OR IGNORE)", "zi, date_sha",
        "P4 (mandatul 04 §5): fotografia atribuției pe fiecare stare nouă a datelor: g1, martorul instalat, regula "
        "cost/funding, cash și 1.000 de traiectorii aleatoare pe aceleași oportunități, la capital inițial identic.",
        [("zi", "zi", "ziua UTC a calculului (AAAA-LL-ZZ)"), ("date_sha", "text", "amprenta datelor folosite"),
         ("versiune", "text", "p4-1"), ("reguli", "text", "amprenta regulilor înghețate"),
         ("calculat_la", "ms", "momentul calculului"), ("n_decizii", "nr", "decizii maturizate citite"),
         ("n_pozitii", "nr", "poziții etichetate (ambele politici)"), ("zile", "nr", "zile în perioada evaluată"),
         ("rezultat", "json", "politicile, diferențele zilnice cu intervale, reperele aleatoare, execuția, sesiunea, birourile")]),
    "lab_levier": _t(
        "LAB", "laborator._step_oglinda (experiment_levier.inregistreaza)", "append-only", "strategie, ts, symbol, latura",
        "M12 (b): fiecare intrare a brațelor oglindă (rețeaua de levier, fix, aleator) pe intrările producției din "
        "laborator, cu multiplicatorul mărimii folosit; și intrările sărite.",
        [("strategie", "text", "exp_m12_levier / exp_m12_fix / exp_m12_aleator"),
         ("ts", "ms", "bara intrării (= t0 în lab_tranzactii)"), ("symbol", "simbol", "piața"), ("latura", "±1", "latura"),
         ("m", "nr", "multiplicatorul mărimii (0–3; 1 la brațul fix și „fără m”)"),
         ("sursa", "text", "model / fix / aleator / fără m / pauza"),
         ("notional", "USD", "noționalul deschis (0 = sărită)"),
         ("risc", "USD", "riscul la stop = noțional × distanța stopului (0 = sărită)"),
         ("motiv", "text", "deschisa / m0 (sărită de rețea) / risc (sub minim sau plafon) / pauza (stop zilnic sau total)")],
        "Brațele copiază intrările și ieșirile brațului „productie” (aceeași piață, bară, latură, preț); diferă doar mărimea."),
    "levier_umbra": _t(
        "AI", "levier (rețeaua de levier M12, în umbră)", "adaugă (OR IGNORE) + actualizează (rezultat)",
        "ts, symbol, latura", "Multiplicatorul de risc propus de rețeaua de levier pe piață, bară și latură, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("symbol", "simbol", "piața"), ("latura", "±1", "latura"),
         ("mult", "nr", "multiplicatorul riscului de 1% (0 = nu intra, plafon 3)"), ("mu_r", "nr", "câștigul așteptat, în R"),
         ("risc_pb", "pb", "1 R = vol24 × √6, în pb"), ("executat", "0/1", "1 = poziția a fost executată"),
         ("realizat_pb", "pb", "netul realizat la 6 h"), ("realizat_r", "nr", "netul realizat, în R")]),
    "levier_istoric": _t(
        "AI", "levier (rețeaua de levier M12)", "upsert", "ts", "Antrenarea rețelei de levier și creșterea pe date nevăzute.",
        [("ts", "ms", "bara"), ("neuroni", "nr", "neuroni"), ("incercari", "nr", "încercări"), ("acceptat", "0/1", "1 = folosită"),
         ("g_validare", "nr", "creșterea log pe tranzacție (validare)"), ("g_fix", "nr", "aceeași cu m = 1"),
         ("g_aleator", "nr", "aceeași cu m amestecat"), ("mult_mediu", "nr", "multiplicatorul mediu acum"),
         ("intra_pct", "nr", "% din oportunități cu m > 0"), ("randuri", "nr", "rânduri de antrenare"),
         ("randuri_val", "nr", "rânduri de validare"), ("secunde", "nr", "durata, secunde")]),
    "comp_instrumente": _t(
        "COMPANIE", "company.orchestration (în umbră)", "adaugă (OR IGNORE)", "symbol",
        "Piețele companiei și biroul lor.",
        [("symbol", "simbol", "piața"), ("desk", "text", "biroul"), ("clasa", "text", "clasa biroului"),
         ("prima_data", "ms", "prima bară văzută")]),
    "comp_puls": _t(
        "COMPANIE", "company.orchestration", "adaugă (OR IGNORE)", "ts, desk", "Starea fiecărui birou la fiecare bară.",
        [("ts", "ms", "bara"), ("desk", "text", "biroul"), ("stare", "text", "shadow / …"),
         ("n_instrumente", "nr", "piețe"), ("n_eligibile", "nr", "piețe eligibile (spread mic, semnal)"),
         ("n_idei", "nr", "oportunități propuse"), ("n_experiment", "nr", "din ele, experiment"),
         ("evidenta", "nr", "exemple maturizate ale specialistului"), ("scris_la", "ms", "momentul scrierii")]),
    "comp_oportunitati": _t(
        "COMPANIE", "company.orchestration", "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, desk, symbol, sens",
        "Oportunitățile propuse de birouri, cu distribuția netului, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("desk", "text", "biroul"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("h", "bare", "orizontul"), ("mu_pb", "pb", "netul așteptat"), ("q05_pb", "pb", "cuantila 5%"),
         ("q95_pb", "pb", "cuantila 95%"), ("p_net_pozitiv", "fracție", "probabilitatea unui net > 0"),
         ("incertitudine_pb", "pb", "incertitudinea"), ("evidenta", "nr", "exemple"), ("model", "text", "modelul"),
         ("experiment", "0/1", "1 = experiment"), ("spread", "fracție", "spreadul"), ("realizat_pb", "pb", "netul realizat"),
         ("schema", "nr", "versiunea schemei companiei")]),
    "comp_portofoliu": _t(
        "COMPANIE", "company.orchestration (CIO + CRO)", "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, symbol, sens",
        "Portofoliul unic al companiei la fiecare bară: ponderea CIO și cea aprobată de CRO.",
        [("ts", "ms", "bara"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"), ("desk", "text", "biroul"),
         ("mu_pb", "pb", "netul așteptat"), ("w_cio", "fracție", "ponderea propusă de CIO"),
         ("w_cro", "fracție", "ponderea aprobată de CRO"), ("realizat_pb", "pb", "netul realizat")]),
    "comp_cicluri": _t(
        "COMPANIE", "company.orchestration (COO; evaluarea CFO/Audit)", "adaugă (OR IGNORE) + actualizează (evaluare)", "ts",
        "Un ciclu al companiei pe bară și evaluarea lui față de generația existentă și de aleator.",
        [("ts", "ms", "bara"), ("brut_cio", "fracție", "expunerea brută propusă"), ("brut_cro", "fracție", "expunerea aprobată"),
         ("verdict", "text", "verdictul CRO"), ("motive", "json", "motivele CRO"), ("conflicte", "json", "conflictele CIO"),
         ("motiv_cio", "text", "motivul CIO"), ("limite", "text", "versiunea limitelor de risc"),
         ("n_eligibile", "nr", "piețe eligibile"), ("scris_la", "ms", "momentul scrierii"),
         ("net_companie_pb", "pb", "netul companiei"), ("net_generatie_pb", "pb", "netul generației existente"),
         ("net_aleator_pb", "pb", "netul aleatorului"), ("aleator_p", "fracție", "p față de aleator"),
         ("evaluat_la", "ms", "evaluarea (NULL = nematurizat)")]),
    "comp_manifest": _t(
        "COMPANIE (K3, [LAB])", "company.orchestration._bara", "adaugă (OR IGNORE)", "ts, symbol",
        "Manifestul barei la T: universul văzut de companie la decizie (pozițiile și ponderile sunt în comp_portofoliu). "
        "Generația existentă și aleatorul se evaluează pe acest univers, nu pe ce etichete au sosit.",
        [("ts", "ms", "bara deciziei"), ("symbol", "simbol", "piața"), ("desk", "text", "biroul"),
         ("sp0", "fracție", "spreadul cunoscut la T (cotația barei sau cel înregistrat la decizie)"),
         ("ansamblu", "-1..1", "ansamblul la T"), ("eligibil", "0/1", "1 = spread < 1% și ansamblu cunoscut"),
         ("scris_la", "ms", "momentul scrierii")]),
    "comp_maturizare": _t(
        "COMPANIE (K3, [LAB])", "company.orchestration._evalueaza", "adaugă + actualizează până la starea finală", "ts",
        "Starea maturizării fiecărei bare a companiei v1, ca academy.scoreaza: pending / partial / complete / expired_missing. "
        "O etichetă întârziată intră o singură dată; o bară finală (complete, expired_missing) nu se mai rescrie.",
        [("ts", "ms", "bara"), ("stare", "text", "pending / partial / complete / expired_missing"),
         ("n_pozitii", "nr", "poziții aprobate (w_cro > 0)"), ("n_etichete", "nr", "din ele, cu etichetă"),
         ("n_univers", "nr", "piețe eligibile în manifest"), ("n_univers_etichete", "nr", "din ele, cu etichetă"),
         ("n_generatie", "nr", "alegerile generației existente (4)"), ("n_generatie_etichete", "nr", "din ele, cu etichetă"),
         ("manifest", "text", "la T / reconstituit (barele de dinainte de K3) / vechi (închise de regula veche)"),
         ("rev", "nr", "a câta rescriere (0 = prima)"), ("actualizat_la", "ms", "ultima scriere")]),
    "comp_candidati": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (specialistul generația 2)",
        "adaugă (OR IGNORE) + actualizează (realizat_pb)", "ts, model, desk, symbol, sens",
        "Ideile candidatului generația 2 (specialist-v2-h1/h6/h24), cu componentele netului așteptat, apoi rezultatul.",
        [("ts", "ms", "bara deciziei"), ("model", "text", "specialist-v2-h{orizont}"), ("desk", "text", "biroul"),
         ("symbol", "simbol", "piața"), ("sens", "±1", "latura"), ("h", "bare", "orizontul"),
         ("mu_pb", "pb", "netul așteptat = selecție − cost − funding"), ("selectie_pb", "pb", "mișcarea relativă așteptată, în sensul laturii"),
         ("cost_pb", "pb", "costul dus-întors cunoscut la decizie"), ("funding_pb", "pb", "fundingul așteptat (+ = încasat de latură)"),
         ("incertitudine_pb", "pb", "abaterea reziduală"), ("evidenta", "nr", "exemple ale biroului"),
         ("experiment", "0/1", "1 = sub pragul învățat (cash)"), ("spread", "fracție", "spreadul cotat"),
         ("realizat_pb", "pb", "netul realizat (lab_scenarii)"), ("schema", "nr", "versiunea schemei companiei")]),
    "comp_candidati_portofoliu": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (CIO + CRO)", "adaugă (OR IGNORE) + actualizează (realizat_pb)",
        "ts, model, symbol, sens", "Portofoliul candidatului la fiecare bară, prin același CIO și CRO ca v1.",
        [("ts", "ms", "bara"), ("model", "text", "modelul"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("desk", "text", "biroul"), ("mu_pb", "pb", "netul așteptat"), ("w_cio", "fracție", "ponderea propusă de CIO"),
         ("w_cro", "fracție", "ponderea aprobată de CRO"), ("realizat_pb", "pb", "netul realizat")]),
    "comp_candidati_cicluri": _t(
        "COMPANIE (K1, [AI])", "company.orchestration.ciclu_v2 (evaluarea: _evalueaza_v2)", "adaugă (OR IGNORE) + actualizează (evaluare)",
        "ts, model", "Un ciclu al candidatului pe bară și orizont: pragul învățat și netul față de generația existentă și aleator.",
        [("ts", "ms", "bara"), ("model", "text", "modelul"), ("h", "bare", "orizontul"),
         ("prag_pb", "pb", "pragul de intrare învățat (NULL = cash)"), ("prag_detalii", "json", "prag -> [idei, medie pb, t]"),
         ("n_idei", "nr", "idei propuse"), ("n_peste_prag", "nr", "idei peste prag"), ("bare_antrenare", "nr", "bare maturizate în antrenare"),
         ("brut_cio", "fracție", "expunerea propusă"), ("brut_cro", "fracție", "expunerea aprobată"), ("verdict", "text", "verdictul CRO"),
         ("motiv_cio", "text", "motivul CIO"), ("scris_la", "ms", "momentul scrierii"), ("net_pb", "pb", "netul candidatului"),
         ("net_generatie_pb", "pb", "generația existentă, aceeași expunere"), ("net_aleator_pb", "pb", "aleatorul, aceeași expunere"),
         ("aleator_p", "fracție", "p față de aleator"), ("evaluat_la", "ms", "evaluarea (NULL = nematurizat)")]),
    "comp_registru": _t(
        "CONT (K2, CFO al companiei)", "company.finance.inregistreaza (din company.orchestration.ciclu)",
        "append-only (declanșatoare SQLite)", "ts, model, symbol, sens, tip",
        "Registrul contului virtual al companiei (10.000 USD, capitalul alocat o dată: fiecare ciclu primește o tranșă de "
        "10.000 / 6). La maturizarea unei poziții, patru rânduri: brut, comision, spread, funding; Σ = noțional × realizat. "
        "Σ pe birouri = total; equity = 10.000 + Σ suma_usd.",
        [("ts", "ms", "bara deciziei (ciclul)"), ("ts_realizare", "ms", "ts + 6 h: momentul în care P&L-ul devine realizat"),
         ("model", "text", "companie-v1"), ("desk", "text", "biroul"), ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("tip", "text", "brut (mijloc→mijloc în sensul laturii) / comision (intrare + ieșire) / spread (spread/2 + alunecare, "
                         "la intrare și la ieșire) / funding (+ = încasat)"),
         ("pb", "pb", "componenta, pe valoarea intrării"), ("w", "fracție", "ponderea aprobată de CRO (din tranșă)"),
         ("notional_usd", "USD", "tranșa × w"), ("suma_usd", "USD", "noțional × pb / 10.000"),
         ("scris_la", "ms", "momentul scrierii")],
        "Nerealizatul nu intră: o poziție vie are doar noționalul (scenariile au doar orizonturile 1/6/24 h)."),
    "comp_risc": _t(
        "CONT (K2, CRO al companiei)", "company.risk_control.scrie_risc (din company.orchestration._bara)",
        "adaugă (OR IGNORE)", "ts",
        "Starea CRO la fiecare bară de decizie: equity-ul companiei realizat până la bară, pierderea zilei și cea totală "
        "(stopurile certificate 3% / 10% sau ale proprietarului, dacă sunt mai stricte), expunerea deschisă, stresul comun BTC ±10%.",
        [("ts", "ms", "bara deciziei"), ("equity", "USD", "10.000 + Σ registru realizat până la ts"),
         ("varf", "USD", "vârful equity-ului"), ("pierdere_zi_pct", "%", "față de equity-ul de la 00:00 UTC"),
         ("pierdere_totala_pct", "%", "față de vârf"), ("expunere_deschisa", "fracție", "ciclurile vii, din capital (Σ brut_cro / 6)"),
         ("expunere_noua", "fracție", "ciclul acestei bare, din capital (brut_cro / 6)"),
         ("beta_net", "fracție", "Σ noțional × latură × β față de BTC / equity (β din 336 h de randamente la mijloc)"),
         ("stres_btc_jos_pct", "%", "din equity, la BTC −10% (negativ = pierdere)"),
         ("stres_btc_sus_pct", "%", "din equity, la BTC +10%"), ("stop_zi", "0/1", "stopul zilnic atins"),
         ("stop_total", "0/1", "stopul total atins"), ("stop_zilnic_pct", "%", "limita zilnică folosită"),
         ("stop_total_pct", "%", "limita totală folosită"), ("pozitii_vii", "nr", "poziții vii + cele aprobate acum"),
         ("cicluri_maturizate", "nr", "cicluri cu poziții maturizate la ts"), ("cicluri_inregistrate", "nr", "din ele, în registru"),
         ("limite", "text", "versiunea limitelor CRO"), ("scris_la", "ms", "momentul scrierii")],
        "Coloanele *_pct sunt procente (unitatea %), nu pb."),
    "comp_registru_candidati": _t(
        "CONT (P1, CFO al companiei)", "company.finance.inregistreaza_candidat (din company.orchestration.ciclu_v2, la fiecare bară)",
        "append-only (declanșatoare SQLite)", "ts, model, symbol, sens, tip",
        "Contul virtual INDEPENDENT al fiecărei politici candidate (specialist-v2-h1 / h6 / h24; mandatul 04 §3): același capital "
        "(10.000 USD) și aceleași reguli ca v1, tranșe de 10.000 / h. La maturizarea unei poziții (ts + h ≤ bara), patru rânduri: "
        "brut, comision, spread, funding; Σ = noțional × netul realizat. CRO judecă v2 din equity-ul acestui cont.",
        [("ts", "ms", "bara deciziei (ciclul)"), ("ts_realizare", "ms", "ts + h: momentul în care P&L-ul devine realizat"),
         ("model", "text", "specialist-v2-h{h}"), ("h", "bare", "orizontul politicii"), ("desk", "text", "biroul"),
         ("symbol", "simbol", "piața"), ("sens", "±1", "latura"),
         ("tip", "text", "brut / comision / spread / funding (ca în comp_registru)"),
         ("pb", "pb", "componenta, pe valoarea intrării"), ("w", "fracție", "ponderea aprobată de CRO (din tranșă)"),
         ("notional_usd", "USD", "tranșa (10.000 / h) × w"), ("suma_usd", "USD", "noțional × pb / 10.000"),
         ("scris_la", "ms", "momentul scrierii")],
        "Separat de comp_registru (care rămâne numai al lui v1). Equity v2 = 10.000 + Σ suma_usd pe model."),
    "comp_verdicte_risc": _t(
        "CONT (P1, CRO al companiei)", "company.risk_control.scrie_verdict (din company.orchestration._bara și _bara_v2)",
        "append-only (declanșatoare SQLite)", "ts, model",
        "Fiecare verdict CRO (v1 = companie-v1 și fiecare politică v2), cu setul EFECTIV de limite (valorile, sursa fiecăreia: "
        "certificat / proprietar, ce ceruse proprietarul, de unde și când a fost citit), starea contului la decizie și intrările "
        "verdictului. `risk_control.reconstituie_verdict` refă verdictul numai din rând; după o repornire fără setari.json, "
        "limitele se reconstituie din ultimul rând (nu cad pe cele certificate).",
        [("ts", "ms", "bara deciziei"), ("model", "text", "companie-v1 / specialist-v2-h{h}"),
         ("verdict", "text", "approved / reduced / veto"), ("versiune_limite", "text", "amprenta setului aplicat"),
         ("limite", "json", "{versiune, valori (toate plafoanele + stopurile), surse, proprietar (cerut), sursa_citire, "
                            "citit_la (ms), setari_mtime (ms), eroare}"),
         ("stare_risc", "text", "cunoscuta / necunoscuta (registrul necitit: nicio creștere de expunere)"),
         ("equity", "USD", "equity-ul contului (realizat până la ts); NULL dacă starea e necunoscută"),
         ("pierdere_zi_pct", "%", "față de equity-ul de la 00:00 UTC"), ("pierdere_totala_pct", "%", "față de vârf"),
         ("expunere_deschisa", "fracție", "ciclurile vii, din capital"), ("cicluri_maturizate", "nr", "cicluri cu poziții maturizate la ts"),
         ("cicluri_inregistrate", "nr", "din ele, în registrul contului"), ("brut_cio", "fracție", "expunerea propusă de CIO"),
         ("brut_cro", "fracție", "expunerea aprobată"),
         ("intrari", "json", "{ponderi: [[symbol, sens, w_cio, birou, mu_pb]], spreaduri: {symbol: fracție}}"),
         ("motive", "json", "motivele CRO"), ("scris_la", "ms", "momentul scrierii")],
        "Coloanele *_pct sunt procente (unitatea %), nu pb."),
    # ---------------- Academia companiei [LAB] K3 (descrise de [CONT] din definițiile din company/academy.py, pentru C11) ----
    "acad_roluri": _t(
        "LAB (K3, Academia)", "company.academy.migreaza", "adaugă (OR IGNORE)", "analyst_id",
        "Cele 200 de posturi ale academiei: 20 de birouri × 10 roluri.",
        [("analyst_id", "text", "biroul-rolul (ex. C01-R09)"), ("desk", "text", "biroul"), ("rol", "text", "rolul R01…R10"),
         ("nume", "text", "numele postului"), ("tip", "text", "selectie / cost / regim / prob"), ("creat_la", "ms", "crearea")]),
    "acad_bare": _t(
        "LAB (K3, Academia)", "company.academy.Academie (pasul barei)", "adaugă (OR IGNORE)", "ts",
        "O bară procesată de academie: universul, prognozele, durata.",
        [("ts", "ms", "bara deciziei"), ("mediu", "text", "mediul (reluare / în timp real)"), ("scris_la", "ms", "momentul scrierii"),
         ("intarziere_ms", "nr", "întârzierea față de bară, în milisecunde (durată)"), ("n_univers", "nr", "piețe în univers"),
         ("n_eligibile", "nr", "piețe eligibile"), ("n_prognoze", "nr", "prognoze scrise"), ("n_analisti", "nr", "analiști activi"),
         ("durata_ms", "nr", "durata pasului, în milisecunde (durată)"), ("antrenat", "nr", "modele reantrenate la bară")]),
    "acad_prognoze": _t(
        "LAB (K3, Academia)", "company.academy.Academie", "adaugă (OR IGNORE)", "ts, analyst_id, model, h, symbol, sens, mediu",
        "Prognozele fiecărui analist, scrise ÎNAINTE de rezultat.",
        [("mediu", "text", "mediul"), ("ts", "ms", "bara"), ("analyst_id", "text", "analistul"), ("model", "text", "versiunea modelului"),
         ("symbol", "simbol", "piața"), ("sens", "±1", "latura"), ("h", "bare", "orizontul"), ("desk", "text", "biroul"),
         ("rol", "text", "rolul"), ("tip", "text", "tipul prognozei"), ("valoare", "nr", "prognoza (pb, probabilitate sau scor, după tip)"),
         ("aux", "nr", "valoare auxiliară"), ("ales", "0/1", "1 = aleasă de analist"), ("scris_la", "ms", "momentul scrierii")]),
    "acad_scor": _t(
        "LAB (K3, Academia)", "company.academy.Academie (scorul la maturizare)", "upsert (INSERT OR REPLACE, rev + 1)", "analyst_id, model, h, ts",
        "Scorul pe bară al fiecărui analist și model, din prognoze ⋈ etichete (lab_scenarii).",
        [("analyst_id", "text", "analistul"), ("model", "text", "modelul"), ("h", "bare", "orizontul"), ("ts", "ms", "bara"),
         ("valoare", "nr", "valoarea rolului pe bară (mai mare = mai bine)"), ("aux", "nr", "valoare auxiliară"),
         ("n_prognoze", "nr", "prognoze"), ("n_etichete", "nr", "etichete cunoscute"),
         ("stare", "text", "pending / partial / complete / expired_missing"), ("rev", "nr", "revizia"), ("actualizat_la", "ms", "actualizarea")]),
    "acad_modele": _t(
        "LAB (K3, Academia)", "company.academy.Academie (reantrenarea)", "adaugă (OR IGNORE)", "analyst_id, model, h, antrenat_ts",
        "Modelele antrenate (coeficienții), cu bara de antrenare.",
        [("analyst_id", "text", "*-rolul (comun) sau analistul"), ("model", "text", "modelul"), ("h", "bare", "orizontul"),
         ("antrenat_ts", "ms", "bara de antrenare T0"), ("n", "nr", "rânduri de antrenare"), ("bare", "nr", "bare de antrenare"),
         ("coef", "json", "coeficienții"), ("scris_la", "ms", "momentul scrierii")]),
    "acad_trials": _t(
        "LAB (K3, Academia)", "company.academy.Academie (încercările)", "adaugă (OR IGNORE) + actualizează (decizia)", "trial_id",
        "Registrul încercărilor academiei: ipoteza, versiunile, examenul și decizia; toate rămân scrise.",
        [("trial_id", "text", "sha1(analist|model)[:12]"), ("analyst_id", "text", "analistul"), ("desk", "text", "biroul"),
         ("rol", "text", "rolul"), ("model", "text", "modelul"), ("parinte", "text", "modelul de la care pornește"),
         ("generatie", "nr", "generația"), ("ipoteza", "text", "ipoteza"), ("motiv", "text", "eroarea măsurată pe care o atacă"),
         ("spec", "json", "specificația modelului"), ("versiuni", "json", "cod, trăsături, etichete, examen"), ("seed", "nr", "sămânța"),
         ("creat_ts", "ms", "bara creării"), ("creat_la", "ms", "momentul creării"), ("stare", "text", "in_examinare / …"),
         ("decizie", "text", "decizia examenului"), ("decizie_ts", "ms", "momentul deciziei"), ("rezultat", "json", "rezultatul")]),
    "acad_stare": _t(
        "LAB (K3, Academia)", "company.academy.Academie", "upsert (ON CONFLICT) + actualizează", "analyst_id",
        "Starea fiecărui analist: lucrează / așteaptă date, blocajul și ultimele momente.",
        [("analyst_id", "text", "analistul"), ("stare", "text", "lucreaza / asteapta_date / …"), ("blocaj", "text", "de ce nu lucrează"),
         ("reincercare", "ms", "următoarea încercare"), ("prima_prognoza", "ms", "bara primei prognoze"),
         ("ultima_prognoza", "ms", "bara ultimei prognoze"), ("ultimul_antrenament", "ms", "bara ultimei reantrenări"),
         ("ultimul_rezultat", "ms", "ultima bară cu scor complet"), ("ultima_eroare", "text", "ultima eroare"),
         ("n_prognoze", "nr", "prognoze scrise"), ("influenta", "text", "influența asupra portofoliului (niciuna)"),
         ("actualizat_la", "ms", "actualizarea")]),
    "acad_evenimente": _t(
        "LAB (K3, Academia)", "company.academy.Academie", "adaugă", "id", "Jurnalul academiei: ipoteze noi, retrageri, promovări.",
        [("id", "nr", "numărul rândului"), ("ts", "ms", "bara"), ("scris_la", "ms", "momentul scrierii"), ("tip", "text", "tipul"),
         ("analyst_id", "text", "analistul"), ("text", "text", "descrierea")]),
    "acad_puls": _t(
        "LAB (K3, Academia)", "company.academy", "upsert (INSERT OR REPLACE)", "cheie", "Starea pasului academiei (rezervare, puls, de unde reia scorul).",
        [("cheie", "text", "rezervare / puls / scor_de_la / etichete_vazute"), ("valoare", "text", "valoarea (text sau JSON)"),
         ("scris_la", "ms", "momentul scrierii")]),
    "acad_etichete": _t(
        "LAB (K3, Academia)", "company.academy.migreaza / scorul", "upsert", "ts, h", "Câte etichete (scenarii maturizate) are fiecare bară și orizont.",
        [("ts", "ms", "bara"), ("h", "bare", "orizontul"), ("n", "nr", "etichete"), ("suma", "nr", "suma etichetelor (control)")]),
    "acad_emiteri": _t(
        "LAB (K3, Academia)", "company.academy (emiterea prognozelor)", "adaugă (OR IGNORE)", "ts, h",
        "Proveniența fiecărei emiteri (bară × orizont): momentul și dacă a fost scrisă înainte de rezultat (shadow) sau la reluare.",
        [("ts", "ms", "bara"), ("h", "bare", "orizontul"), ("emis_la", "ms", "momentul emiterii"),
         ("provenienta", "text", "shadow / replay / provenienta_neconfirmata")]),
    "acad_scor_0": _t(
        "LAB (K3, Academia)", "company.academy (prima închidere a barei)", "adaugă (OR IGNORE)", "analyst_id, model, h, ts",
        "Scorul cunoscut la PRIMA închidere a barei (nu se rescrie la revizii) și proveniența lui.",
        [("analyst_id", "text", "analistul"), ("model", "text", "modelul"), ("h", "bare", "orizontul"), ("ts", "ms", "bara"),
         ("valoare_0", "nr", "scorul la prima închidere"), ("prov", "text", "proveniența"), ("inchis_la", "ms", "momentul închiderii")]),
    "acad_decizii": _t(
        "LAB (K3, Academia)", "company.coordinator (coordonatorul de birou)", "adaugă (OR IGNORE) + actualizează (rezultatul)", "ts, desk, model, h",
        "Decizia LONG / SHORT / CASH a fiecărui birou și model de coordonator, trecută prin CRO, apoi rezultatul la maturizare (în umbră).",
        [("ts", "ms", "bara"), ("desk", "text", "biroul"), ("model", "text", "coord-ctl-1 / coord-g1"), ("h", "bare", "orizontul"),
         ("decizie", "text", "LONG / SHORT / CASH"), ("pozitii", "json", "pozițiile"), ("motive", "json", "motivele"),
         ("surse", "json", "prognozele folosite"), ("refuzat", "json", "candidații refuzați"), ("cro", "text", "verdictul CRO"),
         ("cro_motive", "json", "motivele CRO"), ("comparatie", "json", "comparația cu controlul"), ("emis_la", "ms", "emiterea"),
         ("provenienta", "text", "proveniența"), ("snapshot_id", "text", "fotografia folosită"), ("net_pb", "pb", "netul realizat"),
         ("net_pb_0", "pb", "netul la prima închidere"), ("contrafactual_pb", "pb", "netul contrafactual"),
         ("n_etichete", "nr", "etichete"), ("stare", "text", "pending / partial / complete / expired_missing"), ("rev", "nr", "revizia"),
         ("actualizat_la", "ms", "actualizarea")]),
    "acad_decizii_fara": _t(
        "LAB (K3, Academia)", "company.coordinator (controlul fără rol)", "adaugă (OR IGNORE) + actualizează (net_pb)", "ts, desk, model, rol",
        "Decizia biroului FĂRĂ fiecare rol, pe același snapshot: contribuția rolului = echipa completă − echipa fără el.",
        [("ts", "ms", "bara"), ("desk", "text", "biroul"), ("model", "text", "modelul"), ("rol", "text", "rolul scos (sau duplicat)"),
         ("schimbat", "0/1", "1 = decizia se schimbă fără rol"), ("decizie", "text", "decizia fără rol"), ("pozitii", "json", "pozițiile"),
         ("net_pb", "pb", "netul realizat")]),
    "acad_coord_x": _t(
        "LAB (K3, Academia)", "company.coordinator", "adaugă (OR IGNORE)", "ts, desk, symbol",
        "Intrările coordonatorului pe piață: voturile de selecție și estimările de sens, cost, funding, stres.",
        [("ts", "ms", "bara"), ("desk", "text", "biroul"), ("symbol", "simbol", "piața"), ("voturi", "nr", "voturile de selecție"),
         ("pl", "fracție", "șansa de net pozitiv LONG"), ("ps", "fracție", "șansa de net pozitiv SHORT"), ("cost", "nr", "costul estimat"),
         ("fund", "nr", "fundingul estimat"), ("pstres", "fracție", "probabilitatea de stres")]),
    "acad_experimente": _t(
        "LAB (K3, Academia)", "company.coordinator", "adaugă (OR IGNORE) + actualizează (rezultatul)", "id",
        "Experimentele declarate înainte de rezultat: ipoteza, factorul, comparația și criteriul de abandon.",
        [("id", "text", "experimentul"), ("ipoteza", "text", "ipoteza"), ("factor", "text", "factorul testat"),
         ("comparatie", "text", "comparatorii"), ("criteriu_abandon", "text", "criteriul de abandon"), ("creat_la", "ms", "crearea"),
         ("stare", "text", "in_desfasurare / …"), ("rezultat", "json", "rezultatul")]),
}

# Interogările standard ale studiului orar: (nume, ce răspunde, SQL, parametri de exemplu).
# Parametrii: mod = 'simulare'; t_ms = un moment în ms; t_s = același moment în secunde; zi = 'AAAA-LL-ZZ'.
INTEROGARI = [
    ("sold_registru", "Σ registru pe mod (= numerarul; 10.000 e rândul capital_initial)",
     "SELECT mod, ROUND(SUM(suma_usd), 4) AS sold, COUNT(*) AS randuri FROM jurnal_contabil GROUP BY mod", ()),
    ("reconciliere_ultima", "ultima reconciliere pe bară și abaterea ei",
     "SELECT ts, sold_registru, numerar, abatere, ok FROM reconciliere WHERE mod = ? ORDER BY ts DESC LIMIT 1",
     ("simulare",)),
    ("registru_pe_zi_si_tip", "situația P&L din registru: fiecare zi pe tipuri",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd, COUNT(*) AS n "
     "FROM jurnal_contabil WHERE mod = ? AND ts >= ? GROUP BY zi, tip ORDER BY zi, tip", ("simulare", 0)),
    ("net_pe_tranzactie", "netul real pe tranzacție (pnl + ambele comisioane + funding), cu latura",
     "SELECT t.id, t.symbol, t.side, t.entry_ts, t.exit_ts, t.pnl AS pnl_trades, ROUND(SUM(j.suma_usd), 4) AS net "
     "FROM trades t JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode "
     "WHERE t.mode = ? AND t.exit_ts >= ? GROUP BY t.id ORDER BY t.exit_ts", ("simulare", 0)),
    ("net_pe_latura", "LONG față de SHORT, din registru",
     "SELECT t.side, COUNT(DISTINCT t.id) AS n, ROUND(SUM(j.suma_usd), 2) AS net FROM trades t "
     "JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode WHERE t.mode = ? AND t.exit_ts IS NOT NULL "
     "AND t.exit_ts >= ? GROUP BY t.side", ("simulare", 0)),
    ("cost_executie", "costul execuției față de mijloc și față de ultimul preț, pe fază și sursa mijlocului",
     "SELECT faza, sursa_mijloc, COUNT(*) AS n, ROUND(SUM(cost_usd), 2) AS cost, ROUND(SUM(cost_model_usd), 2) AS fata_de_ultimul, "
     "ROUND(AVG(spread) * 10000, 1) AS spread_pb FROM executii WHERE mod = ? AND ts >= ? GROUP BY faza, sursa_mijloc",
     ("simulare", 0)),
    ("controale_azi", "rezultatul controalelor C0–C11 de azi",
     "SELECT control, nume, populatie, exceptii, rezultat FROM controale_test WHERE zi = ? ORDER BY ts, control",
     ("2026-12-10",)),
    ("capital_48h", "curba capitalului (equity.ts e în SECUNDE)",
     "SELECT ts * 1000 AS ts_ms, equity FROM equity WHERE mode = ? AND ts >= ? ORDER BY ts", ("simulare", 0)),
    ("bare_lipsa", "barele reconciliate pe zi (24 = nicio oră fără aplicație)",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, COUNT(DISTINCT ts) AS bare FROM reconciliere WHERE mod = ? "
     "GROUP BY zi ORDER BY zi", ("simulare",)),
    ("finantare_pe_tranzactie", "fundingul plătit / primit pe fiecare poziție",
     "SELECT trade_id, simbol, COUNT(*) AS ore, ROUND(SUM(suma_usd), 4) AS usd FROM jurnal_contabil "
     "WHERE mod = ? AND tip = 'finantare' AND ts >= ? GROUP BY trade_id ORDER BY usd", ("simulare", 0)),
    ("acoperire_pe_zi", "acoperirea BTC pe zi: P&L, comision, funding",
     "SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd FROM jurnal_contabil "
     "WHERE mod = ? AND tip LIKE 'acoperire%' AND ts >= ? GROUP BY zi, tip ORDER BY zi", ("simulare", 0)),
    ("laborator_pe_strategie", "brațele laboratorului (pnl fără comisionul de intrare: −5 pb × noțional)",
     "SELECT s.nume, t.strategie, COUNT(*) AS n, SUM(t.side > 0) AS long, SUM(t.side < 0) AS short, "
     "ROUND(SUM(t.pnl), 2) AS pnl, ROUND(AVG(t.ret) * 10000, 1) AS ret_pb, ROUND(AVG(t.pnl > 0), 3) AS castig "
     "FROM lab_tranzactii t LEFT JOIN lab_strategii s ON s.id = t.strategie WHERE t.t1 >= ? GROUP BY t.strategie "
     "ORDER BY pnl DESC", (0,)),
    ("voci_7z", "fiecare voce: preziceri evaluate și media semnal × realizat",
     "SELECT voice, COUNT(*) AS n, AVG(signal * realized) * 10000 AS scor_pb FROM predictions "
     "WHERE evaluated = 1 AND realized IS NOT NULL AND ts >= ? GROUP BY voice ORDER BY scor_pb DESC", (0,)),
    ("stiri_legate_24h", "rata de legare a știrilor pe sursă",
     "SELECT sursa, COUNT(*) AS n, ROUND(AVG(legata), 3) AS legate FROM stiri_vazute WHERE first_seen >= ? "
     "GROUP BY sursa ORDER BY n DESC", (0,)),
    ("spread_pe_piata_24h", "spreadul mediu pe piață (fracție → pb), pentru costuri",
     "SELECT symbol, COUNT(*) AS bare, ROUND(AVG(spread) * 10000, 1) AS spread_pb, ROUND(AVG(vol24)) AS vol24_usd "
     "FROM inregistrari WHERE ts >= ? GROUP BY symbol ORDER BY spread_pb DESC", (0,)),
    ("avertismente_24h", "avertismentele din log (log.ts e în SECUNDE)",
     "SELECT ts * 1000 AS ts_ms, msg FROM log WHERE level = 'warn' AND ts >= ? ORDER BY ts DESC", (0,)),
]

CAPCANE = [
    "Timpul e în ms peste tot, cu 6 excepții în SECUNDE: equity.ts, log.ts, models.ts, lab_incercari.ts, "
    "lab_strategii.adaugat, studiu_piete.adaugat. Pentru o zi: date(ts / 1000, 'unixepoch') la ms, date(ts, 'unixepoch') la s.",
    "Latura e text în trades.side și jurnal_ai_tranzactii.side (long / short) și număr ±1 în lab_tranzactii, lab_mijloc, "
    "studiu_pozitii, retea_invatare, executii.sens.",
    "trades.pnl nu are comisionul de intrare și nici fundingul; netul pe tranzacție = Σ jurnal_contabil.suma_usd "
    "pe trade_id (interogarea net_pe_tranzactie).",
    "lab_tranzactii.pnl / ret nu au comisionul de intrare (5 pb); netul pe aceeași bază cu producția: "
    "contabilitate_lab.LaboratorPeAceeasiBaza (/api/pnl_lab).",
    "Spreadul e fracție relativă la mijloc în toate tabelele (0,0005 = 5 pb); *_pb sunt deja în puncte de bază.",
    "candles.c e ultima tranzacție, nu mijlocul cotației: pentru costuri și umpleri reale folosiți spread_istoric (bid/ask) "
    "sau executii.mijloc.",
    "acoperire.pnl / fee sunt rotunjite la cenți; sumele exacte sunt în jurnal_contabil.",
    "jurnal_contabil.finantare / acoperire_finantare: până la instalarea [CONT] r21 (10.12 seara) simularea plătea la "
    "fiecare bară nouă B poziția întreagă × rata cu eticheta B (a orei care abia începe) pentru ora încheiată, fără "
    "fracțiuni de oră; după: continuu, perioada [L, L + 1 h) la rata cu eticheta L din `funding`, proporțional cu timpul "
    "ținut, cu un rând și la ieșire / ajustare (contabilitate_finantare.py).",
    "executii cu sursa_mijloc = 'ref' (până la 9.12 17:57 UTC) nu au mijlocul real: costul lor față de mijloc e 0 prin "
    "construcție.",
    "vol24 are două sensuri: în inregistrari e volumul pe 24 h în USD; în jurnal_ai și studiu_pozitii e volatilitatea "
    "(abaterea randamentelor orare pe 24 h, fracție).",
    "Citiți o copie: memorie.db + memorie.db-wal împreună (fără WAL lipsesc ultimele minute); niciodată scriere în date\\.",
]


# ---------------- verificarea pe baza reală ----------------
def _con(sursa):
    if isinstance(sursa, sqlite3.Connection):
        return sursa
    c = getattr(sursa, "conn", None)
    if isinstance(c, sqlite3.Connection):
        return c
    raise TypeError("verifica() primește un sqlite3.Connection sau un Store")


def _lock(sursa):
    lk = getattr(sursa, "_lock", None)
    return lk if lk is not None else _FaraLock()


class _FaraLock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def tabele_db(con) -> dict:
    """{tabel: (coloane, fără rowid)} din baza reală (fără tabelele interne sqlite_*)."""
    out = {}
    for nume, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        cols = [r[1] for r in con.execute(f'PRAGMA table_info("{nume}")')]
        out[nume] = (cols, "WITHOUT ROWID" in (sql or "").upper())
    return out


def _unitate_gresita(unit, valori):
    """Prima valoare care nu se potrivește cu unitatea documentată (None = toate bune)."""
    if unit in UNITATI_TIMP:
        lo, hi = UNITATI_TIMP[unit]
        for v in valori:
            if v is None:
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                return v
            if not (lo <= x <= hi):
                return v
    elif unit == "zi":
        for v in valori:
            if v is not None and not RE_ZI.match(str(v)):
                return v
    return None


def verifica(sursa, esantion: int = ESANTION) -> dict:
    """Compară baza reală cu documentația: tabele / coloane nedocumentate, coloane dispărute, unitatea de timp pe
    ultimele `esantion` valori ale fiecărei coloane de timp, interogările standard (EXPLAIN QUERY PLAN). Doar citire."""
    con = _con(sursa)
    with _lock(sursa):
        db = tabele_db(con)
        nedoc_tab, nedoc_col, disparute, unitati, verificate = [], [], [], [], 0
        for t, (cols, fara_rowid) in sorted(db.items()):
            doc = TABELE.get(t)
            if doc is None:
                nedoc_tab.append(t)
                continue
            doc_cols = {c for c, _, _ in doc["coloane"]}
            nedoc_col += [f"{t}.{c}" for c in cols if c not in doc_cols]
            disparute += [f"{t}.{c}" for c, _, _ in doc["coloane"] if c not in cols]
            for c, unit, _ in doc["coloane"]:
                if c not in cols or unit not in ("ms", "s", "zi"):
                    continue
                ordine = "" if fara_rowid else " ORDER BY rowid DESC"
                try:
                    vals = [r[0] for r in con.execute(
                        f'SELECT "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL{ordine} LIMIT ?', (int(esantion),))]
                except sqlite3.Error:
                    continue
                if not vals:
                    continue
                verificate += 1
                if "0 = " in (dict((x, d) for x, _, d in doc["coloane"]).get(c) or ""):
                    vals = [v for v in vals if v not in (0, 0.0)]      # santinela documentată (ex. 0 = fără pauză), nu o unitate greșită
                rau = _unitate_gresita(unit, vals)
                if rau is not None:
                    unitati.append(f"{t}.{c}: {rau} nu e în {unit}")
        interogari = []
        # EXPLAIN nu verifică schema unei instrucțiuni deja pregătite (cache-ul sqlite3 al conexiunii): după o redenumire,
        # textul identic ar trece. Versiunea schemei în comentariu schimbă textul numai când se schimbă schema.
        try:
            ver = int(con.execute("PRAGMA schema_version").fetchone()[0])
        except sqlite3.Error:
            ver = 0
        for nume, _, sql, par in INTEROGARI:
            tabele_q = {x for x in re.findall(r"(?:FROM|JOIN)\s+([a-z_0-9]+)", sql)}
            if not tabele_q <= set(db):
                interogari.append({"nume": nume, "ok": None, "eroare": "tabel încă necreat"})
                continue
            try:
                con.execute(f"EXPLAIN QUERY PLAN {sql} -- schema {ver}", par).fetchall()
                interogari.append({"nume": nume, "ok": True, "eroare": None})
            except sqlite3.Error as e:
                interogari.append({"nume": nume, "ok": False, "eroare": str(e)})
    q_rele = [f"interogarea {q['nume']}: {q['eroare']}" for q in interogari if q["ok"] is False]
    n_col = sum(len(c) for c, _ in db.values())
    return {
        "tabele": len(db), "tabele_documentate": len(db) - len(nedoc_tab),
        "coloane": n_col, "coloane_documentate": n_col - len(nedoc_col) - sum(len(db[t][0]) for t in nedoc_tab),
        "tabele_nedocumentate": nedoc_tab, "coloane_nedocumentate": nedoc_col, "coloane_disparute": disparute,
        "coloane_timp_verificate": verificate, "unitati_gresite": unitati,
        "interogari": len(INTEROGARI), "interogari_ok": sum(1 for q in interogari if q["ok"]),
        "interogari_verificate": sum(1 for q in interogari if q["ok"] is not None),
        "interogari_rele": q_rele,
        "exceptii": ([f"tabel nedocumentat: {t}" for t in nedoc_tab] + [f"coloană nedocumentată: {c}" for c in nedoc_col]
                     + [f"coloană dispărută: {c}" for c in disparute] + [f"unitate: {u}" for u in unitati] + q_rele),
    }


# ---------------- SCHEMA_DATE.md ----------------
def genereaza_md(rezultat: dict = None) -> str:
    """Textul pentru SCHEMA_DATE.md, din aceeași sursă cu verificarea C11."""
    L = ["# SCHEMA_DATE — baza de date a aplicației (`date\\memorie.db`)", "",
         "Generat din `pariuai/contabilitate_schema.py` [CONT] P0.6. Aceeași descriere e verificată de controlul **C11** "
         "la fiecare bară, în log (o dată) și în `controale_test`: un tabel sau o coloană nouă fără descriere apare ca "
         "„documentație incompletă” (nu e deficiență și nu pică testele altui culoar); o coloană documentată dispărută, "
         "o unitate de timp greșită sau o interogare standard care nu mai rulează apar ca deficiență. "
         "Cine adaugă un tabel îl descrie în `TABELE` și regenerează fișierul: "
         "`python -c \"from pariuai import contabilitate_schema as s; open('SCHEMA_DATE.md','w',encoding='utf-8')"
         ".write(s.genereaza_md())\"`.", ""]
    if rezultat:
        L += [f"Ultima verificare pe baza reală: {rezultat['tabele_documentate']}/{rezultat['tabele']} tabele și "
              f"{rezultat['coloane_documentate']}/{rezultat['coloane']} coloane documentate; "
              f"{rezultat['coloane_timp_verificate']} coloane de timp verificate, {len(rezultat['unitati_gresite'])} greșite; "
              f"{rezultat['interogari_ok']}/{rezultat['interogari']} interogări standard rulează. Descrise în total: "
              f"{len(TABELE)} tabele (unele apar în bază abia la primul lor rând).", ""]
    L += ["## Unități", "", "| unitate | înseamnă |", "|---|---|"]
    L += [f"| {u} | {d} |" for u, d in UNITATI.items()]
    L += ["", "## Capcane (de citit înainte de orice interogare)", ""]
    L += [f"{i}. {c}" for i, c in enumerate(CAPCANE, 1)]
    L += ["", "## Tabele", "", "| tabel | culoar | cine scrie | regim | cheie | coloane |", "|---|---|---|---|---|---|"]
    for t, d in TABELE.items():
        L.append(f"| [{t}](#{t}) | {d['culoar']} | {d['scrie']} | {d['regim']} | {d['cheie']} | {len(d['coloane'])} |")
    for t, d in TABELE.items():
        L += ["", f"### {t}", "", d["scop"], "",
              f"Scrie: {d['scrie']}. Regim: {d['regim']}. Cheie: {d['cheie']}. Culoar: {d['culoar']}.", "",
              "| coloană | unitate | ce este |", "|---|---|---|"]
        L += [f"| `{c}` | {u} | {x} |" for c, u, x in d["coloane"]]
        if d["nota"]:
            L += ["", f"Notă: {d['nota']}"]
    L += ["", "## Interogările standard ale studiului orar", "",
          "Parametrii: `mod` = 'simulare'; un moment în ms (de ex. acum − 24 h); ziua 'AAAA-LL-ZZ'. "
          "Toate sunt doar citire și se compilează la fiecare bară (C11).", ""]
    for nume, scop, sql, par in INTEROGARI:
        L += [f"### {nume}", "", scop + f" (parametri de exemplu: {list(par)})", "", "```sql", sql, "```", ""]
    return "\n".join(L).rstrip() + "\n"

# ---------------- sesiunea principală: mandatele 09–11 (generația, învățarea, ciclul de decizie) ----------------
TABELE.update({
    "cicluri": _t(
        "PRINCIPAL", "ciclu.Ciclu (din engine.trade)", "upsert", "ciclu_id",
        "Un rând pe ciclu de decizie (mandatul 11 §1): bara, momentul, calea, câte piețe, ieșirea anticipată, rezumatul cauzelor.",
        [('ciclu_id', 'text', 'ciclu id'), ('ts_bara', 'ms', 'ts bara'), ('scris_la', 'ms', 'scris la'), ('cale', 'text', 'cale'), ('analizate', 'nr', 'analizate'), ('listate', 'nr', 'listate'), ('eligibile', 'nr', 'eligibile'), ('iesire_anticipata', 'text', 'iesire anticipata'), ('rezumat', 'text', 'rezumat')]),
    "ciclu_cauze": _t(
        "PRINCIPAL", "ciclu.Ciclu (din engine.trade)", "upsert", "ciclu_id, symbol",
        "Prima cauză terminală a fiecărui simbol în fiecare ciclu de decizie, cu celelalte filtre și valorile de la decizie.",
        [('ciclu_id', 'text', 'ciclu id'), ('symbol', 'text', 'symbol'), ('ts_bara', 'ms', 'ts bara'), ('cauza', 'text', 'cauza'), ('alte', 'text', 'alte'), ('valori', 'text', 'valori')]),
    "gen_candidati": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "cand_id",
        "Candidații primei generații de specialiști (mandatul 09): ID, părinte, ipoteză, versiuni, semnătură stabilă, stare.",
        [('cand_id', 'text', 'cand id'), ('familie', 'text', 'familie'), ('parinte', 'text', 'parinte'), ('generatie', 'nr', 'generatie'), ('ipoteza', 'text', 'ipoteza'), ('versiune_date', 'text', 'versiune date'), ('versiune_model', 'text', 'versiune model'), ('semnatura', 'text', 'semnatura'), ('resurse', 'text', 'resurse'), ('stare', 'text', 'stare'), ('cohorta', 'text', 'cohorta'), ('criteriu_respingere', 'text', 'criteriu respingere'), ('seed', 'nr', 'seed'), ('creat_la', 'ms', 'creat la'), ('stare_la', 'ms', 'stare la'), ('motiv', 'text', 'motiv')]),
    "gen_locuri": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "loc",
        "Locurile acordate de planificatorul unic al generației.",
        [('loc', 'nr', 'loc'), ('cand_id', 'text', 'cand id'), ('acordat_la', 'ms', 'acordat la')]),
    "gen_emisii": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "cand_id, cheie, symbol, h",
        "Emisiile specialiștilor, scrise înainte de rezultat (o cheie = o instanță).",
        [('cand_id', 'text', 'cand id'), ('cheie', 'text', 'cheie'), ('symbol', 'text', 'symbol'), ('h', 'nr', 'h'), ('ts_bara', 'ms', 'ts bara'), ('t_receptie', 'ms', 't receptie'), ('emis_la', 'ms', 'emis la'), ('provenienta', 'text', 'provenienta'), ('p', 'nr', 'p'), ('ref_r2', 'nr', 'ref r2'), ('ref_flux', 'nr', 'ref flux'), ('sens', 'nr', 'sens'), ('actiune', 'text', 'actiune'), ('cunoscut', 'text', 'cunoscut'), ('model_ts', 'ms', 'model ts')]),
    "gen_rezultate": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "cand_id, cheie, symbol, h",
        "Rezultatele mature ale emisiilor specialiștilor.",
        [('cand_id', 'text', 'cand id'), ('cheie', 'text', 'cheie'), ('symbol', 'text', 'symbol'), ('h', 'nr', 'h'), ('matur_la', 'ms', 'matur la'), ('y', 'nr', 'y'), ('clasa', 'nr', 'clasa'), ('r_pb', 'nr', 'r pb'), ('net_pb', 'nr', 'net pb'), ('net_intarziat_pb', 'nr', 'net intarziat pb'), ('scris_la', 'ms', 'scris la')]),
    "gen_modele": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "cand_id, h, antrenat_ts",
        "Coeficienții specialiștilor, pe zi de antrenare (numai trecutul).",
        [('cand_id', 'text', 'cand id'), ('h', 'nr', 'h'), ('antrenat_ts', 'ms', 'antrenat ts'), ('n', 'nr', 'n'), ('coef', 'text', 'coef'), ('scris_la', 'ms', 'scris la')]),
    "gen_puls": _t(
        "PRINCIPAL", "company.generatia.pas", "upsert", "cheie",
        "Starea generației (puls, evaluare, duplicare, direcție inversă).",
        [('cheie', 'text', 'cheie'), ('valoare', 'text', 'valoare'), ('scris_la', 'ms', 'scris la')]),
    "pol_versiuni": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "pol_id",
        "Versiunile politicii (campion / candidat / retras): parametri, date de antrenare, amprentă, cod, motiv (mandatul 10).",
        [('pol_id', 'text', 'pol id'), ('rol', 'text', 'rol'), ('parinte', 'text', 'parinte'), ('creat_la', 'ms', 'creat la'), ('antrenat_pana', 'ms', 'antrenat pana'), ('n_date', 'nr', 'n date'), ('date_amprenta', 'text', 'date amprenta'), ('cod', 'text', 'cod'), ('amprenta', 'text', 'amprenta'), ('params', 'text', 'params'), ('motiv', 'text', 'motiv'), ('promovat_la', 'ms', 'promovat la'), ('retras_la', 'ms', 'retras la'), ('motiv_retragere', 'text', 'motiv retragere')]),
    "pol_decizii": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "pol_id, cheie, symbol, h",
        "Deciziile politicilor (CIO: o țintă; CRO: veto) pe fiecare oportunitate, înainte de rezultat.",
        [('pol_id', 'text', 'pol id'), ('cheie', 'text', 'cheie'), ('symbol', 'text', 'symbol'), ('h', 'nr', 'h'), ('ts_bara', 'ms', 'ts bara'), ('emis_la', 'ms', 'emis la'), ('provenienta', 'text', 'provenienta'), ('p_miscare', 'nr', 'p miscare'), ('p_sus', 'nr', 'p sus'), ('prag_pb', 'nr', 'prag pb'), ('cost_pb', 'nr', 'cost pb'), ('avantaj_pb', 'nr', 'avantaj pb'), ('tinta', 'text', 'tinta'), ('marime', 'nr', 'marime'), ('veto', 'text', 'veto'), ('stiut', 'text', 'stiut'), ('ts_intrare', 'ms', 'ts intrare'), ('estimare', 'nr', 'estimare')]),
    "pol_rezultate": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "pol_id, cheie, symbol, h",
        "Rezultatele mature ale deciziilor politicilor (net după cost și funding, estimare marcată).",
        [('pol_id', 'text', 'pol id'), ('cheie', 'text', 'cheie'), ('symbol', 'text', 'symbol'), ('h', 'nr', 'h'), ('matur_la', 'ms', 'matur la'), ('y_miscare', 'nr', 'y miscare'), ('y_sus', 'nr', 'y sus'), ('net_pb', 'nr', 'net pb'), ('net_usd', 'nr', 'net usd'), ('cost_usd', 'nr', 'cost usd'), ('funding_pb', 'nr', 'funding pb'), ('estimare', 'nr', 'estimare'), ('scris_la', 'ms', 'scris la')]),
    "pol_lectii": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "lectie_id",
        "Lecțiile formulate din valori mature (populație, zile, calibrare înainte/după, exemple contrare).",
        [('lectie_id', 'text', 'lectie id'), ('creat_la', 'ms', 'creat la'), ('conditie', 'text', 'conditie'), ('populatie', 'nr', 'populatie'), ('zile', 'nr', 'zile'), ('surse_comune', 'text', 'surse comune'), ('p_medie', 'nr', 'p medie'), ('observat', 'nr', 'observat'), ('brier_inainte', 'nr', 'brier inainte'), ('brier_dupa', 'nr', 'brier dupa'), ('ajustare', 'nr', 'ajustare'), ('exemple_contrare', 'text', 'exemple contrare'), ('text', 'text', 'text'), ('pol_id', 'text', 'pol id')]),
    "pol_incidente": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "inc_id",
        "Incidentele de mentenanță (deschise / închise), cu marcajul „numai sesiunea de dezvoltare”.",
        [('inc_id', 'text', 'inc id'), ('deschis_la', 'ms', 'deschis la'), ('tip', 'text', 'tip'), ('descriere', 'text', 'descriere'), ('piata', 'text', 'piata'), ('numai_dezvoltare', 'nr', 'numai dezvoltare'), ('stare', 'text', 'stare'), ('inchis_la', 'ms', 'inchis la'), ('rezolvare', 'text', 'rezolvare'), ('ultima_vedere', 'ms', 'ultima vedere')]),
    "pol_puls": _t(
        "PRINCIPAL", "company.invatare.pas", "upsert", "cheie",
        "Starea învățării (puls, evaluarea pereche, raportul zilnic, reperul observației).",
        [('cheie', 'text', 'cheie'), ('valoare', 'text', 'valoare'), ('scris_la', 'ms', 'scris la')]),
    "cont_pereche": _t(
        "CONT", "contabilitate_pereche.pas (din coordinator.pas, o dată pe oră)", "adaugă (INSERT OR IGNORE)", "ts",
        "Conturile pereche ale politicilor (mandatul 10 §3, 08 §4, 05 §3): deciziile pol_decizii trecute prin regulile contului "
        "firmei (positions.py) într-o bază în memorie — campion, campion duplicat, fără informație, candidat; tranzacții economice, "
        "P&L pe zi, scăderea marcată la piață, costuri, funding reconciliat / nereconciliat, abțineri; din pereche-2 (r27): cascada "
        "U3 brut → după cost → după întârziere (T + o bară) cu / fără informație, contul unic al abținerilor, zilele lipsă; din pereche-3 "
        "(r28): cascada și contul abținerilor fără stopul contului, stopul pe fiecare cont (atins / ar fi atins, creșteri blocate, efectul "
        "în USD), costul întârzierii pe tranzacții distincte (pb); din pereche-4 (r29): „la T” = intrarea ideală la închiderea barei "
        "declanșatorului, „la T + o bară” = max(prima cotație executabilă, T + o bară) pe orice proveniență (în prospectiv intrarea "
        "reală e deja T + o bară), întârzierea emiterii / intrării (`executie`), blocul reluării recalculat la cel mult 6 ore "
        "(`reluat`, `calculat_la_cotatia`, `durata_ms` pe bloc). SIMULARE, numai raport.",
        [('ts', 'ms', 'ultima oră de cotații (spread_istoric) acoperită'), ('creat_la', 'ms', 'momentul scrierii'),
         ('versiune', 'text', 'pereche-1 / pereche-2 / pereche-3 / pereche-4'), ('campion', 'text', 'pol_id campion'), ('candidat', 'text', 'pol_id candidat'),
         ('durata_ms', 'nr', 'durata calculului'), ('raport', 'text', 'raportul JSON (provenienta → conturi, control_multiplicare, informatie, cascada, abtineri, punte, pereche, zile)')]),
})

# ---------------- [AI] M4 (mandatul 08 §2): registrul organizației — stările candidaților generației ----------------
TABELE.update({
    "organizatie_stari": _t(
        "AI", "company.organizatie.pas (din coordinator.pas, o dată pe oră)", "upsert", "cand_id",
        "Starea curentă a fiecărui candidat al generației (propus / in_coada / activ_umbra / in_evaluare / calificat_simulare / "
        "suspendat / arhivat), calculată numai din gen_* și uf_evenimente; examenul pe zile prospective (h = 3), bootstrap + Holm.",
        [('cand_id', 'text', 'candidatul (gen_candidati)'), ('stare', 'text', 'starea din 08 §2'), ('de_la', 'ms', 'momentul intrării în stare'),
         ('motiv', 'text', 'motivul'), ('dovada', 'text', 'JSON: zile, condiții, intervale, Holm'), ('versiune', 'text', 'orgst-1'),
         ('verificat_la', 'ms', 'ultima reverificare')]),
    "organizatie_istoric": _t(
        "AI", "company.organizatie.pas", "adaugă (INSERT OR IGNORE)", "cand_id, la",
        "Istoricul append-only al schimbărilor de stare ale candidaților (o stare neschimbată nu se rescrie: fără dubluri la repornire).",
        [('cand_id', 'text', 'candidatul'), ('la', 'ms', 'momentul schimbării'), ('stare', 'text', 'starea nouă'), ('din_stare', 'text', 'starea veche'),
         ('motiv', 'text', 'motivul'), ('dovada', 'text', 'JSON'), ('versiune', 'text', 'orgst-1')]),
    "organizatie_puls": _t(
        "AI", "company.organizatie.pas", "upsert", "cheie",
        "Fotografia ultimului pas al registrului organizației (câți candidați pe fiecare stare, schimbări, durata).",
        [('cheie', 'text', 'cheie'), ('valoare', 'text', 'JSON'), ('scris_la', 'ms', 'scris la')]),
})

# ---------------- [AI] S4 (mandatul 06 §2): profilul rețelei care crește singură și backendurile calculelor dominante ----------------
TABELE.update({
    "neuronal_profil": _t(
        "AI", "neuronal.pas (prin neuronal_backend.scrie_profil), la fiecare pas al rețelei orare / la minut", "upsert",
        "retea, ts",
        "Profilul pasului rețelei pe etape (citire, trăsături, filtru, pregătire, alegere, antrenare, IC, scriere): timpul de "
        "ceas și timpul de procesor al firului (diferența = așteptare: GIL, procesor ocupat, disc), etapa dominantă.",
        [('retea', 'text', 'ora / minut'), ('ts', 'ms', 'bara pasului'), ('scris_la', 'ms', 'scris la'),
         ('secunde', 'nr', 'durata pasului'), ('etape', 'text', 'JSON: pe etapă ms, cpu_ms, n, asteptare_pct, pondere_pct'),
         ('backend', 'text', 'backendul antrenării folosit'), ('ic_backend', 'text', 'vectorizat / pandas'),
         ('randuri', 'nr', 'rânduri de antrenare'), ('neuroni', 'nr', 'neuroni'), ('fire', 'nr', 'fire Python active'),
         ('versiune', 'text', 'nn-s4-1')]),
    "neuronal_backend": _t(
        "AI", "neuronal_backend.alege / scrie_probe (la 24 h pe sarcină)", "adaugă (cheie sarcină × backend × ts)",
        "sarcina, backend, ts",
        "Proba backendurilor antrenării pe aceleași loturi din aceeași copie a rețelei: ms pe lot, exemple/s, abaterea față "
        "de referința numpy și toleranța declarată; activ = cel mai rapid care trece toleranța.",
        [('sarcina', 'text', 'ora / minut'), ('backend', 'text', 'numpy / numpy_bucati / einsum / torch_cpu / torch_cuda'),
         ('ts', 'ms', 'bara probei'), ('disponibil', '0/1', 'rulează în procesul aplicației'), ('motiv', 'text', 'de ce nu'),
         ('ms_lot', 'nr', 'ms pe lot de 2.048'), ('ex_s', 'nr', 'exemple pe secundă'), ('abatere', 'nr', 'față de referință'),
         ('toleranta', 'nr', 'declarată'), ('trecut', '0/1', 'abaterea ≤ toleranța'), ('activ', '0/1', 'ales'),
         ('randuri', 'nr', 'rânduri ale sarcinii'), ('neuroni', 'nr', 'neuroni'), ('versiune', 'text', 'nn-s4-1')]),
})

# ---------------- agentul de execuție (11.12.2026, patch-ul 14): imediat / limită / numerar pe aceeași cantitate ----------------
TABELE.update({
    "exec_decizii": _t(
        "AI", "agent_executie.inregistreaza (din Engine._agent_executie, la fiecare intrare și la CASH-ul din marjă)",
        "adaugă; actualizează starea", "id",
        "Decizia motorului predată agentului de execuție: piața, direcția, cantitatea autorizată de risc, cotația la decizie, "
        "E_net, spread, marja, de ce acum, grupa de învățare, alegerea agentului și explicația ei.",
        [('id', 'text', 'simbol:ts'), ('ts', 'ms', 'momentul deciziei'), ('symbol', 'simbol', 'piața'),
         ('sens', 'nr', '+1 long / −1 short'), ('cantitate', 'nr', 'unități autorizate de RiskGate'),
         ('pret_ref', 'USD', 'mijlocul la decizie'), ('bid0', 'USD', 'bid la decizie'), ('ask0', 'USD', 'ask la decizie'),
         ('e_net_pb', 'pb', 'E_net al motorului'), ('spread_pb', 'pb', 'spreadul la decizie'),
         ('marja_pb', 'pb', 'E_net minus încă un spread (invatare_marja_spread)'), ('motor', 'text', 'executat / cash'),
         ('sursa', 'text', 'normal / invatare'), ('trade_id', 'nr', 'trades.id (NULL la cash)'),
         ('de_ce_acum', 'text', 'motivul motorului'), ('vol24', 'USD', 'volum 24 h'), ('atr_pct', 'nr', 'volatilitate'),
         ('varsta_min', 'nr', 'minute de la semnal'), ('grupa', 'text', 'lichiditate|spread|volatilitate|vârstă'),
         ('alegere', 'text', 'imediat / limita / numerar'), ('de_ce_tip', 'text', 'explicația alegerii'),
         ('estimari', 'text', 'JSON: estimările pe alternativă'), ('termen_ms', 'ms', 'expirarea ordinului pasiv'),
         ('final_ms', 'ms', 'ora finală comună'), ('stare', 'text', 'deschisa / maturata'), ('versiune', 'text', 'agent-executie-1')]),
    "exec_cotatii": _t(
        "AI", "agent_executie.scrie_cotatii (la tick, numai simbolurile urmărite)", "adaugă", "symbol, ts",
        "Cotațiile de după decizie, cu cantitățile afișate și extremele dintre două instantanee ale fluxului.",
        [('symbol', 'simbol', 'piața'), ('ts', 'ms', 'momentul cotației'), ('bid', 'USD', 'bid'), ('ask', 'USD', 'ask'),
         ('bid_size', 'nr', 'cantitate la bid'), ('ask_size', 'nr', 'cantitate la ask'), ('bid_max', 'USD', 'cel mai mare bid de la instantaneul anterior'),
         ('bid_max_size', 'nr', 'cantitatea atunci'), ('ask_min', 'USD', 'cel mai mic ask de la instantaneul anterior'),
         ('ask_min_size', 'nr', 'cantitatea atunci'), ('sursa', 'text', 'flux / instantaneu')]),
    "exec_pasiv": _t(
        "AI", "agent_executie.pas", "upsert / actualizează", "decizie_id",
        "Ordinul pasiv simulat: prețul limită, termenul, execuțiile parțiale dovedite, cantitatea rămasă, starea și motivul.",
        [('decizie_id', 'text', 'exec_decizii.id'), ('pret_limita', 'USD', 'bid (cumpărare) / ask (vânzare) la decizie'),
         ('plasat_ts', 'ms', 'plasare'), ('termen_ts', 'ms', 'expirare'), ('cantitate', 'nr', 'cerută'),
         ('executat', 'nr', 'executată dovedit'), ('ramas', 'nr', 'rămasă'), ('executii', 'text', 'JSON: ts, cantitate, preț'),
         ('in_incrucisare', '0/1', 'episod de încrucișare în curs'), ('ultim_ts', 'ms', 'ultima cotație procesată'),
         ('stare', 'text', 'activ / executat / partial_expirat / expirat / neevaluabil'), ('motiv', 'text', 'de ce neevaluabil')]),
    "exec_rezultate": _t(
        "AI", "agent_executie (maturizarea la ora finală)", "upsert", "decizie_id, alternativa",
        "Rezultatul fiecărei alternative pe cantitatea cerută, la aceeași oră finală; partea neexecutată = 0 USD.",
        [('decizie_id', 'text', 'exec_decizii.id'), ('alternativa', 'text', 'imediat / limita / numerar'),
         ('evaluabil', '0/1', '0 = flux insuficient'), ('cantitate_ceruta', 'nr', 'cerută'), ('cantitate_exec', 'nr', 'executată'),
         ('pret_mediu', 'USD', 'prețul mediu de intrare'), ('pret_iesire', 'USD', 'ieșirea la piață la ora finală'),
         ('cost_estimat_usd', 'USD', 'înainte de ordin'), ('cost_efectiv_usd', 'USD', 'comisioane + spread plătit (− câștigat)'),
         ('rezultat_usd', 'USD', 'net'), ('rezultat_pb', 'pb', 'din noționalul cerut'),
         ('miscare_dupa', 'text', 'JSON: mișcarea după executare la 5/30/60 min'), ('motiv', 'text', 'explicație')]),
})

# ---------------- [AI] U5 partea 2 (mandatul 05): familia acțiunilor tokenizate în „Cine urmează?” (urmeaza-act-1) ----------------
_UFA_SCRIE = "company.urmeaza_actiuni.pas (din coordinator.pas; numai cu calendarul de sesiune verificat)"
TABELE.update({
    "ufa_evenimente": _t(
        "AI", _UFA_SCRIE, "adaugă (INSERT OR IGNORE)", "event_id",
        "Declanșatoarele familiei acțiunilor (bursa SUA): șocul rezidual față de factorul familiei, numai pe bare „regular”, "
        "emis înaintea rezultatului; aceleași coloane ca uf_evenimente plus familia, starea barei și orizonturile întregi în sesiune.",
        [('event_id', 'text', 'ts:sursă:sens'), ('ts', 'ms', 'bara șocului'), ('t_emitere', 'ms', 'T = ts + 1 h'), ('sursa', 'simbol', 'piața-sursă'),
         ('sens', '±1', 'sensul șocului'), ('z', 'nr', 'z rezidual'), ('r_pb', 'pb', 'randamentul barei'), ('factor_pb', 'pb', 'beta × factorul familiei'),
         ('rezidual_pb', 'pb', 'mișcarea proprie'), ('emis_la', 'ms', 'momentul scrierii'), ('provenienta', 'text', 'replay / shadow_prospectiv'),
         ('versiune_relatii', 'text', 'act-<ts>'), ('n_universe', 'nr', 'membrii familiei'), ('n_tinte', 'nr', 'ținte evaluate'),
         ('n_deja', 'nr', 'ținte care se mișcaseră deja'), ('n_fara_date', 'nr', 'fără date la T'), ('afisate', 'json', 'țintele afișate'),
         ('abtinere', '0/1', 'nimeni cu probabilitate suficientă'), ('motiv', 'text', 'motivul abținerii'), ('stiri', 'json', 'poveștile recepționate înainte de T'),
         ('explicatie', 'text', 'asociere, nu cauză'), ('familie', 'text', 'actiuni_sua'), ('stare_bara', 'text', 'regular'),
         ('orizonturi', 'json', 'orizonturile întregi în sesiune'), ('versiune_reguli', 'text', 'urmeaza-act-1')]),
    "ufa_prognoze": _t(
        "AI", _UFA_SCRIE, "adaugă (INSERT OR IGNORE)", "event_id, tinta, h",
        "Prognoza claselor țintei (sus / jos / fără mișcare) la 1 și 3 bare regulare; nu se rescrie.",
        [('event_id', 'text', 'ufa_evenimente'), ('tinta', 'simbol', 'ținta'), ('h', 'bare', 'orizontul'), ('p_sus', 'fracție', 'probabilitatea „sus”'),
         ('p_jos', 'fracție', 'probabilitatea „jos”'), ('p_fara', 'fracție', 'fără mișcare'), ('prag_pb', 'pb', 'pragul θ'), ('ref', 'preț', 'închiderea la T'),
         ('cu_relatie', '0/1', 'din relație (altfel frecvența obișnuită)')]),
    "ufa_rezultate": _t(
        "AI", _UFA_SCRIE, "adaugă (INSERT OR IGNORE)", "event_id, tinta, h",
        "Rezultatul maturizat al prognozei (adăugat separat).",
        [('event_id', 'text', 'ufa_evenimente'), ('tinta', 'simbol', 'ținta'), ('h', 'bare', 'orizontul'), ('clasa', 'nr', '0 fără / 1 sus / 2 jos / 3 ambiguă / 9 indisponibil'),
         ('prima_ora', 'nr', 'bara primei atingeri'), ('r_pb', 'pb', 'randamentul la orizont'), ('scris_la', 'ms', 'momentul scrierii')]),
    "ufa_relatii": _t(
        "AI", _UFA_SCRIE + " — urmeaza._antreneaza, la 24 de bare", "adaugă (INSERT OR IGNORE)", "versiune, sursa, sens, tinta, h",
        "Relațiile familiei (aceleași reguli de activare ca urmeaza-1), pe versiune.",
        [('versiune', 'text', 'act-<ts>'), ('sursa', 'simbol', 'sursa'), ('sens', '±1', 'sensul șocului'), ('tinta', 'simbol', 'ținta'), ('h', 'bare', 'orizontul'),
         ('n', 'nr', 'episoade'), ('zile', 'nr', 'zile distincte'), ('p_sus', 'fracție', 'contractat'), ('p_jos', 'fracție', 'contractat'),
         ('b_sus', 'fracție', 'frecvența obișnuită'), ('b_jos', 'fracție', 'frecvența obișnuită'), ('abatere', 'fracție', 'p − b în direcția relației'),
         ('z', 'nr', 'z față de frecvența obișnuită'), ('directie', 'nr', '1 sus / 2 jos'), ('stare', 'text', 'activa / respinsa')]),
    "ufa_baze": _t(
        "AI", _UFA_SCRIE, "adaugă (INSERT OR IGNORE)", "versiune, tinta, h",
        "Frecvențele obișnuite ale țintei pe barele eligibile (reperul R1 al familiei).",
        [('versiune', 'text', 'act-<ts>'), ('tinta', 'simbol', 'ținta'), ('h', 'bare', 'orizontul'), ('b_sus', 'fracție', '„sus”'), ('b_jos', 'fracție', '„jos”'),
         ('n', 'nr', 'bare cu rezultat')]),
    "ufa_versiuni": _t(
        "AI", _UFA_SCRIE, "adaugă (INSERT OR IGNORE)", "versiune",
        "Versiunile relațiilor familiei: fereastra, candidate / active / respinse, schimbările față de versiunea anterioară.",
        [('versiune', 'text', 'act-<ts>'), ('antrenat_pana', 'ms', 'bara antrenării'), ('de_la', 'ms', 'începutul ferestrei'), ('piete', 'nr', 'membrii familiei'),
         ('candidati', 'nr', 'relații evaluate'), ('active', 'nr', 'active'), ('respinse', 'nr', 'respinse'), ('expira_la', 'ms', 'reantrenarea următoare'),
         ('creat_la', 'ms', 'momentul scrierii'), ('schimbari', 'json', 'apărute / dispărute / păstrate')]),
    "ufa_puls": _t(
        "AI", _UFA_SCRIE, "upsert", "cheie",
        "Fotografiile familiei: puls, stare_pas, ultima_bara, preinregistrare (scrisă o dată), diagnostic (urmeaza-1 pe familie față de urmeaza-act-1, la 24 h).",
        [('cheie', 'text', 'cheie'), ('valoare', 'json', 'JSON'), ('scris_la', 'ms', 'scris la')]),
})

# ---------------- [AI] vocile redundante grupate (protocol C.4 „Cum se evită numărarea dublă”; mandatul 13 §3) ----------------
TABELE.update({
    "voci_grupare": _t(
        "AI", "voci_grupare.pas (din coordinator.pas, cel mult o dată la 6 h)", "adaugă (INSERT OR IGNORE)", "calculat_la",
        "Corelațiile Spearman ale vocilor (predicții, erori, placebo), ablația la frecvență egală cu permutare pe zile, "
        "grupurile (|ρ| > 0,80) și walk-forward-ul ansamblului grupat față de cel actual (purjare 24 h). Influență pe ordine zero.",
        [('calculat_la', 'ms', 'momentul calculului'), ('versiune', 'text', 'voci-grup-1'), ('rezultat', 'json', 'date, acum, walk_forward, verdict')]),
})

# ---------------- [AI] M4 (lista veche): direcția pieței separat de selecție (protocol B04 / B11; rularea 48) ----------------
TABELE.update({
    "factor_comun": _t(
        "AI", "factor_comun.pas (din coordinator.pas, cel mult o dată la 6 h)", "adaugă (INSERT OR IGNORE)", "calculat_la",
        "Ansamblul și fiecare voce descompuse în nivelul comun al barei (direcția) și abaterea între piețe (selecția): partea "
        "comună, IC de selecție, IC de direcție, netul la frecvență egală (actual / selecție / neutru), modelul de direcție "
        "walk-forward (purjare 24 h) și verdictele preînregistrate. Influență pe ordine zero.",
        [('calculat_la', 'ms', 'momentul calculului'), ('versiune', 'text', 'fc-1'), ('rezultat', 'json', 'date, eticheta, ansamblu, voci, examen_selectie, directie, concluzie')]),
})

# ---------------- [CONT] mandatul 10 §4: repornirea din checkpoint pe registrele contului firmei (rularea 32) ----------------
TABELE.update({
    "cont_repornire": _t(
        "CONT", "contabilitate_repornire.pas (din coordinator.pas, cel mult o dată la 6 ore de decizii)", "adaugă (INSERT OR IGNORE)", "ts",
        "Controlul registrelor reale pm_* (ordine față de ținte, execuții față de ordine, comision / P&L pe execuție, finanțarea o dată "
        "pe oră și instrument, reconcilierea, barele sărite și orele fără coordonator legate de repornirile supraveghetorului, orele "
        "deținute fără finanțare) + proba controlată pe o copie temporară: ultimele 24 de bare rulate fără întrerupere și cu opriri "
        "forțate în mijlocul tranzacției, livrări duble și ore cu workerul oprit, pe conexiunea obișnuită și în autocommit; "
        "ordine / execuții / finanțări dublate, decizii pierdute, capitalul la cent. SIMULARE, numai raport.",
        [('ts', 'ms', 'ultima decizie a contului firmei (pm_decizii) acoperită'), ('creat_la', 'ms', 'momentul scrierii'),
         ('versiune', 'text', 'repornire-1'), ('verdict', 'text', 'trece / abateri_in_registre / proba_pica / proba_neefectuata / fara_registre'),
         ('durata_ms', 'nr', 'durata controlului și a probei'), ('raport', 'json', 'control (conturi, reporniri_supraveghetor), proba (referinta, variante), text')]),
    "cont_cotatie": _t(
        "CONT", "contabilitate_cotatie.pas (din contabilitate_pereche.pas, la fiecare cotație orară nouă)", "adaugă (INSERT OR IGNORE)", "ts",
        "Mandatul 10 §2: deciziile L/S ale politicilor (pol_decizii × pol_rezultate) evaluate la prima cotație executabilă de după "
        "emitere, la minut (candles_1m: prima lumânare care începe la sau după emitere, ≤ 5 minute), față de intrarea orară din "
        "pol_rezultate; clasele minut / numai ora / estimare, estimările separate de dovezi; costul rezoluției orare pe tranzacții "
        "distincte cu intervalul pe zile; diferența pe zi candidat − campion ca acum, numai pe dovezi și la prima cotație; eticheta "
        "orei la finanțare. SIMULARE, numai raport.",
        [('ts', 'ms', 'ultima cotație orară (spread_istoric) la scriere'), ('creat_la', 'ms', 'momentul scrierii'),
         ('versiune', 'text', 'cotatie-1'), ('durata_ms', 'nr', 'durata raportului'),
         ('raport', 'json', 'provenienta (politici, control_pol_rezultate, distincte, diferenta_pe_zi, finantare_eticheta), text')]),
})

# ---------------- mandatul 15 (12.12.2026): coordonatorul portofoliului și reanaliza autonomă ----------------
_C = lambda *x: list(x)  # noqa: E731
TABELE.update({
    "lab_scenarii_kronos": _t("LAB", "experiment_scenarii.scrie_decizii (fotografia deciziei)", "adaugă (INSERT OR IGNORE)", "ts, symbol",
                              "Vocea Kronos în fotografia fiecărei decizii, alături de lab_scenarii_decizie (aceeași cheie).",
                              _C(('ts', 'ms', 'bara'), ('symbol', 'simbol', 'piața'), ('kronos', '-1..1', 'semnalul Kronos (NULL = lipsă, nu neutru)'),
                                 ('kronos_stare', 'text', 'emis / lipsa'))),
    "m15_intentii": _t("AI", "portofoliu_m15.Coordonator._executa", "adaugă; actualizează starea", "cheie",
                       "Intenția de intrare, scrisă înainte de execuție, cu cheie unică de idempotență (simbol : bară : latură).",
                       _C(('cheie', 'text', 'simbol:bara_ts:sens'), ('ts', 'ms', 'scrierea'), ('simbol', 'simbol', 'piața'),
                          ('bara_ts', 'ms', 'bara predicției'), ('sens', 'nr', '+1 / −1'), ('cantitate', 'nr', 'unități'),
                          ('risc_usd', 'USD', 'risc planificat (rezervat până la confirmare)'), ('notional', 'USD', 'noțional'),
                          ('tip', 'text', 'avantaj / explorare / învățare impusă'), ('stare', 'text', 'rezervat / executat / esuat'),
                          ('trade_id', 'nr', 'trades.id'), ('motiv', 'text', 'evenimentul'), ('versiune', 'text', 'm15-portofoliu-1'))),
    "m15_stare": _t("AI", "portofoliu_m15.Coordonator.ruleaza", "adaugă", "ts",
                    "Starea portofoliului la fiecare rulare: deschise / țintă, deficit, fezabile, refuzuri pe regulă, buget, următorul eveniment.",
                    _C(('ts', 'ms', 'rularea'), ('motiv', 'text', 'bara / iesire'), ('deschise', 'nr', 'poziții principale'),
                       ('tinta', 'nr', '100'), ('deficit', 'nr', 'țintă − deschise'), ('fezabile', 'nr', 'oportunități admisibile'),
                       ('deschise_acum', 'nr', 'în această rulare'), ('refuzuri', 'text', 'JSON: refuzuri pe regulă'),
                       ('buget', 'text', 'JSON: bugetele de risc'), ('urmatorul_eveniment', 'text', 'reevaluarea'))),
    "m15_excluse": _t("AI", "portofoliu_m15.Coordonator.exclude_dupa_stop", "adaugă", "simbol, bara_ts",
                      "Predicțiile care au atins stopul: nu reintră pe aceeași predicție.",
                      _C(('simbol', 'simbol', 'piața'), ('bara_ts', 'ms', 'bara predicției'), ('motiv', 'text', 'motiv'), ('ts', 'ms', 'scrierea'))),
    "rean_cazuri": _t("AI", "company/reanaliza.pas (pasul periodic)", "adaugă revizii; dezactivează revizia veche", "trade_id, revizie",
                      "Reanaliza fiecărei tranzacții închise: netul complet, clasa, traseul netului realizabil, alternativele, cauzele, verdictul.",
                      _C(('trade_id', 'nr', 'trades.id'), ('revizie', 'text', 'amprenta registrului'), ('versiune', 'text', 'reanaliza-1'),
                         ('activ', '0/1', 'revizia folosită la antrenare'), ('ts_intrare', 'ms', 'intrarea'), ('ts_iesire', 'ms', 'ieșirea'),
                         ('simbol', 'simbol', 'piața'), ('sens', 'nr', '+1 / −1'), ('net_usd', 'USD', 'net complet'), ('brut', 'USD', 'brut'),
                         ('comision_intrare', 'USD', 'comision'), ('comision_iesire', 'USD', 'comision'), ('finantare', 'USD', 'finanțare'),
                         ('stare_contabila', 'text', 'complet / in_reconciliere'), ('clasa', 'text', 'pierdere / zero / castig / ...'),
                         ('prioritate', 'nr', '0 = întâi'), ('risc_usd', 'USD', 'R inițial'), ('traseu', 'text', 'JSON'),
                         ('alternative', 'text', 'JSON'), ('cauze', 'text', 'JSON'), ('verdict', 'text', 'cauza sau nedeterminată'),
                         ('stare', 'text', 'analizat / incomplet'), ('creat', 'ms', 'creat'), ('actualizat', 'ms', 'actualizat'))),
    "rean_remedii": _t("AI", "company/reanaliza.remedii", "adaugă versiuni; actualizează starea", "id",
                       "Politicile alternative generate din tipare repetate: umbră → activ → retras, cu dovezile fiecărei treceri.",
                       _C(('id', 'text', 'regula:varianta[:vN]'), ('tipar', 'text', 'tiparul'), ('regula', 'text', 'regula'),
                          ('parametri', 'text', 'JSON'), ('stare', 'text', 'umbra / activ / retras'), ('creat', 'ms', 'creat'),
                          ('activat', 'ms', 'activat'), ('retras', 'ms', 'retras'), ('dovada_umbra', 'text', 'JSON'),
                          ('dovada_activ', 'text', 'JSON'), ('motiv', 'text', 'motiv'))),
    "rean_parametri": _t("AI", "company/reanaliza.remedii", "upsert / șterge la retragere", "nume",
                         "Parametrii aprobați în simulator citiți de motor (codul și limitele rămân protejate).",
                         _C(('nume', 'text', 'parametrul'), ('valoare', 'text', 'JSON'), ('remediu_id', 'text', 'rean_remedii.id'), ('scris', 'ms', 'scris'))),
    "rean_lectii_folosite": _t("AI", "Engine._protectie_castig", "adaugă", "trade_id, remediu_id",
                               "Fiecare decizie schimbată de o lecție validată, pentru măsurarea efectului.",
                               _C(('ts', 'ms', 'momentul'), ('trade_id', 'nr', 'trades.id'), ('remediu_id', 'text', 'rean_remedii.id'),
                                  ('schimbare', 'text', 'ce s-a schimbat'), ('net_la_iesire', 'USD', 'netul la ieșire'))),
    "rean_tipare": _t("AI", "company/reanaliza.tipare", "rescrie", "tipar, agent",
                      "Tiparele de eroare agregate pe agent: cazuri, zile independente, efect mediu.",
                      _C(('tipar', 'text', 'tiparul'), ('agent', 'text', 'agentul'), ('cazuri', 'nr', 'cazuri'), ('zile', 'nr', 'zile'),
                         ('efect_mediu_usd', 'USD', 'efect'), ('actualizat', 'ms', 'actualizat'))),
})


# ---------------- mandatul 16 (12.12.2026): reevaluarea continuă a pozițiilor ----------------
TABELE.update({
    "m16_episoade": _t("AI", "Engine._reevalueaza (bară, știre, ieșire)", "adaugă", "id",
                       "Fiecare reevaluare a unei poziții, inclusiv PĂSTREAZĂ: dovada, acțiunea, cantitățile, ΔU pe alternative, motivul.",
                       _C(('id', 'nr', 'episodul'), ('ts', 'ms', 'momentul'), ('trade_id', 'nr', 'trades.id'), ('simbol', 'simbol', 'piața'),
                          ('versiune_pozitie', 'nr', 'versiunea stării'), ('dovada', 'text', 'sursa:bara (identificatorul informației)'),
                          ('actiune', 'text', 'pastreaza / mareste / reduce / inchide'), ('cantitate', 'unități', 'înainte'),
                          ('cantitate_tinta', 'unități', 'ținta'), ('pret', 'preț', 'prețul de acum'), ('delta_u', 'json', 'U și ΔU'),
                          ('motiv', 'text', 'explicația internă'), ('versiune', 'text', 'reevaluare-m16-1'), ('agent', 'text', 'agentul'))),
    "m16_intentii": _t("AI", "Engine.planifica_pozitie", "adaugă; actualizează starea", "cheie",
                       "Comanda internă unică de redimensionare, idempotentă (trade : versiune : motiv).",
                       _C(('cheie', 'text', 'trade_id:versiune:motiv'), ('ts', 'ms', 'momentul'), ('trade_id', 'nr', 'trades.id'),
                          ('cantitate_inainte', 'unități', 'înainte'), ('cantitate_tinta', 'unități', 'ținta'), ('stare', 'text', 'rezultatul'),
                          ('motiv', 'text', 'motivul'))),
    "m16_efecte": _t("AI", "reevaluare_m16.masoara_efecte (pasul periodic)", "adaugă", "episod_id",
                     "Efectul net al fiecărei ajustări față de aceeași poziție lăsată în pace până la aceeași ieșire.",
                     _C(('episod_id', 'nr', 'm16_episoade.id'), ('trade_id', 'nr', 'trades.id'), ('actiune', 'text', 'mareste / reduce'),
                        ('efect_usd', 'USD', '+ = intervenția a câștigat'), ('net_tranzactie', 'USD', 'verdictul separat al tranzacției'),
                        ('scris', 'ms', 'scris'))),
    # ---------- mandatul 17: portofoliile paralele de politică și modelul economic (registre separate de contul principal)
    "m17_cont": _t("LAB", "politici_m17.initializeaza", "actualizează", "politica",
                   "Numerarul virtual al fiecărei politici paralele (10.000 USD la pornire); nu e contul principal.",
                   _C(('politica', 'text', 'm16_inghetat / corectat / selectiv / economic / aleator_risc_egal'), ('capital0', 'USD', 'capitalul inițial'),
                      ('numerar', 'USD', 'numerarul virtual curent'), ('creat', 'ms', 'pornirea politicii'), ('versiune', 'text', 'versiunea codului'))),
    "m17_poz": _t("LAB", "politici_m17.pas / pas_tick", "actualizează", "politica, simbol",
                  "Pozițiile deschise ale politicilor paralele (virtuale).",
                  _C(('politica', 'text', 'politica'), ('simbol', 'simbol', 'piața'), ('sens', '±1', 'latura'), ('cant', 'unități', 'cantitatea'),
                     ('px_intrare', 'preț', 'prețul executabil la intrare'), ('mid_intrare', 'preț', 'mijlocul la intrare'), ('stop', 'preț', 'stopul de siguranță'),
                     ('ts', 'ms', 'intrarea'), ('bara_ts', 'ms', 'bara deciziei'), ('risc', 'USD', 'riscul până la stop, cu costuri'),
                     ('notional', 'USD', 'noționalul la intrare'), ('tip', 'text', 'avantaj / explorare / învățare impusă / aleator'),
                     ('e_net_pb', 'pb', 'netul estimat la decizie'), ('finantare', 'USD', 'finanțarea acumulată, semnul brokerului'),
                     ('fin_ts', 'ms', 'ultima acumulare a finanțării'), ('comision_intrare', 'USD', 'comisionul plătit la intrare'))),
    "m17_inchise": _t("LAB", "politici_m17.inchide", "adaugă", "id",
                      "Tranzacțiile închise ale politicilor paralele: brut la prețuri executabile, comisioane, finanțare, net.",
                      _C(('id', 'nr', 'cheie'), ('politica', 'text', 'politica'), ('simbol', 'simbol', 'piața'), ('sens', '±1', 'latura'),
                         ('cant', 'unități', 'cantitatea'), ('ts0', 'ms', 'intrarea'), ('ts1', 'ms', 'ieșirea'), ('px0', 'preț', 'intrarea executabilă'),
                         ('px1', 'preț', 'ieșirea executabilă'), ('brut', 'USD', 'rezultatul la prețuri executabile'), ('comisioane', 'USD', 'cu semn (negativ)'),
                         ('finantare', 'USD', 'cu semn'), ('net', 'USD', 'brut + comisioane + finanțare'), ('motiv', 'text', 'stop / orizont / reevaluare'),
                         ('tip', 'text', 'tipul intrării'), ('e_net_pb', 'pb', 'netul estimat la decizie'), ('risc', 'USD', 'riscul la intrare'),
                         ('notional', 'USD', 'noționalul la intrare'), ('bara_ts', 'ms', 'bara deciziei'))),
    "m17_capital": _t("LAB", "politici_m17.pas", "actualizează", "politica, ts",
                      "Capitalul fiecărei politici la fiecare bară (numerar + latent la mijloc).",
                      _C(('politica', 'text', 'politica'), ('ts', 'ms', 'bara'), ('capital', 'USD', 'capitalul'), ('deschise', 'nr', 'poziții deschise'),
                         ('intrari', 'nr', 'intrări pe bară'), ('iesiri', 'nr', 'ieșiri pe bară'))),
    "m17_verdict": _t("LAB", "politici_m17.salveaza_verdict", "adaugă", "ts",
                      "Verdictul economic (strict, Holm pe zile) și raportul complet al politicilor.",
                      _C(('ts', 'ms', 'momentul'), ('stare', 'text', 'fără avantaj confirmat / avantaj confirmat: …'), ('raport', 'json', 'raportul'))),
    "m17_model": _t("AI", "model_economic.antreneaza (zilnic, fir separat)", "adaugă", "antrenat_la",
                    "Modelul economic: metricile validării cronologice (mereu) și modelul ales (numai dacă e valid).",
                    _C(('versiune', 'text', 'versiunea'), ('antrenat_la', 'ms', 'momentul antrenării'), ('h', 'ore', 'orizontul'),
                       ('stare', 'text', 'valid / fara_avantaj_confirmat'), ('ales', 'text', 'ridge / lgbm'), ('metrici', 'json', 'validarea'),
                       ('blob', 'text', 'modelul serializat (pickle), numai dacă e valid'))),
})
