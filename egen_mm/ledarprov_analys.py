# Analysen av ledarprov.py (grenen prov-ledare). 2026-12-23 (MBH/Claude). Kors lokalt, behover sig.py (ljuset ur Stockbees historik, ligger inte i repot).
import sys,io,subprocess,pandas as pd,numpy as np;sys.path.insert(0,'/home/claude/mm')
import os;os.chdir('/home/claude/mm')
from sig import V
b=subprocess.run(['git','-C','/home/claude/rs-log','show','origin/prov-ledare:ledare.csv.gz'],capture_output=True).stdout
x=pd.read_csv(io.BytesIO(b),compression='gzip');lj=V['H A, 2 dagar i rad'];x['lj']=x.Date.map(lj);x['ar']=x.Date.str[:4]
print(len(x),x.Date.min(),x.Date.max(),x.Ticker.nunique())
x['x10']=x.F10-x.S10;x['x20']=x.F20-x.S20
E=(x.Ext10<=1)&(x.Ext50<=4);L=x.Pos<=3
x=x.sort_values(['Ticker','Date'])
rng=np.random.default_rng(0)
def ci(g,k,n=400):  # bootstrap per manad (signaler samma manad hanger ihop)
    m=g.Date.str[:7];a=g.groupby(m)[k].agg(['sum','count']).values
    if len(a)<6:return (np.nan,np.nan)
    i=rng.integers(0,len(a),(n,len(a)));s=a[i].sum(1);return tuple(np.percentile(s[:,0]/s[:,1],[2.5,97.5]))
def rad(t,g):
    h=g[g.R.notna()]
    if len(h)<30: print(f'{t:34s} n {len(g)} for fa');return
    lo,hi=ci(h,'Pct');u,o=ci(g[g.x10.notna()],'x10')
    print(f"{t:34s} sign {len(g):6d} kop {len(h):6d} | affar {h.Pct.mean():+.2f}% [{lo:+.2f},{hi:+.2f}] R {h.R.mean():+.2f} vinst {100*(h.Pct>0).mean():.0f}% | 10d mot SPY {g.x10.mean():+.2f} [{u:+.2f},{o:+.2f}] median {g.x10.median():+.2f}")
SG=['ACT','DID','LP','HVE','HV1Y','3W','RSH','RSB','FOC']
# bara forsta dagen i en svit: ingen signal samma sort de 5 foregaende raderna
def forsta(g,k):
    p=pd.to_datetime(g.Date);d=g.assign(p=p);prev=d.groupby('Ticker').p.shift();return d[(prev.isna())|((d.p-prev).dt.days>7)]
print('\n== Ledare 1-3 inom Ext10<=1 och Ext50<=4, forsta signaldagen')
rad('alla ledardagar (jamforelse)',x[L&E])
for s in SG: rad(s,forsta(x[L&E&(x[s]==1)],s))
print('\n== plats 4-10, samma granser');[rad(s,forsta(x[~L&E&(x[s]==1)],s)) for s in SG]
print('\n== ledare UTANFOR granserna');[rad(s,forsta(x[L&~E&(x[s]==1)],s)) for s in SG]
print('\n== ledare inom, per ljus')
for s in SG:
    for l in('GO','PAUSE','BACK'): rad(s+' '+l,forsta(x[L&E&(x[s]==1)],s).query('lj==@l'))
print('\n== ledare inom, tva perioder')
for s in SG:
    for t,m in(('2018-21',x.ar<='2021'),('2022-26',x.ar>='2022')): rad(s+' '+t,forsta(x[L&E&(x[s]==1)&m],s))
print('\n== samlat: minst en av sokningarna (utan FOC), per ljus och plats')
x['ANY']=(x[['ACT','DID','LP','HVE','HV1Y','3W','RSH','RSB']].sum(axis=1)>0).astype(int);x['TVA']=(x[['ACT','DID','LP','HVE','HV1Y','RSH','RSB']].sum(axis=1)>=2).astype(int);x['FA']=((x.FOC==1)&(x.ACT==1)).astype(int)
for s in('ANY','TVA','FA'):
    rad(s+' ledare',forsta(x[L&E&(x[s]==1)],s));rad(s+' plats 4-10',forsta(x[~L&E&(x[s]==1)],s))
    for l in('GO','PAUSE','BACK'): rad(s+' ledare '+l,forsta(x[L&E&(x[s]==1)],s).query('lj==@l'))
print('\n== ledarens plats, FOC');[rad('FOC plats %d'%p,forsta(x[E&(x.Pos==p)&(x.FOC==1)],'FOC')) for p in(1,2,3)]
print('\n== gruppens styrka, FOC ledare');[rad('FOC grupp '+t,forsta(x[L&E&(x.FOC==1)&m],'FOC')) for t,m in(('0-50',x.GrpPct<50),('50-80',(x.GrpPct>=50)&(x.GrpPct<80)),('80-100',x.GrpPct>=80))]
f=forsta(x[L&E&(x.ANY==1)],'ANY');h=f[f.Pct.notna()].sort_values('Pct');n=len(h);print('ANY ledare: basta 5 % av affarerna star for',round(h.Pct.tail(n//20).sum()/h.Pct.sum(),2),'av summan; utan dem snitt',round(h.Pct.head(n-n//20).mean(),2))
print('\n== SIST: FA per period och ljus')
for t,m in(('2018-21',x.ar<='2021'),('2022-26',x.ar>='2022')):
    for l in('GO','PAUSE','BACK'): rad('FA '+t+' '+l,forsta(x[L&E&(x.FA==1)&m],'FA').query('lj==@l'))
g=forsta(x[L&E&(x.FA==1)],'FA');g=g[g.R.notna()];print(g.groupby('ar').Pct.agg(['mean','count']).round(2).T.to_string());print(g[['Risk','Days']].median().to_dict())
