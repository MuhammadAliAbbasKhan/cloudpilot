"""Tag compliance matrix and safe dry-run remediation plan generator."""

from __future__ import annotations

from typing import Any

from engine.models import CloudInventory, Recommendation

GOVERNANCE_TAGS = ("Project", "Environment", "ManagedBy", "Purpose", "CostCenter")


def build_tag_compliance_matrix(inventory: CloudInventory) -> dict[str, Any]:
    """Evaluate FinOps cost-allocation tag coverage across all taggable live resources."""
    taggable_items: list[tuple[str, str, dict[str, str]]] = []

    for b in inventory.s3_buckets:
        taggable_items.append(("S3 Bucket", b.name, b.tags))
    for i in inventory.ec2_instances:
        taggable_items.append(("EC2 Instance", f"{i.name} ({i.instance_id})", i.tags))
    for v in inventory.ebs_volumes:
        taggable_items.append(("EBS Volume", v.volume_id, v.tags))

    total = len(taggable_items)
    per_tag: dict[str, dict[str, Any]] = {}
    for key in GOVERNANCE_TAGS:
        tagged_count = sum(1 for _, _, tags in taggable_items if key in tags and str(tags[key]).strip())
        pct = round((tagged_count / total) * 100) if total > 0 else 100
        per_tag[key] = {
            "tagged": tagged_count,
            "total": total,
            "compliance_pct": pct,
        }

    # Core required FinOps triad (Project, Environment, ManagedBy)
    core_keys = ("Project", "Environment", "ManagedBy")
    core_compliant = sum(
        1 for _, _, tags in taggable_items if all(k in tags and str(tags[k]).strip() for k in core_keys)
    )
    overall_pct = round((core_compliant / total) * 100) if total > 0 else 100

    non_compliant = []
    for rtype, name, tags in taggable_items:
        missing = [k for k in core_keys if k not in tags or not str(tags[k]).strip()]
        if missing:
            non_compliant.append({"resource_type": rtype, "resource": name, "missing_tags": missing})

    return {
        "total_taggable_resources": total,
        "core_compliant_resources": core_compliant,
        "overall_compliance_pct": overall_pct,
        "per_tag": per_tag,
        "non_compliant_resources": non_compliant,
    }


def build_dry_run_remediation_plan(
    inventory: CloudInventory,
    recommendations: list[Recommendation],
) -> list[dict[str, Any]]:
    """Generate safe, dry-run-first cleanup & remediation commands with rollback guidance."""
    plan: list[dict[str, Any]] = []
    region = inventory.region

    for rec in recommendations:
        cat = rec.category
        if cat == "unattached_ebs":
            plan.append(
                {
                    "id": rec.id,
                    "title": f"Snapshot & Dry-Run Delete Orphaned EBS {rec.resource_id}",
                    "safety_level": "SAFE_DRY_RUN",
                    "requires_snapshot": True,
                    "estimated_monthly_savings_usd": rec.monthly_savings_usd,
                    "command": (
                        f"# Step 1: Safety snapshot first\n"
                        f"aws ec2 create-snapshot --region {region} --volume-id {rec.resource_id} "
                        f"--description 'CloudPilot pre-cleanup backup'\n"
                        f"# Step 2: Dry-run delete verification\n"
                        f"aws ec2 delete-volume --region {region} --volume-id {rec.resource_id} --dry-run"
                    ),
                    "rollback_note": "Restore volume anytime from the pre-cleanup EBS snapshot.",
                }
            )
        elif cat == "unused_eip":
            plan.append(
                {
                    "id": rec.id,
                    "title": f"Dry-Run Release Idle Elastic IP {rec.resource_id}",
                    "safety_level": "SAFE_DRY_RUN",
                    "requires_snapshot": False,
                    "estimated_monthly_savings_usd": rec.monthly_savings_usd,
                    "command": f"aws ec2 release-address --region {region} --allocation-id {rec.resource_id} --dry-run",
                    "rollback_note": "Re-allocate via Terraform (`aws_eip`) if needed later.",
                }
            )
        elif cat == "idle_compute":
            plan.append(
                {
                    "id": rec.id,
                    "title": f"Dry-Run Stop Idle Non-Prod EC2 {rec.resource_id}",
                    "safety_level": "SAFE_DRY_RUN",
                    "requires_snapshot": False,
                    "estimated_monthly_savings_usd": rec.monthly_savings_usd,
                    "command": f"aws ec2 stop-instances --region {region} --instance-ids {rec.resource_id} --dry-run",
                    "rollback_note": f"Start immediately with `aws ec2 start-instances --instance-ids {rec.resource_id}`.",
                }
            )
        elif cat == "storage_modernization":
            plan.append(
                {
                    "id": rec.id,
                    "title": f"Zero-Downtime Dry-Run gp2 -> gp3 Upgrade ({rec.resource_id})",
                    "safety_level": "ZERO_DOWNTIME",
                    "requires_snapshot": False,
                    "estimated_monthly_savings_usd": rec.monthly_savings_usd,
                    "command": (
                        f"aws ec2 modify-volume --region {region} --volume-id {rec.resource_id} "
                        f"--volume-type gp3 --dry-run"
                    ),
                    "rollback_note": "Online modification; revert to gp2 after 6h cooldown if required.",
                }
            )
        else:
            plan.append(
                {
                    "id": rec.id,
                    "title": f"Terraform Declarative Remediation: {rec.title}",
                    "safety_level": "TERRAFORM_PLAN",
                    "requires_snapshot": False,
                    "estimated_monthly_savings_usd": rec.monthly_savings_usd,
                    "command": (
                        f"# Apply patch in infrastructure/environments/{rec.environment}/main.tf then preview:\n"
                        f"terraform -chdir=infrastructure/environments/{rec.environment} plan"
                    ),
                    "rollback_note": "Revert the Git commit and re-run `terraform apply`.",
                }
            )

    return plan
