# egen_mm/utbrott_analys.py -- provet "fungerar utbrotten just nu?": sager de senaste utbrottens utfall nagot om nasta kop? 2026-12-23 (MBH/Claude). Kors lokalt.
# Bara det som var kant pa kvallen dag D anvands: affarer som ar STANGDA senast D, eller F5 for signaler minst 5 dagar gamla. Nivaer = plats i de 252 foregaende dagarna.
import sys,os;sys.path.insert(0,'/home/claude/mm');os.chdir('/home/claude/mm')
import pandas as pd,numpy as np
from sig import V
x=pd.read_csv('/home/claude/tvl/ledare.csv.gz');D=sorted(x.Date.unique());ix={d:i for i,d in enumerate(D)};x['i']=x.Date.map(ix);x['lj']=x.Date.map(V['H A, 2 dagar i rad'])
E=(x.Ext10<=1)&(x.Ext50<=4);u=x[E&((x.ACT==1)|(x.FOC==1)|(x.LP==1)|(x.HV1Y==1))].copy();n=len(D);print(len(D),'dagar',D[0],D[-1],'utbrott i matningen',int(u.Pct.notna().sum()))
def rull(slut,v,N):   # medel av v for affarer med slutdag i (D-N, D]
    s=np.zeros(n);k=np.zeros(n);ok=(slut<n)&v.notna();np.add.at(s,slut[ok].astype(int),v[ok]);np.add.at(k,slut[ok].astype(int),1)
    s=pd.Series(s).rolling(N).sum();k=pd.Series(k).rolling(N).sum();return (s/k).where(k>=20)
t=u[u.Pct.notna()];sl=(t.i+t.Days);M={}
for N in(5,10,20): M[f'snitt stangda {N}d']=rull(sl,t.Pct,N);M[f'vinstandel {N}d']=rull(sl,(t.Pct>0)*100.,N)
g=u[u.F5.notna()];M['F5 mot SPY 10d']=rull(g.i+5,g.F5-g.S5,10);M['F5 10d']=rull(g.i+5,g.F5,10)
tr=x[E&((x.ACT==1)|(x.FOC==1))];M['andel som loser ut 10d']=rull(tr.i+1,tr.Pct.notna()*100.,10)
def forsta(g):
    g=g.sort_values(['Ticker','i']);p=g.groupby('Ticker').i.shift();return g[p.isna()|(g.i-p>5)]
rng=np.random.default_rng(1)
def ci(a,b,k=1000):
    A,B=(z.groupby(z.Date.str[:7]).Pct.agg(['sum','count']) for z in(a,b));m=sorted(set(A.index)|set(B.index));A=A.reindex(m).fillna(0).values;B=B.reindex(m).fillna(0).values
    q=rng.integers(0,len(m),(k,len(m)));s=A[q].sum(1);r=B[q].sum(1);d=s[:,0]/s[:,1]-r[:,0]/r[:,1];return np.nanpercentile(d,[2.5,97.5])
KOP={'READY+ACT ledare 1-3':forsta(x[E&(x.Pos<=3)&(x.ACT==1)&(x.FOC==1)]),'Actionable alla platser':forsta(x[E&(x.ACT==1)])}
for namn,h in KOP.items():
    h=h[h.Pct.notna()];print('\n==',namn,len(h),'snitt',round(h.Pct.mean(),2))
    for k,s in M.items():
        r=s.rolling(252,min_periods=120).rank(pct=True);z=h.i.map(r);a,b,c=(h[(z>l)&(z<=o)] for l,o in((0,1/3),(1/3,2/3),(2/3,1)));lo,hi=ci(c,a)
        f=lambda q:q.Pct.mean();per=[f(c[(c.Date<'2022')==m])-f(a[(a.Date<'2022')==m]) for m in(True,False)]
        print(f'{k:24s} svag {f(a):+.2f} ({len(a)}) mitt {f(b):+.2f} stark {f(c):+.2f} ({len(c)}) | skillnad {f(c)-f(a):+.2f} [{lo:+.2f},{hi:+.2f}] | 18-21 {per[0]:+.2f} 22-26 {per[1]:+.2f}')
    s=M['snitt stangda 10d'];z=h.i.map(s.rolling(252,min_periods=120).rank(pct=True))
    for l in('GO','PAUSE','BACK'): print('  inom',l,[(t,round(h[(h.lj==l)&m].Pct.mean(),2),int(((h.lj==l)&m).sum())) for t,m in(('svag',z<=1/3),('mitt',(z>1/3)&(z<=2/3)),('stark',z>2/3))])
print('\nnu',{k:(round(s.iloc[-1],2),round(s.rolling(252,min_periods=120).rank(pct=True).iloc[-1]*100)) for k,s in M.items()})
