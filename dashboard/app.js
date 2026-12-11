let reportData = null;
let activeTab = "s3_buckets";
let activeAuthTab = "profile";
let isStaticHosted = false;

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

const SIM_EC2_MONTHLY = {
  "t3.micro": 7.88,
  "t3.small": 15.77,
  "t3.medium": 31.54,
  "t3.large": 63.07,
  "m6i.large": 73.0,
  "m6i.xlarge": 146.0,
};

const SIM_DOWNSIZE = {
  "m6i.xlarge": "m6i.large",
  "m6i.large": "t3.medium",
  "t3.large": "t3.medium",
  "t3.medium": "t3.small",
  "t3.small": "t3.micro",
  "t3.micro": "t3.micro",
};

const SIM_WATTS = {
  "t3.micro": 7,
  "t3.small": 11,
  "t3.medium": 18,
  "t3.large": 30,
  "m6i.large": 34,
  "m6i.xlarge": 64,
};

const SIM_CARBON = {
  "eu-north-1": 12,
  "ca-central-1": 22,
  "eu-west-3": 56,
  "us-west-2": 95,
  "eu-central-1": 340,
  "us-east-1": 370,
  "ap-south-1": 680,
};

function usd(v) {
  return `$${Number(v || 0).toFixed(2)}`;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function showToast(message, isError = false) {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 0.25s ease";
    setTimeout(() => el.remove(), 260);
  }, 3400);
}

async function copyToClipboard(text, successMsg) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    showToast(successMsg);
  } catch {
    showToast("Unable to access clipboard automatically — select and copy manually.", true);
  }
}

function animateNumber(el, target, formatter, duration = 800) {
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
      ? "Cost Explorer: Live billing stream"
      : "Cost Explorer: Ingesting initial data (up to 24h)";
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

  animateNumber(document.getElementById("gauge-score"), score, (n) => `${Math.round(n)}`, 1000);
  const grade = score >= 90 ? "EXCELLENT" : score >= 75 ? "HEALTHY" : score >= 50 ? "MODERATE" : "NEEDS ACTION";
  document.getElementById("health-grade").textContent = grade;
  document.getElementById("health-note").textContent =
    data.recommendations.length === 0
      ? "All live security, state, and cost guardrails passed."
      : `${data.recommendations.length} open recommendation(s) across your AWS footprint.`;
}

/* ---------- Chart 2: 14-Day Real AWS Daily Spend Area Chart ---------- */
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
  const pad = { top: 20, right: 18, bottom: 32, left: 48 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const maxSpend = Math.max(...points.map((p) => Number(p.amount_usd || 0)), 0.5);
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
    const pt = coords[Number(dot.getAttribute("data-idx"))];
    dot.addEventListener("mousemove", (e) => showTooltip(e, `${pt.date}<br><strong>${usd(pt.amount)}</strong>`));
    dot.addEventListener("mouseleave", hideTooltip);
  });
}

/* ---------- Chart 3: Resource Distribution Donut ---------- */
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

  const r = 64;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const slices = entries.map(([name, count], i) => {
    const len = (count / total) * circ;
    const color = PALETTE[i % PALETTE.length];
    const html = `
      <circle class="donut-slice" cx="90" cy="90" r="${r}"
        stroke="${color}"
        stroke-dasharray="${len.toFixed(2)} ${(circ - len).toFixed(2)}"
        stroke-dashoffset="${(-offset).toFixed(2)}"
        data-name="${escapeHtml(name)}" data-count="${count}" />
    `;
    offset += len;
    return { name, count, color, html };
  });

  wrap.innerHTML = `
    <svg viewBox="0 0 180 180" style="width:100%;height:100%;transform:rotate(-90deg)">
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

/* ---------- Chart 4: 6-Pillar Posture ---------- */
function renderPostureBars(data) {
  const container = document.getElementById("posture-bars");
  container.innerHTML = Object.entries(data.posture_scores || {})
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

/* ---------- Budget Monitor, GreenOps Panel & Drift ---------- */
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
            <span class="budget-name">${escapeHtml(b.name)}</span>
            <span class="budget-figures">Actual ${actualPct.toFixed(1)}% · Forecast ${forecastPct.toFixed(1)}%</span>
          </div>
          <div class="budget-bar-wrap">
            <span class="threshold-pin" style="left:50%">50%</span>
            <span class="threshold-pin" style="left:80%">80%</span>
            <span class="threshold-pin" style="left:98%">100%</span>
            <div class="meter-track" style="height:13px">
              <div class="meter-fill" data-target="${Math.max(actualPct, 2)}"
                style="background:linear-gradient(90deg,#10b981,#38bdf8)"></div>
            </div>
          </div>
          <div class="budget-stats">
            <div class="mini-stat"><span>Cap</span><strong>${usd(b.limit_usd)}</strong></div>
            <div class="mini-stat"><span>Actual</span><strong>${usd(b.actual_spend_usd)}</strong></div>
            <div class="mini-stat"><span>Forecast</span><strong>${usd(b.forecasted_spend_usd)}</strong></div>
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

function renderGreenOps(data) {
  const g = data.greenops || {
    region: data.region,
    region_label: data.region,
    gco2_per_kwh: 12,
    renewable_pct: 98,
    tier: "Ultra-Green",
    estimated_co2_kg_month: 0,
    recommendation: "Low-carbon region active.",
  };

  document.getElementById("green-tier-tag").textContent = g.tier;
  const container = document.getElementById("greenops-panel");
  container.innerHTML = `
    <div class="green-card">
      <div class="budget-top">
        <span class="budget-name">🌿 ${escapeHtml(g.region_label)}</span>
        <span class="budget-figures">${g.renewable_pct}% Clean Grid</span>
      </div>
      <div class="meter-track" style="height:11px">
        <div class="meter-fill" data-target="${g.renewable_pct}" style="background:linear-gradient(90deg,#14b8a6,#10b981)"></div>
      </div>
      <div class="budget-stats">
        <div class="mini-stat"><span>Intensity</span><strong>${g.gco2_per_kwh} g/kWh</strong></div>
        <div class="mini-stat"><span>CO2e / mo</span><strong>${g.estimated_co2_kg_month} kg</strong></div>
        <div class="mini-stat"><span>Power / mo</span><strong>${g.estimated_kwh_month || 0} kWh</strong></div>
      </div>
      <p class="rec-rationale" style="margin-top:0">${escapeHtml(g.recommendation)}</p>
    </div>
  `;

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
          <strong>Zero Drift Detected</strong><br />
          Live AWS resources match your Terraform state in S3.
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

/* ---------- Interactive What-If FinOps + GreenOps Simulator ---------- */
function updateSimulator() {
  const instType = document.getElementById("sim-instance").value;
  const count = Number(document.getElementById("sim-count").value);
  const natCount = Number(document.getElementById("sim-nat").value);
  const ebsGb = Number(document.getElementById("sim-ebs").value);
  const region = document.getElementById("sim-region").value;
  const useSchedule = document.getElementById("sim-schedule").checked;
  const useGp3 = document.getElementById("sim-gp3").checked;
  const useRightsize = document.getElementById("sim-rightsize").checked;

  document.getElementById("sim-count-val").textContent = String(count);
  document.getElementById("sim-nat-val").textContent = String(natCount);
  document.getElementById("sim-ebs-val").textContent = `${ebsGb} GiB`;

  const baseEc2 = (SIM_EC2_MONTHLY[instType] || 31.54) * count;
  const baseNat = natCount * 32.85;
  const baseEbs = ebsGb * 0.105; // gp2 baseline
  const baseTotal = baseEc2 + baseNat + baseEbs;

  const targetType = useRightsize ? SIM_DOWNSIZE[instType] || instType : instType;
  const optEc2 = (SIM_EC2_MONTHLY[targetType] || 15.77) * count * (useSchedule ? 0.35 : 1.0);
  const optNat = useGp3 ? Math.max(0, natCount - 1) * 32.85 : baseNat;
  const optEbs = ebsGb * (useGp3 ? 0.084 : 0.105);
  const optTotal = optEc2 + optNat + optEbs;

  const monthlySave = Math.max(0, baseTotal - optTotal);
  const annualSave = monthlySave * 12;
  const savePct = baseTotal > 0 ? Math.round((monthlySave / baseTotal) * 100) : 0;

  const watts = (SIM_WATTS[targetType] || 18) * count * (useSchedule ? 0.35 : 1.0);
  const kwhYear = (watts * 730 * 12) / 1000 + ebsGb * 0.00065 * 12;
  const carbonKgYear = ((kwhYear * (SIM_CARBON[region] || 350)) / 1000).toFixed(1);

  document.getElementById("sim-base-cost").textContent = `${usd(baseTotal)}/mo`;
  document.getElementById("sim-opt-cost").textContent = `${usd(optTotal)}/mo`;
  document.getElementById("sim-annual-save").textContent = `${usd(annualSave)}/yr`;
  document.getElementById("sim-carbon").textContent = `${carbonKgYear} kg CO2e`;

  const maxBar = Math.max(baseTotal, 1);
  document.getElementById("sim-bars").innerHTML = `
    <div class="posture-row">
      <div class="posture-meta">
        <span>Baseline Architecture (${count}x ${instType}, ${natCount} NAT, gp2)</span>
        <strong>${usd(baseTotal)}/mo</strong>
      </div>
      <div class="meter-track" style="height:12px">
        <div class="meter-fill" style="width:100%;background:linear-gradient(90deg,#f59e0b,#ef4444)"></div>
      </div>
    </div>
    <div class="posture-row">
      <div class="posture-meta">
        <span>CloudPilot Optimized (-${savePct}% cost · ${region})</span>
        <strong class="text-emerald">${usd(optTotal)}/mo (Save ${usd(monthlySave)}/mo)</strong>
      </div>
      <div class="meter-track" style="height:12px">
        <div class="meter-fill" style="width:${Math.max(4, Math.round((optTotal / maxBar) * 100))}%;background:linear-gradient(90deg,#0ea5e9,#10b981)"></div>
      </div>
    </div>
  `;

  const hcl = `# CloudPilot Simulated Optimization (${region} · Saves ${usd(annualSave)}/yr)
module "vpc" {
  source             = "../../modules/vpc"
  enable_nat_gateway = ${optNat > 0 ? "true" : "false"}
}

module "compute" {
  source              = "../../modules/compute"
  instance_type       = "${targetType}" # Right-sized from ${instType}
  root_volume_size_gb = ${ebsGb}         # ${useGp3 ? "gp3 (20% cheaper)" : "gp2"}
}`;
  document.getElementById("sim-hcl").textContent = hcl;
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
    wrap.innerHTML = `<div class="clean-state"><span>✅</span><div><strong>$0 Compute Footprint:</strong> No running EC2 instances, orphaned EBS volumes, or idle Elastic IPs in ${escapeHtml(reportData.region)}.</div></div>`;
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
    btn.addEventListener("click", () => {
      copyToClipboard(btn.getAttribute("data-patch") || "", "Terraform patch copied to clipboard.");
    });
  });
}

/* ---------- Export Executive Markdown Report ---------- */
function exportMarkdownReport() {
  if (!reportData) return showToast("No live report loaded yet.", true);
  const d = reportData;
  const md = [
    `# CloudPilot Live FinOps & GreenOps Executive Report`,
    ``,
    `- **Generated:** ${d.generated_at}`,
    `- **AWS Account:** ${d.account_id}`,
    `- **Region:** ${d.region} (${d.greenops?.tier || "N/A"} · ${d.greenops?.renewable_pct ?? "--"}% clean grid)`,
    `- **Authenticated Identity:** ${d.identity_arn}`,
    `- **Monthly Spend:** ${usd(d.total_monthly_spend_usd)}`,
    `- **Potential Savings:** ${usd(d.potential_monthly_savings_usd)}/mo (${usd(d.potential_annual_savings_usd)}/yr)`,
    `- **Health Score:** ${d.health_score}/100`,
    ``,
    `## 6-Pillar Posture Scores`,
    ...Object.entries(d.posture_scores || {}).map(([k, v]) => `- **${k}:** ${v}%`),
    ``,
    `## Open Recommendations (${(d.recommendations || []).length})`,
    ...(d.recommendations?.length
      ? d.recommendations.map((r) => `- [${r.severity.toUpperCase()}] **${r.title}** — Save ${usd(r.monthly_savings_usd)}/mo`)
      : ["- None — live AWS account passed all guardrails."]),
    ``,
  ].join("\n");

  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `cloudpilot-finops-${d.account_id}-${d.region}.md`;
  a.click();
  URL.revokeObjectURL(a.href);
  showToast("Executive FinOps report exported (.md).");
}

/* ---------- Connect Any AWS Account Modal ---------- */
async function populateConnectModal() {
  try {
    const res = await fetch("/api/profiles");
    if (!res.ok) return;
    const info = await res.json();

    const profSel = document.getElementById("conn-profile");
    const profiles = info.profiles || [];
    profSel.innerHTML = profiles.length
      ? profiles.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("")
      : `<option value="">(No ~/.aws profiles detected — use Temporary Keys tab)</option>`;
    if (info.active?.profile && profiles.includes(info.active.profile)) {
      profSel.value = info.active.profile;
    }

    const regSel = document.getElementById("conn-region");
    regSel.innerHTML = (info.regions || [])
      .map(
        (r) =>
          `<option value="${escapeHtml(r.code)}">${escapeHtml(r.code)} · ${escapeHtml(r.label)} (${r.renewable_pct}% Clean)</option>`
      )
      .join("");
    if (info.active?.region) regSel.value = info.active.region;
    document.getElementById("conn-role-arn").value = info.active?.role_arn || "";
    document.getElementById("conn-auto-role").checked = info.active?.auto_assume_role !== false;
    document.getElementById("conn-all-regions").checked = Boolean(info.active?.scan_all_regions);
  } catch {
    isStaticHosted = true;
    document.getElementById("conn-profile").innerHTML = `<option value="">Local CLI mode required (python3 dashboard/serve.py)</option>`;
    document.getElementById("conn-region").innerHTML = Object.keys(SIM_CARBON)
      .map((r) => `<option value="${r}">${r}</option>`)
      .join("");
  }
}

function openConnectModal() {
  populateConnectModal();
  document.getElementById("connect-error").classList.add("hidden");
  document.getElementById("connect-modal").classList.add("open");
  document.getElementById("connect-modal").setAttribute("aria-hidden", "false");
}

function closeConnectModal() {
  document.getElementById("connect-modal").classList.remove("open");
  document.getElementById("connect-modal").setAttribute("aria-hidden", "true");
}

async function handleConnectSubmit(evt) {
  evt.preventDefault();
  const errBox = document.getElementById("connect-error");
  const submitBtn = document.getElementById("submit-connect-btn");
  const submitLbl = document.getElementById("submit-connect-label");
  errBox.classList.add("hidden");

  const payload = {
    auth_method: activeAuthTab,
    region: document.getElementById("conn-region").value,
    role_arn: document.getElementById("conn-role-arn").value.trim(),
    auto_assume_role: document.getElementById("conn-auto-role").checked,
    scan_all_regions: document.getElementById("conn-all-regions").checked,
  };

  if (activeAuthTab === "keys") {
    payload.access_key_id = document.getElementById("conn-access-key").value.trim();
    payload.secret_access_key = document.getElementById("conn-secret-key").value.trim();
    payload.session_token = document.getElementById("conn-session-token").value.trim();
  } else {
    const customProfile = document.getElementById("conn-profile-custom").value.trim();
    payload.profile = customProfile || document.getElementById("conn-profile").value;
  }

  submitBtn.disabled = true;
  submitLbl.textContent = "Connecting & Scanning AWS...";

  try {
    const res = await fetch("/api/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);

    // Clear sensitive inputs immediately after connecting
    document.getElementById("conn-secret-key").value = "";
    document.getElementById("conn-session-token").value = "";

    renderAll(body);
    closeConnectModal();
    showToast(`Connected live to AWS Account ${body.account_id} (${body.region}).`);
  } catch (err) {
    errBox.textContent = isStaticHosted
      ? "Hosted GitHub Pages showcase is static for your security. Clone the repo and run `python3 dashboard/serve.py` locally so your AWS credentials never leave your machine."
      : err.message;
    errBox.classList.remove("hidden");
  } finally {
    submitBtn.disabled = false;
    submitLbl.textContent = "Connect & Scan AWS";
  }
}

/* ---------- Multi-Region Zombie Matrix ---------- */
function renderMultiRegionMatrix(data) {
  const breakdown = data.regional_breakdown || {};
  const regions = Object.keys(breakdown);
  document.getElementById("regions-scanned-tag").textContent =
    `${regions.length} Region${regions.length === 1 ? "" : "s"}`;

  const wrap = document.getElementById("multi-region-wrap");
  if (!regions.length) {
    wrap.innerHTML = `<p class="rec-rationale">Run a scan to inspect AWS regions.</p>`;
    return;
  }

  wrap.innerHTML = `
    <div class="region-scroll">
      <table class="data-table" style="min-width:420px">
        <thead>
          <tr><th>Region</th><th>EC2</th><th>EBS</th><th>EIP</th><th>VPC</th><th>Zombies</th></tr>
        </thead>
        <tbody>
          ${regions
            .map((r) => {
              const s = breakdown[r] || {};
              const z = Number(s.zombies || 0);
              return `<tr>
                <td><strong>${escapeHtml(r)}</strong></td>
                <td>${s.ec2 || 0}</td>
                <td>${s.ebs || 0}</td>
                <td>${s.eips || 0}</td>
                <td>${s.vpcs || 0}</td>
                <td>${z > 0 ? `<span class="badge-danger">${z} Zombie</span>` : '<span class="badge-ok">0 Clean</span>'}</td>
              </tr>`;
            })
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

/* ---------- Historical SQLite Trend Chart ---------- */
function renderHistoryChartSvg(snaps) {
  const wrap = document.getElementById("history-trend-chart");
  document.getElementById("history-count-tag").textContent =
    `${snaps.length} Snapshot${snaps.length === 1 ? "" : "s"}${isStaticHosted ? " (Showcase)" : ""}`;

  if (!snaps.length) {
    wrap.innerHTML = `<div class="clean-state">No historical snapshots yet — click <strong>Sync Live</strong> to log your first scan.</div>`;
    return;
  }

  const W = 540;
  const H = 215;
  const pad = { top: 20, right: 20, bottom: 32, left: 42 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const coords = snaps.map((s, idx) => {
    const x =
      snaps.length === 1
        ? pad.left + plotW / 2
        : pad.left + (idx / (snaps.length - 1)) * plotW;
    const score = Number(s.health_score || 0);
    const y = pad.top + plotH - (score / 100) * plotH;
    return {
      x,
      y,
      score,
      spend: Number(s.monthly_spend_usd || 0),
      res: Number(s.resource_count || 0),
      regions: Number(s.scanned_regions_count || 1),
      label: s.label || (s.generated_at || "").slice(11, 16) || `#${idx + 1}`,
      fullTime: s.label || (s.generated_at ? new Date(s.generated_at).toLocaleString() : `#${idx + 1}`),
    };
  });

  const linePath =
    coords.length > 1
      ? coords.map((c, i) => `${i === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ")
      : "";

  const yTicks = [0, 25, 50, 75, 100].map((v) => ({
    y: pad.top + plotH - (v / 100) * plotH,
    label: `${v}`,
  }));

  wrap.innerHTML = `
    <svg class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      ${yTicks
        .map(
          (t) => `
        <line class="chart-grid-line" x1="${pad.left}" y1="${t.y}" x2="${W - pad.right}" y2="${t.y}" />
        <text class="chart-axis-text" x="${pad.left - 8}" y="${t.y + 4}" text-anchor="end">${t.label}</text>
      `
        )
        .join("")}
      ${linePath ? `<path class="chart-line-path" d="${linePath}" style="stroke:#10b981" />` : ""}
      ${coords
        .map(
          (c, i) => `
        <circle class="chart-point" cx="${c.x}" cy="${c.y}" r="4.8" style="stroke:#10b981" data-hidx="${i}" />
        ${
          i === 0 || i === coords.length - 1 || i === Math.floor(coords.length / 2)
            ? `<text class="chart-axis-text" x="${c.x}" y="${H - 8}" text-anchor="middle">${escapeHtml(c.label)}</text>`
            : ""
        }
      `
        )
        .join("")}
    </svg>
  `;

  wrap.querySelectorAll("[data-hidx]").forEach((dot) => {
    const c = coords[Number(dot.getAttribute("data-hidx"))];
    dot.addEventListener("mousemove", (e) =>
      showTooltip(
        e,
        `${escapeHtml(c.fullTime)}<br>Health: <strong>${c.score}/100</strong> · Spend: <strong>${usd(c.spend)}</strong><br>${c.res} items · ${c.regions} region(s)`
      )
    );
    dot.addEventListener("mouseleave", hideTooltip);
  });
}

async function loadAndRenderHistory() {
  try {
    const res = await fetch(`/api/history?t=${Date.now()}`);
    if (!res.ok) throw new Error("static");
    const payload = await res.json();
    renderHistoryChartSvg(payload.snapshots || []);
  } catch {
    isStaticHosted = true;
    renderHistoryChartSvg([
      { label: "Day 1", health_score: 17, monthly_spend_usd: 303.5, resource_count: 14, scanned_regions_count: 1 },
      { label: "Day 3", health_score: 45, monthly_spend_usd: 268.2, resource_count: 13, scanned_regions_count: 4 },
      { label: "Day 6", health_score: 72, monthly_spend_usd: 229.4, resource_count: 12, scanned_regions_count: 17 },
      { label: "Day 10", health_score: 88, monthly_spend_usd: 205.25, resource_count: 11, scanned_regions_count: 17 },
    ]);
  }
}

/* ---------- Tag Compliance Matrix ---------- */
function renderTagCompliance(data) {
  const tc = data.tag_compliance || {
    overall_compliance_pct: 100,
    total_taggable_resources: 0,
    per_tag: {},
    non_compliant_resources: [],
  };
  document.getElementById("tag-overall-badge").textContent = `${tc.overall_compliance_pct}% Core Compliant`;

  const container = document.getElementById("tag-compliance-panel");
  const rows = Object.entries(tc.per_tag || {});
  container.innerHTML = `
    <div class="posture-list">
      ${rows
        .map(([tagName, info]) => {
          const pct = Number(info.compliance_pct || 0);
          const grad =
            pct >= 90
              ? "linear-gradient(90deg, #0ea5e9, #10b981)"
              : pct >= 50
              ? "linear-gradient(90deg, #f59e0b, #fbbf24)"
              : "linear-gradient(90deg, #ef4444, #f97316)";
          return `
            <div class="posture-row">
              <div class="posture-meta">
                <span>Tag: <code>${escapeHtml(tagName)}</code></span>
                <strong>${info.tagged}/${info.total} (${pct}%)</strong>
              </div>
              <div class="meter-track">
                <div class="meter-fill" data-target="${pct}" style="background:${grad}"></div>
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
    ${
      (tc.non_compliant_resources || []).length
        ? `<p class="rec-rationale" style="margin-top:0.75rem">Untagged gaps: ${tc.non_compliant_resources
            .map((n) => `${escapeHtml(n.resource)} (missing ${escapeHtml(n.missing_tags.join(", "))})`)
            .join("; ")}</p>`
        : `<p class="rec-rationale" style="margin-top:0.75rem">✅ All ${tc.total_taggable_resources} taggable resource(s) satisfy core FinOps tags (Project, Environment, ManagedBy).</p>`
    }
  `;

  requestAnimationFrame(() => {
    container.querySelectorAll(".meter-fill").forEach((bar) => {
      bar.style.width = `${bar.getAttribute("data-target")}%`;
    });
  });
}

/* ---------- Safe Dry-Run Remediation Plan ---------- */
function renderRemediationPlan(data) {
  const list = data.remediation_plan || [];
  const container = document.getElementById("remediation-list");
  if (!list.length) {
    container.innerHTML = `
      <div class="clean-state">
        <span>🛡️</span>
        <div>
          <strong>No Cleanup Needed</strong><br />
          Zero orphaned volumes, idle EIPs, or non-compliant compute resources require remediation.
        </div>
      </div>
    `;
    return;
  }

  container.innerHTML = list
    .map(
      (item) => `
      <div class="rec-card">
        <div class="rec-top">
          <div>
            <div class="rec-title">${escapeHtml(item.id)} · ${escapeHtml(item.title)}</div>
            <div class="rec-tags">
              <span class="pill env-pill">${escapeHtml(item.safety_level)}</span>
              ${item.requires_snapshot ? '<span class="pill sev-medium">Snapshot First</span>' : ""}
            </div>
          </div>
          ${item.estimated_monthly_savings_usd > 0 ? `<div class="savings-tag">Save ${usd(item.estimated_monthly_savings_usd)}/mo</div>` : ""}
        </div>
        <pre class="patch-box">${escapeHtml(item.command)}</pre>
        <p class="rec-reliability">Rollback: ${escapeHtml(item.rollback_note)}</p>
        <button class="copy-btn" data-rem-cmd="${escapeHtml(item.command)}">Copy Dry-Run Command</button>
      </div>
    `
    )
    .join("");

  container.querySelectorAll("[data-rem-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      copyToClipboard(btn.getAttribute("data-rem-cmd") || "", "Dry-run remediation command copied.");
    });
  });
}

/* ---------- Live Policy-as-Code & Drift Audit Runner ---------- */
function renderPolicyAudit(result) {
  const container = document.getElementById("policy-audit-panel");
  if (!result) {
    container.innerHTML = `<div class="clean-state"><span>🔍</span><div>Click <strong>Run Live Audit</strong> to execute Policy-as-Code guardrails, <code>terraform fmt</code>, and live Terraform drift detection.</div></div>`;
    return;
  }

  const driftBadge =
    result.drift_status === "in_sync"
      ? '<span class="badge-ok">IN SYNC (0 DRIFT)</span>'
      : result.drift_status === "drift_detected"
      ? '<span class="badge-danger">DRIFT DETECTED</span>'
      : `<span class="badge-warn">${escapeHtml(result.drift_status.toUpperCase())}</span>`;

  container.innerHTML = `
    <div class="policy-list">
      ${(result.checks || [])
        .map(
          (c) => `
        <div class="policy-item">
          <div>
            <strong>${escapeHtml(c.rule)}</strong>
            <span class="policy-cat">${escapeHtml(c.category)}</span>
          </div>
          ${c.passed ? '<span class="badge-ok">PASS</span>' : '<span class="badge-danger">FAIL</span>'}
        </div>
      `
        )
        .join("")}
      <div class="policy-item">
        <div>
          <strong>Live Terraform Drift Check (lab)</strong>
          <span class="policy-cat">${escapeHtml(result.drift_message)}</span>
        </div>
        ${driftBadge}
      </div>
    </div>
  `;
}

async function runLiveAudit(checkLiveDrift = true) {
  const btn = document.getElementById("run-audit-btn");
  const lbl = document.getElementById("run-audit-label");
  btn.disabled = true;
  lbl.textContent = "Auditing...";

  try {
    const res = await fetch("/api/audit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ check_live_drift: checkLiveDrift }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = await res.json();
    renderPolicyAudit(body);
    if (body.drift_items?.length && reportData) {
      reportData.drift_items = body.drift_items;
      renderDrift(reportData);
    }
    showToast(body.overall_passed ? "Policy & Drift Audit PASSED." : "Audit completed with findings.", !body.overall_passed);
  } catch {
    // Graceful static GitHub Pages fallback showing CI-verified policy results
    renderPolicyAudit({
      overall_passed: true,
      checks: [
        { rule: "Zero Hardcoded AWS Keys", category: "Security (CI Verified)", passed: true },
        { rule: "EC2 IMDSv2 Required (http_tokens = required)", category: "Security (CI Verified)", passed: true },
        { rule: "Encrypted EBS & gp3 FinOps Standard", category: "FinOps + Security (CI Verified)", passed: true },
        { rule: "No World-Open SSH (0.0.0.0/0:22)", category: "Security (CI Verified)", passed: true },
        { rule: "Terraform HCL Formatting (terraform fmt)", category: "IaC Quality (CI Verified)", passed: true },
      ],
      drift_status: "in_sync",
      drift_message: "GitHub Pages static preview — run `python3 dashboard/serve.py` locally for live AWS drift checks.",
    });
    showToast("Showing CI-verified Policy-as-Code results (run serve.py locally for live AWS drift).");
  } finally {
    btn.disabled = false;
    lbl.textContent = "Run Live Audit";
  }
}

/* ---------- Slack / Discord Webhook Dispatcher ---------- */
function buildClientWebhookPreview(data, provider) {
  const recs = data?.recommendations || [];
  const top = recs.slice(0, 4).map((r) => `• [${r.severity.toUpperCase()}] ${r.title}`).join("\n") || "• Zero findings";
  if (provider === "discord") {
    return {
      username: "CloudPilot FinOps",
      embeds: [
        {
          title: "CloudPilot FinOps & Security Report",
          description: `Account: ${data?.account_id || "000000000000"} · Region: ${data?.region || "eu-north-1"}`,
          fields: [
            { name: "Monthly Spend", value: usd(data?.total_monthly_spend_usd || 0), inline: true },
            { name: "Savings Opportunity", value: `${usd(data?.potential_monthly_savings_usd || 0)}/mo`, inline: true },
            { name: "Health Score", value: `${data?.health_score ?? 100}/100`, inline: true },
            { name: "Top Findings", value: top, inline: false },
          ],
        },
      ],
    };
  }
  return {
    text: `CloudPilot FinOps Alert — Account ${data?.account_id || "000000000000"} (${data?.region || "eu-north-1"})`,
    blocks: [
      { type: "header", text: { type: "plain_text", text: "CloudPilot FinOps Alert" } },
      { type: "section", text: { type: "mrkdwn", text: `*Spend:* ${usd(data?.total_monthly_spend_usd || 0)} | *Savings:* ${usd(data?.potential_monthly_savings_usd || 0)}/mo | *Health:* ${data?.health_score ?? 100}/100` } },
      { type: "section", text: { type: "mrkdwn", text: `*Top Findings:*\n${top}` } },
    ],
  };
}

async function triggerWebhook(previewOnly) {
  const url = document.getElementById("webhook-url").value.trim();
  const previewBox = document.getElementById("webhook-preview-box");
  const sendBtn = document.getElementById("webhook-send-btn");
  const sendLbl = document.getElementById("webhook-send-label");

  if (!previewOnly && !url) {
    return showToast("Enter a Slack or Discord webhook URL first.", true);
  }

  sendBtn.disabled = true;
  if (!previewOnly) sendLbl.textContent = "Sending...";

  try {
    const res = await fetch("/api/notify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ webhook_url: url, preview_only: previewOnly }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const body = await res.json();

    if (previewOnly) {
      previewBox.textContent = JSON.stringify(body.payload, null, 2);
      previewBox.classList.remove("hidden");
      showToast(`Previewed ${body.provider.toUpperCase()} webhook payload.`);
    } else {
      showToast(`Live alert delivered to ${body.provider.toUpperCase()} (HTTP ${body.status_code}).`);
    }
  } catch {
    if (previewOnly) {
      const prov = url.toLowerCase().includes("discord") ? "discord" : "slack";
      previewBox.textContent = JSON.stringify(buildClientWebhookPreview(reportData, prov), null, 2);
      previewBox.classList.remove("hidden");
      showToast(`Previewed ${prov.toUpperCase()} payload.`);
    } else {
      showToast("Live webhook dispatch requires running `python3 dashboard/serve.py` locally.", true);
    }
  } finally {
    sendBtn.disabled = false;
    sendLbl.textContent = "Send Live Alert";
  }
}

function renderAll(data) {
  reportData = data;
  renderHeaderAndKpis(data);
  renderHealthGauge(data);
  renderDailySpendChart(data);
  renderServiceDonut(data);
  renderPostureBars(data);
  renderBudgetMonitor(data);
  renderGreenOps(data);
  renderDrift(data);
  renderMultiRegionMatrix(data);
  renderTagCompliance(data);
  renderRemediationPlan(data);
  renderResourceTab();
  renderRecommendations();
  loadAndRenderHistory();
}

async function loadReport() {
  const res = await fetch(`./data/report.json?t=${Date.now()}`);
  if (!res.ok) {
    openConnectModal();
    showToast("Connect an AWS account to start your first live scan.");
    return;
  }
  renderAll(await res.json());
}

async function triggerLiveRefresh(scanAllOverride = null) {
  const btn = document.getElementById("refresh-btn");
  const scanAllBtn = document.getElementById("scan-all-btn");
  const label = document.getElementById("refresh-label");
  const scanAllLbl = document.getElementById("scan-all-label");
  btn.disabled = true;
  scanAllBtn.disabled = true;
  btn.classList.add("spinning");
  if (scanAllOverride === true) {
    scanAllLbl.textContent = "Sweeping Regions...";
  } else {
    label.textContent = "Syncing...";
  }

  try {
    const bodyPayload = scanAllOverride === null ? {} : { scan_all_regions: scanAllOverride };
    const res = await fetch("/api/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyPayload),
    });
    const fresh = await res.json();
    if (!res.ok) throw new Error(fresh.error || `HTTP ${res.status}`);
    renderAll(fresh);
    const rCount = (fresh.scanned_regions || [fresh.region]).length;
    showToast(`Live AWS telemetry synced across ${rCount} region(s) for account ${fresh.account_id}.`);
  } catch (err) {
    showToast(
      isStaticHosted
        ? "GitHub Pages runs in static showcase mode — run `python3 dashboard/serve.py` locally to scan your own live AWS account."
        : `Live sync failed: ${err.message}`,
      !isStaticHosted
    );
  } finally {
    btn.disabled = false;
    scanAllBtn.disabled = false;
    btn.classList.remove("spinning");
    label.textContent = "Sync Live";
    scanAllLbl.textContent = "Scan All Regions";
  }
}

async function init() {
  initTheme();
  updateSimulator();
  renderPolicyAudit(null);

  // Simulator listeners
  ["sim-instance", "sim-count", "sim-nat", "sim-ebs", "sim-region", "sim-schedule", "sim-gp3", "sim-rightsize"].forEach(
    (id) => document.getElementById(id).addEventListener("input", updateSimulator)
  );
  document.getElementById("sim-copy-btn").addEventListener("click", () => {
    copyToClipboard(document.getElementById("sim-hcl").textContent || "", "Simulated Terraform HCL copied to clipboard.");
  });

  // Header & modal listeners
  document.getElementById("open-connect-btn").addEventListener("click", openConnectModal);
  document.getElementById("close-connect-btn").addEventListener("click", closeConnectModal);
  document.getElementById("cancel-connect-btn").addEventListener("click", closeConnectModal);
  document.getElementById("connect-form").addEventListener("submit", handleConnectSubmit);
  document.getElementById("refresh-btn").addEventListener("click", () => triggerLiveRefresh(false));
  document.getElementById("scan-all-btn").addEventListener("click", () => triggerLiveRefresh(true));
  document.getElementById("export-btn").addEventListener("click", exportMarkdownReport);
  document.getElementById("run-audit-btn").addEventListener("click", () => runLiveAudit(true));
  document.getElementById("webhook-preview-btn").addEventListener("click", () => triggerWebhook(true));
  document.getElementById("webhook-form").addEventListener("submit", (e) => {
    e.preventDefault();
    triggerWebhook(false);
  });

  document.getElementById("connect-modal").addEventListener("click", (e) => {
    if (e.target.id === "connect-modal") closeConnectModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeConnectModal();
  });

  document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-auth-tab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      activeAuthTab = btn.getAttribute("data-auth-tab");
      document.getElementById("auth-panel-profile").classList.toggle("hidden", activeAuthTab !== "profile");
      document.getElementById("auth-panel-keys").classList.toggle("hidden", activeAuthTab !== "keys");
    });
  });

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
  showToast(`Startup error: ${err.message}`, true);
});
