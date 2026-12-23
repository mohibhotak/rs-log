// prov_natt/kor.js -- PARALLELLPROV: motorns nattliga aktiehamtning (Price_Data) kord i GitHub.
//
// Changelog (senaste forst):
//   2026-12-23 v1.0 (MBH "Gor det vid sidan om"/Claude): ny fil. Paverkar INTE motorn, arsfilen eller output/.
//       motor_kod.js = 25 funktioner kopierade ordagrant ur Scanners.gs v16.134-data (SHA-1 per funktion kontrollerad).
//       Skriver bara till grenen prov-nattkurser: pris/pris_<dag>.csv (Price_Datas 30 kolumner) och logg.csv.
//
// Kanda skillnader mot motorn: (1) kolumn HVol kan aldrig bli "HVE" har (rekordet ligger i fliken HVE_Rekord),
// (2) ingen Alpaca-reserv, felen loggas i stallet, (3) hal i Yahoos serie fylls ur timstaplar, inte ur fliken Yahoo_Hal.
// Urval: overmangd av motorns (likvid aktie ELLER RS-percentil >= 70). Motorns eget urval jamfors mot denna.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const HDR = ['Date','Ticker','Price','EMA5','EMA10','EMA20','SMA50','SMA150','SMA200','ATR14','ADR20pct','Extension_ATR','SMA50_Rising','Dollar_Vol','Tight','Open','Ext10','Ext50','High52','Low52','VolToday','RS_NH','RS_NH_dagar','RS_over_EMA20','52v','SMA20','Spann1d','Spann2d','HVol','DID'];
const FILTERS = { YAHOO_HIST_DAYS: 400, ADR_PERIOD: 20, ATR_PERIOD: 14, RELVOL_PERIOD: 50, SMA50_RISING_DAYS: 10, MIN_HISTORY_BARS: 201, MIN_HISTORY_FLOW_BARS: 50,
  EMA_FAST: 5, EMA_MID: 10, EMA_SLOW: 20, SMA_TREND: 50, SMA_MID: 150, SMA_LONG: 200, TIGHT_CLOSE_DIFF_PCT: 0.05, ACT_RSNH_LOOKBACK: 250, ACT_RSNH_WITHIN: 10,
  LIQ_MIN_SHARES30: 500000, LIQ_MIN_DOLVOL50: 30000000, ACT_MIN_RS: 70 };
const UA = { 'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json' }, Y = 'https://query1.finance.yahoo.com/v8/finance/chart/';

function nyDel(d, tz) {
  const p = {}; new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(d).forEach(x => { p[x.type] = x.value; });
  return p;
}
function formatDate(d, tz, f) { const p = nyDel(d, tz); return f.replace('yyyy', p.year).replace('MM', p.month).replace('dd', p.day).replace('HH', p.hour).replace('mm', p.minute); }

/** Kor motorns kod i en egen miljo. hamtat: url-nyckel -> {kod, text}. Saknas ett svar satts M.behov och varvet gors om. */
function miljo(bench, kalender) {
  const c = { FILTERS, Math, Number, String, JSON, Date, Object, Infinity, NaN, isNaN, Array, encodeURIComponent, hamtat: {}, behov: null,
    Logger: { log: s => { c.logg.push(String(s)); } }, logg: [],
    Utilities: { formatDate, sleep: () => {} },
    YFILL_STATS_: { checked: 0, filled: 0, stale: 0, staleList: [] }, YH_NEW_: [], YH_INTRA_: {},
    YH_STATS_: { holes: 0, cache: 0, own: 0, intra: 0, unfilled: 0, nontrade: 0, notrade: 0, dates: {}, unfilledList: [] },
    actBench_: () => bench, yhCalendar_: () => kalender, yhLoadCache_: () => ({}), yhOwnClose_: () => 0 };
  c.UrlFetchApp = { fetch: url => {
    const k = nyckel(url), r = c.hamtat[k];
    if (!r) { c.behov = url; throw new Error('BEHOV'); }
    return { getResponseCode: () => r.kod, getContentText: () => r.text };
  } };
  vm.createContext(c); vm.runInContext(fs.readFileSync(path.join(__dirname, 'motor_kod.js'), 'utf8'), c);
  return c;
}
function nyckel(url) { return url.replace(Y, '').replace(/\?.*interval=(\w+).*/, '|$1'); }

const vila = ms => new Promise(r => setTimeout(r, ms));
async function hamta(url, stat) {
  let sist = { kod: 0, text: '' };
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch(url, { headers: UA, signal: AbortSignal.timeout(30000) }); sist = { kod: r.status, text: await r.text() };
      if (r.status === 200 || r.status === 404) return sist;
      stat.http[r.status] = (stat.http[r.status] || 0) + 1;
    } catch (e) { stat.http.nat = (stat.http.nat || 0) + 1; }
    await vila(1500 * Math.pow(3, i));
  }
  return sist;
}

/** En aktie -> Price_Data-rad, samma ordning som runYahooBatch. */
async function enAktie(M, s, dag, hamtaFn) {
  for (let varv = 0; varv < 4; varv++) {
    M.behov = null; let o = null, fel = null;
    try { o = M.fetchYahooOnly_(s.ticker); } catch (e) { fel = e; }
    if (M.behov) {
      const u = M.behov, k = nyckel(u); delete M.YH_INTRA_[s.ticker.trim().toUpperCase()];
      M.hamtat[k] = await hamtaFn(u); continue;
    }
    Object.keys(M.hamtat).forEach(k => { if (k.split('|')[0] === encodeURIComponent(s.ticker)) delete M.hamtat[k]; });
    if (fel) return { fel: fel.message };
    if (o.closes.length < FILTERS.MIN_HISTORY_FLOW_BARS) return { fel: 'For kort historik' };
    const m = M.calcMetrics(o), dv = M.calcDollarVol(s, o); M.rsSignals_(o, m);
    if (o.closes.length < FILTERS.MIN_HISTORY_BARS) M.kortHist_(m);
    return { rad: M.priceRowValues_(dag, s.ticker, m, dv), sist: o.dates[o.dates.length - 1] };
  }
  return { fel: 'for manga varv' };
}

function csvRader(t) {
  const ut = []; let r = [], c = '', q = false;
  for (let i = 0; i < t.length; i++) { const x = t[i];
    if (q) { if (x === '"') { if (t[i + 1] === '"') { c += '"'; i++; } else q = false; } else c += x; }
    else if (x === '"') q = true; else if (x === ',') { r.push(c); c = ''; } else if (x === '\n') { r.push(c.replace(/\r$/, '')); ut.push(r); r = []; c = ''; } else c += x; }
  if (c || r.length) { r.push(c); ut.push(r); } return ut;
}
function urval(txt) {
  const v = csvRader(txt), h = v[0], ix = n => h.indexOf(n), ut = [];
  v.slice(1).forEach(r => { const n = k => Number(r[ix(k)]) || 0, s = { ticker: String(r[ix('Ticker')] || '').trim().toUpperCase(), price: n('Price'), avg10: n('AvgVol10') };
    if (!s.ticker) return;
    const likvid = n('AvgVol30') >= FILTERS.LIQ_MIN_SHARES30 && s.price * n('AvgVol50') >= FILTERS.LIQ_MIN_DOLVOL50;
    if (likvid || n('Percentile') >= FILTERS.ACT_MIN_RS) ut.push(s); });
  return ut;
}
const csv = v => v.map(x => { x = String(x); return /[",\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x; }).join(',');

async function main() {
  const UT = process.argv[2], start = new Date(), stat = { http: {} }, rep = path.join(__dirname, '..');
  const plan = process.env.PLAN || 'manuell', LOGG = path.join(UT, 'logg.csv');
  const logga = (dag, status, n, fel, not) => { if (!fs.existsSync(LOGG)) fs.writeFileSync(LOGG, 'Start_UTC,Slut_UTC,Planerad,Dag,Status,Aktier,Fel,Not\n');
    fs.appendFileSync(LOGG, csv([start.toISOString().slice(0, 19), new Date().toISOString().slice(0, 19), plan, dag, status, n, fel, not]) + '\n'); console.log(dag, status, n, fel, not); };
  const nowS = Math.floor(Date.now() / 1000);
  const sp = await hamta(Y + 'SPY?period1=' + (nowS - 430 * 86400) + '&period2=' + (nowS + 86400) + '&interval=1d&includePrePost=false&events=', stat);
  if (sp.kod !== 200) return logga('', 'YAHOO NEKAR', 0, 1, 'SPY HTTP ' + sp.kod);
  const M0 = miljo({}, null), R = JSON.parse(sp.text).chart.result[0], mt = new Date(R.meta.regularMarketTime * 1000);
  const dag = formatDate(mt, 'America/New_York', 'yyyy-MM-dd');
  if (Number(formatDate(mt, 'America/New_York', 'HHmm')) < 1300 || start - mt < 30 * 60000) return logga(dag, 'BORSEN OPPEN', 0, 0, 'inget skrivet');
  const fil = path.join(UT, 'pris', 'pris_' + dag + '.csv');
  if (fs.existsSync(fil) && plan !== 'manuell') return logga(dag, 'REDAN KLAR', 0, 0, '');
  M0.yahooFillLastClose_(R);
  const bench = {}, kal = {}; R.timestamp.forEach((t, i) => { const x = R.indicators.quote[0].close[i]; if (x != null && x > 0) { const d = new Date(t * 1000).toISOString().slice(0, 10); bench[d] = x; kal[d] = 1; } });
  const lista = urval(fs.readFileSync(path.join(rep, 'output', 'rs_stocks.csv'), 'utf8')), M = miljo(bench, kal), rader = [], fel = [], gamla = [];
  let nasta = 0;
  await Promise.all(Array.from({ length: 6 }, async () => { while (nasta < lista.length) { const s = lista[nasta++], m = miljo(bench, kal); let r; try { r = await enAktie(m, s, dag, u => hamta(u, stat)); } catch (e) { r = { fel: e.message }; }
    if (r.rad) { rader.push(r.rad); if (r.sist !== dag) gamla.push(s.ticker + ' ' + r.sist); } else fel.push(s.ticker + ': ' + r.fel); } }));
  const slut = rader.length < lista.length * 0.9 ? 'OFULLSTANDIG' : 'OK';
  rader.sort((a, b) => a[1] < b[1] ? -1 : 1);
  fs.mkdirSync(path.dirname(fil), { recursive: true });
  if (slut === 'OK') fs.writeFileSync(fil, [HDR].concat(rader).map(csv).join('\n') + '\n');
  if (fel.length || gamla.length) fs.writeFileSync(path.join(UT, 'pris', 'fel_' + dag + '.txt'), 'FEL\n' + fel.sort().join('\n') + '\nGAMMAL STAPEL\n' + gamla.sort().join('\n') + '\n');
  logga(dag, slut, rader.length, fel.length, 'gammal stapel ' + gamla.length + ' | http ' + JSON.stringify(stat.http));
}
module.exports = { miljo, enAktie, urval, formatDate, HDR };
if (require.main === module) main().catch(e => { console.error(e); process.exit(1); });
