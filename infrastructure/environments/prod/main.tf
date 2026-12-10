terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "CloudPilot"
      Environment = "prod"
      ManagedBy   = "Terraform"
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

module "vpc" {
  source = "../../modules/vpc"

  name_prefix          = "cloudpilot-prod"
  vpc_cidr             = "10.30.0.0/16"
  availability_zones   = slice(data.aws_availability_zones.available.names, 0, 2)
  public_subnet_cidrs  = ["10.30.1.0/24", "10.30.2.0/24"]
  private_subnet_cidrs = ["10.30.11.0/24", "10.30.12.0/24"]
  enable_nat_gateway   = true
}

module "security" {
  source = "../../modules/security"

  name_prefix = "cloudpilot-prod"
  vpc_id      = module.vpc.vpc_id
}

module "network" {
  source = "../../modules/network"

  name_prefix             = "cloudpilot-prod"
  vpc_id                  = module.vpc.vpc_id
  aws_region              = var.aws_region
  route_table_ids         = [module.vpc.private_route_table_id]
  flow_log_retention_days = 30
}

module "compute" {
  source = "../../modules/compute"

  name_prefix                = "cloudpilot-prod"
  instance_type              = "t3.medium"
  subnet_id                  = module.vpc.private_subnet_ids[0]
  security_group_ids         = [module.security.app_security_group_id]
  enable_detailed_monitoring = true
  workload_role              = "prod-api"
}

module "monitoring" {
  source = "../../modules/monitoring"

  name_prefix        = "cloudpilot-prod"
  instance_id        = module.compute.instance_id
  high_cpu_threshold = 75
}
