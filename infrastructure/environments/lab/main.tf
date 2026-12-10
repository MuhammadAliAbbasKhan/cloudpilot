terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Partial backend configuration:
  #   terraform init -backend-config=backend.hcl
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "CloudPilot"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

locals {
  name_prefix = "cloudpilot-${var.environment}"
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
data "aws_availability_zones" "available" {
  state = "available"
}

# --------------------------------------------
# Modular Lab Infrastructure (opt-in via enable_workloads = true)
# Keeps lab at $0 while developing offline; flip to true for live experiments.
# --------------------------------------------
module "vpc" {
  count  = var.enable_workloads ? 1 : 0
  source = "../../modules/vpc"

  name_prefix        = local.name_prefix
  vpc_cidr           = "10.10.0.0/16"
  availability_zones = slice(data.aws_availability_zones.available.names, 0, 2)
  enable_nat_gateway = false
}

module "security" {
  count  = var.enable_workloads ? 1 : 0
  source = "../../modules/security"

  name_prefix = local.name_prefix
  vpc_id      = module.vpc[0].vpc_id
}

module "network" {
  count  = var.enable_workloads ? 1 : 0
  source = "../../modules/network"

  name_prefix             = local.name_prefix
  vpc_id                  = module.vpc[0].vpc_id
  aws_region              = var.aws_region
  route_table_ids         = [module.vpc[0].private_route_table_id]
  flow_log_retention_days = 7
}

module "compute" {
  count  = var.enable_workloads ? 1 : 0
  source = "../../modules/compute"

  name_prefix        = local.name_prefix
  instance_type      = var.instance_type
  subnet_id          = module.vpc[0].private_subnet_ids[0]
  security_group_ids = [module.security[0].app_security_group_id]
}

module "monitoring" {
  count  = var.enable_workloads ? 1 : 0
  source = "../../modules/monitoring"

  name_prefix = local.name_prefix
  instance_id = module.compute[0].instance_id
}

module "cost" {
  count  = var.enable_workloads && var.alert_email != "" ? 1 : 0
  source = "../../modules/cost"

  name_prefix           = local.name_prefix
  environment           = var.environment
  alert_email           = var.alert_email
  anomaly_threshold_usd = 5
}

# --------------------------------------------
# Outputs
# --------------------------------------------
output "aws_account_id" {
  description = "AWS Account ID currently targeted by the lab environment"
  value       = data.aws_caller_identity.current.account_id
}

output "aws_region" {
  description = "AWS Region currently targeted by the lab environment"
  value       = data.aws_region.current.name
}

output "environment" {
  description = "Active CloudPilot environment name"
  value       = var.environment
}

output "workload_instance_id" {
  description = "Lab workload EC2 instance ID (null when enable_workloads = false)"
  value       = var.enable_workloads ? module.compute[0].instance_id : null
}
