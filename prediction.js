document.addEventListener("DOMContentLoaded", async () => {
  await MarketPulse.loadApiStocks();
  const {STOCKS,$,money,trendClass,createLineChart,apiRequest}=MarketPulse;
  const stockSelect=$("#predictionStock");
  stockSelect.innerHTML=STOCKS.map(stock=>`<option value="${stock.symbol}">${stock.symbol} — ${stock.name}</option>`).join("");
  stockSelect.value=STOCKS.some(s=>s.symbol==="RELIANCE")?"RELIANCE":STOCKS[0]?.symbol||"";
  let chart=null;
  async function generatePrediction(){
    const symbol=stockSelect.value, days=Number($("#predictionHorizon").value);
    const button=$("#runPrediction");button.disabled=true;button.textContent="Fetching Yahoo Finance data…";
    $("#predictionExplanation").textContent="Loading the latest available quote and historical data from Yahoo Finance…";
    try{
      const [quoteResponse,prediction,history]=await Promise.all([
        apiRequest(`/stocks/quotes/?symbols=${encodeURIComponent(symbol)}`),
        apiRequest("/predictions/",{method:"POST",body:JSON.stringify({symbol,horizonDays:days})}),
        apiRequest(`/stocks/${encodeURIComponent(symbol)}/history/?period=1y`)
      ]);
      const quote=quoteResponse.results?.[0];
      if(!quote)throw new Error(quoteResponse.errors?.[0]?.error||"Yahoo Finance latest quote unavailable.");
      const points=history.results||[];
      if(points.length<2)throw new Error("Yahoo Finance did not return enough historical prices for the chart.");
      const latest=Number(quote.price),ref=Number(prediction.referencePrice),predicted=Number(prediction.predictedPrice),pct=Number(prediction.changePercent);
      window.__predictionSymbol = symbol;
      const signal=pct>0.35?"Bullish":pct< -0.35?"Bearish":"Neutral";
      $("#predictionMetrics").innerHTML=`
        <article class="card"><div class="stat-label">Latest Yahoo quote</div><div class="stat-value mono">${money(latest)}</div><div class="stat-foot muted">${new Date(quote.timestamp).toLocaleString()}</div></article>
        <article class="card"><div class="stat-label">Model reference close</div><div class="stat-value mono">${money(ref)}</div><div class="stat-foot muted">Latest daily historical close</div></article>
        <article class="card"><div class="stat-label">Hypothetical model price</div><div class="stat-value mono">${money(predicted)}</div><div class="stat-foot ${trendClass(pct)}">${pct>0?"+":""}${pct.toFixed(2)}% scenario</div></article>
        <article class="card"><div class="stat-label">Scenario direction</div><div class="stat-value">${signal}</div><div class="stat-foot muted">${days} trading-day horizon</div></article>`;
      const historicalPrices=points.map(p=>Number(p.price));
      const labels=points.map(p=>new Date(p.timestamp).toLocaleDateString());
      const historical=historicalPrices.concat(Array(days).fill(null));
      const forecast=Array(Math.max(0,historicalPrices.length-1)).fill(null)
        .concat([historicalPrices[historicalPrices.length-1]]);
      for(let i=1;i<=days;i++){
        labels.push(`T+${i}`);
        forecast.push(Number((ref+(predicted-ref)*i/days).toFixed(2)));
      }
      if(chart)chart.destroy();
      chart=createLineChart($("#predictionChart"),labels,[
        {label:"Yahoo Finance historical close",data:historical,borderColor:"#65a8ff",backgroundColor:"#65a8ff12",fill:true},
        {label:"Experimental model scenario",data:forecast,borderColor:pct>=0?"#25c685":"#ff647c",borderDash:[6,5],spanGaps:false,fill:false}
      ]);
      $("#modelEvaluation").innerHTML=`
        <div class="metric"><span>Mean absolute error (MAE)</span><strong>${prediction.mae==null?"Unavailable":money(prediction.mae)}</strong></div>
        <div class="metric"><span>Root mean squared error (RMSE)</span><strong>${prediction.rmse==null?"Unavailable":money(prediction.rmse)}</strong></div>`;
      $("#predictionExplanation").innerHTML=`<div class="signal-card"><div class="signal-top"><strong>${symbol}</strong><span class="signal-tag ${signal.toLowerCase()}">${signal} scenario</span></div><div class="signal-price mono">${money(predicted)}</div><p class="muted">${prediction.message||"Experimental model output."}</p><p class="muted">Latest Yahoo quote: ${money(latest)} at ${new Date(quote.timestamp).toLocaleString()}. Model reference close: ${money(ref)}.</p></div>`;
    }catch(error){
      $("#predictionMetrics").innerHTML=`<article class="card"><div class="stat-label">Live data / forecast</div><div class="stat-value">Unavailable</div><div class="stat-foot muted">${error.message}</div></article>`;
      $("#predictionExplanation").textContent=`Could not generate a data-backed scenario: ${error.message}. No sample price has been substituted.`;
      if(chart){chart.destroy();chart=null;}
    }finally{button.disabled=false;button.textContent="Refresh data & generate scenario ↗";}
  }
  $("#runPrediction").addEventListener("click",generatePrediction);
  stockSelect.addEventListener("change",generatePrediction);
  $("#predictionHorizon").addEventListener("change",generatePrediction);
  await generatePrediction();
  async function refreshQuoteOnly(){
    const symbol=window.__predictionSymbol;
    if(!symbol)return;
    try{
      const data=await apiRequest(`/stocks/quotes/?symbols=${encodeURIComponent(symbol)}`);
      const quote=data.results?.[0];
      if(!quote)return;
      const first=$("#predictionMetrics .card");
      if(first)first.innerHTML=`<div class="stat-label">Latest Yahoo quote</div><div class="stat-value mono">${money(quote.price)}</div><div class="stat-foot muted">${new Date(quote.timestamp).toLocaleString()}</div>`;
    }catch(_){}
  }
  window.setInterval(refreshQuoteOnly,30000);
});
