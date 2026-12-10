"""Zero-dependency Slack & Discord webhook alert dispatcher for CloudPilot."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


def detect_webhook_provider(webhook_url: str) -> str:
    url = webhook_url.strip().lower()
    if "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url:
        return "discord"
    if "hooks.slack.com/" in url:
        return "slack"
    return "generic"


def build_alert_payload(report: dict[str, Any], provider: str = "slack") -> dict[str, Any]:
    """Build a rich formatted FinOps & Security alert payload for Slack or Discord."""
    account = report.get("account_id", "unknown")
    region = report.get("region", "unknown")
    spend = float(report.get("total_monthly_spend_usd", 0.0))
    savings = float(report.get("potential_monthly_savings_usd", 0.0))
    health = int(report.get("health_score", 100))
    recs = report.get("recommendations") or []
    high_risks = [r for r in recs if r.get("severity") == "high"]
    drift_count = len(report.get("drift_items") or [])
    regions_scanned = len(report.get("scanned_regions") or [region])

    status_emoji = "✅" if health >= 85 and not high_risks and drift_count == 0 else "⚠️"
    summary_line = (
        f"{status_emoji} CloudPilot Live FinOps Alert — Account `{account}` ({region}, {regions_scanned} region(s))"
    )
    top_findings = [f"• [{r['severity'].upper()}] {r['title']}" for r in recs[:5]]
    findings_text = "\n".join(top_findings) if top_findings else "• Zero open FinOps waste or security findings."

    if provider == "discord":
        color = 0x10B981 if health >= 85 and not high_risks else (0xF59E0B if health >= 60 else 0xEF4444)
        return {
            "username": "CloudPilot FinOps",
            "embeds": [
                {
                    "title": f"{status_emoji} CloudPilot FinOps & Security Report",
                    "description": f"**Account:** `{account}` · **Primary Region:** `{region}` · **Regions Scanned:** `{regions_scanned}`",
                    "color": color,
                    "fields": [
                        {"name": "Monthly Spend", "value": f"${spend:.2f}", "inline": True},
                        {"name": "Savings Opportunity", "value": f"${savings:.2f}/mo", "inline": True},
                        {"name": "Health Score", "value": f"{health}/100", "inline": True},
                        {"name": "High-Risk Findings", "value": str(len(high_risks)), "inline": True},
                        {"name": "Terraform Drift", "value": str(drift_count), "inline": True},
                        {"name": "Top Findings", "value": findings_text, "inline": False},
                    ],
                }
            ],
        }

    # Slack / generic Block Kit payload
    return {
        "text": summary_line,
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": f"{status_emoji} CloudPilot FinOps Alert"}},
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Account:*\n`{account}`"},
                    {"type": "mrkdwn", "text": f"*Region(s):*\n`{region}` ({regions_scanned} scanned)"},
                    {"type": "mrkdwn", "text": f"*Monthly Spend:*\n`${spend:.2f}`"},
                    {"type": "mrkdwn", "text": f"*Savings Opportunity:*\n`${savings:.2f}/mo`"},
                    {"type": "mrkdwn", "text": f"*Health Score:*\n`{health}/100`"},
                    {"type": "mrkdwn", "text": f"*High Risks / Drift:*\n`{len(high_risks)}` / `{drift_count}`"},
                ],
            },
            {"type": "section", "text": {"type": "mrkdwn", "text": f"*Top Findings:*\n{findings_text}"}},
        ],
    }


def send_webhook_alert(webhook_url: str, report: dict[str, Any], timeout: int = 10) -> dict[str, Any]:
    """Dispatch a live webhook notification to Slack or Discord."""
    url = webhook_url.strip()
    if not (url.startswith("https://") or url.startswith("http://")):
        raise ValueError("Webhook URL must start with https://")

    provider = detect_webhook_provider(url)
    payload = build_alert_payload(report, provider=provider)
    data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "CloudPilot-FinOps/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return {
                "delivered": True,
                "provider": provider,
                "status_code": resp.status,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"Webhook rejected with HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Webhook connection failed: {exc.reason}") from exc
