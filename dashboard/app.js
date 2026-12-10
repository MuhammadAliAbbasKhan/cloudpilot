let reportData = null;

function usd(value) {
  return `$${Number(value).toFixed(2)}`;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function renderSummary(data) {
  document.getElementById("meta-badges").innerHTML = `
    <span class="badge">Mode: ${escapeHtml(data.mode)}</span>
    <span class="badge">Account: ${escapeHtml(data.account_id)}</span>
    <span class="badge">Region: ${escapeHtml(data.region)}</span>
  `;

  document.getElementById("kpi-spend").textContent = usd(data.total_monthly_spend_usd);
  const inv = data.inventory_summary;
  document.getElementById("kpi-inventory").textContent =
    `${inv.ec2_instances} EC2 · ${inv.ebs_volumes} EBS · ${inv.elastic_ips} EIP`;

  document.getElementById("kpi-savings").textContent = `${usd(data.potential_monthly_savings_usd)}/mo`;
  document.getElementById("kpi-savings-pct").textContent = `${data.savings_percentage}% cost reduction opportunity`;

  document.getElementById("kpi-annual").textContent = `${usd(data.potential_annual_savings_usd)}/yr`;

  const healthEl = document.getElementById("kpi-health");
  healthEl.textContent = `${data.health_score} / 100`;
  healthEl.style.color =
    data.health_score >= 80 ? "#10b981" : data.health_score >= 50 ? "#f59e0b" : "#ef4444";
  document.getElementById("kpi-drift").textContent =
    `${data.drift_items.length} drift item(s) · ${data.recommendations.length} open findings`;
}

function renderCategoryBars(data) {
  const totals = {};
  for (const r of data.recommendations) {
    if (r.monthly_savings_usd > 0) {
      totals[r.category] = (totals[r.category] || 0) + r.monthly_savings_usd;
    }
  }
  const entries = Object.entries(totals).sort((a, b) => b[1] - a[1]);
  const container = document.getElementById("category-bars");

  if (!entries.length) {
    container.innerHTML = `<p class="empty-state">No wasted spend detected.</p>`;
    return;
  }

  const maxVal = entries[0][1];
  container.innerHTML = entries
    .map(([cat, amount]) => {
      const pct = Math.max(8, Math.round((amount / maxVal) * 100));
      return `
        <div class="bar-row">
          <div class="bar-meta">
            <span>${escapeHtml(cat.replaceAll("_", " "))}</span>
            <strong>${usd(amount)}/mo</strong>
          </div>
          <div class="bar-track">
            <div class="bar-fill" style="width:${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderDrift(data) {
  const container = document.getElementById("drift-list");
  if (!data.drift_items.length) {
    container.innerHTML = `<p class="empty-state">Zero infrastructure drift detected — AWS matches Terraform state.</p>`;
    return;
  }
  container.innerHTML = data.drift_items
    .map(
      (d) => `
        <div class="drift-card">
          <div class="rec-title">${escapeHtml(d.resource_address)}</div>
          <div class="rec-tags">
            <span class="pill sev-medium">${escapeHtml(d.action)}</span>
            <span class="pill env-pill">${escapeHtml(d.environment)}</span>
          </div>
          <p class="rec-rationale">${escapeHtml(d.summary)}</p>
        </div>
      `
    )
    .join("");
}

function renderRecommendations() {
  if (!reportData) return;
  const env = document.getElementById("filter-env").value;
  const sev = document.getElementById("filter-severity").value;

  const filtered = reportData.recommendations.filter(
    (r) => (env === "all" || r.environment === env) && (sev === "all" || r.severity === sev)
  );

  const container = document.getElementById("recommendations-list");
  if (!filtered.length) {
    container.innerHTML = `<p class="empty-state">No recommendations match the current filter.</p>`;
    return;
  }

  container.innerHTML = filtered
    .map(
      (r) => `
        <div class="rec-card">
          <div class="rec-top">
            <div>
              <div class="rec-title">${escapeHtml(r.id)} · ${escapeHtml(r.title)}</div>
              <div class="rec-tags">
                <span class="pill sev-${escapeHtml(r.severity)}">${escapeHtml(r.severity)}</span>
                <span class="pill env-pill">${escapeHtml(r.environment)}</span>
                <span class="pill env-pill">${escapeHtml(r.category)}</span>
                <span class="pill env-pill">Risk: ${escapeHtml(r.risk_level)}</span>
              </div>
            </div>
            <div class="savings-tag">
              ${r.monthly_savings_usd > 0 ? `Save ${usd(r.monthly_savings_usd)}/mo` : "Governance / Security"}
            </div>
          </div>
          <p class="rec-rationale">${escapeHtml(r.rationale)}</p>
          <p class="rec-reliability">Reliability check: ${escapeHtml(r.reliability_note)}</p>
          <pre class="patch-box">${escapeHtml(r.terraform_patch)}</pre>
          <button class="copy-btn" data-patch="${escapeHtml(r.terraform_patch)}">Copy Terraform Patch</button>
        </div>
      `
    )
    .join("");

  container.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(btn.getAttribute("data-patch") || "");
      btn.textContent = "Copied!";
      setTimeout(() => (btn.textContent = "Copy Terraform Patch"), 1400);
    });
  });
}

async function init() {
  const res = await fetch("./data/report.json");
  reportData = await res.json();
  renderSummary(reportData);
  renderCategoryBars(reportData);
  renderDrift(reportData);
  renderRecommendations();

  document.getElementById("filter-env").addEventListener("change", renderRecommendations);
  document.getElementById("filter-severity").addEventListener("change", renderRecommendations);
}

init().catch((err) => {
  document.getElementById("recommendations-list").innerHTML =
    `<p class="empty-state">Failed to load report.json: ${escapeHtml(err.message)}</p>`;
});
