document.addEventListener("DOMContentLoaded", async () => {
  const $ = MarketPulse.$;
  let chart = null;
  const fmt = value => "₹" + Number(value).toLocaleString("en-IN", {minimumFractionDigits:2, maximumFractionDigits:2});
  async function refreshHome() {
    try {
      const data = await MarketPulse.apiRequest("/market/indices/");
      const nifty = data.results?.find(item => item.symbol === "NIFTY50");
      if (!nifty) throw new Error(data.errors?.[0]?.error || "Nifty quote unavailable.");
      $("#homeNiftyValue").textContent = fmt(nifty.price);
      $("#homeNiftyChange").textContent = `${nifty.change >= 0 ? "↗ +" : "↘ "}${nifty.change.toFixed(2)} (${nifty.changePct >= 0 ? "+" : ""}${nifty.changePct.toFixed(2)}%)`;
      $("#homeNiftyChange").style.color = nifty.changePct >= 0 ? "#28e6a2" : "#ff7187";
      $("#homeQuoteTimestamp").textContent = `Latest Yahoo candle: ${new Date(nifty.timestamp).toLocaleString()}`;
      $("#homeTrendText").textContent = nifty.changePct >= 0 ? "Positive vs previous close" : "Negative vs previous close";
      $("#homeMarketSignal").textContent = nifty.changePct >= 0 ? "Up vs previous close" : "Down vs previous close";
      $("#homeDataBadge").innerHTML = '<span class="sr-status-dot"></span> YAHOO FINANCE';
    } catch (error) {
      $("#homeNiftyValue").textContent = "Unavailable";
      $("#homeNiftyChange").textContent = "Yahoo Finance quote unavailable";
      $("#homeDataDisclaimer").textContent = error.message + " · No demo price is substituted.";
    }
    try {
      const data = await MarketPulse.apiRequest("/market/indices/history/?symbol=NIFTY50&period=1d&interval=5m");
      const points = data.results || [];
      if (!points.length) throw new Error("No intraday index candles are available.");
      if (chart) chart.destroy();
      chart = MarketPulse.createLineChart($("#homeIndexChart"),
        points.map(point => new Date(point.timestamp).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})),
        [{label:"Nifty 50 · Yahoo Finance 5-minute close",data:points.map(point=>point.close),
          borderColor:"#28e6a2",backgroundColor:"rgba(40,230,162,.12)",fill:true}]);
    } catch (error) {
      $("#homeTrendText").textContent = `Intraday chart unavailable: ${error.message}`;
    }
  }
  await refreshHome();
  window.setInterval(refreshHome, 30000);
});
