document.addEventListener("DOMContentLoaded", async () => {
  await MarketPulse.loadApiStocks();
  const {STOCKS,$,money,createLineChart,apiRequest}=MarketPulse;
  const stockSelect=$("#analysisStock");
  stockSelect.innerHTML=STOCKS.map(stock=>`<option value="${stock.symbol}">${stock.symbol} — ${stock.name}</option>`).join("");
  stockSelect.value=STOCKS.some(s=>s.symbol==="RELIANCE")?"RELIANCE":STOCKS[0]?.symbol||"";
  let chart=null;
  async function renderAnalysis(){
    const symbol=stockSelect.value, range=$("#analysisRange").value;
    const config=range==="1D"?{period:"1d",interval:"5m"}:range==="1W"?{period:"5d",interval:"15m"}:{period:"1mo",interval:"60m"};
    $("#analysisSignals").textContent="Fetching Yahoo Finance data…";
    $("#indicatorCards").innerHTML="";
    try{
      const [intraday,indicatorResponse,quoteResponse]=await Promise.all([
        apiRequest(`/stocks/${encodeURIComponent(symbol)}/intraday/?period=${config.period}&interval=${config.interval}`),
        apiRequest(`/stocks/${encodeURIComponent(symbol)}/indicators/`),
        apiRequest(`/stocks/quotes/?symbols=${encodeURIComponent(symbol)}`)
      ]);
      const points=intraday.results||[], indicators=indicatorResponse.indicators||{}, quote=quoteResponse.results?.[0];
      if(!points.length)throw new Error("No Yahoo Finance candles are available for this ticker and interval.");
      const prices=points.map(p=>Number(p.close));
      const moving=prices.map((_,i)=>{const w=prices.slice(Math.max(0,i-6),i+1);return Number((w.reduce((a,b)=>a+b,0)/w.length).toFixed(2));});
      const rsi=indicators.rsi14,macd=indicators.macd,sma20=indicators.sma20;
      $("#indicatorCards").innerHTML=`
        <article class="card"><div class="stat-label">Latest Yahoo quote</div><div class="stat-value">${quote?money(quote.price):money(prices.at(-1))}</div><div class="stat-foot muted">${quote?new Date(quote.timestamp).toLocaleString():"Latest chart candle"}</div></article>
        <article class="card"><div class="stat-label">Relative Strength Index (14)</div><div class="stat-value">${rsi==null?"Unavailable":rsi.toFixed(2)}</div><div class="stat-foot muted">Calculated from daily Yahoo closes</div></article>
        <article class="card"><div class="stat-label">MACD</div><div class="stat-value">${macd==null?"Unavailable":macd.toFixed(4)}</div><div class="stat-foot muted">Daily Yahoo history</div></article>
        <article class="card"><div class="stat-label">SMA 20</div><div class="stat-value mono">${sma20==null?"Unavailable":money(sma20)}</div><div class="stat-foot muted">Daily Yahoo history</div></article>`;
      const labels=points.map(p=>new Date(p.timestamp).toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}));
      if(chart)chart.destroy();
      chart=MarketPulse.createLineChart($("#analysisChart"),labels,[
        {label:`Yahoo Finance ${config.interval} close`,data:prices,borderColor:"#65a8ff",backgroundColor:"#65a8ff12",fill:true},
        {label:"7-candle moving average",data:moving,borderColor:"#f3c969",fill:false}
      ]);
      const trend=prices.at(-1)>=moving.at(-1);
      $("#analysisSignals").innerHTML=`
        <div class="list-row"><span><strong>Short-term price vs moving average</strong><small class="muted" style="display:block">Based on selected intraday interval</small></span><span class="signal-tag ${trend?"bullish":"bearish"}">${trend?"Above":"Below"}</span></div>
        <div class="list-row"><span><strong>RSI (14)</strong><small class="muted" style="display:block">Daily candles · Yahoo Finance</small></span><strong>${rsi==null?"—":rsi.toFixed(2)}</strong></div>
        <div class="list-row"><span><strong>MACD</strong><small class="muted" style="display:block">Daily candles · Yahoo Finance</small></span><strong>${macd==null?"—":macd.toFixed(4)}</strong></div>
        <p class="card-note">Source: Yahoo Finance via yfinance. Latest candle: ${new Date(points.at(-1).timestamp).toLocaleString()}. Indicators are descriptive, not trading recommendations.</p>`;
    }catch(error){
      $("#indicatorCards").innerHTML=`<article class="card"><div class="stat-label">Yahoo Finance data</div><div class="stat-value">Unavailable</div><div class="stat-foot muted">${error.message}</div></article>`;
      $("#analysisSignals").textContent="No sample values have been substituted. Check the Yahoo ticker mapping or try another stock/time window.";
      if(chart){chart.destroy();chart=null;}
    }
  }
  $("#refreshAnalysis").addEventListener("click",renderAnalysis);
  stockSelect.addEventListener("change",renderAnalysis);
  $("#analysisRange").addEventListener("change",renderAnalysis);
  await renderAnalysis();
  window.setInterval(renderAnalysis,30000);
});
