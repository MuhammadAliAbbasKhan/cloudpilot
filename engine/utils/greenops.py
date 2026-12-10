"""GreenOps carbon-intensity & renewable energy reference data for AWS regions."""

from __future__ import annotations

from typing import Any

# Reference grid carbon intensity (gCO2eq/kWh) and renewable energy share (%)
REGION_CARBON_PROFILE: dict[str, dict[str, Any]] = {
    "eu-north-1": {"label": "Europe (Stockholm)", "gco2_per_kwh": 12, "renewable_pct": 98, "tier": "Ultra-Green"},
    "ca-central-1": {"label": "Canada (Central)", "gco2_per_kwh": 22, "renewable_pct": 95, "tier": "Ultra-Green"},
    "eu-west-3": {"label": "Europe (Paris)", "gco2_per_kwh": 56, "renewable_pct": 91, "tier": "Very Green"},
    "us-west-2": {"label": "US West (Oregon)", "gco2_per_kwh": 95, "renewable_pct": 84, "tier": "Green"},
    "eu-west-1": {"label": "Europe (Ireland)", "gco2_per_kwh": 275, "renewable_pct": 58, "tier": "Moderate"},
    "eu-central-1": {"label": "Europe (Frankfurt)", "gco2_per_kwh": 340, "renewable_pct": 52, "tier": "Moderate"},
    "us-east-1": {"label": "US East (N. Virginia)", "gco2_per_kwh": 370, "renewable_pct": 44, "tier": "Moderate"},
    "us-east-2": {"label": "US East (Ohio)", "gco2_per_kwh": 420, "renewable_pct": 38, "tier": "High Carbon"},
    "ap-southeast-1": {"label": "Asia Pacific (Singapore)", "gco2_per_kwh": 410, "renewable_pct": 32, "tier": "High Carbon"},
    "ap-south-1": {"label": "Asia Pacific (Mumbai)", "gco2_per_kwh": 680, "renewable_pct": 24, "tier": "High Carbon"},
}

# Approximate average watts per EC2 instance type (including PUE 1.15)
EC2_AVG_WATTS: dict[str, float] = {
    "t3.nano": 4.0,
    "t3.micro": 7.0,
    "t3.small": 11.0,
    "t3.medium": 18.0,
    "t3.large": 30.0,
    "t3.xlarge": 56.0,
    "m6i.large": 34.0,
    "m6i.xlarge": 64.0,
    "c6i.large": 36.0,
    "c6i.xlarge": 68.0,
}


def compute_greenops_summary(
    region: str,
    running_instance_types: list[str],
    total_ebs_gb: int,
) -> dict[str, Any]:
    profile = REGION_CARBON_PROFILE.get(
        region,
        {"label": region, "gco2_per_kwh": 350, "renewable_pct": 45, "tier": "Moderate"},
    )
    watts_compute = sum(EC2_AVG_WATTS.get(t, 20.0) for t in running_instance_types)
    # ~0.00065 kWh/GB-month for SSD storage with replication + PUE
    kwh_month = (watts_compute * 730 / 1000.0) + (total_ebs_gb * 0.00065)
    co2_kg_month = round((kwh_month * profile["gco2_per_kwh"]) / 1000.0, 3)

    recommendation = (
        f"{region} ({profile['label']}) is already an {profile['tier']} region ({profile['renewable_pct']}% low-carbon grid)."
        if profile["gco2_per_kwh"] <= 100
        else f"Migrating non-latency-critical workloads from {region} ({profile['gco2_per_kwh']} gCO2/kWh) to eu-north-1 (12 gCO2/kWh) could cut compute emissions by up to {round((1 - 12 / profile['gco2_per_kwh']) * 100)}%."
    )

    return {
        "region": region,
        "region_label": profile["label"],
        "gco2_per_kwh": profile["gco2_per_kwh"],
        "renewable_pct": profile["renewable_pct"],
        "tier": profile["tier"],
        "estimated_kwh_month": round(kwh_month, 2),
        "estimated_co2_kg_month": co2_kg_month,
        "estimated_co2_kg_year": round(co2_kg_month * 12, 2),
        "recommendation": recommendation,
    }
