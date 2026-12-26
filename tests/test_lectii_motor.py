"""Probe deterministe pentru motorul de învățare. Numai date temporare."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pariuai.lectii import motor as LM
from pariuai.lectii.motor import Motor,M,H,USD,TAXA,ALUN,D0,CREIERE,ORI,costul,des,imp
from pariuai.lectii.serviciu import executa,marcaj,consuma,RAPORT,Lacat

T=1_800_000_000_000

def cadru(i,pret=100,piete=("A",),r=0.,v=100,**kw):
    t=T+i*M
    return dict(t=t,piete={p:[pret,pret,v,v,r,True,t-100] for p in piete},**kw)

def doi(i,pa,pb=100,**kw):
    """Două piețe care se deosebesc prin spread: A fără, B cu 0,2%. O piață singură nu are cu cine se compara, deci nu învață."""
    f=cadru(i,pa,piete=("A","B"),**kw)
    f["piete"]["B"][:2]=[pb*.999,pb*1.001]
    return f

def impinge(a,usd):
    """Coeficient pus de mână: la un minut, piața cu spread mai mic (A) ar aduce `usd` LONG față de media celor două."""
    a.bune={0:9.}
    a.r.n[0]=200
    a.r.b[0,9,1]=-40*usd/(np.tanh(2)/2)

class Probe(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.rad=Path(d.name)
        loc=patch('pariuai.lectii.serviciu.REZERVA',0)          # proba nu depinde de cât loc are discul pe care rulează
        loc.start()
        self.addCleanup(loc.stop)
        self.db=self.rad/"proba.db"
        self.a=Motor(self.db)
        self.addCleanup(lambda:self.a.inchide())

    def test_pornirea_din_ce_s_a_invatat_pe_trecut(self):
        S=LM.samanta()
        self.assertEqual(S[2]['termene'],[5,15,30,60,120,240,480,720])
        goale=[i for i,h in enumerate(H) if h not in S[2]['termene']]
        self.assertFalse(S[0][goale].any() or S[1][goale].any())
        self.assertTrue((np.linalg.eigvalsh(S[0])>-1e-6*np.abs(S[0]).max()).all())
        b=Motor(self.rad/'s.db',pornire=S)
        for i in range(6):
            self.assertTrue(b.pas(doi(i,200 if i<5 else 206)))
        y=b.cadru(T//M+5)[3]
        # O săritură față de celelalte piețe: pe trecut, prețul se întorcea de obicei. La termenele fără sămânță și fără lecții nu știe nimic.
        self.assertTrue(y[0,4,0]<.499 and y[1,4,0]>.501 and y[0,12,0]==.5,y[0,:,0])
        # Trecutul dă modelul, nu dovada: niciun termen nu e dovedit și nimic nu intră în clasament.
        self.assertEqual((b.bune,b.ultim['clasament'],b.raport()['samanta']),({},[],S[2]))
        w=b.r.stare()
        b.inchide()
        b=Motor(self.rad/'s.db',pornire=S)
        self.assertEqual(b.r.stare(),w)
        b.inchide()
        for text in ('','{}','{"A":"xx","b":"yy"}',(Path(LM.__file__).with_name('samanta.json')).read_text('utf-8').replace('"A": "','"A": "AAAA')):
            (self.rad/'rea.json').write_text(text,'utf-8')
            self.assertIsNone(LM.samanta(self.rad/'rea.json'))
        self.assertIsNone(LM.samanta(self.rad/'lipsa.json'))

    def test_decizia_nu_foloseste_pretul_urmator(self):
        a=self.a
        a.pas(doi(0,200))
        x=a.cadru(T//M)[3].copy()
        self.assertEqual(x[0,0,0],.5)
        a.pas(doi(1,100))
        self.assertEqual(a.r.n.sum(),0)
        a.pas(doi(2,110))
        np.testing.assert_array_equal(x,a.cadru(T//M)[3])
        self.assertEqual(list(a.r.n[0]),[2,2,2])
        self.assertLess(a.r.b[0,9,0],0) # A, cu spread mai mic, a urcat 100→110, deși reperul era 200; B a stat
        self.assertEqual(a.raport()["ferestre"][0]["brier"],.25)
        self.assertEqual(a.ultim['recap']['plus100'],1)
        self.assertEqual(a.ultim['recap']['minus100'],1)

    def test_mersul_intregii_piete_nu_se_invata(self):
        for i in range(8):self.a.pas(doi(i,100+i,100+i))
        self.assertEqual(list(self.a.r.n[0]),[12,12,12])
        self.assertLess(abs(self.a.r.b[:,:,:]).max(),1e-9)
        self.assertEqual(self.a.raport()["ferestre"][0]["brier"],.25)

    def test_lectiile_suprapuse_cantaresc_cat_partea_lor_noua(self):
        a=self.a
        for i in range(9):a.pas(doi(i,100+i))
        x=np.tanh(2)/2
        for i,h in enumerate(H[:3]):
            u=2**(-1/10080)
            self.assertAlmostEqual(a.r.A[i,9,9],2*x*x/(h+1)*sum(u**k for k in range(8-h)),places=6)
            self.assertEqual(a.r.n[i,0],2*(8-h))

    def test_parerea_creierelor_se_invata(self):
        """Un simț care știe la fiecare minut ce piață urcă: în câteva sute de minute modelul îl crede, iar banul e bătut. Fără el rămâne la 0,25."""
        g=np.random.default_rng(5)
        P=[f"P{k}" for k in range(12)]
        for cu in (True,False):
            a=Motor(self.rad/f"c{cu}.db")
            self.addCleanup(a.inchide)
            pret,vine=np.full(12,100.),g.choice((-1,1),(260,12))
            for i in range(258):
                pret*=1+.002*vine[i]
                f=cadru(i,piete=P)
                for k,p in enumerate(P):f["piete"][p][:2]=[float(pret[k])]*2
                v=[[None]*(CREIERE*ORI) for _ in P]
                for k in range(12):v[k][6]=.05*int(vine[i+2,k]) # „burse”, la 15 minute: spune ce se întâmplă între minutele i+1 și i+2
                if cu:f["creiere"]=dict(simturi=dict(zip(P,v)),forme={"P0":.4,"P1":-7})
                a.pas(f)
            z=a.raport()
            o=z["orizonturi"][0]
            x=a.cadru((T//M)+257)[2]
            if cu:
                self.assertLess(o["brier"],.2)
                self.assertGreater(o["nimerite"],90)
                self.assertEqual((z["creiere"],x[0,0].round(3),x[1,0]),(1,.4,-1))
                self.assertEqual(list(np.flatnonzero(x[3])[-2:]),[D0+6,D0+CREIERE*ORI+2])
            else:
                self.assertLess(abs(o["brier"]-.25),.01)
                self.assertEqual(z["creiere"],0)

    def test_numai_termenele_dovedite_intra_in_clasament(self):
        a=self.a
        a.pas(cadru(0))
        self.assertEqual(a.bune,{})
        h0=T//M//60//24*24
        def zile(castig):
            for d,g in enumerate(castig):
                p=[[0,0.,0.] for _ in H]
                p[0],p[5]=[1000,250-g,520],[1000,250+g,480]
                p[12]=[1000,240,600]    # șapte zile: opt zile de prognoze suprapuse fac numai două bucăți
                a.c.execute("INSERT OR REPLACE INTO ore VALUES(?,?)",(h0+24*(d-8),imp([LM.contori(),p,1])))
        zile([1,2,1.5,1,2.5,1,2,1])
        self.assertEqual(list(a.dovedite()),[0])
        zile([4,-3,2,-2,1,-1,2,-3])
        self.assertEqual(a.dovedite(),{})

    def test_costuri_ambele_sensuri(self):
        for i in range(3):
            f=cadru(i,r=.006)
            f['piete']['A'][:2]=[99,101]
            self.a.pas(f)
        z=self.a.raport()
        self.assertEqual(z["ferestre"][0]["estimate_n"],2)
        L={c["sens"]:c["net"] for c in des(self.a.c.execute("SELECT date FROM cazuri ORDER BY m DESC LIMIT 1").fetchone()[0])}
        for s,nume in ((1,"LONG"),(-1,"SHORT")):
            pi=(100+s)*(1+s*ALUN)
            pe=(100-s)*(1-s*ALUN)
            net=USD/pi*(s*(pe-pi)-(pi+pe)*TAXA-s*.01)
            self.assertAlmostEqual(L[nume],net,places=3)
            self.assertLess(net,0)
        c=costul([99,101,1,1,.006,0]) # ce se știe la prognoză: aproape cât a costat cu adevărat
        self.assertAlmostEqual(c[0,0],1500*(.0012+.02)+.15,places=9)
        self.assertAlmostEqual(c[0,1],1500*(.0012+.02)-.15,places=9)
        self.assertLess(abs(c[0,0]+L["LONG"]),.5)

    def test_cantitate_si_finantare(self):
        for i in range(3):
            f=cadru(i,100+i,piete=("FIN","MIC","UNUL"))
            f['piete']['UNUL'][3 if i==1 else 2]=.1
            f['piete']['MIC'][2:4]=[0,0]
            if i==1:f['piete']['FIN'][4]=None
            self.a.pas(f)
        self.assertEqual(list(self.a.r.n[0]),[3,0,1])
        self.assertEqual(self.a.ultim["recap"]["evaluate"],1)

    def test_gauri_si_date_din_viitor(self):
        for i in (0,1,3,4):
            self.a.pas(cadru(i))
        self.assertEqual(self.a.r.n.sum(),0)
        self.assertEqual(self.a.ultim["lipsesc_minute"],1)
        f=cadru(5,piete=("vechi","viitor","invers"))
        f["piete"]["vechi"][-1]=f["t"]-15001
        f["piete"]["viitor"][-1]=f["t"]+1
        f["piete"]["invers"][1]=90
        self.a.pas(f)
        self.assertEqual(self.a.ultim["valide"],0)
        self.assertEqual(self.a.r.n.sum(),0)

    def test_fiecare_sens_are_urme_proprii_si_eticheta(self):
        for i in range(4):
            f=cadru(i,100+i,piete=("A","B","C"))
            if i==1:
                f["evenimente"]=[[T+M,p,s,k,"j","motiv"] for p,s,k in (
                    ("A",1,"refuz"),("A",-1,"detine"),("B",1,"refuz"),("B",1,"intrare"),("B",-1,"cerere"))]
                f["evenimente"]+=[[T+M+1,"C",1,"intrare","j","viitor"],[T,"C",-1,"refuz","j","vechi"]]
            self.a.pas(f)
        r=self.a.ultim["recap"]
        self.assertEqual([r[k] for k in ("refuzate","detinute","intrari","cerute","fara_urma")],[1,1,1,1,2])
        X=self.a.cadru(T//M+1)[2]
        self.assertEqual(X[0,10:].sum(),2)
        self.assertEqual(X[2,10:].sum(),0)
        self.assertEqual(r["invatate"],3)

    def test_martor_zilnic_pastrat_la_repornire(self):
        # T este la 08:00 UTC. Începem cu șase minute înainte de miezul nopții.
        i=1440-T//M%1440-6
        for k in range(6):self.a.pas(doi(i+k,100+k))
        z=self.a.raport()["ferestre"][0]
        self.assertEqual(z["brier_fix"],.25)
        self.assertNotEqual(z["brier"],.25)
        w=self.a.r.coeficienti()[:,:,0]
        self.a.pas(doi(i+6,106))
        np.testing.assert_array_equal(self.a.ia("fix"),w)
        self.a.inchide()
        self.a=Motor(self.db)
        self.a.pas(doi(i+7,107))
        np.testing.assert_array_equal(self.a.ia("fix"),w)
        self.assertFalse(np.array_equal(w,self.a.r.coeficienti()[:,:,0]))

    def test_repornire_fara_dubluri(self):
        a=self.a
        for i in range(6):a.pas(cadru(i,100+i))
        model=a.r.stare()
        rez=a.raport()
        a.inchide()
        self.a=Motor(self.db)
        self.assertFalse(self.a.pas(cadru(5,1)))
        self.assertFalse(self.a.pas(cadru(1,1)))
        self.assertEqual(model,self.a.r.stare())
        self.assertEqual(rez,self.a.raport())
        self.assertTrue(self.a.pas(cadru(6)))
        with self.assertRaises(ValueError):Motor(self.db,"marcaje")

    def test_rollback(self):
        for i in range(2):self.a.pas(cadru(i))
        with patch.object(self.a,'pun',side_effect=sqlite3.OperationalError("disc")):
            with self.assertRaises(sqlite3.OperationalError):self.a.pas(cadru(2))
        self.assertEqual(self.a.r.n.sum(),0)
        self.assertEqual(self.a.ultim["actualizari"],2)
        self.assertTrue(self.a.pas(cadru(2)))
        self.assertEqual(self.a.r.n.sum(),3)

    def test_recuperare_separata(self):
        for i in range(3):self.a.pas(cadru(i,100+i,recuperat=(i==0)))
        z=self.a.raport()["ferestre"][0]
        self.assertEqual(z["recuperate"],1)
        self.assertIsNone(z["brier"])
        self.assertEqual(z["direct_n"],0)
        self.assertEqual(z["estimate_n"],2)
        self.a.pas(cadru(3))
        z=self.a.raport()["ferestre"][0]
        self.assertEqual(z["direct_n"],2)
        self.assertEqual(z["brier"],.25)

    def test_alegerea_e_fixata_si_nu_se_inlocuieste(self):
        a=self.a
        impinge(a,400.)
        a.pas(doi(0,100))
        self.assertEqual((a.ultim['clasament'][0]["piata"],a.ultim['clasament'][0]["sens"]),("A","LONG"))
        self.assertAlmostEqual(a.ultim['clasament'][0]["estimat"],400-1500*.0012,places=0)
        a.pas(doi(1,100))
        f=doi(2,110)
        del f["piete"]["A"]
        a.pas(f)
        z=a.raport()["selectia"][0]
        self.assertEqual((z["scadente"],z["verificate"],z["medie"]),(1,0,None))

    def test_alegerea_se_verifica_si_cand_pierde(self):
        a=self.a
        impinge(a,400.)
        a.pas(doi(0,100))
        a.bune={}
        a.pas(doi(1,100))
        self.assertEqual(a.ultim["clasament"],[])
        a.pas(doi(2,90))
        z=a.raport()["selectia"][0]
        self.assertEqual((z["scadente"],z["verificate"],z["minus20"]),(1,1,1))
        self.assertLess(z["medie"],-100)

    def test_interval_mobil(self):
        for i in range(125):self.a.pas(cadru(i))
        z=self.a.raport()
        self.assertEqual(len(z["orizonturi"]),13)
        self.assertEqual(z["ferestre"][0]["cadre"],60)
        self.assertEqual(z["ferestre"][1]["cadre"],125)
        self.assertEqual(z["ferestre"][1]["invatate"],sum(max(0,124-h) for h in H))
        self.assertEqual(z["ferestre"][0]["invatate"],sum(max(0,min(60,124-h)) for h in H))
        self.assertEqual(z["ferestre"][0]["brier"],.25)

    def test_marcaj_fara_dolari(self):
        b=Motor(self.rad/"m.db","marcaje")
        self.addCleanup(b.inchide)
        tab=self.rad/"pret.json"
        for i in range(3):
            t=T+i*M
            tab.write_text(json.dumps(dict(versiune=1,scris_la=t//1000,coloane=["piata","pret","se_poate"],
                                randuri=[["X",100+i,1],["Y",105,0]])),encoding="utf-8")
            self.assertIsNone(marcaj(tab,t-1))
            self.assertIsNone(marcaj(tab,t+90001))
            b.pas(marcaj(tab,t))
        self.assertEqual(list(b.r.n[0]),[1,0,0])
        self.assertEqual(b.raport()["clasament"],[])

    def test_coada_cu_intrari_duplicate_si_eronate(self):
        q=self.rad/"intrari"
        q.mkdir()
        (q/f"{T-M}.json").write_text("stricat",encoding="utf-8")
        for i in (1,0,2):
            (q/f"{T+M*i}.json").write_text(json.dumps(cadru(i)),encoding="utf-8")
        n,erori=consuma(self.a,self.rad,T+M)
        self.assertEqual(n,2)
        self.assertEqual(len(erori),2)
        self.assertTrue((q/f"{T+M*2}.json").is_file())
        (q/f"{T}.json").write_text(json.dumps(cadru(0)),encoding="utf-8")
        self.assertEqual(consuma(self.a,self.rad,T+M*2)[0],1)
        self.assertEqual(self.a.ultim["actualizari"],3)
        self.assertEqual(len(list(q.glob("*.json"))),0)

    def test_disc_aproape_plin_asteapta(self):
        dos=self.rad/'intrari'
        dos.mkdir()
        (dos/f'{T}.json').write_text(json.dumps(cadru(0)),'utf-8')
        with patch('pariuai.lectii.serviciu.REZERVA',1<<62):
            n,probleme=consuma(self.a,self.rad,T)
        self.assertEqual((n,len(probleme),(dos/f'{T}.json').is_file()),(0,1,True))
        self.assertIn('Spațiu liber sub 4 GB',probleme[0])
        self.assertEqual(consuma(self.a,self.rad,T)[0],1)

    def test_disc_nescris_nu_consuma(self):
        q=self.rad/"intrari"
        q.mkdir()
        f=q/f"{T}.json"
        f.write_text(json.dumps(cadru(0)),encoding="utf-8")
        with patch.object(self.a,'pas',side_effect=sqlite3.OperationalError("disc")):
            with self.assertRaises(sqlite3.OperationalError):consuma(self.a,self.rad,T)
        self.assertTrue(f.exists())

    def test_serviciu_un_singur_proces_si_istoric(self):
        self.assertEqual(executa(self.rad,True),0)
        d=self.rad/"lectii"
        self.assertIn("Pascal",(d/RAPORT).read_text(encoding="utf-8"))
        self.assertEqual(json.loads((d/"istoric.json").read_text(encoding="utf-8"))["stare"],"asteapta")
        blocare=Lacat(d/"proces.lock")
        self.addCleanup(blocare.f.close)
        self.assertTrue(blocare.incuie())
        self.assertEqual(executa(self.rad,True),3)

if __name__=="__main__":
    unittest.main()
