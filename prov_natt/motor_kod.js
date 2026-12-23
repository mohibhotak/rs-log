function fetchYahooOnly_(ticker) {
  // v16.70: YAHOO_HIST_DAYS kalenderdagar i stallet for range=1y (250-stapelsfonstret for RS ny topp)
  var nowS = Math.floor(new Date().getTime() / 1000);
  var url = "https://query1.finance.yahoo.com/v8/finance/chart/" + encodeURIComponent(ticker) +
    "?period1=" + (nowS - FILTERS.YAHOO_HIST_DAYS * 86400) + "&period2=" + (nowS + 86400) +
    "&interval=1d&includePrePost=false&events=";
  var resp = UrlFetchApp.fetch(url, { muteHttpExceptions:true, headers:{"User-Agent":"Mozilla/5.0","Accept":"application/json"} });
  if (resp.getResponseCode() !== 200) throw new Error("HTTP " + resp.getResponseCode());
  var json = JSON.parse(resp.getContentText());
  var result = json && json.chart && json.chart.result && json.chart.result[0];
  if (!result) throw new Error("Ingen data");
  yahooFillLastClose_(result);   // v16.62: senaste avslutade session har close=NULL hos Yahoo
  yahooHoleFill_(ticker, result, true);   // v16.68: hela staplar tomma mitt i serien
  var quote = result.indicators.quote[0];
  var closes=quote.close||[],highs=quote.high||[],lows=quote.low||[],vols=quote.volume||[],opens=quote.open||[];
  var clean = { closes:[], highs:[], lows:[], vols:[], dates:[], opens:[] };   // v16.76: + opens
  var ts = result.timestamp || [];
  for (var i = 0; i < closes.length; i++) {
    if (closes[i] != null && highs[i] != null && lows[i] != null) {
      clean.closes.push(closes[i]); clean.highs.push(highs[i]);
      clean.lows.push(lows[i]); clean.vols.push(vols[i]||0);
      clean.opens.push(opens[i] != null ? opens[i] : null);   // v16.76: for Oppn% (andring fran oppning)
      clean.dates.push(yhDay_(ts[i]));   // v16.70: for RS-linjen (datum mot SPY)
    }
  }
  return clean;
}
function yahooFillLastClose_(result) {
  try {
    var q = result && result.indicators && result.indicators.quote && result.indicators.quote[0];
    var ts = result && result.timestamp, m = (result && result.meta) || {};
    if (!q || !ts || !ts.length || !q.close) return false;
    YFILL_STATS_.checked++;
    var i = ts.length - 1;
    if (!m.regularMarketTime) return false;
    var mt = new Date(m.regularMarketTime * 1000);
    var metaDate = Utilities.formatDate(mt, "America/New_York", "yyyy-MM-dd");
    var metaHHmm = Number(Utilities.formatDate(mt, "America/New_York", "HHmm"));
    var barDate  = Utilities.formatDate(new Date(ts[i] * 1000), "America/New_York", "yyyy-MM-dd");
    var price = Number(m.regularMarketPrice);
    var hi = q.high ? q.high[i] : null, lo = q.low ? q.low[i] : null;
    var filled = false;
    if ((q.close[i] === null || q.close[i] === undefined) &&
        barDate === metaDate && metaHHmm >= 1600 && price > 0 && hi != null && lo != null) {
      q.close[i] = price;
      if (q.volume && (q.volume[i] === null || q.volume[i] === undefined) && m.regularMarketVolume) q.volume[i] = m.regularMarketVolume;
      YFILL_STATS_.filled++;
      filled = true;
    }
    // Avslutad session men den senaste anvandbara stapeln ar INTE den sessionen
    // (stapeln saknas helt, eller close gick inte att komplettera) -> en session gammal.
    var lastOk = (q.close[i] !== null && q.close[i] !== undefined) ? barDate : "";
    if (metaHHmm >= 1600 && lastOk !== metaDate) {
      YFILL_STATS_.stale++;
      if (YFILL_STATS_.staleList.length < 10) YFILL_STATS_.staleList.push(m.symbol || "?");
    }
    return filled;
  } catch (e) {
    Logger.log("yahooFillLastClose_ fel (ignoreras): " + e.message);
    return false;
  }
}
function yahooHoleFill_(ticker, result, needHL) {
  var out = { holes: [], unfilledIdx: [] };
  try {
    var q = result && result.indicators && result.indicators.quote && result.indicators.quote[0];
    var ts = (result && result.timestamp) || [];
    if (!q || !q.close || ts.length < 2) return out;
    var T = String(ticker).trim().toUpperCase(), cache = null, cal = null, calDone = false;
    for (var i = 0; i < ts.length - 1; i++) {
      if (q.close[i] !== null && q.close[i] !== undefined) continue;
      var d = Utilities.formatDate(new Date(ts[i] * 1000), "America/New_York", "yyyy-MM-dd");
      // v16.69: NULL pa en dag da borsen var stangd (index som ^VIX) ar inget hal
      if (!calDone) { cal = yhCalendar_(); calDone = true; }
      if (cal && !cal[d]) { YH_STATS_.nontrade++; continue; }
      YH_STATS_.holes++; YH_STATS_.dates[d] = (YH_STATS_.dates[d] || 0) + 1; out.holes.push(d);
      cache = cache || yhLoadCache_();
      var key = T + "|" + d, e = cache[key], bar = null, kind = "";
      if (e && e.c > 0 && (!needHL || (e.h > 0 && e.l > 0))) { bar = e; kind = "cache"; }
      else {
        var own = yhOwnClose_(T, d), ib = yhIntraday_(T), b = ib ? ib[d] : null;
        if (own > 0 && b) bar = { o: b.o, h: Math.max(b.h, own), l: Math.min(b.l, own), c: own, v: b.v, src: "egen+tim" };
        else if (own > 0) bar = { o: own, h: own, l: own, c: own, v: 0, src: "egen" };
        else if (b) bar = { o: b.o, h: b.h, l: b.l, c: b.c, v: b.v, src: "tim" };
        if (bar) {
          cache[key] = bar;
          YH_NEW_.push([d, T, bar.o, bar.h, bar.l, bar.c, bar.v, bar.src,
                        Utilities.formatDate(new Date(), "UTC", "yyyy-MM-dd HH:mm")]);
          kind = bar.src === "tim" ? "tim" : "egen";
        }
      }
      if (!bar) {
        // v16.69: timstaplarna finns och tacker dagen, men inte en enda affar -> ingen handel
        var im = YH_INTRA_[T], first = null;
        if (im) for (var k in im) if (first === null || k < first) first = k;
        if (im && first !== null && d >= first) { YH_STATS_.notrade++; YH_STATS_.holes--; YH_STATS_.dates[d]--; out.holes.pop(); continue; }
        YH_STATS_.unfilled++; out.unfilledIdx.push(i);
        if (YH_STATS_.unfilledList.length < 10) YH_STATS_.unfilledList.push(T + " " + d);
        continue;
      }
      if (kind === "cache") YH_STATS_.cache++; else if (kind === "tim") YH_STATS_.intra++; else YH_STATS_.own++;
      q.close[i] = bar.c;
      if (q.open)   q.open[i]   = bar.o;
      if (q.high)   q.high[i]   = bar.h;
      if (q.low)    q.low[i]    = bar.l;
      if (q.volume) q.volume[i] = bar.v;
    }
  } catch (e) { Logger.log("yahooHoleFill_ " + ticker + " fel (ignoreras): " + e.message); }
  return out;
}
function yhIntraday_(ticker) {
  if (YH_INTRA_.hasOwnProperty(ticker)) return YH_INTRA_[ticker];
  var map = null;
  try {
    var url = "https://query1.finance.yahoo.com/v8/finance/chart/" + encodeURIComponent(ticker) +
              "?range=1y&interval=1h&includePrePost=false&events=";   // 1y: tacker SMA200-fonstret
    var resp = UrlFetchApp.fetch(url, { muteHttpExceptions: true, headers: { "User-Agent": "Mozilla/5.0", "Accept": "application/json" } });
    if (resp.getResponseCode() === 200) {
      var r = JSON.parse(resp.getContentText()).chart.result[0];
      var ts = r.timestamp || [], q = (r.indicators && r.indicators.quote && r.indicators.quote[0]) || {};
      map = {};
      for (var i = 0; i < ts.length; i++) {
        var c = q.close ? q.close[i] : null;
        if (c === null || c === undefined) continue;
        var dt = new Date(ts[i] * 1000);
        var hm = Number(Utilities.formatDate(dt, "America/New_York", "HHmm"));
        if (hm < 930 || hm >= 1600) continue;
        var d = Utilities.formatDate(dt, "America/New_York", "yyyy-MM-dd");
        var h = (q.high && q.high[i] != null) ? q.high[i] : c, l = (q.low && q.low[i] != null) ? q.low[i] : c;
        var o = (q.open && q.open[i] != null) ? q.open[i] : c, v = (q.volume && q.volume[i]) || 0;
        var b = map[d];
        if (!b) map[d] = { o: o, h: h, l: l, c: c, v: v };
        else { if (h > b.h) b.h = h; if (l < b.l) b.l = l; b.c = c; b.v += v; }
      }
    }
  } catch (e) { map = null; Logger.log("yhIntraday_ " + ticker + " fel (ignoreras): " + e.message); }
  YH_INTRA_[ticker] = map;
  Utilities.sleep(200);
  return map;
}
function calcMetrics(ohlcv) {
  var closes=ohlcv.closes,highs=ohlcv.highs,lows=ohlcv.lows,n=closes.length,price=closes[n-1];
  var ema5=calcEMA(closes,FILTERS.EMA_FAST),ema10=calcEMA(closes,FILTERS.EMA_MID);
  var ema20=calcEMA(closes,FILTERS.EMA_SLOW),sma50=calcSMA(closes,FILTERS.SMA_TREND);
  var sma150=calcSMA(closes,FILTERS.SMA_MID),sma200=calcSMA(closes,FILTERS.SMA_LONG);
  var sma20=calcSMA(closes,20);   // v16.98: Price_Data kol 26 (bredd: % over SMA20)
  var sma50old=calcSMA(closes.slice(0,n-FILTERS.SMA50_RISING_DAYS),FILTERS.SMA_TREND);
  var sma50Rising=(sma50!==null&&sma50old!==null)?sma50>sma50old:false;
  var atr14=calcATR(highs,lows,closes,FILTERS.ATR_PERIOD);
  var adr20=calcADR(highs,lows,FILTERS.ADR_PERIOD);
  // v16.115: dagsspann % (hogsta/lagsta - 1) senaste dagen och max av de tva senaste (frusen kurs = uppkopt)
  var spann1=(n>=1&&lows[n-1]>0)?(highs[n-1]/lows[n-1]-1)*100:null;
  var spann2=(spann1!==null&&n>=2&&lows[n-2]>0)?Math.max(spann1,(highs[n-2]/lows[n-2]-1)*100):null;
  var extensionATR=(atr14&&atr14>0)?Math.abs(price-ema10)/atr14:999;   // Price_Data kol 12 (oforandrad)
  // v16.70: Ext10 EXAKT som Swing Data: |pris-EMA10|/EMA10*100 / (ATR14 Wilder/pris*100)
  var atrW=calcATRWilder(highs,lows,closes,FILTERS.ATR_PERIOD);
  var ext10=(atrW&&atrW>0&&ema10&&ema10>0)?(Math.abs(price-ema10)/ema10)/(atrW/price):999;
  // v16.72: Ext50 EXAKT som Swing Data: |pris-SMA50|/SMA50*100 / (ATR14 Wilder/pris*100)
  var ext50=(atrW&&atrW>0&&sma50&&sma50>0)?(Math.abs(price-sma50)/sma50)/(atrW/price):999;
  var weekly=aggregateWeekly(ohlcv);
  var tightData=calcTightConsolidation(weekly,atr14,price);
  var relVol=calcRelVol(ohlcv.vols);
  // v16.76: oppningskurs senaste session + 52 veckors high/low (252 staplar)
  var open=(ohlcv.opens&&ohlcv.opens.length===n&&ohlcv.opens[n-1]>0)?ohlcv.opens[n-1]:null;
  var hi52=null,lo52=null;
  for(var q=Math.max(0,n-252);q<n;q++){if(hi52===null||highs[q]>hi52)hi52=highs[q];if(lo52===null||lows[q]<lo52)lo52=lows[q];}
  var volToday=(ohlcv.vols&&ohlcv.vols.length===n)?ohlcv.vols[n-1]:null;   // v16.77
  return { open:open,hi52:hi52,lo52:lo52,volToday:volToday,price:price,ema5:ema5,ema10:ema10,ema20:ema20,sma20:sma20,sma50:sma50,sma150:sma150,sma200:sma200,
    sma50Rising:sma50Rising,sma50old:sma50old,atr14:atr14,adr20:adr20,extensionATR:extensionATR,atrW:atrW,ext10:ext10,ext50:ext50,
    tight:tightData.tight,tightReason:tightData.reason,relVol:relVol,spann1:spann1,spann2:spann2 };   // v16.115
}
function calcDollarVol(stock,ohlcv) {
  var n=ohlcv.closes.length;
  if(n>=10){var sum=0;for(var i=n-10;i<n;i++)sum+=ohlcv.vols[i]*ohlcv.closes[i];var avg=sum/10;if(avg>0)return avg;}
  return(stock.avg10||0)*(stock.price||0);
}
function rsSignals_(ohlcv, m) {
  try {
    var r = rsNewHighInfo_(ohlcv, FILTERS.ACT_RSNH_LOOKBACK, 1);   // v16.82: bara dagens stapel (= MBH:s screener villkor 14/15)
    m.rsSig = r.found ? (r.triangle ? "RS BEFORE PRICE" : "RS HIGH") : "";
    m.rsAgo = r.found ? r.barsAgo : -1;
    var bench = actBench_(), c = ohlcv.closes, d = ohlcv.dates || [], n = c.length, ema = null, a = 2 / 21, last = null;
    for (var i = 0; i < n; i++) {
      var b = bench[d[i]]; if (!(b > 0) || !(c[i] > 0)) continue;
      var rs = c[i] / b; ema = (ema === null) ? rs : a * rs + (1 - a) * ema; last = rs;
    }
    m.rsEma = (ema === null) ? "" : (last > ema ? "JA" : "NEJ");
    var h = ohlcv.highs, l = ohlcv.lows, k = h.length;
    if (k >= 2 && m.hi52 !== null && m.lo52 !== null) {
      var w = [];
      if (h[k - 1] >= m.hi52) w.push("HIGH");
      if (l[k - 1] <= m.lo52) w.push("LOW");
      m.w52 = w.join("+");
    }
    m.did = did_(ohlcv.highs, ohlcv.lows, ohlcv.highs.length);   // v16.124
    m.hv = (ohlcv.vols && ohlcv.vols.length === ohlcv.closes.length) ? hv1y_(ohlcv.closes, ohlcv.vols, ohlcv.closes.length) : "";   // v16.123
  } catch (e) { Logger.log("rsSignals_ fel: " + e.message); }
}
function rsNewHighInfo_(ohlcv, lookback, within, benchOpt) {
  var out = { found: false, triangle: false, barsAgo: -1, label: "", err: "" };
  try {
    var bench = benchOpt || actBench_();
    var c = ohlcv.closes, h = ohlcv.highs, d = ohlcv.dates || [], n = c.length;
    if (!d.length) { out.err = "datum saknas"; return out; }
    var rs = new Array(n);
    for (var i = 0; i < n; i++) { var b = bench[d[i]]; rs[i] = (b > 0) ? c[i] / b : NaN; }
    for (var t = n - 1; t >= Math.max(0, n - within); t--) {
      var from = t - lookback + 1;
      if (from < 0) { if (!out.err) out.err = "for kort historik"; break; }
      if (isNaN(rs[t])) continue;
      var maxRs = -Infinity, maxH = -Infinity;
      for (var j = from; j <= t; j++) { if (!isNaN(rs[j]) && rs[j] > maxRs) maxRs = rs[j]; if (h[j] > maxH) maxH = h[j]; }
      if (rs[t] >= maxRs - 1e-12) {
        var tri = h[t] < maxH;
        if (!out.found) { out.found = true; out.barsAgo = n - 1 - t; out.triangle = tri; }
        else if (tri) out.triangle = true;
      }
    }
    if (out.found) out.label = (out.triangle ? "RS fore pris" : "RS ny topp") + " (" + (out.barsAgo === 0 ? "idag" : out.barsAgo + " d sedan") + ")";
  } catch (e) { out.err = e.message; }
  return out;
}
function hv1y_(c, v, n) {
  if (!c || !v || n < 3 || c.length < n || v.length < n) return "";
  if (!(c[n - 1] > c[n - 2]) || !(v[n - 1] > 0)) return "NEJ";
  var mx = -1, cnt = 0;
  for (var i = Math.max(1, n - 252); i < n - 1; i++) if (c[i] > c[i - 1] && v[i] > 0) { cnt++; if (v[i] > mx) mx = v[i]; }
  return (cnt > 0 && v[n - 1] > mx) ? "HV1Y" : "NEJ";
}
function calcEMA(closes,period) {
  if(closes.length<period)return null;
  var k=2/(period+1),val=0;
  for(var i=0;i<period;i++)val+=closes[i]; val=val/period;
  for(var i=period;i<closes.length;i++)val=closes[i]*k+val*(1-k);
  return val;
}
function calcATR(highs,lows,closes,period) {
  var n=closes.length; if(n<period+1)return null;
  var tr=[];
  for(var i=1;i<n;i++)tr.push(Math.max(highs[i]-lows[i],Math.abs(highs[i]-closes[i-1]),Math.abs(lows[i]-closes[i-1])));
  var recent=tr.slice(-period),sum=0;
  for(var i=0;i<recent.length;i++)sum+=recent[i];
  return sum/recent.length;
}
function calcATRWilder(highs,lows,closes,period) {
  var n=closes.length; if(n<period+1)return null;
  var tr=[highs[0]-lows[0]];
  for(var i=1;i<n;i++)tr.push(Math.max(highs[i]-lows[i],Math.abs(highs[i]-closes[i-1]),Math.abs(lows[i]-closes[i-1])));
  var a=0; for(var j=0;j<period;j++)a+=tr[j]; a=a/period;
  for(var k=period;k<n;k++)a=(a*(period-1)+tr[k])/period;
  return a;
}
function calcADR(highs,lows,period) {
  var n=highs.length; if(n<period)return null;
  var sum=0; for(var i=n-period;i<n;i++)sum+=highs[i]/lows[i];
  return((sum/period)-1)*100;
}
function calcSMA(closes,period) {
  if(closes.length<period)return null;
  var sum=0; for(var i=closes.length-period;i<closes.length;i++)sum+=closes[i];
  return sum/period;
}
function calcTightConsolidation(weekly, dailyAtr14, currentPrice) {
  var wc=weekly.closes,wh=weekly.highs,wl=weekly.lows,wo=weekly.opens,n=wc.length;
  if (n<3) return {tight:false,reason:"For lite veckodata"};
  var WkC=wc[n-1],WkC1=wc[n-2],WkC2=wc[n-3],WkH=wh[n-1],WkH1=wh[n-2],WkH2=wh[n-3];
  var WkL=wl[n-1],WkL1=wl[n-2],WkL2=wl[n-3],WkO2=wo[n-3];
  var weeklyAtr=dailyAtr14*Math.sqrt(5),tol=weeklyAtr/(currentPrice*2);
  var tc1=Math.abs(WkC-WkC1)/WkC1<=tol,tc2=Math.abs(WkC1-WkC2)/WkC2<=tol,tc3=Math.abs(WkC-WkC2)/WkC2<=tol;
  var condTightClose=tc1&&tc2&&tc3;
  var th1=Math.abs(WkH-WkH1)/WkH1<=tol,th2=Math.abs(WkH1-WkH2)/WkH2<=tol,condTightHigh=th1&&th2;
  var tl1=Math.abs(WkL-WkL1)/WkL1<=tol,tl2=Math.abs(WkL1-WkL2)/WkL2<=tol,condTightLow=tl1&&tl2;
  var condFirstCandle=false,rangeW2=WkH2-WkL2,rangeW1=WkH1-WkL1;
  if(WkC2>=WkO2){var bW2=WkC2-WkO2;var wT=(WkH2-WkC2)+(WkO2-WkL2);condFirstCandle=(wT>2*bW2)||(rangeW2<rangeW1);}
  else{var bW2=WkO2-WkC2;var wT=(WkH2-WkO2)+(WkC2-WkL2);condFirstCandle=(wT>2*bW2)||(rangeW2<rangeW1);}
  var condition16=condTightClose&&(condTightHigh||condTightLow)&&condFirstCandle;
  var maxPct=FILTERS.TIGHT_CLOSE_DIFF_PCT;
  var condCloseDiff=(Math.abs(WkC1-WkC2)/WkC2<=maxPct)&&(Math.abs(WkC-WkC2)/WkC2<=maxPct);
  var tight=condition16||condCloseDiff;
  var reason="";
  if(condition16)reason="3W tight (close+high/low+base)";else if(condCloseDiff)reason="3W tight (close diff <5%)";
  return {tight:tight,reason:reason};
}
function aggregateWeekly(ohlcv) {
  var closes=ohlcv.closes,highs=ohlcv.highs,lows=ohlcv.lows,vols=ohlcv.vols,n=closes.length;
  var weeks = { opens:[],highs:[],lows:[],closes:[],vols:[] };
  var i = n - 1;
  while (i >= 0) {
    var wStart=Math.max(0,i-4),wHigh=highs[wStart],wLow=lows[wStart],wVol=0;
    for (var j=wStart;j<=i;j++){if(highs[j]>wHigh)wHigh=highs[j];if(lows[j]<wLow)wLow=lows[j];wVol+=vols[j];}
    weeks.opens.unshift(closes[wStart]);weeks.closes.unshift(closes[i]);
    weeks.highs.unshift(wHigh);weeks.lows.unshift(wLow);weeks.vols.unshift(wVol);
    i = wStart - 1;
  }
  return weeks;
}
function calcRelVol(vols) {
  var n=vols.length,rvPeriod=FILTERS.RELVOL_PERIOD;
  if(n<rvPeriod+1)return null;
  var todayVol=vols[n-1],sum=0;
  for(var i=n-rvPeriod-1;i<n-1;i++)sum+=vols[i];
  var sma50vol=sum/rvPeriod; if(sma50vol===0)return null;
  return todayVol/sma50vol;
}
function did_(h, l, n) {
  if (!h || !l || n < 3 || h.length < n || l.length < n) return "";
  var in1 = h[n - 1] < h[n - 2] && l[n - 1] > l[n - 2], in2 = h[n - 2] < h[n - 3] && l[n - 2] > l[n - 3];
  return (in1 && in2) ? "JA" : "NEJ";
}
function priceRowValues_(date, ticker, m, dollarVol) {
  return [date,ticker,fmtD(m.price),fmtD(m.ema5),fmtD(m.ema10),fmtD(m.ema20),
    fmtD(m.sma50),fmtD(m.sma150),fmtD(m.sma200),fmtD(m.atr14),fmtPct(m.adr20),
    m.extensionATR.toFixed(3),m.sma50Rising?"JA":"NEJ",fmtM(dollarVol),
    m.tight?"JA":"NEJ"].concat(pdExtra_(m));
}
function pdExtra_(m) {
  function x(v) { return (v === null || v === undefined || isNaN(v) || v >= 999) ? "" : Number(v.toFixed(3)); }
  return [fmtD(m.open), x(m.ext10), x(m.ext50), fmtD(m.hi52), fmtD(m.lo52), (m.volToday > 0 ? m.volToday : ""),
          m.rsSig || "", (m.rsAgo === undefined || m.rsAgo === null || m.rsAgo < 0) ? "" : m.rsAgo, m.rsEma || "", m.w52 || "", (m.sma20 > 0 ? fmtD(m.sma20) : ""), x(m.spann1), x(m.spann2), m.hv || "", m.did || ""];   // v16.123: + HVol   // v16.115   // v16.81, v16.98: + SMA20
}
function kortHist_(m) {
  m.tight = false; m.sma50Rising = false; m.hi52 = null; m.lo52 = null;
  m.rsSig = ""; m.rsAgo = -1; m.rsEma = ""; m.w52 = ""; m.hv = ""; m.did = "";
  return m;
}
function fmtD(v){return v!==null&&v!==undefined?Number(v.toFixed(4)):"";}
function fmtPct(v){return v!==null&&v!==undefined?v.toFixed(2)+"%":"--";}
function fmtM(n){if(!n||isNaN(n))return"--";if(n>=1e9)return"$"+(n/1e9).toFixed(1)+"B";if(n>=1e6)return"$"+(n/1e6).toFixed(1)+"M";return"$"+(n/1e3).toFixed(0)+"K";}
function yhDay_(t) { return new Date(t * 1000).toISOString().substring(0, 10); }
