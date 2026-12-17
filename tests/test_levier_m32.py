"""Fără conturi sau rețea. Se rulează ca script în același mod ca test_m15_portofoliu."""
import os, tempfile, time, sqlite3, json
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from types import SimpleNamespace
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as loc:
    os.environ.update(PARIUAI_DATA=loc,AITRADING_LUCRU=loc,EWT_SIMULARE="1")
    from pariuai.levier_m32 import decizie, presiune, capacitate, marja_libera, buget
    from pariuai.store import Store
    from pariuai.broker import PaperBroker
    from pariuai.decontare_m32 import recupereaza
    from pariuai import stop_m24
    from experimente.reconciliere_e28 import verificat
    def nivel(*args):
        return decizie(*args)['levier']
    assert nivel(1,20,.02,3,True,False,True)==1
    assert decizie(15,20,.02,3,False,False,True)['scara']==.5
    assert decizie(15,20,.02,3,True,False,True)['scara']==1
    assert nivel(15,20,.02,3,True,False,True)==2
    assert nivel(200,20,.02,3,True,False,True)==3
    assert nivel(200,20,.02,3,False,False,True)==2
    assert nivel(200,20,.02,2,True,False,True)==2
    assert nivel(200,20,.02,1,True,False,True)==1
    assert nivel(200,20,.02,3,True,True,True)==1
    assert nivel(200,20,.02,3,True,False,False)==1
    assert nivel(200,20,.14,3,True,False,True)==1
    assert decizie(float('nan'),1,.02,2,True,False,True) is None
    assert decizie(-1,1,.02,2,True,False,True) is None
    assert capacitate(dict(bid_size=3,ask_size=5,ts=1),100.,1.,10) is None
    assert abs(capacitate(dict(bid_size=3,ask_size=5,ts=9),100.,1.,10)-30)<1e-8
    assert capacitate(dict(bid_size=0,ask_size=9,ts=9),100.,1.,10) is None
    p=decizie(200,20,.02,3,True,False,True)
    assert buget(p,1.3,1,.1,18.,40.)==(1.3,40.)
    assert buget(p,1.9,1,.1,10.,40.)==(1.5,30.)
    assert buget(p,.2,1,.3,1,1)[0]<.3
    assert not presiune([(1,-3,True)]*4+[(100,-4,True)],100)['frana']
    assert presiune([(1,-3,True)]*5+[(101,50,False)],100)['frana']
    assert not presiune([(1,-3,True)]*5,36000000)['frana']
    print("OK limite, marjă, lichiditate și oprirea concentrării pe sens")
    st=Store(Path(loc)/'memorie.db')
    stop_m24.migreaza(st.conn)
    st._stop_ev_ok=True
    b=PaperBroker(st,10000)
    b.atomic_m32=True
    b._persist()
    def check():
        assert b.reconciliaza_registrul(salveaza=False)['ok']
        assert Decimal(json.loads(b.file.read_bytes())['cash'])==b.cash
    before=b.file.read_bytes()
    st.execute("""CREATE TRIGGER test_eroare BEFORE INSERT ON jurnal_contabil BEGIN SELECT RAISE(ABORT,'defect'); END""")
    try:
        b.open('A',1,5,100,95,2,'test',25)
        raise AssertionError("lipsă rollback")
    except sqlite3.IntegrityError:pass
    assert not b.positions and b.cash==10000 and before==b.file.read_bytes()
    assert not st.query('select * from trades')
    st.execute('DROP TRIGGER test_eroare')
    with patch('pariuai.decontare_m32.publica',side_effect=OSError('pană de curent')):
        assert b.open('A',1,5,100,95,2,'test',25)
        assert before==b.file.read_bytes() and b.esec_salvare
    recupereaza(st,b.file)
    check()
    recupereaza(st,b.file)
    b=PaperBroker(st,10000)
    b.atomic_m32=True
    assert len(b.positions)==1
    assert abs(marja_libera(b,10000,{'A':110})-9725)<1e-8
    print("OK revenire după eroare de registru și întrerupere după COMMIT")
    assert b.add('A',1,101,2)
    b.reduce('A',1,100,'test')
    b.set_hedge('BTC',.001,60000)
    b.apply_funding('A',.0001,102)
    b.finantare=SimpleNamespace(rata=lambda s,t:(.0001,True))
    b.acumuleaza_finantare(int(time.time()*1000)+3600000,{'A':102,'BTC':60000})
    check()
    sold=b.cash
    prev=b.file.read_bytes()
    def iesire():
        b.close('A',102,'stop-loss')
        assert st.conn.in_transaction
        raise RuntimeError('test')
    try:st.incearca_stop_simulat(iesire)
    except RuntimeError as err:assert str(err)=='test'
    assert b.cash==sold and b.positions['A']['size']==5 and b.file.read_bytes()==prev
    check()
    assert st.incearca_stop_simulat(lambda:b.close('A',102,'stop-loss'))
    assert not b.positions
    check()
    assert len(st.query("SELECT * FROM executii WHERE faza='iesire'"))==1
    assert st.query("select count(*) from jurnal_contabil where tip='comision_iesire'")[0][0]==2
    st.conn.close()
    print("OK adăugare, reducere, acoperire, finanțare, anulare și stop unic")
    try:verificat(dict(erori={},salturi=[],delta=-1.02728563394))
    except ValueError:pass
    else:raise AssertionError('abatere necunoscută admisă')
    print("OK o abatere fără origine verificabilă nu este corectată")
