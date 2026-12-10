"""Generates concrete Terraform recommendations, savings math, posture scores, and FinOps reports."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from engine.analyzers import Finding, analyze_inventory
from engine.analyzers.governance import build_dry_run_remediation_plan, build_tag_compliance_matrix
from engine.models import CloudInventory, FinOpsReport, Recommendation
from engine.utils.greenops import compute_greenops_summary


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
            "# infrastructure/modules/compute/main.tf\n"
            '- volume_type = "gp2"\n'
            '+ volume_type = "gp3"'
        )
    if cat == "unattached_ebs":
        return (
            f"# Remove orphaned aws_ebs_volume ({finding.resource_id}) after final snapshot\n"
            f'- resource "aws_ebs_volume" "{finding.resource_id}" {{ ... }}'
        )
    if cat == "unused_eip":
        return (
            f"# Release unused Elastic IP ({meta.get('public_ip', finding.resource_id)})\n"
            f'- resource "aws_eip" "{finding.resource_id}" {{ ... }}'
        )
    if cat == "security_risk" and "IMDSv2" in finding.title:
        return (
            "metadata_options {\n"
            '  http_endpoint = "enabled"\n'
            '  http_tokens   = "required"\n'
            "}"
        )
    if cat == "security_risk" and "S3 bucket" in finding.title:
        return (
            'resource "aws_s3_bucket_public_access_block" "this" {\n'
            f'  bucket                  = "{finding.resource_id}"\n'
            "  block_public_acls       = true\n"
            "  block_public_policy     = true\n"
            "  ignore_public_acls      = true\n"
            "  restrict_public_buckets = true\n"
            "}"
        )
    if cat == "security_risk" and "Security Group" in finding.title:
        return (
            "# Remove 0.0.0.0/0 SSH rule in infrastructure/modules/security/main.tf\n"
            '- cidr_blocks = ["0.0.0.0/0"]\n'
            '+ cidr_blocks = [] # Use AWS SSM Session Manager'
        )
    if cat == "security_risk":
        return "root_block_device {\n  encrypted = true\n}"
    if cat == "tag_governance":
        return (
            "default_tags {\n"
            "  tags = {\n"
            '    Project     = "CloudPilot"\n'
            f'    Environment = "{finding.environment}"\n'
            '    ManagedBy   = "Terraform"\n'
            "  }\n"
            "}"
        )
    return "# Apply via infrastructure/global/budgets/main.tf"


def compute_health_score(findings: list[Finding], drift_count: int) -> int:
    """Calculate a 0-100 CloudPilot FinOps & Reliability Health Score."""
    penalties = {"high": 12, "medium": 6, "low": 3}
    deduction = sum(penalties.get(f.severity, 3) for f in findings) + (drift_count * 8)
    return max(0, min(100, 100 - deduction))


def compute_posture_scores(inventory: CloudInventory, findings: list[Finding]) -> dict[str, int]:
    """Compute per-pillar 0-100 FinOps & Security posture scores from real AWS telemetry."""
    cost_guardrails = 100 if inventory.budgets else (65 if inventory.mode == "demo" else 20)

    has_lock_table = any(t.billing_mode == "PAY_PER_REQUEST" for t in inventory.dynamodb_tables)
    has_versioned_bucket = any(b.versioning_enabled for b in inventory.s3_buckets)
    state_locking = 100 if (has_lock_table and has_versioned_bucket) else (80 if inventory.mode == "demo" else 40)

    storage_issues = sum(
        1 for f in findings if f.category in ("unattached_ebs", "storage_modernization") or "S3 bucket" in f.title or "EBS" in f.title
    )
    storage_security = max(0, 100 - storage_issues * 20)

    net_issues = sum(1 for f in findings if f.category == "unused_eip" or "Security Group" in f.title)
    network_security = max(0, 100 - net_issues * 25)

    compute_issues = sum(1 for f in findings if f.category in ("idle_compute", "rightsizing") or "IMDSv2" in f.title)
    compute_efficiency = max(0, 100 - compute_issues * 20)

    drift_hygiene = max(0, 100 - len(inventory.drift_items) * 25)

    return {
        "Cost Guardrails": cost_guardrails,
        "State & Locking": state_locking,
        "Storage & Encryption": storage_security,
        "Network Security": network_security,
        "Compute Efficiency": compute_efficiency,
        "Drift Hygiene": drift_hygiene,
    }


def build_report(inventory: CloudInventory) -> FinOpsReport:
    """Run all analyzers and compile a complete FinOpsReport with live telemetry & patches."""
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

    sev_order = {"high": 0, "medium": 1, "low": 2}
    recommendations.sort(key=lambda r: (-r.monthly_savings_usd, sev_order.get(r.severity, 3)))

    estimated_resource_spend = round(
        sum(i.monthly_cost_usd for i in inventory.ec2_instances)
        + sum(v.monthly_cost_usd for v in inventory.ebs_volumes)
        + sum(e.monthly_cost_usd for e in inventory.elastic_ips),
        2,
    )
    budget_actual = round(max((b.actual_spend_usd for b in inventory.budgets), default=0.0), 2)
    total_spend = max(estimated_resource_spend, budget_actual)

    total_monthly_savings = round(sum(r.monthly_savings_usd for r in recommendations), 2)
    total_annual_savings = round(total_monthly_savings * 12, 2)
    savings_pct = round((total_monthly_savings / total_spend) * 100, 1) if total_spend > 0 else 0.0

    health_score = compute_health_score(findings, len(inventory.drift_items))
    posture_scores = compute_posture_scores(inventory, findings)

    service_distribution = {
        "S3 Buckets": len(inventory.s3_buckets),
        "DynamoDB": len(inventory.dynamodb_tables),
        "AWS Budgets": len(inventory.budgets),
        "IAM Roles/Policies": len(inventory.iam_summary.roles) + len(inventory.iam_summary.custom_policies),
        "VPCs": len(inventory.vpcs),
        "Security Groups": len(inventory.security_groups),
        "EC2 Instances": len(inventory.ec2_instances),
        "EBS Volumes": len(inventory.ebs_volumes),
        "Elastic IPs": len(inventory.elastic_ips),
    }

    running_types = [i.instance_type for i in inventory.ec2_instances if i.state == "running"]
    total_ebs_gb = sum(v.size_gb for v in inventory.ebs_volumes)
    greenops = compute_greenops_summary(inventory.region, running_types, total_ebs_gb)
    tag_compliance = build_tag_compliance_matrix(inventory)
    remediation_plan = build_dry_run_remediation_plan(inventory, recommendations)
    scanned_regions = inventory.scanned_regions or [inventory.region]
    regional_breakdown = inventory.regional_breakdown or {
        inventory.region: {
            "ec2": len(inventory.ec2_instances),
            "ebs": len(inventory.ebs_volumes),
            "eips": len(inventory.elastic_ips),
            "vpcs": len(inventory.vpcs),
            "sgs": len(inventory.security_groups),
            "zombies": sum(1 for v in inventory.ebs_volumes if v.state == "available")
            + sum(1 for e in inventory.elastic_ips if not e.associated),
        }
    }

    return FinOpsReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        mode=inventory.mode,
        account_id=inventory.account_id,
        region=inventory.region,
        identity_arn=inventory.identity_arn,
        total_monthly_spend_usd=total_spend,
        potential_monthly_savings_usd=total_monthly_savings,
        potential_annual_savings_usd=total_annual_savings,
        savings_percentage=savings_pct,
        health_score=health_score,
        inventory_summary={
            "ec2_instances": len(inventory.ec2_instances),
            "ebs_volumes": len(inventory.ebs_volumes),
            "elastic_ips": len(inventory.elastic_ips),
            "s3_buckets": len(inventory.s3_buckets),
            "dynamodb_tables": len(inventory.dynamodb_tables),
            "budgets": len(inventory.budgets),
            "vpcs": len(inventory.vpcs),
            "security_groups": len(inventory.security_groups),
            "iam_roles": len(inventory.iam_summary.roles),
            "iam_policies": len(inventory.iam_summary.custom_policies),
            "iam_users": len(inventory.iam_summary.users),
            "drift_items": len(inventory.drift_items),
            "recommendations": len(recommendations),
        },
        posture_scores=posture_scores,
        service_distribution=service_distribution,
        budgets=list(inventory.budgets),
        daily_costs=list(inventory.daily_costs),
        service_costs=list(inventory.service_costs),
        cost_explorer_status=inventory.cost_explorer_status,
        greenops=greenops,
        scanned_regions=scanned_regions,
        regional_breakdown=regional_breakdown,
        tag_compliance=tag_compliance,
        remediation_plan=remediation_plan,
        resources={
            "s3_buckets": [asdict(x) for x in inventory.s3_buckets],
            "dynamodb_tables": [asdict(x) for x in inventory.dynamodb_tables],
            "budgets": [asdict(x) for x in inventory.budgets],
            "vpcs": [asdict(x) for x in inventory.vpcs],
            "security_groups": [asdict(x) for x in inventory.security_groups],
            "iam": asdict(inventory.iam_summary),
            "ec2_instances": [asdict(x) for x in inventory.ec2_instances],
            "ebs_volumes": [asdict(x) for x in inventory.ebs_volumes],
            "elastic_ips": [asdict(x) for x in inventory.elastic_ips],
        },
        recommendations=recommendations,
        drift_items=list(inventory.drift_items),
    )
