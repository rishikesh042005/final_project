document.addEventListener("DOMContentLoaded", async () => {
  await MarketPulse.loadApiStocks();
  await MarketPulse.syncSavedWatchlist();
  const { $, money, changeHTML, stockIdentity, apiRequest } = MarketPulse;
  let watchStocks = [];
  async function refreshQuotes() {
    const symbols = MarketPulse.getWatchlist();
    watchStocks = symbols.map(symbol => MarketPulse.stockBySymbol(symbol));
    if (symbols.length) {
      try {
        const data = await apiRequest(`/stocks/quotes/?symbols=${encodeURIComponent(symbols.slice(0,20).join(","))}`);
        const bySymbol = new Map((data.results||[]).map(q=>[q.symbol,q]));
        watchStocks = watchStocks.map(stock => Object.assign(stock, bySymbol.get(stock.symbol)||{}));
      } catch (_) {}
    }
    renderWatchlist();
  }
  function renderWatchlist() {
    const query = $("#watchSearch").value.trim().toLowerCase();
    const allStocks = watchStocks;
    const filteredStocks = allStocks.filter(stock => (stock.symbol+" "+stock.name).toLowerCase().includes(query));
    $("#watchCount").textContent = `${allStocks.length} asset${allStocks.length===1?"":"s"}`;
    $("#watchRows").innerHTML = filteredStocks.map(stock => `
      <tr><td>${stockIdentity(stock)}</td>
      <td class="mono">${stock.quoteTimestamp ? money(stock.price) : "Quote unavailable"}</td>
      <td>${stock.quoteTimestamp ? changeHTML(stock.changePct) : "—"}</td>
      <td class="mono">${stock.quoteTimestamp ? Number(stock.volume||0).toLocaleString("en-IN") : "—"}</td>
      <td><button class="table-action" data-remove="${stock.symbol}">× Remove</button></td></tr>`).join("");
    $("#watchEmpty").hidden = filteredStocks.length>0;
    $("#watchRows").closest(".table-wrap").hidden = filteredStocks.length===0;
    $("#watchStats").innerHTML = `
      <article class="card"><div class="stat-label">Saved assets</div><div class="stat-value">${allStocks.length}</div><div class="stat-foot muted">Stored in this browser</div></article>
      <article class="card"><div class="stat-label">Positive latest movers</div><div class="stat-value positive">${allStocks.filter(s=>s.quoteTimestamp&&s.changePct>0).length}</div><div class="stat-foot muted">Yahoo Finance quote</div></article>
      <article class="card"><div class="stat-label">Negative latest movers</div><div class="stat-value negative">${allStocks.filter(s=>s.quoteTimestamp&&s.changePct<0).length}</div><div class="stat-foot muted">Yahoo Finance quote</div></article>
      <article class="card"><div class="stat-label">Quote source</div><div class="stat-value" style="font-size:20px">Yahoo Finance</div><div class="stat-foot muted">Latest available · refreshes every 30 seconds</div></article>`;
  }
  $("#watchSearch").addEventListener("input", renderWatchlist);
  $("#watchRows").addEventListener("click", async event => {
    const button=event.target.closest("[data-remove]");
    if(button){await MarketPulse.removeFromWatchlist(button.dataset.remove);await refreshQuotes();}
  });
  window.addEventListener("watchlistchange", refreshQuotes);
  window.addEventListener("storage", refreshQuotes);
  await refreshQuotes();
  window.setInterval(refreshQuotes,30000);
});
