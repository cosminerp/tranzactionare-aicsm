"""Detector R07 de cercetare la închiderea orei, fără broker, ordine, rețea, DB ori setări.
Input: pariuai.scalp_reguli ca R, lumânări obiect R.Bare în secunde, stare explicită a ultimei
observații pe simbol. Output: dict descriptiv. Nu citește deschiderea barei următoare.
"""
import math
H=3600

def observa(R, b, ora_inchisa, ultima_semnalare=None):
    """Ora închisă este momentul ÎNCHEIERII în UTC (secunde). Input strict, deja disponibil.
    Starea trebuie reconstituită pe bare anterioare, bară cu bară, dacă procesul a fost oprit.
    Nu se antedatează un semnal. Apelantul salvează și ora reală a observației.
    """
    if ora_inchisa % H or b.pas!=H or b.n<102 or b.ts[-1]+H!=ora_inchisa:
        return {"stare":"date_incomplete_sau_nealiniate"}
    if ultima_semnalare is not None:
        if ultima_semnalare%H or ultima_semnalare>=ora_inchisa:
            return {"stare":"stare_invalida_sau_duplicat"}
        if ora_inchisa-ultima_semnalare < R.PAUZA*H:
            return {"stare":"pauza"}
    date=[x[-102:] for x in (b.ts,b.o,b.h,b.l,b.c,b.v)]
    if any(len(x)!=102 for x in date):
        return {"stare":"date_incomplete_sau_nealiniate"}
    for i,(ts,o,h,l,c,v) in enumerate(zip(*date)):
        if (ts!=ora_inchisa-(102-i)*H or not all(math.isfinite(x) for x in (o,h,l,c,v))
                or not 0<l<=min(o,c)<=max(o,c)<=h or v<0):
            return {"stare":"bara_invalida"}
    # semnale() din studiul în lot omite ultimele două bare. La observație se cheamă direct r07.
    u=R.Bare(*date,pas=H)
    sens,dist=R.r07(101,u,R.Ind(u))
    if not sens:
        return {"stare":"absent"}
    return dict(stare="observatie_simulare", inchidere=ora_inchisa, sens=sens,
                distanta=dist, raport=R.REGULI["R07"][1], bare_max=R.MAX_BARE,
                regula="R07_1h_observare_v1", referinta=u.c[-1])
