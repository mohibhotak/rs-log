# egen_mm/tv_listor.py -- arlig uppdatering av MBH:s TradingView-listor ("Theme ..."): tar bort avnoterade, lagger till nya, SECTION 1 = ADR > 3 % och >= 30 MUSD per dag over strecket.
# 2026-12-23 (MBH/Claude): kord en gang. Indata lokalt: kopia.json (listorna), scan.json (TV:s screener), adr.csv (grenen adr-listor), motorns Aktie_Data. Skriver inget sjalv.
import json,csv,re,collections
D='/home/claude/tvl/'
L=json.load(open(D+'kopia.json'));S={r[0]:r for r in json.load(open(D+'scan.json'))}
A={r['Symbol']:r for r in csv.DictReader(open(D+'adr.csv'))}
R={r['Ticker'].replace('-','.'):r['Industry'] for r in csv.DictReader(open('/home/claude/rs-log/output/rs_stocks.csv'))}
TI={k.replace('-','.'):(v.get('info') or {}).get('industry') for k,v in json.load(open('/home/claude/rs-log/data_persist/ticker_info.json')).items()}
US=('NASDAQ','NYSE','AMEX','CBOE'); us={}
for s in S:
    e,t=s.split(':',1)
    if e in US: us[t]=s
n=lambda x: re.sub(r'[^a-z&]','',x.lower().replace('theme',''))
import glob
_M=json.load(open(glob.glob('/tmp/claude-tool-results/*/*WTA82*')[0]))['values']; MOT={}
for r in _M[1:]:
    try: MOT[r[0].replace('-','.')]=(float(r[10].replace(',','.')),float(r[7]))
    except Exception: pass
BYTT={'NYSE:FREY':'NYSE:TE','NYSE:MODG':'NYSE:CALY','NASDAQ:POAI':'NASDAQ:AGPU'}   # namnbyten (T1 Energy, Callaway Golf, Axe Compute)
grp={n(g):g for g in set(R.values())}; G={}
for l in L:
    if l[1].lower().startswith('theme') or l[1].startswith(('Furnishings','Real Estate')):
        g=grp.get(n(l[1])) or ('Auto Manufacturers' if 'Auto Manufacturers' in l[1] else None); G[l[0]]=(l[1],g,l[5])
harlista={g for _,g,_ in G.values() if g}
def ind(t):
    if t in R: return R[t]
    i=TI.get(t); return i if i in grp.values() else None
def matt(y):   # (ADR, omsattning, kalla)
    t=y.split(':',1)[1]; a=A.get(t)
    if y in S and y.split(':')[0] in US and a and a['Bars'] and a['ADR20']: return float(a['ADR20']),float(a['DolVol50']),'egen'
    if y in S and y.split(':')[0] in US and t in MOT: return MOT[t][0],MOT[t][1],'motor'
    if y in S and S[y][3] and S[y][1] and S[y][2]: return S[y][3],S[y][1]*S[y][2],'TV'
    return None,(S[y][1] or 0)*(S[y][2] or 0) if y in S else 0,'saknas'
snabb=lambda y:(lambda a,d,k:a is not None and a>3 and d>=30e6)(*matt(y))
ut={};logg=collections.defaultdict(list)
for i,(namn,g,sy) in G.items():
    gammal=[y for y in sy if not y.startswith('###')]; ny=[]; 
    for y in gammal:
        e,t=y.split(':',1); z=y
        if not g and y in BYTT and BYTT[y] in S: z=BYTT[y]; logg['namnbyte'].append((namn,y,z))
        elif y not in S:
            if g and t in us and ind(t)==g: z=us[t]; logg['byt'].append((namn,y,z))
            elif not g and e in US and t in us: z=us[t]; logg['byt?'].append((namn,y,z,S[z][7],ind(t)))
            elif g=='Asset Management' and t in us and S[us[t]][5]=='closedend': z=us[t]; logg['byt'].append((namn,y,z))
            elif e in US and t in A: logg['kvar'].append((namn,y))   # finns pa borslistan (units m.m.), saknas bara i TV:s screener
            elif e in US:
                if False: pass
                else: logg['bort'].append((namn,y,'OTC' if 'OTC:'+t in S else us.get(t,''))); continue
            else: logg['utl'].append((namn,y))
        t=z.split(':',1)[1]
        if g and g!='Shell Companies' and z.split(':')[0] in US and ind(t) and ind(t)!=g and ind(t) in harlista and ind(t)!='Shell Companies' and t in A and z in S and S[z][4] in('stock','dr') and S[z][5] in('common',''): logg['flytt'].append((namn,z,ind(t))); continue
        if z not in ny: ny.append(z)
    if g and g!='Shell Companies':
        for t,y in us.items():
            if ind(t)==g and t in A and S[y][4] in('stock','dr') and S[y][5] in('common','') and y not in ny: ny.append(y); logg['nya'].append((namn,y,'rs' if t in R else 'ung'))
    egen_sekt=[y for y in sy if y.startswith('###') and y!='###SECTION 1']
    o=sorted([y for y in ny if snabb(y)],key=lambda y:-matt(y)[1]); u=sorted([y for y in ny if not snabb(y)],key=lambda y:-matt(y)[1])
    ut[i]=(namn,g,o,u,bool(egen_sekt),sy)

bort={(x[0],x[1]) for x in logg['bort']}; F={}
for i,(namn,g,o,u,e,sy) in ut.items():
    F[i]=[y for y in sy if (namn,y) not in bort] if e else (o+(['###SECTION 1']+u if u else []))
