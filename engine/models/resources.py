"""Typed data models for CloudPilot FinOps collection, analysis, and recommendations."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class EC2InstanceMetric:
    instance_id: str
    name: str
    environment: str
    instance_type: str
    state: str
    avg_cpu_7d: float
    p95_cpu_7d: float
    monthly_cost_usd: float
    tags: dict[str, str] = field(default_factory=dict)
    imds_v2_enforced: bool = True


@dataclass(frozen=True)
class EBSVolumeInfo:
    volume_id: str
    size_gb: int
    volume_type: str
    state: str
    encrypted: bool
    monthly_cost_usd: float
    environment: str = "lab"
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ElasticIPInfo:
    allocation_id: str
    public_ip: str
    associated: bool
    monthly_cost_usd: float = 3.65
    environment: str = "lab"


@dataclass(frozen=True)
class DriftItem:
    environment: str
    resource_address: str
    action: str
    summary: str


@dataclass(frozen=True)
class CloudInventory:
    account_id: str
    region: str
    mode: str
    ec2_instances: list[EC2InstanceMetric] = field(default_factory=list)
    ebs_volumes: list[EBSVolumeInfo] = field(default_factory=list)
    elastic_ips: list[ElasticIPInfo] = field(default_factory=list)
    drift_items: list[DriftItem] = field(default_factory=list)


@dataclass(frozen=True)
class Recommendation:
    id: str
    category: str
    severity: str
    resource_id: str
    environment: str
    title: str
    rationale: str
    current_monthly_usd: float
    projected_monthly_usd: float
    monthly_savings_usd: float
    annual_savings_usd: float
    risk_level: str
    reliability_note: str
    terraform_patch: str


@dataclass
class FinOpsReport:
    generated_at: str
    mode: str
    account_id: str
    region: str
    total_monthly_spend_usd: float
    potential_monthly_savings_usd: float
    potential_annual_savings_usd: float
    savings_percentage: float
    health_score: int
    inventory_summary: dict[str, Any]
    recommendations: list[Recommendation]
    drift_items: list[DriftItem]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
