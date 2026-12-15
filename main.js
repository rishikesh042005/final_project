
/* Shared StockRiz data and utilities. Demo values remain the offline fallback. */

const API_BASE = window.STOCKRIZ_API_BASE || (
  ["5500", "5501"].includes(window.location.port)
    ? "http://127.0.0.1:8000/api"
    : `${window.location.origin}/api`
);

let apiCsrf = "";

/* API REQUEST WITH TIMEOUT */
async function apiRequest(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();

  if (method !== "GET" && method !== "HEAD" && !apiCsrf) {
    try {
      const csrfResponse = await fetch(`${API_BASE}/csrf/`, {
        credentials: "include",
        signal: AbortSignal.timeout(10000)
      });

      const csrfData = await csrfResponse.json();
      apiCsrf = csrfData.csrfToken || "";
    } catch (error) {
      console.warn("Could not obtain CSRF token:", error.message);
    }
  }

  const headers = { ...(options.headers || {}) };

  if (options.body) {
    headers["Content-Type"] = "application/json";
  }

  if (apiCsrf) {
    headers["X-CSRFToken"] = apiCsrf;
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      method,
      headers,
      credentials: "include",
      signal: controller.signal
    });

    const result = await response.json().catch(() => ({}));

    if (result.csrfToken) {
      apiCsrf = result.csrfToken;
    }

    if (!response.ok) {
      throw new Error(
        result.error || `Request failed (${response.status})`
      );
    }

    return result;

  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error(`API request timed out: ${path}`);
    }

    throw error;

  } finally {
    clearTimeout(timeout);
  }
}

/* LOAD API STOCKS WITHOUT BLOCKING PAGE INITIALIZATION */
async function loadApiStocks() {
  try {
    const allStocks = [];
    let page = 1;
    let pages = 1;

    do {
      const data = await apiRequest(
        `/stocks/?page=${page}&page_size=5000`
      );

      if (Array.isArray(data.results)) {
        allStocks.push(...data.results);
      }

      pages = Math.max(1, Number(data.pages || 1));
      page++;

    } while (page <= pages && page <= 10);

    if (allStocks.length) {
      STOCKS.splice(
        0,
        STOCKS.length,
        ...allStocks.map((stock, index) => ({
          ...stock,
          volume: Number(stock.volume || 0) >= 1000000
            ? `${(Number(stock.volume) / 1000000).toFixed(2)}M`
            : String(stock.volume || 0),
          seed: index * 3 + 5
        }))
      );

      window.dispatchEvent(new Event("stockdataready"));
    }

    return allStocks;

  } catch (error) {
    console.info(
      "StockRiz API unavailable; using built-in demonstration data.",
      error.message
    );

    return [];
  }
}

/* SYNC SAVED WATCHLIST */
async function syncSavedWatchlist() {
  try {
    const data = await apiRequest("/watchlist/");

    if (Array.isArray(data.results)) {
      saveWatchlist(data.results.map(stock => stock.symbol));
    }

    return true;

  } catch (error) {
    console.warn("Watchlist sync unavailable:", error.message);
    return false;
  }
}

/* DEMONSTRATION STOCK DATA */
const STOCKS = [
  {symbol:"RELIANCE",name:"Reliance Industries",price:1468.35,change:18.45,changePct:1.27,volume:"4.82M",seed:5},
  {symbol:"TCS",name:"Tata Consultancy Services",price:3924.10,change:-22.30,changePct:-0.56,volume:"1.18M",seed:9},
  {symbol:"INFY",name:"Infosys",price:1582.75,change:14.20,changePct:0.91,volume:"3.76M",seed:12},
  {symbol:"HDFCBANK",name:"HDFC Bank",price:1765.50,change:7.85,changePct:0.45,volume:"5.03M",seed:15},
  {symbol:"ICICIBANK",name:"ICICI Bank",price:1284.60,change:-9.15,changePct:-0.71,volume:"2.44M",seed:20},
  {symbol:"ITC",name:"ITC Limited",price:431.25,change:3.65,changePct:0.85,volume:"6.91M",seed:23},
  {symbol:"WIPRO",name:"Wipro",price:286.80,change:-2.40,changePct:-0.83,volume:"2.06M",seed:28},
  {symbol:"LT",name:"Larsen & Toubro",price:3548.90,change:31.70,changePct:0.90,volume:"0.86M",seed:32},
  {symbol:"SBIN",name:"State Bank of India",price:812.40,change:5.90,changePct:0.73,volume:"4.15M",seed:36},
  {symbol:"BHARTIARTL",name:"Bharti Airtel",price:1898.20,change:-11.50,changePct:-0.60,volume:"1.73M",seed:40}
];

const INDEXES = [
  {symbol:"NIFTY 50",name:"Nifty 50",price:24856.50,change:126.35,pct:0.51},
  {symbol:"SENSEX",name:"BSE Sensex",price:81408.15,change:342.80,pct:0.42},
  {symbol:"BANK NIFTY",name:"Bank Nifty",price:51240.70,change:-108.25,pct:-0.21},
  {symbol:"NIFTY IT",name:"Nifty IT",price:42185.30,change:284.10,pct:0.68}
];

/* DOM HELPERS */
const $ = (selector, root = document) =>
  root.querySelector(selector);

const $$ = (selector, root = document) =>
  [...root.querySelectorAll(selector)];

/* FORMATTING */
const money = value =>
  "₹" + Number(value).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });

const signed = value =>
  `${value > 0 ? "+" : ""}${Number(value).toFixed(2)}%`;

const trendClass = value =>
  value > 0 ? "positive" : value < 0 ? "negative" : "neutral";

const escapeHTML = value =>
  String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[character]));

/* STOCK HELPERS */
function stockBySymbol(symbol) {
  return STOCKS.find(stock => stock.symbol === symbol) || STOCKS[0];
}

function iconFor(symbol) {
  return String(symbol || "").slice(0, 2);
}

function stockIdentity(stock) {
  return `
    <div class="stock-name">
      <span class="ticker-icon">${escapeHTML(iconFor(stock.symbol))}</span>
      <span>
        <strong>${escapeHTML(stock.symbol)}</strong>
        <small>${escapeHTML(stock.name)}</small>
      </span>
    </div>
  `;
}

function changeHTML(percent) {
  return `<span class="change ${trendClass(percent)}">${signed(percent)}</span>`;
}

/* WATCHLIST */
function getWatchlist() {
  try {
    const saved = JSON.parse(
      localStorage.getItem("marketpulse-watchlist")
    );

    return Array.isArray(saved)
      ? saved.filter(symbol =>
          STOCKS.some(stock => stock.symbol === symbol)
        )
      : ["RELIANCE", "INFY", "HDFCBANK"];

  } catch {
    return ["RELIANCE", "INFY", "HDFCBANK"];
  }
}

function saveWatchlist(list) {
  localStorage.setItem(
    "marketpulse-watchlist",
    JSON.stringify([...new Set(list)])
  );

  window.dispatchEvent(new Event("watchlistchange"));
}

async function addToWatchlist(symbol) {
  const list = getWatchlist();

  if (list.includes(symbol)) {
    showToast(`${symbol} is already in your watchlist.`);
    return;
  }

  list.push(symbol);
  saveWatchlist(list);

  try {
    await apiRequest("/watchlist/", {
      method: "POST",
      body: JSON.stringify({ symbol })
    });
  } catch (_) {
    /* Browser watchlist remains available when signed out. */
  }

  showToast(`${symbol} added to watchlist.`);
}

async function removeFromWatchlist(symbol) {
  saveWatchlist(
    getWatchlist().filter(item => item !== symbol)
  );

  try {
    await apiRequest(
      `/watchlist/?symbol=${encodeURIComponent(symbol)}`,
      { method: "DELETE" }
    );
  } catch (_) {
    /* Browser watchlist remains available when signed out. */
  }

  showToast(`${symbol} removed from watchlist.`);
}

/* TOAST */
function showToast(message) {
  const element = $("#toast");
  if (!element) return;

  element.textContent = message;
  element.classList.add("show");

  clearTimeout(window.__toastTimer);

  window.__toastTimer = setTimeout(() => {
    element.classList.remove("show");
  }, 2400);
}

/* SAMPLE CHART DATA */
function sampleSeries(stock, count = 36, scale = 1) {
  return Array.from({ length: count }, (_, index) => {
    const wave =
      Math.sin((index + stock.seed) * 0.7) * stock.price * 0.006;

    const drift =
      index / (count - 1) * stock.price * 0.04;

    const fluctuation =
      Math.cos(index * 1.4 + stock.seed) * stock.price * 0.003;

    return Number(
      (
        (stock.price * 0.94) +
        drift +
        wave +
        fluctuation
      ).toFixed(2)
    ) * scale;
  });
}

/* CHART DEFAULTS */
function chartDefaults() {
  return {
    responsive: true,
    maintainAspectRatio: false,

    interaction: {
      intersect: false,
      mode: "index"
    },

    plugins: {
      legend: {
        labels: {
          color: "#91a1b3",
          usePointStyle: true,
          boxWidth: 7,
          font: { family: "Inter", size: 11 }
        }
      },

      tooltip: {
        backgroundColor: "#111c29",
        borderColor: "#2a3a4d",
        borderWidth: 1,
        titleColor: "#e7edf5",
        bodyColor: "#c4d0dd"
      }
    },

    scales: {
      x: {
        ticks: {
          color: "#718398",
          maxTicksLimit: 8,
          font: { size: 10 }
        },
        grid: { color: "#202d3b55" }
      },

      y: {
        ticks: {
          color: "#718398",
          font: { size: 10 },
          callback: value =>
            "₹" + Number(value).toLocaleString("en-IN")
        },
        grid: { color: "#202d3b" }
      }
    }
  };
}

/* LINE CHART */
function createLineChart(canvas, labels, datasets) {
  if (!window.Chart || !canvas) return null;

  const options = chartDefaults();

  return new Chart(canvas, {
    type: "line",
    data: { labels, datasets },

    options: {
      ...options,

      elements: {
        point: { radius: 0, hoverRadius: 4 },
        line: { borderWidth: 2, tension: 0.32 }
      },

      plugins: {
        ...options.plugins,

        legend: {
          display: datasets.length > 1,
          labels: options.plugins.legend.labels
        }
      }
    }
  });
}

/* SHARED NAVIGATION */
document.addEventListener("DOMContentLoaded", () => {
  const page = document.body.dataset.page;

  $$("[data-page]").forEach(link => {
    if (link.dataset.page === page) {
      link.classList.add("active");
    }
  });

  const toggle = $("#menuToggle");
  const navigation = $("#navLinks");

  if (toggle && navigation) {
    toggle.addEventListener("click", () => {
      const open = navigation.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  const search = $("#globalSearch");

  if (search) {
    search.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        localStorage.setItem("stockriz-search", search.value);
        location.href = "market.html";
      }
    });
  }
});

/* EXPORT SHARED FUNCTIONS */
window.MarketPulse = {
  STOCKS,
  INDEXES,
  $,
  $$,
  money,
  signed,
  trendClass,
  escapeHTML,
  stockBySymbol,
  stockIdentity,
  changeHTML,
  getWatchlist,
  saveWatchlist,
  addToWatchlist,
  removeFromWatchlist,
  showToast,
  sampleSeries,
  createLineChart,
  chartDefaults,
  apiRequest,
  loadApiStocks,
  syncSavedWatchlist
};
