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
const dealBreakdownEl = document.getElementById("deal-breakdown");
const dealEvaluationsEl = document.getElementById("deal-evaluations");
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
  const [chainData, evaluatedData] = await Promise.all([
    fetchJson(`/api/chains/${encodeURIComponent(chainSlug)}${query}`),
    fetchJson(`/api/evaluated/${encodeURIComponent(chainSlug)}`).catch(() => ({
      available: false,
      reason: "Evaluation endpoint unavailable",
      best: {},
      all: [],
    })),
  ]);
  state.chain = chainData;
  state.chain.evaluated = evaluatedData;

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
      humanDealType(deal.deal_type || "other"),
      deal.effective_price_amount != null
        ? `Effective ${formatCurrency(deal.effective_price_amount)}`
        : (deal.price_text || "No price"),
      `Confidence: ${deal.confidence || "unknown"}`,
      deal.deal_items?.length ? `${deal.deal_items.length} items` : null,
      deal.conditions?.length ? `${deal.conditions.length} conditions` : null,
    ]
      .filter(Boolean)
      .map((chip) => `<span class="deal-chip">${escapeHtml(chip)}</span>`)
      .join("");

    const flags = buildFlagPills(deal).join("");

    card.innerHTML = `
      <div class="deal-card-top">
        <div class="deal-card-title">${escapeHtml(deal.title || "Untitled deal")}</div>
      </div>
      <div class="deal-card-summary">${escapeHtml(truncate(deal.summary || deal.offer_text || "", 260))}</div>
      <div class="deal-chip-row">${chips}</div>
      ${flags ? `<div class="deal-flag-row">${flags}</div>` : ""}
      <div class="deal-card-meta">
        Source: ${escapeHtml(deal.source_name || "Unknown source")}<br>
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
  renderDealBreakdown(selectedDeal);
  renderDealEvaluations(selectedDeal);
  dealJsonEl.textContent = selectedDeal ? JSON.stringify(selectedDeal, null, 2) : "Select a parsed deal card.";
  crawlJsonEl.textContent = state.chain.normalized
    ? JSON.stringify(state.chain.normalized, null, 2)
    : "No normalized payload found for this chain.";
}

function renderDealEvaluations(deal) {
  const evaluated = state.chain?.evaluated;
  if (!deal) {
    dealEvaluationsEl.className = "deal-breakdown empty-state";
    dealEvaluationsEl.textContent = "Select a parsed deal card.";
    return;
  }
  if (!evaluated?.available) {
    dealEvaluationsEl.className = "deal-breakdown empty-state";
    dealEvaluationsEl.textContent = evaluated?.reason || "No evaluated ranking data available.";
    return;
  }

  const rows = (evaluated.all || []).filter((row) => row.deal_title === deal.title);
  const best = [];
  const globalBest = evaluated.best || {};
  if (globalBest.value?.deal_title === deal.title) {
    best.push(renderEvaluationCard("Best Value", globalBest.value));
  }
  if (globalBest.protein_per_dollar?.deal_title === deal.title) {
    best.push(renderEvaluationCard("Best Protein / Dollar", globalBest.protein_per_dollar));
  }
  if (globalBest.protein_per_calorie?.deal_title === deal.title) {
    best.push(renderEvaluationCard("Best Protein / Calorie", globalBest.protein_per_calorie));
  }

  const allRows = rows.length
    ? renderStructuredList(rows.map((row) => renderEvaluationRow(row)))
    : '<div class="muted-inline">No evaluated options stored for this deal yet.</div>';

  dealEvaluationsEl.className = "deal-breakdown";
  dealEvaluationsEl.innerHTML = `
    <div class="breakdown-section">
      <p class="eyebrow">Top Picks</p>
      ${best.length ? `<div class="evaluation-grid">${best.join("")}</div>` : '<div class="muted-inline">This deal is not currently the top-ranked option in any global category.</div>'}
    </div>
    <div class="breakdown-section">
      <p class="eyebrow">All Evaluated Options</p>
      ${allRows}
    </div>
  `;
}

function renderDealBreakdown(deal) {
  if (!deal) {
    dealBreakdownEl.className = "deal-breakdown empty-state";
    dealBreakdownEl.textContent = "Select a parsed deal card.";
    return;
  }

  const statRows = [
    breakdownStat("Deal Type", humanDealType(deal.deal_type || "other")),
    breakdownStat("Headline", formatMaybePrice(deal.headline_price_amount, deal.price_text)),
    breakdownStat("Effective", formatMaybePrice(deal.effective_price_amount, "Unknown")),
    breakdownStat("Min Purchase", formatMaybePrice(deal.min_purchase_amount, "None")),
    breakdownStat("Store Scope", humanStoreScope(deal.store_scope || "national")),
    breakdownStat("Confidence", deal.confidence || "unknown"),
  ].join("");

  const flags = buildFlagPills(deal).join("") || '<span class="muted-inline">No structured flags</span>';

  const dealItems = (deal.deal_items || []).length
    ? renderStructuredList(
        deal.deal_items.map((item) => {
          const parts = [
            `<strong>${escapeHtml(item.item_name_text || "Unknown item")}</strong>`,
            escapeHtml(humanItemRole(item.item_role || "unknown")),
          ];
          if (item.selection_group) {
            parts.push(`group ${escapeHtml(item.selection_group)}`);
          }
          if (item.discount_kind) {
            parts.push(escapeHtml(humanDiscountKind(item.discount_kind)));
          }
          if (item.benefit_price_amount != null) {
            parts.push(`benefit ${escapeHtml(formatCurrency(item.benefit_price_amount))}`);
          }
          if (item.notes) {
            parts.push(escapeHtml(item.notes));
          }
          return parts.join(" • ");
        }),
      )
    : '<div class="muted-inline">No structured deal items</div>';

  const conditions = (deal.conditions || []).length
    ? renderStructuredList(
        deal.conditions.map((condition) => {
          const parts = [
            `<strong>${escapeHtml(condition.display_text || condition.condition_type || "Condition")}</strong>`,
          ];
          if (condition.value_text) {
            parts.push(escapeHtml(condition.value_text));
          }
          if (condition.value_numeric != null && condition.unit) {
            parts.push(`${escapeHtml(String(condition.value_numeric))} ${escapeHtml(condition.unit)}`);
          }
          if (condition.raw_text) {
            parts.push(escapeHtml(truncate(condition.raw_text, 160)));
          }
          return parts.join(" • ");
        }),
      )
    : '<div class="muted-inline">No structured conditions</div>';

  dealBreakdownEl.className = "deal-breakdown";
  dealBreakdownEl.innerHTML = `
    <div class="breakdown-grid">
      ${statRows}
    </div>
    <div class="breakdown-section">
      <p class="eyebrow">Flags</p>
      <div class="deal-flag-row">${flags}</div>
    </div>
    <div class="breakdown-section">
      <p class="eyebrow">Discounted / Eligible Items</p>
      ${dealItems}
    </div>
    <div class="breakdown-section">
      <p class="eyebrow">Conditions</p>
      ${conditions}
    </div>
  `;
}

function breakdownStat(label, value) {
  return `
    <div class="breakdown-stat">
      <span class="breakdown-stat-label">${escapeHtml(label)}</span>
      <strong class="breakdown-stat-value">${escapeHtml(value)}</strong>
    </div>
  `;
}

function renderStructuredList(items) {
  return `<div class="structured-list">${items.map((item) => `<div class="structured-row">${item}</div>`).join("")}</div>`;
}

function buildFlagPills(deal) {
  const flagMap = [
    [deal.requires_app, "App only"],
    [deal.requires_loyalty, "Rewards"],
    [deal.requires_new_user, "New user"],
    [deal.one_time_use, "One-time"],
    [deal.equal_or_lesser_value, "Equal/lesser"],
    [deal.limited_time, "Limited time"],
    [deal.meal_deal, "Meal deal"],
    [deal.participating_locations_only, "Participating only"],
    [deal.excludes_delivery, "No delivery"],
  ];
  return flagMap
    .filter(([enabled]) => Boolean(enabled))
    .map(([, label]) => `<span class="deal-flag">${escapeHtml(label)}</span>`);
}

function renderEvaluationCard(label, row) {
  const stats = [
    row.estimated_out_of_pocket_amount != null ? formatCurrency(row.estimated_out_of_pocket_amount) : "Price n/a",
    row.total_protein_g != null ? `${trimNumber(row.total_protein_g)}g protein` : "Protein n/a",
    row.total_calories != null ? `${trimNumber(row.total_calories)} cal` : "Calories n/a",
  ];
  return `
    <div class="evaluation-card">
      <span class="evaluation-label">${escapeHtml(label)}</span>
      <strong class="evaluation-title">${escapeHtml(row.option_label)}</strong>
      <div class="evaluation-stats">${stats.map((stat) => `<span class="deal-chip">${escapeHtml(stat)}</span>`).join("")}</div>
      <div class="evaluation-metrics">
        ${metricPill("Value", row.value_score)}
        ${metricPill("Protein/$", row.protein_per_dollar)}
        ${metricPill("Protein/Cal", row.protein_per_calorie)}
      </div>
    </div>
  `;
}

function renderEvaluationRow(row) {
  const bits = [
    `<strong>${escapeHtml(row.option_label)}</strong>`,
    row.estimated_out_of_pocket_amount != null ? `out of pocket ${escapeHtml(formatCurrency(row.estimated_out_of_pocket_amount))}` : "out of pocket n/a",
    row.total_protein_g != null ? `${escapeHtml(trimNumber(row.total_protein_g))}g protein` : "protein n/a",
    row.total_calories != null ? `${escapeHtml(trimNumber(row.total_calories))} cal` : "calories n/a",
    row.protein_per_dollar != null ? `protein/$ ${escapeHtml(trimMetric(row.protein_per_dollar))}` : null,
    row.protein_per_calorie != null ? `protein/cal ${escapeHtml(trimMetric(row.protein_per_calorie))}` : null,
    row.value_score != null ? `value ${escapeHtml(trimMetric(row.value_score))}` : null,
    `complete ${escapeHtml(trimMetric(row.completeness_score))}`,
    `confidence ${escapeHtml(trimMetric(row.confidence_score))}`,
  ].filter(Boolean);
  return bits.join(" • ");
}

function metricPill(label, value) {
  if (value == null) {
    return "";
  }
  return `<span class="deal-flag">${escapeHtml(label)} ${escapeHtml(trimMetric(value))}</span>`;
}

function humanDealType(value) {
  const mapping = {
    free_item: "Free item",
    add_on_price: "Add one price",
    bundle_price: "Bundle price",
    value_menu: "Value menu",
    bogo: "BOGO",
    fixed_off: "Fixed discount",
    percent_off: "Percent off",
    free_delivery: "Free delivery",
    other: "Other",
  };
  return mapping[value] || titleCaseFromToken(value);
}

function humanStoreScope(value) {
  return titleCaseFromToken(value).replaceAll("Participating Locations", "Participating locations");
}

function humanItemRole(value) {
  return titleCaseFromToken(value);
}

function humanDiscountKind(value) {
  return titleCaseFromToken(value);
}

function titleCaseFromToken(value) {
  return String(value)
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatCurrency(amount) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: amount % 1 === 0 ? 0 : 2,
  }).format(amount);
}

function formatMaybePrice(amount, fallback) {
  return amount != null ? formatCurrency(amount) : fallback;
}

function trimMetric(value) {
  return Number(value).toFixed(3).replace(/\.?0+$/, "");
}

function trimNumber(value) {
  return Number(value).toFixed(2).replace(/\.?0+$/, "");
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
