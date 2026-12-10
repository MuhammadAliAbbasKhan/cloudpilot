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
      Environment = "staging"
      ManagedBy   = "Terraform"
    }
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

module "vpc" {
  source = "../../modules/vpc"

  name_prefix          = "cloudpilot-staging"
  vpc_cidr             = "10.20.0.0/16"
  availability_zones   = slice(data.aws_availability_zones.available.names, 0, 2)
  public_subnet_cidrs  = ["10.20.1.0/24", "10.20.2.0/24"]
  private_subnet_cidrs = ["10.20.11.0/24", "10.20.12.0/24"]
  enable_nat_gateway   = false
}

module "security" {
  source = "../../modules/security"

  name_prefix = "cloudpilot-staging"
  vpc_id      = module.vpc.vpc_id
}

module "compute" {
  source = "../../modules/compute"

  name_prefix        = "cloudpilot-staging"
  instance_type      = "t3.small"
  subnet_id          = module.vpc.private_subnet_ids[0]
  security_group_ids = [module.security.app_security_group_id]
  workload_role      = "staging-api"
}

module "monitoring" {
  source = "../../modules/monitoring"

  name_prefix = "cloudpilot-staging"
  instance_id = module.compute.instance_id
}
