"""ASTRA 02 secț. 4 — cheia OpenAI: protejată pe disc, niciodată întoarsă, stările conexiunii. Secret fictiv, detectabil."""
import ast, json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import astra_cheie as K, astra_m41 as A

FICTIV = "sk-test-FICTIV-0123456789-NU-E-O-CHEIE-REALA"
if sys.platform != "win32":                                    # pe alt sistem: o criptare de probă, ca testul să verifice restul drumului
    K.protejeaza = lambda b: b"PROBA" + bytes(x ^ 0x5A for x in b)
    K.desface = lambda b: bytes(x ^ 0x5A for x in b[5:])


def t01_pe_disc_numai_criptat_si_dus_intors():
    d = tempfile.mkdtemp()
    assert K.verifica(d) == "lipsă" and not K.exista(d)
    K.salveaza(d, "  " + FICTIV + "\n")
    brut = open(os.path.join(d, "astra", "cheie.dpapi"), "rb").read()
    assert FICTIV.encode() not in brut and b"FICTIV" not in brut and len(brut) > 10
    assert K.verifica(d) == "ok" and K.citeste(d) == FICTIV
    assert sorted(os.listdir(os.path.join(d, "astra"))) == ["cheie.dpapi"]          # nimic altceva: fără .tmp, fără copie în clar
    assert K.sterge(d) and K.verifica(d) == "lipsă" and not K.sterge(d)


def t02_chei_respinse_fara_ecou():
    d = tempfile.mkdtemp()
    for rau in ("", None, "parola-mea-lunga-de-tot-0000", "sk-scurt", "sk-are spatiu inauntru 0123456789", "sk-" + "x" * 500):
        try: K.salveaza(d, rau); raise AssertionError(repr(rau))
        except ValueError as e: assert rau is None or not rau or rau not in str(e)
    assert not K.exista(d)


def t03_starile_conexiunii():
    d = tempfile.mkdtemp()
    assert A.stare(d)["stare"] == "OPRIT" and A.stare(d)["plafon_usd_pe_zi"] == 0
    K.salveaza(d, FICTIV)
    s = A.stare(d); assert s["stare"] == "CONFIGURAT FĂRĂ APEL" and s["plafon_usd_pe_zi"] == 0 and not s["apeluri_aprobate"]   # cheia singură nu autorizează nimic
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 0}, open(os.path.join(d, "astra", "config.json"), "w"))
    assert A.stare(d)["stare"] == "CONFIGURAT FĂRĂ APEL"                                                                      # aprobare fără plafon = tot oprit
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 1.5}, open(os.path.join(d, "astra", "config.json"), "w"))
    assert A.stare(d)["stare"] == "API ACTIV ÎN SIMULARE" and A.stare(d)["plafon_usd_pe_zi"] == 1.5
    open(os.path.join(d, "astra", "cheie.dpapi"), "wb").write(b"stricat")
    assert A.stare(d)["stare"] == "INDISPONIBIL" and A.stare(d)["plafon_usd_pe_zi"] == 0
    K.sterge(d); json.dump({"test_sintetic": True}, open(os.path.join(d, "astra", "config.json"), "w"))
    assert A.stare(d)["stare"] == "TEST SINTETIC"


def t04_raspunsul_paginii_nu_contine_cheia():
    d = tempfile.mkdtemp(); K.salveaza(d, FICTIV)
    r = json.dumps(A.raspuns(d, True), ensure_ascii=False)
    assert "FICTIV" not in r and "sk-" not in r and '"simulare": true' in r and A.MODEL in r
    assert json.loads(r)["apeluri_azi"] == 0 and json.loads(r)["cost_azi_usd"] == 0.0


def t05_fara_drum_spre_broker_setari_sau_retea():
    for m in (K, A):
        arb = ast.parse(open(m.__file__, encoding="utf-8").read()); imp = set()
        for n in ast.walk(arb):
            if isinstance(n, ast.Import): imp |= {a.name.split(".")[0] for a in n.names}
            if isinstance(n, ast.ImportFrom): imp |= {a.name for a in n.names} if not n.module else {n.module.split(".")[0]}
        permise = {"ctypes", "os", "sys", "pathlib", "json", "time", "astra_cheie"}
        if m is A: permise |= {"astra_adaptor", "astra_baza", "astra_cititor", "astra_evaluator", "astra_executie", "astra_elevi", "astra_lectii", "astra_comparatie", "threading"}   # modulele Astra; rețeaua e numai în adaptor (vezi test_astra_m41)
        assert imp <= permise, imp
    web = open(os.path.join(os.path.dirname(K.__file__), "web.py"), encoding="utf-8").read()
    bloc = web[web.index("async def astra_cheie_pune"):web.index("def astra_cheie_sterge")]
    assert "log" not in bloc.lower() and "print(" not in bloc and "config.save" not in bloc      # cheia nu ajunge în jurnal sau în setări


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
