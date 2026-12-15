
document.addEventListener("DOMContentLoaded", async () => {
  // Load local stock data, but don't let a failure stop the Market page.
  try {
    await MarketPulse.loadApiStocks();
  } catch (error) {
    console.warn("Could not load API stock data:", error);
  }

  const {
    STOCKS,
    $,
    $$,
    money,
    trendClass,
    changeHTML,
    stockIdentity,
    escapeHTML,
    apiRequest,
    addToWatchlist
  } = MarketPulse;

  let page = 1;
  let pageSize = 20;
  let pages = 1;
  let total = STOCKS.length;
  let sortKey = "symbol";
  let sortDirection = 1;
  let requestSerial = 0;
  let searchTimer;
  let detailChart = null;
  let currentRows = [];
  let selectedSymbol = null;

  const savedSearch = localStorage.getItem("stockriz-search");

  if (savedSearch) {
    $("#marketSearch").value = savedSearch;
    localStorage.removeItem("stockriz-search");
  }

  // MARKET SUMMARY CARDS
  $("#marketStats").innerHTML = `
    <article class="card">
      <div class="stat-label">Nifty 50 · Yahoo Finance</div>
      <div class="stat-value mono" id="niftyValue">—</div>
      <div class="stat-foot" id="niftyChange">Loading latest quote…</div>
    </article>

    <article class="card">
      <div class="stat-label">Sensex · Yahoo Finance</div>
      <div class="stat-value mono" id="sensexValue">—</div>
      <div class="stat-foot" id="sensexChange">Loading latest quote…</div>
    </article>

    <article class="card">
      <div class="stat-label">Listed stocks</div>
      <div class="stat-value" id="universeTotal">—</div>
      <div class="stat-foot muted">Exchange directory</div>
    </article>

    <article class="card">
      <div class="stat-label">Current results</div>
      <div class="stat-value" id="visibleTotal">—</div>
      <div class="stat-foot muted">Matching search</div>
    </article>
  `;

  // LOAD NIFTY AND SENSEX
  async function loadIndices() {
    try {
      const data = await apiRequest("/market/indices/");
      const results = Array.isArray(data.results) ? data.results : [];

      const nifty = results.find(x => x.symbol === "NIFTY50");
      const sensex = results.find(x => x.symbol === "SENSEX");

      [
        [nifty, "#niftyValue", "#niftyChange"],
        [sensex, "#sensexValue", "#sensexChange"]
      ].forEach(([quote, valueSelector, changeSelector]) => {
        if (!quote) return;

        $(valueSelector).textContent = money(quote.price);

        const change = Number(quote.change || 0);
        const changePct = Number(quote.changePct || 0);

        $(changeSelector).textContent =
          `${change >= 0 ? "+" : ""}${change.toFixed(2)} ` +
          `(${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%) · ` +
          `${quote.timestamp ? new Date(quote.timestamp).toLocaleTimeString() : "Latest available"}`;

        $(changeSelector).className =
          `stat-foot ${trendClass(changePct)}`;
      });

      if (!nifty) {
        $("#niftyChange").textContent = "Nifty quote unavailable";
      }

      if (!sensex) {
        $("#sensexChange").textContent = "Sensex quote unavailable";
      }

    } catch (error) {
      $("#niftyChange").textContent =
        `Yahoo quote unavailable: ${error.message}`;

      $("#sensexChange").textContent =
        "Index quote unavailable";
    }
  }

  // RENDER MARKET TABLE
  function renderRows(rows) {
    $("#marketRows").innerHTML = rows.map(stock => {
      const hasQuote =
        Number(stock.price) > 0 &&
        Boolean(stock.quoteTimestamp);

      const time = hasQuote
        ? new Date(stock.quoteTimestamp).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit"
          })
        : "";

      return `
        <tr
          data-select="${escapeHTML(stock.symbol)}"
          tabindex="0"
          role="button"
          aria-label="View ${escapeHTML(stock.name || stock.symbol)}"
        >
          <td>
            ${stockIdentity(stock)}
            <small class="muted">
              ${escapeHTML(stock.exchange || "")}
            </small>
          </td>

          <td class="mono">
            ${
              hasQuote
                ? money(stock.price) +
                  `<small class="muted quote-time">Yahoo · ${time}</small>`
                : '<span class="muted">Quote unavailable</span>'
            }
          </td>

          <td>
            ${
              hasQuote
                ? `${changeHTML(stock.changePct)}
                   <small class="muted">
                     (${Number(stock.change || 0) >= 0 ? "+" : ""}${Number(stock.change || 0).toFixed(2)})
                   </small>`
                : '<span class="muted">—</span>'
            }
          </td>

          <td class="mono">
            ${
              hasQuote
                ? Number(stock.volume || 0).toLocaleString("en-IN")
                : "—"
            }
          </td>

          <td>
            <button
              class="table-action"
              data-add="${escapeHTML(stock.symbol)}"
              type="button"
            >
              ＋ Add
            </button>
          </td>
        </tr>
      `;
    }).join("");

    $("#marketEmpty").hidden = rows.length > 0;
  }

  // SORT TABLE ROWS
  function renderSortedRows() {
    let rows = [...currentRows];

    if (sortKey) {
      rows.sort((a, b) => {
        const x = a[sortKey] ?? "";
        const y = b[sortKey] ?? "";

        const comparison =
          typeof x === "number" && typeof y === "number"
            ? x - y
            : String(x).localeCompare(String(y));

        return comparison * sortDirection;
      });
    }

    renderRows(rows);
  }

  // LOAD STOCK DIRECTORY AND QUOTES
  async function loadPage() {
    const serial = ++requestSerial;

    const query = $("#marketSearch").value.trim();
    const exchange = $("#exchangeFilter").value;

    $("#universeStatus").textContent =
      "Loading exchange directory…";

    try {
      const params = new URLSearchParams({
        q: query,
        exchange,
        page: String(page),
        page_size: String(pageSize)
      });

      const data = await apiRequest(`/stocks/?${params}`);

      if (serial !== requestSerial) return;

      total = Number(data.total || 0);
      pages = Number(data.pages || 1);

      // Display directory results immediately.
      currentRows = Array.isArray(data.results)
        ? data.results
        : [];

      renderSortedRows();

      $("#universeTotal").textContent =
        Number(
          data.universe?.total_imported || total
        ).toLocaleString("en-IN");

      $("#visibleTotal").textContent =
        total.toLocaleString("en-IN");

      $("#stockCount").textContent =
        `${total.toLocaleString("en-IN")} stocks`;

      $("#pageInfo").textContent =
        `Page ${data.page || page} of ${pages} · ` +
        `${total.toLocaleString("en-IN")} matches`;

      $("#prevPage").disabled = page <= 1;
      $("#nextPage").disabled = page >= pages;

      $("#universeStatus").textContent =
        `${data.universe?.message || "Exchange directory loaded."} ` +
        "Fetching latest available Yahoo Finance quotes…";

      // Fetch live quotes separately.
      // Use directory symbols such as RELIANCE, TCS and INFY.
      const symbols = currentRows
        .map(stock => stock.symbol)
        .filter(Boolean)
        .slice(0, 20);

      if (symbols.length > 0) {
        try {
          const quoteData = await apiRequest(
            `/stocks/quotes/?symbols=${encodeURIComponent(symbols.join(","))}`
          );

          if (serial !== requestSerial) return;

          const quotes = new Map(
            (quoteData.results || []).map(quote => [
              quote.symbol,
              quote
            ])
          );

          currentRows = currentRows.map(stock => {
            const quote = quotes.get(stock.symbol);

            if (!quote) return stock;

            const updated = {
              ...stock,
              ...quote,
              quoteTimestamp: quote.timestamp,
              quoteSource: quote.source,
              isDemo: false
            };

            const known = STOCKS.find(
              item => item.symbol === stock.symbol
            );

            if (known) {
              Object.assign(known, updated);
            }

            return updated;
          });

          renderSortedRows();

          const errCount = Array.isArray(quoteData.errors) ? quoteData.errors.length : 0;
          if (quotes.size === 0 && errCount > 0) {
            $("#universeStatus").textContent =
              `Directory loaded; Yahoo Finance quotes unavailable: ${quoteData.errors[0].error || "upstream error"}`;
          } else if (errCount > 0) {
            $("#universeStatus").textContent =
              `Exchange directory loaded. Updated ${quotes.size} quotes (${errCount} unavailable).`;
          } else {
            $("#universeStatus").textContent =
              "Exchange directory loaded. Latest available Yahoo Finance quotes updated.";
          }

        } catch (quoteError) {
          if (serial !== requestSerial) return;

          $("#universeStatus").textContent =
            `Directory loaded; some live quotes are unavailable. ${quoteError.message}`;
        }
      }

    } catch (error) {
      if (serial !== requestSerial) return;

      // Use local sample data if the backend is unavailable.
      const fallback = STOCKS.filter(stock =>
        (
          stock.symbol + " " + stock.name
        ).toLowerCase().includes(query.toLowerCase()) &&
        (
          exchange === "ALL" ||
          stock.exchange === exchange
        )
      );

      currentRows = fallback.slice(0, pageSize);

      renderRows(currentRows);

      total = fallback.length;
      pages = 1;

      $("#universeTotal").textContent =
        total.toLocaleString("en-IN");

      $("#visibleTotal").textContent =
        total.toLocaleString("en-IN");

      $("#stockCount").textContent =
        `${total} sample stocks`;

      $("#universeStatus").textContent =
        `Backend unavailable; sample directory only. ${error.message}`;

      $("#pageInfo").textContent =
        `Sample results: ${total}`;

      $("#prevPage").disabled = true;
      $("#nextPage").disabled = true;
    }
  }

  // SEARCH
  $("#marketSearch").addEventListener("input", () => {
    clearTimeout(searchTimer);
    page = 1;

    searchTimer = setTimeout(() => {
      loadPage();
    }, 250);
  });

  // EXCHANGE FILTER
  $("#exchangeFilter").addEventListener("change", () => {
    page = 1;
    loadPage();
  });

  // PAGINATION
  $("#prevPage").addEventListener("click", () => {
    if (page > 1) {
      page--;
      loadPage();
    }
  });

  $("#nextPage").addEventListener("click", () => {
    if (page < pages) {
      page++;
      loadPage();
    }
  });

  // SORT BUTTONS
  $$("[data-sort]").forEach(button => {
    button.addEventListener("click", () => {
      const key = button.dataset.sort;

      sortDirection =
        sortKey === key ? -sortDirection : 1;

      sortKey = key;
      renderSortedRows();
    });
  });

  // TABLE CLICK EVENTS
  $("#marketRows").addEventListener("click", event => {
    const addButton = event.target.closest("[data-add]");

    if (addButton) {
      event.stopPropagation();
      addToWatchlist(addButton.dataset.add);
      return;
    }

    const row = event.target.closest("[data-select]");

    if (row) {
      showStock(row.dataset.select);
    }
  });

  // KEYBOARD ACCESSIBILITY
  $("#marketRows").addEventListener("keydown", event => {
    if (
      (event.key === "Enter" || event.key === " ") &&
      event.target.matches("tr[data-select]")
    ) {
      event.preventDefault();
      showStock(event.target.dataset.select);
    }
  });

  // OPEN STOCK DETAILS
  async function showStock(symbol) {
    selectedSymbol = symbol;

    const stock =
      currentRows.find(item => item.symbol === symbol) ||
      STOCKS.find(item => item.symbol === symbol) ||
      { symbol, name: symbol };

    $("#stockDetail").hidden = false;

    $("#detailTitle").textContent =
      `${stock.name} (${stock.symbol})`;

    $("#detailMeta").textContent =
      `${stock.exchange || "Exchange"} · Yahoo ticker ` +
      `${stock.yahooTicker || stock.yahoo_ticker || symbol + ".NS"}`;

    $("#detailHistoryStatus").textContent =
      "Fetching latest available Yahoo Finance intraday candles…";

    $("#detailHistory").innerHTML = "";

    $("#detailStats").innerHTML = `
      <article class="card">
        <div class="stat-label">Latest Yahoo quote</div>
        <div class="stat-value">
          ${stock.price ? money(stock.price) : "Loading…"}
        </div>
        <div class="stat-foot muted">
          ${
            stock.quoteTimestamp
              ? new Date(stock.quoteTimestamp).toLocaleString()
              : "Not yet fetched"
          }
        </div>
      </article>

      <article class="card">
        <div class="stat-label">Change vs previous close</div>
        <div class="stat-value">
          ${
            stock.price
              ? Number(stock.changePct || 0).toFixed(2) + "%"
              : "—"
          }
        </div>
        <div class="stat-foot muted">
          Yahoo Finance data
        </div>
      </article>
    `;

    $("#stockDetail").scrollIntoView({
      behavior: "smooth",
      block: "start"
    });

    await loadDetailChart();
  }

  // LOAD INTRADAY CHART AND STOCK QUOTE
  async function loadDetailChart() {
    if (!selectedSymbol) return;

    const symbol = selectedSymbol;

    const stock =
      currentRows.find(item => item.symbol === symbol) ||
      STOCKS.find(item => item.symbol === symbol) ||
      { symbol };

    const interval = $("#detailInterval").value;

    $("#detailHistoryStatus").textContent =
      `Loading Yahoo Finance ${interval} candles…`;

    try {
      const data = await apiRequest(
        `/stocks/${encodeURIComponent(symbol)}/intraday/` +
        `?period=${interval === "1m" ? "1d" : "5d"}&interval=${interval}`
      );

      if (selectedSymbol !== symbol) return;

      const points = Array.isArray(data.results)
        ? data.results
        : [];

      if (!points.length) {
        throw new Error("No intraday candles returned.");
      }

      const labels = points.map(point =>
        new Date(point.timestamp).toLocaleTimeString([], {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit"
        })
      );

      if (detailChart) {
        detailChart.destroy();
      }

      detailChart = MarketPulse.createLineChart(
        $("#detailChart"),
        labels,
        [{
          label: `${symbol} · ${interval} close`,
          data: points.map(point => point.close),
          borderColor: "#36c98f",
          backgroundColor: "rgba(54,201,143,.10)",
          fill: true
        }]
      );

      $("#detailHistory").innerHTML =
        points.slice(-20).reverse().map(point => `
          <tr>
            <td>${new Date(point.timestamp).toLocaleString()}</td>
            <td class="mono">${money(point.close)}</td>
            <td>${Number(point.volume || 0).toLocaleString("en-IN")}</td>
          </tr>
        `).join("");

      $("#detailHistoryStatus").textContent =
        `Source: ${data.source || "Yahoo Finance"}. ` +
        `Latest available candle ` +
        `${new Date(points[points.length - 1].timestamp).toLocaleString()}. ` +
        "Auto-refreshes about every 30 seconds while selected.";

      // Fetch the latest quote independently.
      try {
        const quoteData = await apiRequest(
          `/stocks/quotes/?symbols=${encodeURIComponent(symbol)}`
        );

        if (selectedSymbol !== symbol) return;

        const quote = quoteData.results?.[0];

        if (quote) {
          Object.assign(stock, quote, {
            quoteTimestamp: quote.timestamp
          });

          $("#detailStats").innerHTML = `
            <article class="card">
              <div class="stat-label">Latest Yahoo quote</div>
              <div class="stat-value">${money(quote.price)}</div>
              <div class="stat-foot muted">
                ${new Date(quote.timestamp).toLocaleString()}
              </div>
            </article>

            <article class="card">
              <div class="stat-label">Change vs previous close</div>
              <div class="stat-value">
                ${Number(quote.changePct || 0).toFixed(2)}%
              </div>
              <div class="stat-foot ${trendClass(quote.changePct)}">
                Yahoo Finance
              </div>
            </article>
          `;
        }

      } catch (quoteError) {
        console.warn("Detail quote unavailable:", quoteError);
      }

    } catch (error) {
      if (selectedSymbol !== symbol) return;

      if (detailChart) {
        detailChart.destroy();
        detailChart = null;
      }

      $("#detailHistoryStatus").textContent =
        `Intraday data unavailable: ${error.message}. ` +
        "Check the Yahoo ticker mapping or try another interval.";
    }
  }

  // DETAIL CONTROLS
  $("#detailInterval").addEventListener(
    "change",
    loadDetailChart
  );

  $("#refreshStockQuote").addEventListener(
    "click",
    loadDetailChart
  );

  $("#closeDetail").addEventListener("click", () => {
    $("#stockDetail").hidden = true;
    selectedSymbol = null;
  });

  // REFRESH EXCHANGE DIRECTORY
  $("#refreshUniverse").addEventListener("click", async () => {
    const button = $("#refreshUniverse");

    button.disabled = true;
    button.textContent = "Refreshing…";

    $("#universeStatus").textContent =
      "Refreshing NSE/BSE directory…";

    try {
      const result = await apiRequest(
        "/stocks/universe/refresh/",
        { method: "POST" }
      );

      $("#universeStatus").textContent =
        `${result.message} ` +
        `${JSON.stringify(result.counts || {})} ` +
        `${result.errors?.join(" | ") || ""}`;

      page = 1;
      await loadPage();

    } catch (error) {
      $("#universeStatus").textContent =
        `Listing refresh failed; saved directory retained. ${error.message}`;

    } finally {
      button.disabled = false;
      button.textContent = "↻ Refresh listings";
    }
  });

  // INITIAL PAGE LOAD
  await Promise.all([
    loadPage(),
    loadIndices()
  ]);

  // CHECK DIRECTORY UPDATE STATUS
  try {
    const status = await apiRequest(
      "/stocks/universe/status/"
    );

    const last = status.last_success
      ? new Date(status.last_success).getTime()
      : 0;

    const today = new Date().toISOString().slice(0, 10);

    if (
      (!last || Date.now() - last > 86400000) &&
      localStorage.getItem("stockriz-auto-refresh-date") !== today
    ) {
      localStorage.setItem(
        "stockriz-auto-refresh-date",
        today
      );

      $("#universeStatus").textContent =
        "Stock directory is stale; refreshing listings…";

      try {
        await apiRequest(
          "/stocks/universe/refresh/",
          { method: "POST" }
        );

        await loadPage();

      } catch (error) {
        console.warn("Automatic directory refresh failed:", error);
      }
    }

  } catch (error) {
    console.warn("Could not check directory status:", error);
  }

  // AUTOMATIC REFRESH EVERY 30 SECONDS
  window.setInterval(() => {
    loadPage();
    loadIndices();

    if (selectedSymbol) {
      loadDetailChart();
    }
  }, 30000);

});
