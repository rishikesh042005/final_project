
document.addEventListener("DOMContentLoaded", async () => {
  await MarketPulse.loadApiStocks();
  const {
    INDEXES, STOCKS, $, money, trendClass,
    changeHTML, stockIdentity, sampleSeries, createLineChart
  } = MarketPulse;

  $("#indexCards").innerHTML = INDEXES.map(index => `
    <article class="card">
      <div class="stat-label">${index.name}<span>↗</span></div>
      <div class="stat-value mono">
        ${index.price.toLocaleString("en-IN", {minimumFractionDigits: 2})}
      </div>
      <div class="stat-foot ${trendClass(index.pct)}">
        ${index.change > 0 ? "▲" : "▼"} ${Math.abs(index.change).toFixed(2)}
        (${index.pct > 0 ? "+" : ""}${index.pct.toFixed(2)}%)
        <span class="muted">demo</span>
      </div>
    </article>
  `).join("");

  const predictions = [STOCKS[0], STOCKS[2], STOCKS[4]];

  $("#predictionSnapshot").innerHTML = predictions.map((stock, index) => `
    <div class="list-row">
      ${stockIdentity(stock)}
      <div class="price-block">
        <strong>${money(stock.price * (index === 1 ? 1.018 : index === 2 ? 0.992 : 1.011))}</strong>
        <small class="${index === 2 ? "negative" : "positive"}">
          ${index === 2 ? "Bearish" : "Bullish"} demo
        </small>
      </div>
    </div>
  `).join("");

  const movers = [...STOCKS]
    .sort((a, b) => b.changePct - a.changePct)
    .slice(0, 5);

  $("#moversTable").innerHTML = movers.map(stock => `
    <tr>
      <td>${stockIdentity(stock)}</td>
      <td class="align-right mono">${money(stock.price)}</td>
      <td class="align-right">${changeHTML(stock.changePct)}</td>
    </tr>
  `).join("");

  const trending = [STOCKS[3], STOCKS[5], STOCKS[7], STOCKS[8]];

  $("#trendingList").innerHTML = trending.map(stock => `
    <div class="list-row">
      ${stockIdentity(stock)}
      <div class="price-block">
        <strong>${money(stock.price)}</strong>
        <small>${changeHTML(stock.changePct)}</small>
      </div>
      <button class="table-action" data-add="${stock.symbol}"
        aria-label="Add ${stock.symbol} to watchlist">＋</button>
    </div>
  `).join("");

  $("#trendingList").addEventListener("click", event => {
    const button = event.target.closest("[data-add]");
    if (button) MarketPulse.addToWatchlist(button.dataset.add);
  });

  let chart;

  function drawChart(range = "1D") {
    const count = range === "1D" ? 24 :
                  range === "1W" ? 30 :
                  range === "1M" ? 34 : 36;

    const labels = Array.from({length: count}, (_, i) =>
      range === "1D"
        ? `${String(Math.floor(i / 2) + 9).padStart(2, "0")}:${i % 2 ? "30" : "00"}`
        : range === "1W"
        ? `Day ${i + 1}`
        : range === "1M"
        ? `Day ${i + 1}`
        : `Period ${i + 1}`
    );

    const prices = sampleSeries(STOCKS[0], count).map((value, i) =>
      Number((24800 + (value - STOCKS[0].price) * 0.65 + i * 2).toFixed(2))
    );

    if (chart) chart.destroy();

    chart = createLineChart(
      $("#dashboardChart"),
      labels,
      [{
        label: "Illustrative market index",
        data: prices,
        borderColor: "#25c685",
        backgroundColor: "#25c68518",
        fill: true
      }]
    );
  }

  $("#dashboardRanges").addEventListener("click", event => {
    const button = event.target.closest("button[data-range]");
    if (!button) return;

    $("#dashboardRanges .active")?.classList.remove("active");
    button.classList.add("active");
    drawChart(button.dataset.range);
  });

  drawChart();
});
