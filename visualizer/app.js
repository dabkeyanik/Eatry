const state = {
  overview: null,
  chain: null,
  selectedChainSlug: null,
  selectedCrawlId: null,
  selectedDealIndex: null,
  selectedRawIndex: 0,
};

const chainListEl = document.getElementById("chain-list");
const statChainsEl = document.getElementById("stat-chains");
const statDealsEl = document.getElementById("stat-deals");
const chainTitleEl = document.getElementById("chain-title");
const crawlSelectEl = document.getElementById("crawl-select");
const dealListEl = document.getElementById("deal-list");
const dealCountPillEl = document.getElementById("deal-count-pill");
const rawSourceTabsEl = document.getElementById("raw-source-tabs");
const rawSourceDetailEl = document.getElementById("raw-source-detail");
const dealJsonEl = document.getElementById("deal-json");
const crawlJsonEl = document.getElementById("crawl-json");
const refreshButtonEl = document.getElementById("refresh-button");

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }
  return response.json();
}

async function loadOverview() {
  state.overview = await fetchJson("/api/overview");
  renderOverview();

  const preferredChain = state.overview.chains.find((chain) => chain.deal_count > 0) || state.overview.chains[0];
  if (preferredChain) {
    await loadChain(preferredChain.slug);
  }
}

async function loadChain(chainSlug, crawlId = null) {
  state.selectedChainSlug = chainSlug;
  state.selectedCrawlId = crawlId;
  state.selectedDealIndex = null;
  state.selectedRawIndex = 0;

  const query = crawlId ? `?crawl_id=${encodeURIComponent(crawlId)}` : "";
  state.chain = await fetchJson(`/api/chains/${encodeURIComponent(chainSlug)}${query}`);

  if (state.chain.normalized && state.chain.normalized.deals.length > 0) {
    state.selectedDealIndex = 0;
  }

  renderOverview();
  renderChain();
}

function renderOverview() {
  if (!state.overview) {
    return;
  }

  statChainsEl.textContent = String(state.overview.total_chains);
  statDealsEl.textContent = String(state.overview.total_deals);

  chainListEl.innerHTML = "";
  state.overview.chains.forEach((chain) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chain-item";
    if (chain.slug === state.selectedChainSlug) {
      button.classList.add("active");
    }
    button.innerHTML = `
      <div class="chain-item-top">
        <span class="chain-item-name">${escapeHtml(chain.name)}</span>
        <span class="pill">${chain.deal_count} deals</span>
      </div>
      <div class="chain-item-meta">
        Latest crawl: ${escapeHtml(chain.latest_crawl_id || "none")}<br>
        Raw snapshots: ${chain.raw_crawl_count}
      </div>
    `;
    button.addEventListener("click", () => {
      loadChain(chain.slug);
    });
    chainListEl.appendChild(button);
  });
}

function renderChain() {
  if (!state.chain) {
    return;
  }

  chainTitleEl.textContent = state.chain.chain_name;

  renderCrawlSelect();
  renderDeals();
  renderRawSources();
  renderJsonPanels();
}

function renderCrawlSelect() {
  crawlSelectEl.innerHTML = "";
  const crawls = state.chain.available_crawls || [];
  crawls.forEach((crawl) => {
    const option = document.createElement("option");
    option.value = crawl.crawl_id;
    option.textContent = `${crawl.crawl_id} • ${crawl.deal_count} deals`;
    if (crawl.crawl_id === state.chain.selected_crawl_id) {
      option.selected = true;
    }
    crawlSelectEl.appendChild(option);
  });

  crawlSelectEl.onchange = () => {
    const value = crawlSelectEl.value;
    loadChain(state.selectedChainSlug, value);
  };
}

function renderDeals() {
  const deals = state.chain.normalized?.deals || [];
  dealCountPillEl.textContent = `${deals.length} deals`;
  dealListEl.innerHTML = "";

  if (deals.length === 0) {
    const empty = document.createElement("div");
    empty.className = "raw-source-detail empty-state";
    empty.textContent = "No parsed deals for this crawl. Raw sources may still be useful.";
    dealListEl.appendChild(empty);
    dealJsonEl.textContent = "No parsed deals in this crawl.";
    return;
  }

  deals.forEach((deal, index) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "deal-card";
    if (index === state.selectedDealIndex) {
      card.classList.add("active");
    }

    const chips = [
      deal.price_text || "No price",
      `Confidence: ${deal.confidence || "unknown"}`,
      deal.source_name || "Unknown source",
    ]
      .filter(Boolean)
      .map((chip) => `<span class="deal-chip">${escapeHtml(chip)}</span>`)
      .join("");

    card.innerHTML = `
      <div class="deal-card-top">
        <div class="deal-card-title">${escapeHtml(deal.title || "Untitled deal")}</div>
      </div>
      <div class="deal-card-summary">${escapeHtml(truncate(deal.summary || deal.offer_text || "", 260))}</div>
      <div class="deal-chip-row">${chips}</div>
      <div class="deal-card-meta">
        Fetched: ${escapeHtml(deal.fetched_at || "unknown")}
      </div>
    `;
    card.addEventListener("click", () => {
      state.selectedDealIndex = index;
      renderDeals();
      renderJsonPanels();
    });
    dealListEl.appendChild(card);
  });
}

function renderRawSources() {
  const sources = state.chain.raw_sources || [];
  rawSourceTabsEl.innerHTML = "";

  if (sources.length === 0) {
    rawSourceDetailEl.className = "raw-source-detail empty-state";
    rawSourceDetailEl.textContent = "No raw sources found for this crawl.";
    return;
  }

  sources.forEach((source, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tab-button";
    if (index === state.selectedRawIndex) {
      button.classList.add("active");
    }
    button.textContent = source.source_name;
    button.addEventListener("click", () => {
      state.selectedRawIndex = index;
      renderRawSources();
    });
    rawSourceTabsEl.appendChild(button);
  });

  const source = sources[state.selectedRawIndex] || sources[0];
  rawSourceDetailEl.className = "raw-source-detail";
  rawSourceDetailEl.innerHTML = `
    <div class="raw-card">
      <h4>${escapeHtml(source.source_name)}</h4>
      <div class="source-meta">
        Source URL: ${escapeHtml(source.source_url || "n/a")}<br>
        Final URL: ${escapeHtml(source.final_url || "n/a")}<br>
        Saved at: ${escapeHtml(source.saved_at || "n/a")}<br>
        Content type: ${escapeHtml(source.content_type || "n/a")}
      </div>
      <div class="raw-actions">
        <a class="raw-link" href="${source.raw_url}" target="_blank" rel="noreferrer">Open raw source</a>
      </div>
      <pre class="code-block">${escapeHtml(source.preview || "")}</pre>
    </div>
  `;
}

function renderJsonPanels() {
  const deals = state.chain.normalized?.deals || [];
  const selectedDeal = deals[state.selectedDealIndex] || null;
  dealJsonEl.textContent = selectedDeal ? JSON.stringify(selectedDeal, null, 2) : "Select a parsed deal card.";
  crawlJsonEl.textContent = state.chain.normalized
    ? JSON.stringify(state.chain.normalized, null, 2)
    : "No normalized payload found for this chain.";
}

function truncate(text, maxLength) {
  if (text.length <= maxLength) {
    return text;
  }
  return `${text.slice(0, maxLength - 1)}…`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

refreshButtonEl.addEventListener("click", async () => {
  await loadOverview();
});

loadOverview().catch((error) => {
  chainTitleEl.textContent = "Failed to load viewer";
  crawlJsonEl.textContent = error.message;
});
