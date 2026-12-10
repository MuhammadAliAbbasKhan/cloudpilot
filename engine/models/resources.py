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
class S3BucketInfo:
    name: str
    region: str
    versioning_enabled: bool
    encrypted: bool
    public_access_blocked: bool
    tags: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DynamoDBTableInfo:
    name: str
    status: str
    billing_mode: str
    item_count: int
    size_bytes: int


@dataclass(frozen=True)
class BudgetInfo:
    name: str
    limit_usd: float
    actual_spend_usd: float
    forecasted_spend_usd: float
    time_unit: str = "MONTHLY"


@dataclass(frozen=True)
class SecurityGroupInfo:
    group_id: str
    group_name: str
    vpc_id: str
    open_ssh_world: bool
    ingress_rule_count: int


@dataclass(frozen=True)
class VPCInfo:
    vpc_id: str
    cidr_block: str
    is_default: bool
    state: str
    name: str = ""


@dataclass(frozen=True)
class IAMSummaryInfo:
    users: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    custom_policies: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DailyCostPoint:
    date: str
    amount_usd: float


@dataclass(frozen=True)
class ServiceCostItem:
    service: str
    amount_usd: float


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
    identity_arn: str = ""
    ec2_instances: list[EC2InstanceMetric] = field(default_factory=list)
    ebs_volumes: list[EBSVolumeInfo] = field(default_factory=list)
    elastic_ips: list[ElasticIPInfo] = field(default_factory=list)
    s3_buckets: list[S3BucketInfo] = field(default_factory=list)
    dynamodb_tables: list[DynamoDBTableInfo] = field(default_factory=list)
    budgets: list[BudgetInfo] = field(default_factory=list)
    vpcs: list[VPCInfo] = field(default_factory=list)
    security_groups: list[SecurityGroupInfo] = field(default_factory=list)
    iam_summary: IAMSummaryInfo = field(default_factory=IAMSummaryInfo)
    daily_costs: list[DailyCostPoint] = field(default_factory=list)
    service_costs: list[ServiceCostItem] = field(default_factory=list)
    cost_explorer_status: str = "ok"
    scanned_regions: list[str] = field(default_factory=list)
    regional_breakdown: dict[str, dict[str, int]] = field(default_factory=dict)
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
    identity_arn: str
    total_monthly_spend_usd: float
    potential_monthly_savings_usd: float
    potential_annual_savings_usd: float
    savings_percentage: float
    health_score: int
    inventory_summary: dict[str, Any]
    posture_scores: dict[str, int]
    service_distribution: dict[str, int]
    budgets: list[BudgetInfo]
    daily_costs: list[DailyCostPoint]
    service_costs: list[ServiceCostItem]
    cost_explorer_status: str
    greenops: dict[str, Any]
    scanned_regions: list[str]
    regional_breakdown: dict[str, dict[str, int]]
    tag_compliance: dict[str, Any]
    remediation_plan: list[dict[str, Any]]
    resources: dict[str, Any]
    recommendations: list[Recommendation]
    drift_items: list[DriftItem]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
