"""Generates concrete Terraform recommendations, savings math, and FinOps health scores."""

from __future__ import annotations

from datetime import datetime, timezone

from engine.analyzers import Finding, analyze_inventory
from engine.models import CloudInventory, FinOpsReport, Recommendation


def _render_terraform_patch(finding: Finding) -> str:
    cat = finding.category
    meta = finding.metadata

    if cat in ("idle_compute", "rightsizing"):
        current = meta.get("instance_type", "t3.medium")
        target = meta.get("target_type", "t3.micro")
        return (
            f"# infrastructure/environments/{finding.environment}/main.tf\n"
            f'- instance_type = "{current}"\n'
            f'+ instance_type = "{target}"'
        )
    if cat == "storage_modernization":
        return (
            f"# infrastructure/modules/compute/main.tf\n"
            f'- volume_type = "gp2"\n'
            f'+ volume_type = "gp3"'
        )
    if cat == "unattached_ebs":
        return (
            f"# Remove orphaned aws_ebs_volume ({finding.resource_id}) after final snapshot\n"
            f"- resource \"aws_ebs_volume\" \"{finding.resource_id}\" {{ ... }}"
        )
    if cat == "unused_eip":
        return (
            f"# Release unused Elastic IP ({meta.get('public_ip', finding.resource_id)})\n"
            f"- resource \"aws_eip\" \"{finding.resource_id}\" {{ ... }}"
        )
    if cat == "security_risk" and "IMDSv2" in finding.title:
        return (
            "metadata_options {\n"
            '  http_endpoint = "enabled"\n'
            '  http_tokens   = "required"\n'
            "}"
        )
    if cat == "security_risk":
        return "root_block_device {\n  encrypted = true\n}"
    if cat == "tag_governance":
        return (
            'default_tags {\n'
            '  tags = {\n'
            '    Project     = "CloudPilot"\n'
            f'    Environment = "{finding.environment}"\n'
            '    ManagedBy   = "Terraform"\n'
            '  }\n'
            '}'
        )
    return "# Review via terraform plan"


def compute_health_score(findings: list[Finding], drift_count: int) -> int:
    """Calculate a 0-100 CloudPilot FinOps & Reliability Health Score."""
    penalties = {"high": 12, "medium": 6, "low": 3}
    deduction = sum(penalties.get(f.severity, 3) for f in findings) + (drift_count * 8)
    return max(0, min(100, 100 - deduction))


def build_report(inventory: CloudInventory) -> FinOpsReport:
    """Run all analyzers and compile a complete FinOpsReport with Terraform patches."""
    findings = analyze_inventory(inventory)

    recommendations: list[Recommendation] = []
    for idx, f in enumerate(findings, start=1):
        monthly_savings = round(max(0.0, f.current_monthly_usd - f.projected_monthly_usd), 2)
        recommendations.append(
            Recommendation(
                id=f"CP-{idx:03d}",
                category=f.category,
                severity=f.severity,
                resource_id=f.resource_id,
                environment=f.environment,
                title=f.title,
                rationale=f.rationale,
                current_monthly_usd=f.current_monthly_usd,
                projected_monthly_usd=f.projected_monthly_usd,
                monthly_savings_usd=monthly_savings,
                annual_savings_usd=round(monthly_savings * 12, 2),
                risk_level=f.risk_level,
                reliability_note=f.reliability_note,
                terraform_patch=_render_terraform_patch(f),
            )
        )

    # Sort recommendations by highest savings first, then severity
    sev_order = {"high": 0, "medium": 1, "low": 2}
    recommendations.sort(key=lambda r: (-r.monthly_savings_usd, sev_order.get(r.severity, 3)))

    total_spend = round(
        sum(i.monthly_cost_usd for i in inventory.ec2_instances)
        + sum(v.monthly_cost_usd for v in inventory.ebs_volumes)
        + sum(e.monthly_cost_usd for e in inventory.elastic_ips),
        2,
    )
    total_monthly_savings = round(sum(r.monthly_savings_usd for r in recommendations), 2)
    total_annual_savings = round(total_monthly_savings * 12, 2)
    savings_pct = round((total_monthly_savings / total_spend) * 100, 1) if total_spend > 0 else 0.0

    health_score = compute_health_score(findings, len(inventory.drift_items))

    return FinOpsReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        mode=inventory.mode,
        account_id=inventory.account_id,
        region=inventory.region,
        total_monthly_spend_usd=total_spend,
        potential_monthly_savings_usd=total_monthly_savings,
        potential_annual_savings_usd=total_annual_savings,
        savings_percentage=savings_pct,
        health_score=health_score,
        inventory_summary={
            "ec2_instances": len(inventory.ec2_instances),
            "ebs_volumes": len(inventory.ebs_volumes),
            "elastic_ips": len(inventory.elastic_ips),
            "drift_items": len(inventory.drift_items),
            "recommendations": len(recommendations),
        },
        recommendations=recommendations,
        drift_items=list(inventory.drift_items),
    )
