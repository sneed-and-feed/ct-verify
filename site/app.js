"use strict";

const state = {
  data: null,
  verdict: "ALL",
  backing: "ALL",
  invariant: "ALL",
  query: "",
  showHeuristics: true,
  openIds: new Set(["DK-02", "DK-15"]),
  liveCache: new Map(),
};

const VERDICT_LABELS = {
  LITERATURE_CONTAMINATION: "Literature Contamination",
  CONFIRMED_CORRUPTION: "Confirmed Corruption",
  DOWNGRADED_PROTOCOL_EXPLAINED: "Protocol Explained",
  KILLED_ARTIFACT: "Killed Artifact",
};

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function fmtInt(n) {
  return typeof n === "number" ? n.toLocaleString("en-US") : "—";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/* Two-state color-scheme toggle per Modern Web Guidance (dark-mode-toggle) */
function initThemeToggle() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const btn = document.getElementById("theme-toggle");
  if (!meta || !btn) return;

  const getSystemScheme = () =>
    window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

  const getStored = () => {
    try {
      return localStorage.getItem("color-scheme");
    } catch {
      return null;
    }
  };

  btn.addEventListener("click", () => {
    const stored = getStored();
    const system = getSystemScheme();
    const rendered = stored === "light" || stored === "dark" ? stored : system;
    const target = rendered === "dark" ? "light" : "dark";

    if (target === system) {
      try {
        localStorage.removeItem("color-scheme");
      } catch {}
      meta.content = "light dark";
    } else {
      try {
        localStorage.setItem("color-scheme", target);
      } catch {}
      meta.content = target;
    }
  });

  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme") {
      meta.content = e.newValue === "light" || e.newValue === "dark" ? e.newValue : "light dark";
    }
  });
}

function renderHeaderAndMeta(data) {
  const m = data.meta;
  const ts = m.data_timestamp || "unknown";
  document.getElementById("masthead-snapshot").textContent = `Snapshot ${ts.slice(0, 10)} · API v${m.api_version}`;
  document.getElementById("stat-proto").textContent = fmtInt(m.total_proto_studies);
  document.getElementById("stat-results").textContent = fmtInt(m.total_results_studies);
  document.getElementById("stat-total-witnesses").textContent = fmtInt(m.total_witnesses);
  document.getElementById("stat-unique-ncts").textContent = fmtInt(m.unique_failing_ncts);
  document.getElementById("prev-timestamp").textContent = ts;
  document.getElementById("attr-api").textContent = `v${m.api_version}`;
  document.getElementById("attr-ts").textContent = ts;
  document.getElementById("attr-mods").textContent = `Transformations: ${m.modifications || ""}`;

  const vc = data.verdict_counts || {};
  document.getElementById("count-contamination").textContent = fmtInt(vc.LITERATURE_CONTAMINATION || 0);
  document.getElementById("count-corruption").textContent = fmtInt(vc.CONFIRMED_CORRUPTION || 0);
  document.getElementById("count-downgraded").textContent = fmtInt(vc.DOWNGRADED_PROTOCOL_EXPLAINED || 0);
  document.getElementById("count-killed").textContent = fmtInt(vc.KILLED_ARTIFACT || 0);
}

function renderProvenanceTiers(data) {
  const grid = document.getElementById("tier-grid");
  grid.innerHTML = data.provenance_tiers
    .map((t) => {
      const isSmt = t.tier === "Z3_SMT_UNSAT";
      let subHtml = "";
      if (isSmt && t.exported_smt2) {
        subHtml = `<div class="tier-sublist"><span>${fmtInt(t.exported_smt2)} standalone witnesses/*.smt2</span><span>QF_LIA minimal unsat core</span></div>`;
      } else if (t.breakdown) {
        subHtml = `<div class="tier-sublist">${Object.entries(t.breakdown)
          .map(([k, v]) => `<span>${escapeHtml(k)}: ${fmtInt(v)}</span>`)
          .join("")}</div>`;
      } else {
        subHtml = `<div class="tier-sublist"><span>Triage screen only</span><span>Requires Wave 2 adjudication</span></div>`;
      }
      return `
        <article class="tier-card">
          <div class="tier-top">
            <span class="tier-code ${isSmt ? "is-smt" : ""}">${escapeHtml(t.tier)}</span>
            <span class="tier-count">${fmtInt(t.count)}</span>
          </div>
          <div class="tier-title">${escapeHtml(t.label)}</div>
          <p class="tier-desc">${escapeHtml(t.description)}</p>
          ${subHtml}
        </article>
      `;
    })
    .join("");
}

function filteredCases() {
  const q = state.query.trim().toLowerCase();
  return state.data.cases.filter((c) => {
    if (state.verdict !== "ALL" && c.verdict !== state.verdict) return false;
    if (state.backing !== "ALL" && c.proof_backing !== state.backing) return false;
    if (state.invariant !== "ALL" && c.invariant_id !== state.invariant) return false;
    if (q) {
      const hay = [
        c.docket_id,
        c.primary_nct,
        ...(c.nct_ids || []),
        c.lead_sponsor,
        c.invariant_id,
        c.sub_rule,
        c.proof_backing,
        c.summary,
        ...(c.literature_sources || []).map((s) => `${s.identifier} ${s.title}`),
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderLiveBox(nctId) {
  const cached = state.liveCache.get(nctId);
  if (!cached) return "";
  if (cached.status === "loading") {
    return `<div class="live-box" role="status">Fetching live ClinicalTrials.gov API v2 record for <span class="mono">${escapeHtml(nctId)}</span>…</div>`;
  }
  if (cached.status === "error") {
    return `<div class="live-box" role="status">Live fetch failed for <span class="mono">${escapeHtml(nctId)}</span>: ${escapeHtml(cached.message)}. Open the <a href="https://clinicaltrials.gov/api/v2/studies/${encodeURIComponent(nctId)}" target="_blank" rel="noopener noreferrer">raw API v2 JSON directly</a>.</div>`;
  }
  const s = cached.payload;
  return `
    <div class="live-box" role="status">
      <strong>Live ClinicalTrials.gov API v2 Check</strong> · <span class="mono">${escapeHtml(nctId)}</span>
      <span class="live-checked">checked ${escapeHtml(cached.checkedAt)}</span>
      <div class="live-grid">
        <div class="live-kv"><span>Overall Status</span><strong>${escapeHtml(s.overallStatus)}</strong></div>
        <div class="live-kv"><span>Enrollment</span><strong>${escapeHtml(s.enrollment)}</strong></div>
        <div class="live-kv"><span>Has Results</span><strong>${escapeHtml(String(s.hasResults))}</strong></div>
        <div class="live-kv"><span>Results First Posted</span><strong>${escapeHtml(s.resultsFirstPostDate)}</strong></div>
        <div class="live-kv"><span>Last Update Posted</span><strong>${escapeHtml(s.lastUpdatePostDate)}</strong></div>
      </div>
    </div>
  `;
}

function renderDossierBody(c) {
  const nct = c.primary_nct;
  const smtCaptionId = `smt-cap-${c.docket_id}`;
  const smtHtml = c.smtlib2_text
    ? `
      <figure class="smt-figure">
        <figcaption class="smt-header" id="${escapeHtml(smtCaptionId)}">
          <span>${escapeHtml(c.smtlib2_ref)} · Z3 replay: ${escapeHtml(c.smt_replayed || "unsat_verified")}</span>
          <button type="button" class="btn-copy" data-copy-smt="${escapeHtml(c.docket_id)}">Copy .smt2</button>
        </figcaption>
        <pre class="smt-pre" role="region" aria-labelledby="${escapeHtml(smtCaptionId)}" tabindex="0"><code class="language-smtlib">${escapeHtml(c.smtlib2_text.trim())}</code></pre>
      </figure>
    `
    : "";

  const contamHtml =
    c.contamination_hits && c.contamination_hits.length > 0
      ? `
      <div class="contamination-block">
        <h3>Verified Downstream Contamination Hits (${c.contamination_hits.length})</h3>
        <ul class="contamination-list">
          ${c.contamination_hits
            .map((h) => {
              const src = h.citing_source || {};
              return `<li><strong>[${escapeHtml(h.impact_severity)}]</strong> <a href="${escapeHtml(src.url)}" target="_blank" rel="noopener noreferrer"><span class="mono">${escapeHtml(src.identifier)}</span></a> — ${escapeHtml(src.title)}<br>${escapeHtml(h.contaminated_claim)}</li>`;
            })
            .join("")}
        </ul>
      </div>
    `
      : "";

  const evItems = (c.verbatim_evidence || []).map((e) => `<li>${escapeHtml(e)}</li>`).join("");
  const rtItems = (c.red_team_falsification_attempts || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("");

  const sourcesHtml =
    c.literature_sources && c.literature_sources.length > 0
      ? `
      <div class="sources-row">
        <span class="sources-label">Verified Sources:</span>
        ${c.literature_sources
          .map(
            (s) =>
              `<a class="source-chip" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.source_type)}:${escapeHtml(s.identifier)} <span aria-hidden="true">↗</span></a>`
          )
          .join("")}
      </div>
    `
      : "";

  const regHtml = c.regression_test_needed
    ? `<div class="regression-note"><strong>Wave 3 Regression Fix:</strong> ${escapeHtml(c.regression_test_needed)}</div>`
    : "";

  const extraNctLinks = (c.nct_ids || [])
    .slice(1, 6)
    .map(
      (id) =>
        `<a class="btn-link" href="https://clinicaltrials.gov/study/${encodeURIComponent(id)}" target="_blank" rel="noopener noreferrer">${escapeHtml(id)} <span aria-hidden="true">↗</span></a>`
    )
    .join("");

  return `
    <div class="dossier-body">
      <p class="detail-summary">${escapeHtml(c.summary)}</p>
      <div class="action-bar">
        <button type="button" class="btn-primary" data-verify-live="${escapeHtml(nct)}" data-dk="${escapeHtml(c.docket_id)}">
          Verify ${escapeHtml(nct)} Live via API v2
        </button>
        <a class="btn-link" href="https://clinicaltrials.gov/study/${encodeURIComponent(nct)}" target="_blank" rel="noopener noreferrer">CT.gov Record ${escapeHtml(nct)} <span aria-hidden="true">↗</span></a>
        <a class="btn-link" href="https://clinicaltrials.gov/api/v2/studies/${encodeURIComponent(nct)}" target="_blank" rel="noopener noreferrer">Raw API JSON ${escapeHtml(nct)} <span aria-hidden="true">↗</span></a>
        ${extraNctLinks}
      </div>
      <div id="live-slot-${escapeHtml(c.docket_id)}">${renderLiveBox(nct)}</div>
      ${contamHtml}
      ${smtHtml}
      <div class="detail-grid">
        <div class="detail-col">
          <h3>Verbatim Registry &amp; Literature Evidence</h3>
          <ul class="bullet-list">${evItems}</ul>
        </div>
        <div class="detail-col">
          <h3>Adversarial Red-Team Attempts</h3>
          <ul class="bullet-list">${rtItems}</ul>
        </div>
      </div>
      ${sourcesHtml}
      ${regHtml}
    </div>
  `;
}

function syncToggleAllButton() {
  const list = document.getElementById("dossier-list");
  const btn = document.getElementById("btn-toggle-all");
  if (!list || !btn) return;
  const items = list.querySelectorAll(":scope > details");
  const allOpen = items.length > 0 && Array.prototype.every.call(items, (d) => d.open);
  btn.setAttribute("aria-expanded", String(allOpen));
}

function renderDossiers() {
  const list = document.getElementById("dossier-list");
  const matches = filteredCases();
  document.getElementById("docket-counter").textContent = `Showing ${matches.length} of ${state.data.cases.length} cases`;

  if (matches.length === 0) {
    list.innerHTML = `<div class="empty-state">No adjudicated cases match the current filters.</div>`;
    syncToggleAllButton();
    return;
  }

  list.innerHTML = matches
    .map((c) => {
      const isOpen = state.openIds.has(c.docket_id);
      const isSmt = c.proof_backing === "Z3_SMT_UNSAT";
      const pbLabel = c.smtlib2_ref ? `${c.proof_backing} (.smt2)` : c.proof_backing;
      const nctExtra = c.nct_ids.length > 1 ? ` (+${c.nct_ids.length - 1})` : "";
      const sponsorLine = [
        c.lead_sponsor || "Unknown sponsor",
        c.phase || null,
        c.enrollment_count != null ? `N=${fmtInt(c.enrollment_count)}` : null,
      ]
        .filter(Boolean)
        .join(" · ");

      return `
        <details class="dossier-item" id="case-${escapeHtml(c.docket_id)}" data-dk="${escapeHtml(c.docket_id)}"${isOpen ? " open" : ""}>
          <summary class="dossier-summary">
            <span class="dk-id">${escapeHtml(c.docket_id)}</span>
            <div class="dossier-main">
              <div class="dossier-tags">
                <span class="badge badge-${escapeHtml(c.verdict)}">${escapeHtml(VERDICT_LABELS[c.verdict] || c.verdict)}</span>
                <span class="badge ${isSmt ? "badge-smt" : "badge-tier"}">${escapeHtml(pbLabel)}</span>
                <span class="badge badge-tier">${escapeHtml(c.invariant_id)}:${escapeHtml(c.sub_rule)}</span>
              </div>
              <div class="dossier-title-row">
                <span class="nct-primary">${escapeHtml(c.primary_nct)}${escapeHtml(nctExtra)}</span>
                <span class="sponsor-meta">${escapeHtml(sponsorLine)}</span>
              </div>
              <p class="dossier-snippet">${escapeHtml(c.summary)}</p>
            </div>
          </summary>
          ${renderDossierBody(c)}
        </details>
      `;
    })
    .join("");

  syncToggleAllButton();
}

/* Build prevalence table once, then filter visibility and reorder existing <tr> nodes without innerHTML rebuilds */
function buildPrevalenceTable() {
  const tbody = document.getElementById("prevalence-tbody");
  const rows = [...(state.data.prevalence_by_sub_rule || [])].sort(
    (a, b) => b.witness_count - a.witness_count
  );

  tbody.innerHTML = rows
    .map((r) => {
      const rateVal = r.rate != null ? r.rate : -1;
      const rateStr = r.rate != null ? `${(r.rate * 100).toFixed(3)}%` : "n/a";
      const isSmt = r.proof_backing === "Z3_SMT_UNSAT";
      return `
        <tr data-backing="${escapeHtml(r.proof_backing)}">
          <th scope="row" class="mono">${escapeHtml(r.invariant_id)}</th>
          <td class="mono">${escapeHtml(r.sub_rule)}</td>
          <td data-value="${escapeHtml(r.proof_backing)}"><span class="badge ${isSmt ? "badge-smt" : "badge-tier"}">${escapeHtml(r.proof_backing)}</span></td>
          <td class="num" data-value="${Number(r.witness_count)}">${fmtInt(r.witness_count)}</td>
          <td class="num" data-value="${Number(r.unique_ncts)}">${fmtInt(r.unique_ncts)}</td>
          <td class="num" data-value="${Number(r.denominator)}">${fmtInt(r.denominator)}</td>
          <td class="num" data-value="${rateVal}">${escapeHtml(rateStr)}</td>
        </tr>
      `;
    })
    .join("");
}

function applyPrevalenceFilter() {
  const tbody = document.getElementById("prevalence-tbody");
  for (const row of tbody.rows) {
    const isHeur = row.dataset.backing === "HEURISTIC_SCREEN";
    row.hidden = !state.showHeuristics && isHeur;
  }
}

function reorderRows(tbody, orderedRows) {
  const move = () => {
    for (const row of orderedRows) {
      if (typeof tbody.moveBefore === "function") {
        try {
          tbody.moveBefore(row, null);
        } catch {
          tbody.appendChild(row);
        }
      } else {
        tbody.appendChild(row);
      }
    }
  };
  const table = document.getElementById("prevalence-table");
  if (typeof table.startViewTransition === "function") {
    try {
      table.startViewTransition(move);
    } catch {
      move();
    }
  } else {
    move();
  }
}

function sortPrevalenceBy(button) {
  const table = document.getElementById("prevalence-table");
  const tbody = table.tBodies[0];
  const status = document.getElementById("table-sort-status");
  const th = button.closest("th");
  if (!th || !tbody) return;

  const direction = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
  for (const header of table.tHead.rows[0].cells) header.removeAttribute("aria-sort");
  th.setAttribute("aria-sort", direction);

  const index = th.cellIndex;
  const type = th.dataset.type || "string";
  const factor = direction === "ascending" ? 1 : -1;

  const keyed = [...tbody.rows].map((row) => {
    const cell = row.cells[index];
    const raw = cell.dataset.value ?? cell.textContent.trim();
    return { row, val: type === "number" ? Number(raw) : raw };
  });

  keyed.sort((a, b) =>
    factor * (type === "number" ? a.val - b.val : collator.compare(a.val, b.val))
  );

  reorderRows(
    tbody,
    keyed.map((k) => k.row)
  );

  const visibleCount = [...tbody.rows].filter((r) => !r.hidden).length;
  const label = button.textContent.trim();
  if (status) {
    status.textContent = `Sorted by ${label}, ${direction}, ${visibleCount} rows`;
  }
}

async function verifyLiveNct(nctId, dkId) {
  state.liveCache.set(nctId, { status: "loading" });
  const slot = document.getElementById(`live-slot-${dkId}`);
  if (slot) slot.innerHTML = renderLiveBox(nctId);

  try {
    const resp = await fetch(`https://clinicaltrials.gov/api/v2/studies/${encodeURIComponent(nctId)}`, {
      headers: { Accept: "application/json" },
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const json = await resp.json();
    const ps = json.protocolSection || {};
    const sm = ps.statusModule || {};
    const dm = ps.designModule || {};
    const enr = dm.enrollmentInfo || {};
    state.liveCache.set(nctId, {
      status: "ok",
      checkedAt: new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC",
      payload: {
        overallStatus: sm.overallStatus || "—",
        enrollment: enr.count != null ? `${enr.count} (${enr.type || "?"})` : "—",
        hasResults: Boolean(json.hasResults),
        resultsFirstPostDate: (sm.resultsFirstPostDateStruct || {}).date || "—",
        lastUpdatePostDate: (sm.lastUpdatePostDateStruct || {}).date || "—",
      },
    });
  } catch (err) {
    state.liveCache.set(nctId, {
      status: "error",
      message: err && err.message ? err.message : "Network error",
    });
  }
  const slotAfter = document.getElementById(`live-slot-${dkId}`);
  if (slotAfter) slotAfter.innerHTML = renderLiveBox(nctId);
}

function setVerdictFilter(verdict) {
  state.verdict = verdict;
  document.querySelectorAll("#verdict-pills .pill").forEach((btn) => {
    const active = btn.dataset.verdict === verdict;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  renderDossiers();
}

function toggleAllDossiers(sourceBtn) {
  const list = document.getElementById("dossier-list");
  const expand = sourceBtn.getAttribute("aria-expanded") !== "true";
  for (const details of list.querySelectorAll(":scope > details")) {
    details.open = expand;
    if (expand) state.openIds.add(details.dataset.dk);
    else state.openIds.delete(details.dataset.dk);
  }
  syncToggleAllButton();
}

function bindEvents() {
  document.querySelectorAll("[data-quick-verdict]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setVerdictFilter(btn.dataset.quickVerdict);
      document.getElementById("dossiers").scrollIntoView({ behavior: "smooth" });
    });
  });

  document.getElementById("verdict-pills").addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");
    if (!btn) return;
    setVerdictFilter(btn.dataset.verdict);
  });

  document.getElementById("filter-backing").addEventListener("change", (e) => {
    state.backing = e.target.value;
    renderDossiers();
  });

  document.getElementById("filter-invariant").addEventListener("change", (e) => {
    state.invariant = e.target.value;
    renderDossiers();
  });

  document.getElementById("filter-search").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderDossiers();
  });

  document.getElementById("btn-reset").addEventListener("click", () => {
    state.verdict = "ALL";
    state.backing = "ALL";
    state.invariant = "ALL";
    state.query = "";
    document.getElementById("filter-backing").value = "ALL";
    document.getElementById("filter-invariant").value = "ALL";
    document.getElementById("filter-search").value = "";
    setVerdictFilter("ALL");
  });

  document.getElementById("toggle-heuristics").addEventListener("change", (e) => {
    state.showHeuristics = e.target.checked;
    applyPrevalenceFilter();
  });

  /* Native <details> toggle sync (capture phase because toggle doesn't bubble) */
  document.addEventListener(
    "toggle",
    (e) => {
      if (!e.target.matches("#dossier-list > details")) return;
      const dk = e.target.dataset.dk;
      if (e.target.open) state.openIds.add(dk);
      else state.openIds.delete(dk);
      syncToggleAllButton();
    },
    { capture: true }
  );

  /* Invoker commands (--toggle-all and --sort) + feature-detected fallback */
  const hasInvokerCommands = Object.hasOwn(HTMLButtonElement.prototype, "commandForElement");
  const dossierList = document.getElementById("dossier-list");
  const prevTable = document.getElementById("prevalence-table");

  dossierList.addEventListener("command", (e) => {
    if (e.command === "--toggle-all") toggleAllDossiers(e.source);
  });

  prevTable.addEventListener("command", (e) => {
    if (e.command === "--sort") sortPrevalenceBy(e.source);
  });

  if (!hasInvokerCommands) {
    const toggleBtn = document.getElementById("btn-toggle-all");
    toggleBtn?.addEventListener("click", () => toggleAllDossiers(toggleBtn));
    for (const btn of prevTable.tHead.querySelectorAll('button[command="--sort"]')) {
      btn.addEventListener("click", () => sortPrevalenceBy(btn));
    }
  }

  dossierList.addEventListener("click", (e) => {
    const liveBtn = e.target.closest("[data-verify-live]");
    if (liveBtn) {
      verifyLiveNct(liveBtn.dataset.verifyLive, liveBtn.dataset.dk);
      return;
    }

    const copyBtn = e.target.closest("[data-copy-smt]");
    if (copyBtn) {
      const c = state.data.cases.find((x) => x.docket_id === copyBtn.dataset.copySmt);
      if (c && c.smtlib2_text && navigator.clipboard) {
        navigator.clipboard.writeText(c.smtlib2_text).then(() => {
          copyBtn.textContent = "Copied";
          setTimeout(() => {
            copyBtn.textContent = "Copy .smt2";
          }, 1500);
        });
      }
    }
  });
}

async function init() {
  initThemeToggle();
  try {
    const resp = await fetch("data.json");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();
    renderHeaderAndMeta(state.data);
    renderProvenanceTiers(state.data);
    renderDossiers();
    buildPrevalenceTable();
    applyPrevalenceFilter();
    bindEvents();
  } catch (err) {
    document.getElementById("dossier-list").innerHTML =
      `<div class="empty-state">Failed to load <code>data.json</code>: ${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener("DOMContentLoaded", init);
