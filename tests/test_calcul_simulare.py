"""Teste locale pe o copie sintetică. Nicio cerere la aplicație sau la bursă."""
import os
os.environ.setdefault("EWT_SIMULARE", "1")  # testul rulează numai în simulare
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
import math
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from pariuai import calcul_simulare as cs, config, neuronal
from pariuai.contabilitate import Registru
from pariuai.store import Store


def test_calcul():
    with tempfile.TemporaryDirectory() as loc, patch.object(config, "DATA_DIR", Path(loc)):
        st = Store(Path(loc)/"memorie.db")
        try:
            Registru(st)
            paper = SimpleNamespace(mode="simulare")
            e = SimpleNamespace(store=st, _fir_control=True, s={"mod":"simulare"}, paper=paper, broker=object())
            assert not cs.disponibil(e)
            e.broker = e.paper
            assert cs.disponibil(e)
            now = int(time.time())
            st.execute("INSERT INTO equity VALUES(?, 'simulare', 10000)", (now,))
            from pariuai.kraken_public_m31 import istoric_local
            for k in range(5):
                st.execute("INSERT INTO candles(symbol,ts,l,c,v) VALUES('Z',?,?,?,?)",(k,99,100+k,40))
                st.execute("INSERT INTO inregistrari(symbol,ts,spread) VALUES('Z',?,?)",(k,k/10000))
            for nume, ore in (("profil_iesire",[1,2,3]),("clasament_lab",[2,3])):
                st.izolare_istoric = False
                direct = istoric_local(st, nume, (1,3))
                st.izolare_istoric = True
                separat = istoric_local(st, nume, (1,3))
                assert separat.equals(direct) and sorted(separat["ts"]) == ore
            from pariuai.contabilitate_controale import TesterControale
            tc = TesterControale(st)
            st.execute("INSERT INTO candles(symbol,ts,c) VALUES('IGNORAT',1,70)")
            st.execute("INSERT INTO candles(symbol,ts,c) VALUES('Z',5,NULL)")
            for sfarsit in (3,6):
                ref = {s:tc._inchideri(s,1,sfarsit) for s in ("Z","X")}
                with patch.object(tc, "_inchideri", side_effect=AssertionError("citire individuală")):
                    assert tc._serii_c9({"Z","X"},1,sfarsit) == ref
                with patch("pariuai.kraken_public_m31.istoric_local", side_effect=OSError):
                    assert tc._serii_c9({"Z","X"},1,sfarsit) == ref
            print("OK ferestre temporale si control BTC",flush=True)
            st.execute(neuronal.SCHEMA_1M)
            m = now//300*300000
            st.executemany("INSERT INTO candles_1m(symbol,ts,c,v) VALUES(?,?,?,?)", [
                (f"TEST{j}", m+(i-4000)*60000, 50+j+math.sin(i/(100+j))+math.sin(i/(5+j)), 300+i%19)
                for j in range(14) for i in range(4000)])
            for op in cs.OPERATII:
                t = time.monotonic()
                x = cs.ruleaza(e, op, ore=24, zile=1, clase={}, desk="C01", acum=now*1000, n=14)
                assert isinstance(x,dict) and not x.get("eroare"), (op,x.get("eroare"))
                if op=="minut":
                    assert x.get("randuri",0)>=3000 and x["neuroni"]>0, x
                    assert st.query("select count(*) from neuronal_pred_1m")[0][0] == 14
                if op=="capital":
                    assert x["zile"][0]["sfarsit"]==10000
                if op=="pnl":
                    assert x["n_tranzactii"]==0 and x["mod"]=="simulare"
                if op=="statistici":
                    assert x["capital"] and not any(isinstance(v,dict) and v.get("eroare") for v in x.values()), list(x)
                print("OK",op,round(time.monotonic()-t,2),flush=True)
        finally:
            st.conn.close()


if __name__=="__main__":
    test_calcul()
