let reportData = null;
let activeTab = "s3_buckets";

const PALETTE = [
  "#38bdf8",
  "#10b981",
  "#8b5cf6",
  "#f59e0b",
  "#14b8a6",
  "#ec4899",
  "#6366f1",
  "#f97316",
  "#22c55e",
];

function usd(v) {
  return `$${Number(v || 0).toFixed(2)}`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function animateNumber(el, target, formatter, duration = 850) {
  const start = performance.now();
  function tick(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = formatter(target * eased);
    if (t < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

function showTooltip(evt, html) {
  const tip = document.getElementById("tooltip");
  tip.innerHTML = html;
  tip.style.left = `${evt.clientX}px`;
  tip.style.top = `${evt.clientY}px`;
  tip.classList.add("visible");
}

function hideTooltip() {
  document.getElementById("tooltip").classList.remove("visible");
}

/* ---------- Light / Dark Mode ---------- */
function initTheme() {
  const saved = localStorage.getItem("cloudpilot-theme");
  const preferred = saved || (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  applyTheme(preferred);

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    localStorage.setItem("cloudpilot-theme", next);
  });
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  document.getElementById("theme-icon").textContent = theme === "dark" ? "☀️" : "🌙";
  document.getElementById("theme-text").textContent = theme === "dark" ? "Light" : "Dark";
}

/* ---------- Header & KPIs ---------- */
function renderHeaderAndKpis(data) {
  const isLive = data.mode === "live";
  document.getElementById("mode-label").textContent = isLive
    ? "LIVE AWS TELEMETRY"
    : `${String(data.mode).toUpperCase()} MODE`;
  document.getElementById("identity-line").textContent = data.identity_arn
    ? `Authenticated as ${data.identity_arn}`
    : `AWS Account ${data.account_id}`;
  document.getElementById("chip-account").textContent = `Account: ${data.account_id}`;
  document.getElementById("chip-region").textContent = `Region: ${data.region}`;
  const ts = data.generated_at ? new Date(data.generated_at).toLocaleTimeString() : "--";
  document.getElementById("chip-updated").textContent = `Synced: ${ts}`;

  animateNumber(document.getElementById("kpi-spend"), data.total_monthly_spend_usd, (n) => usd(n));
  const ceClean =
    data.cost_explorer_status === "active"
      ? "Cost Explorer: Live"
      : "Cost Explorer: Ingesting initial billing data (up to 24h)";
  document.getElementById("kpi-ce-status").textContent = ceClean;

  const primaryBudget = (data.budgets || [])[0];
  if (primaryBudget) {
    animateNumber(document.getElementById("kpi-budget-limit"), primaryBudget.limit_usd, (n) => usd(n));
    document.getElementById("kpi-budget-sub").textContent =
      `${primaryBudget.name} · Forecast ${usd(primaryBudget.forecasted_spend_usd)}`;
  } else {
    document.getElementById("kpi-budget-limit").textContent = "None";
    document.getElementById("kpi-budget-sub").textContent = "No AWS Budget configured";
  }

  animateNumber(
    document.getElementById("kpi-savings"),
    data.potential_monthly_savings_usd,
    (n) => `${usd(n)}/mo`
  );
  document.getElementById("kpi-annual").textContent =
    data.potential_monthly_savings_usd > 0
      ? `${usd(data.potential_annual_savings_usd)}/yr (${data.savings_percentage}% savings)`
      : "No idle waste detected — account is lean";

  const totalRes = Object.values(data.service_distribution || {}).reduce((a, b) => a + b, 0);
  animateNumber(document.getElementById("kpi-total-res"), totalRes, (n) => `${Math.round(n)}`);
  const inv = data.inventory_summary || {};
  document.getElementById("kpi-inventory-sub").textContent =
    `${inv.s3_buckets || 0} S3 · ${inv.dynamodb_tables || 0} DDB · ${inv.iam_roles || 0} IAM · ${inv.vpcs || 0} VPC · ${inv.ec2_instances || 0} EC2`;
}

/* ---------- Chart 1: Animated Health Radial Gauge ---------- */
function renderHealthGauge(data) {
  const score = Number(data.health_score || 0);
  const ring = document.getElementById("health-ring");
  const circumference = 2 * Math.PI * 72;
  ring.style.strokeDasharray = `${circumference}`;
  requestAnimationFrame(() => {
    ring.style.strokeDashoffset = `${circumference * (1 - score / 100)}`;
  });

  animateNumber(document.getElementById("gauge-score"), score, (n) => `${Math.round(n)}`, 1050);
  const grade = score >= 90 ? "EXCELLENT" : score >= 75 ? "HEALTHY" : score >= 50 ? "MODERATE" : "NEEDS ACTION";
  document.getElementById("health-grade").textContent = grade;
  document.getElementById("health-note").textContent =
    data.recommendations.length === 0
      ? "All live security, state, and cost guardrails passed with zero open findings."
      : `${data.recommendations.length} open recommendation(s) across your live AWS footprint.`;
}

/* ---------- Chart 2: 14-Day Live AWS Daily Spend Area Chart ---------- */
function renderDailySpendChart(data) {
  const wrap = document.getElementById("daily-spend-chart");
  const points = data.daily_costs || [];
  document.getElementById("ce-badge").textContent =
    data.cost_explorer_status === "active" ? "Cost Explorer Live" : "Cost Explorer Baseline";

  if (!points.length) {
    wrap.innerHTML = `<div class="clean-state">No daily cost datapoints returned yet.</div>`;
    return;
  }

  const W = 680;
  const H = 220;
  const pad = { top: 20, right: 20, bottom: 32, left: 48 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const maxSpend = Math.max(...points.map((p) => Number(p.amount_usd || 0)), 1.0);
  const budgetDaily = ((data.budgets || [])[0]?.limit_usd || 10) / 30;
  const yMax = Math.max(maxSpend * 1.25, budgetDaily * 1.4, 0.5);

  const coords = points.map((p, idx) => {
    const x = pad.left + (idx / Math.max(1, points.length - 1)) * plotW;
    const y = pad.top + plotH - (Number(p.amount_usd || 0) / yMax) * plotH;
    return { x, y, date: p.date, amount: Number(p.amount_usd || 0) };
  });

  const linePath = coords.map((c, i) => `${i === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");
  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} Z`;

  const budgetY = pad.top + plotH - Math.min(1, budgetDaily / yMax) * plotH;
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((frac) => ({
    y: pad.top + plotH - frac * plotH,
    label: `$${(frac * yMax).toFixed(2)}`,
  }));

  wrap.innerHTML = `
    <svg class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <defs>
        <linearGradient id="spendAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.38" />
          <stop offset="100%" stop-color="#10b981" stop-opacity="0.02" />
        </linearGradient>
      </defs>
      ${yTicks
        .map(
          (t) => `
        <line class="chart-grid-line" x1="${pad.left}" y1="${t.y}" x2="${W - pad.right}" y2="${t.y}" />
        <text class="chart-axis-text" x="${pad.left - 8}" y="${t.y + 4}" text-anchor="end">${t.label}</text>
      `
        )
        .join("")}
      <line x1="${pad.left}" y1="${budgetY}" x2="${W - pad.right}" y2="${budgetY}" stroke="#10b981" stroke-dasharray="6 4" stroke-width="1.5" />
      <text x="${W - pad.right}" y="${budgetY - 5}" text-anchor="end" fill="#10b981" font-size="10" font-weight="700">
        Daily Budget Pace ($${budgetDaily.toFixed(2)}/day)
      </text>
      <path class="chart-area-path" d="${areaPath}" fill="url(#spendAreaGrad)" />
      <path class="chart-line-path" d="${linePath}" />
      ${coords
        .map(
          (c, i) => `
        <circle class="chart-point" cx="${c.x}" cy="${c.y}" r="4.2" data-idx="${i}" />
        ${
          i === 0 || i === Math.floor(coords.length / 2) || i === coords.length - 1
            ? `<text class="chart-axis-text" x="${c.x}" y="${H - 8}" text-anchor="middle">${c.date.slice(5)}</text>`
            : ""
        }
      `
        )
        .join("")}
    </svg>
  `;

  wrap.querySelectorAll(".chart-point").forEach((dot) => {
    const idx = Number(dot.getAttribute("data-idx"));
    const pt = coords[idx];
    dot.addEventListener("mousemove", (e) => {
      showTooltip(e, `${pt.date}<br><strong>${usd(pt.amount)}</strong>`);
    });
    dot.addEventListener("mouseleave", hideTooltip);
  });
}

/* ---------- Chart 3: Real AWS Resource Distribution Donut ---------- */
function renderServiceDonut(data) {
  const entries = Object.entries(data.service_distribution || {}).filter(([, count]) => count > 0);
  const total = entries.reduce((sum, [, c]) => sum + c, 0);
  const wrap = document.getElementById("service-donut");
  const legend = document.getElementById("service-legend");

  if (!total) {
    wrap.innerHTML = `<div class="clean-state">No resources discovered yet.</div>`;
    legend.innerHTML = "";
    return;
  }

  const r = 68;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const slices = entries.map(([name, count], i) => {
    const frac = count / total;
    const len = frac * circ;
    const color = PALETTE[i % PALETTE.length];
    const html = `
      <circle class="donut-slice" cx="95" cy="95" r="${r}"
        stroke="${color}"
        stroke-dasharray="${len.toFixed(2)} ${(circ - len).toFixed(2)}"
        stroke-dashoffset="${(-offset).toFixed(2)}"
        data-name="${escapeHtml(name)}" data-count="${count}" />
    `;
    offset += len;
    return { name, count, color, html };
  });

  wrap.innerHTML = `
    <svg viewBox="0 0 190 190" style="width:100%;height:100%;transform:rotate(-90deg)">
      ${slices.map((s) => s.html).join("")}
    </svg>
    <div class="donut-center">
      <div class="donut-total" id="donut-center-num">${total}</div>
      <div class="donut-sub" id="donut-center-lbl">LIVE ITEMS</div>
    </div>
  `;

  legend.innerHTML = slices
    .map(
      (s) => `
    <div class="legend-item">
      <span class="legend-left">
        <span class="legend-dot" style="background:${s.color}"></span>
        <span>${escapeHtml(s.name)}</span>
      </span>
      <strong>${s.count}</strong>
    </div>
  `
    )
    .join("");

  wrap.querySelectorAll(".donut-slice").forEach((el) => {
    el.addEventListener("mousemove", (e) => {
      const n = el.getAttribute("data-name");
      const c = el.getAttribute("data-count");
      document.getElementById("donut-center-num").textContent = c;
      document.getElementById("donut-center-lbl").textContent = n.slice(0, 12);
      showTooltip(e, `${escapeHtml(n)}: <strong>${c}</strong>`);
    });
    el.addEventListener("mouseleave", () => {
      document.getElementById("donut-center-num").textContent = String(total);
      document.getElementById("donut-center-lbl").textContent = "LIVE ITEMS";
      hideTooltip();
    });
  });
}

/* ---------- Chart 4: 6-Pillar Posture Bars ---------- */
function renderPostureBars(data) {
  const container = document.getElementById("posture-bars");
  const entries = Object.entries(data.posture_scores || {});
  container.innerHTML = entries
    .map(([pillar, score]) => {
      const grad =
        score >= 85
          ? "linear-gradient(90deg, #0ea5e9, #10b981)"
          : score >= 60
          ? "linear-gradient(90deg, #f59e0b, #fbbf24)"
          : "linear-gradient(90deg, #ef4444, #f97316)";
      return `
        <div class="posture-row">
          <div class="posture-meta">
            <span>${escapeHtml(pillar)}</span>
            <strong>${score}%</strong>
          </div>
          <div class="meter-track">
            <div class="meter-fill" data-target="${score}" style="background:${grad}"></div>
          </div>
        </div>
      `;
    })
    .join("");

  requestAnimationFrame(() => {
    container.querySelectorAll(".meter-fill").forEach((bar) => {
      bar.style.width = `${bar.getAttribute("data-target")}%`;
    });
  });
}

/* ---------- Budget Monitor & Drift ---------- */
function renderBudgetMonitor(data) {
  const container = document.getElementById("budget-monitor");
  const budgets = data.budgets || [];
  if (!budgets.length) {
    container.innerHTML = `<div class="drift-card">No AWS Budgets found on account ${escapeHtml(data.account_id)}.</div>`;
    return;
  }

  container.innerHTML = budgets
    .map((b) => {
      const actualPct = b.limit_usd > 0 ? Math.min(100, (b.actual_spend_usd / b.limit_usd) * 100) : 0;
      const forecastPct = b.limit_usd > 0 ? Math.min(100, (b.forecasted_spend_usd / b.limit_usd) * 100) : 0;
      return `
        <div class="budget-card">
          <div class="budget-top">
            <span class="budget-name">${escapeHtml(b.name)} (${escapeHtml(b.time_unit)})</span>
            <span class="budget-figures">Actual ${actualPct.toFixed(1)}% · Forecast ${forecastPct.toFixed(1)}%</span>
          </div>
          <div class="budget-bar-wrap">
            <span class="threshold-pin" style="left:50%">50%</span>
            <span class="threshold-pin" style="left:80%">80%</span>
            <span class="threshold-pin" style="left:98%">100%</span>
            <div class="meter-track" style="height:14px">
              <div class="meter-fill" data-target="${Math.max(actualPct, 2)}"
                style="background:linear-gradient(90deg,#10b981,#38bdf8)"></div>
            </div>
          </div>
          <div class="budget-stats">
            <div class="mini-stat"><span>Monthly Cap</span><strong>${usd(b.limit_usd)}</strong></div>
            <div class="mini-stat"><span>Actual Spend</span><strong>${usd(b.actual_spend_usd)}</strong></div>
            <div class="mini-stat"><span>AWS Forecast</span><strong>${usd(b.forecasted_spend_usd)}</strong></div>
          </div>
        </div>
      `;
    })
    .join("");

  requestAnimationFrame(() => {
    container.querySelectorAll(".meter-fill").forEach((bar) => {
      bar.style.width = `${bar.getAttribute("data-target")}%`;
    });
  });
}

function renderDrift(data) {
  const container = document.getElementById("drift-list");
  const items = data.drift_items || [];
  document.getElementById("drift-tag").textContent = items.length ? `${items.length} Drift` : "In Sync";

  if (!items.length) {
    container.innerHTML = `
      <div class="clean-state">
        <span>✅</span>
        <div>
          <strong>Zero Infrastructure Drift Detected</strong><br />
          Live AWS resources match your version-controlled Terraform state in S3.
        </div>
      </div>
    `;
    return;
  }

  container.innerHTML = items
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

/* ---------- Live Resource Explorer Tabs ---------- */
function renderResourceTab() {
  if (!reportData) return;
  const res = reportData.resources || {};
  const wrap = document.getElementById("resource-table-wrap");

  if (activeTab === "s3_buckets") {
    const rows = res.s3_buckets || [];
    if (!rows.length) return (wrap.innerHTML = `<p class="rec-rationale">No S3 buckets found.</p>`);
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Bucket Name</th><th>Region</th><th>Versioning</th><th>Encryption</th><th>Public Access</th></tr></thead>
        <tbody>
          ${rows
            .map(
              (b) => `<tr>
                <td><strong>${escapeHtml(b.name)}</strong></td>
                <td>${escapeHtml(b.region)}</td>
                <td>${b.versioning_enabled ? '<span class="badge-ok">Enabled</span>' : '<span class="badge-warn">Off</span>'}</td>
                <td>${b.encrypted ? '<span class="badge-ok">Encrypted</span>' : '<span class="badge-danger">None</span>'}</td>
                <td>${b.public_access_blocked ? '<span class="badge-ok">Blocked</span>' : '<span class="badge-danger">Open</span>'}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    return;
  }

  if (activeTab === "dynamodb_tables") {
    const rows = res.dynamodb_tables || [];
    if (!rows.length) return (wrap.innerHTML = `<p class="rec-rationale">No DynamoDB tables found.</p>`);
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Table Name</th><th>Status</th><th>Billing Mode</th><th>Items</th><th>Size</th></tr></thead>
        <tbody>
          ${rows
            .map(
              (t) => `<tr>
                <td><strong>${escapeHtml(t.name)}</strong></td>
                <td><span class="badge-ok">${escapeHtml(t.status)}</span></td>
                <td>${escapeHtml(t.billing_mode)}</td>
                <td>${t.item_count}</td>
                <td>${t.size_bytes} B</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    return;
  }

  if (activeTab === "budgets") {
    const rows = res.budgets || [];
    if (!rows.length) return (wrap.innerHTML = `<p class="rec-rationale">No AWS Budgets found.</p>`);
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Budget Name</th><th>Period</th><th>Limit</th><th>Actual</th><th>Forecasted</th></tr></thead>
        <tbody>
          ${rows
            .map(
              (b) => `<tr>
                <td><strong>${escapeHtml(b.name)}</strong></td>
                <td>${escapeHtml(b.time_unit)}</td>
                <td>${usd(b.limit_usd)}</td>
                <td>${usd(b.actual_spend_usd)}</td>
                <td>${usd(b.forecasted_spend_usd)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    return;
  }

  if (activeTab === "iam") {
    const iam = res.iam || { users: [], roles: [], custom_policies: [] };
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Category</th><th>Count</th><th>Live AWS Identities / Policies</th></tr></thead>
        <tbody>
          <tr><td><strong>IAM Users</strong></td><td>${iam.users.length}</td><td>${escapeHtml(iam.users.join(", ") || "None")}</td></tr>
          <tr><td><strong>IAM Roles</strong></td><td>${iam.roles.length}</td><td>${escapeHtml(iam.roles.join(", ") || "None")}</td></tr>
          <tr><td><strong>Custom Policies</strong></td><td>${iam.custom_policies.length}</td><td>${escapeHtml(iam.custom_policies.join(", ") || "None")}</td></tr>
        </tbody>
      </table>`;
    return;
  }

  if (activeTab === "network") {
    const vpcs = res.vpcs || [];
    const sgs = res.security_groups || [];
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Type</th><th>ID / Name</th><th>Details</th><th>Security Check</th></tr></thead>
        <tbody>
          ${vpcs
            .map(
              (v) => `<tr>
                <td>VPC</td>
                <td><strong>${escapeHtml(v.vpc_id)}</strong> (${escapeHtml(v.name)})</td>
                <td>CIDR ${escapeHtml(v.cidr_block)} · ${v.is_default ? "Default VPC" : "Custom VPC"}</td>
                <td><span class="badge-ok">${escapeHtml(v.state)}</span></td>
              </tr>`
            )
            .join("")}
          ${sgs
            .map(
              (g) => `<tr>
                <td>Security Group</td>
                <td><strong>${escapeHtml(g.group_id)}</strong> (${escapeHtml(g.group_name)})</td>
                <td>VPC ${escapeHtml(g.vpc_id)} · ${g.ingress_rule_count} ingress rule(s)</td>
                <td>${g.open_ssh_world ? '<span class="badge-danger">SSH 0.0.0.0/0</span>' : '<span class="badge-ok">No World SSH</span>'}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    return;
  }

  const ec2 = res.ec2_instances || [];
  const ebs = res.ebs_volumes || [];
  const eips = res.elastic_ips || [];
  if (!ec2.length && !ebs.length && !eips.length) {
    wrap.innerHTML = `<div class="clean-state"><span>✅</span><div><strong>\$0 Compute Footprint:</strong> No running EC2 instances, orphaned EBS volumes, or idle Elastic IPs in ${escapeHtml(reportData.region)}.</div></div>`;
    return;
  }
  wrap.innerHTML = `
    <table class="data-table">
      <thead><tr><th>Service</th><th>ID</th><th>Spec / State</th><th>Est. Monthly Cost</th></tr></thead>
      <tbody>
        ${ec2.map((i) => `<tr><td>EC2</td><td><strong>${escapeHtml(i.instance_id)}</strong></td><td>${escapeHtml(i.instance_type)} (${escapeHtml(i.state)}) · CPU ${i.avg_cpu_7d}%</td><td>${usd(i.monthly_cost_usd)}</td></tr>`).join("")}
        ${ebs.map((v) => `<tr><td>EBS</td><td><strong>${escapeHtml(v.volume_id)}</strong></td><td>${v.size_gb} GiB ${escapeHtml(v.volume_type)} (${escapeHtml(v.state)})</td><td>${usd(v.monthly_cost_usd)}</td></tr>`).join("")}
        ${eips.map((e) => `<tr><td>Elastic IP</td><td><strong>${escapeHtml(e.allocation_id)}</strong></td><td>${escapeHtml(e.public_ip)} · ${e.associated ? "Associated" : "Idle"}</td><td>${usd(e.monthly_cost_usd)}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

/* ---------- Recommendations List ---------- */
function renderRecommendations() {
  if (!reportData) return;
  const env = document.getElementById("filter-env").value;
  const sev = document.getElementById("filter-severity").value;

  const filtered = (reportData.recommendations || []).filter(
    (r) => (env === "all" || r.environment === env) && (sev === "all" || r.severity === sev)
  );

  const container = document.getElementById("recommendations-list");
  if (!filtered.length) {
    container.innerHTML = `
      <div class="clean-state">
        <span>🎉</span>
        <div>
          <strong>Clean Live Audit!</strong><br />
          Zero FinOps waste or security violations found for this filter in AWS Account ${escapeHtml(reportData.account_id)}.
        </div>
      </div>
    `;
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
            ${r.monthly_savings_usd > 0 ? `Save ${usd(r.monthly_savings_usd)}/mo` : "Security / Governance"}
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

function renderAll(data) {
  reportData = data;
  renderHeaderAndKpis(data);
  renderHealthGauge(data);
  renderDailySpendChart(data);
  renderServiceDonut(data);
  renderPostureBars(data);
  renderBudgetMonitor(data);
  renderDrift(data);
  renderResourceTab();
  renderRecommendations();
}

async function loadReport() {
  const res = await fetch(`./data/report.json?t=${Date.now()}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  renderAll(await res.json());
}

async function triggerLiveRefresh() {
  const btn = document.getElementById("refresh-btn");
  const label = document.getElementById("refresh-label");
  btn.disabled = true;
  btn.classList.add("spinning");
  label.textContent = "Syncing AWS...";

  try {
    const res = await fetch("/api/refresh", { method: "POST" });
    if (!res.ok) {
      const errBody = await res.text();
      throw new Error(errBody || `HTTP ${res.status}`);
    }
    const fresh = await res.json();
    renderAll(fresh);
    label.textContent = "Synced!";
    setTimeout(() => (label.textContent = "Sync Live AWS"), 1600);
  } catch (err) {
    alert(`Live AWS sync failed: ${err.message}`);
    label.textContent = "Sync Live AWS";
  } finally {
    btn.disabled = false;
    btn.classList.remove("spinning");
  }
}

async function init() {
  initTheme();
  document.getElementById("refresh-btn").addEventListener("click", triggerLiveRefresh);
  document.getElementById("filter-env").addEventListener("change", renderRecommendations);
  document.getElementById("filter-severity").addEventListener("change", renderRecommendations);

  document.querySelectorAll("#resource-tabs .tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll("#resource-tabs .tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      activeTab = tab.getAttribute("data-tab");
      renderResourceTab();
    });
  });

  await loadReport();
}

init().catch((err) => {
  document.getElementById("recommendations-list").innerHTML =
    `<div class="drift-card">Failed to load live AWS report: ${escapeHtml(err.message)}</div>`;
});
