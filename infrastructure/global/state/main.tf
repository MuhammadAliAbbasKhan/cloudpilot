terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "eu-north-1"
}

# --------------------------------------------
# Get current AWS Account ID
# --------------------------------------------
data "aws_caller_identity" "current" {}

# --------------------------------------------
# S3 Bucket - Stores Terraform State files
# --------------------------------------------
resource "aws_s3_bucket" "terraform_state" {
  bucket = "cloudpilot-tfstate-${data.aws_caller_identity.current.account_id}"

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "Terraform Remote State"
  }
}

# Enable versioning (so we can recover old state if needed)
resource "aws_s3_bucket_versioning" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  versioning_configuration {
    status = "Enabled"
  }
}

# Encrypt the state file
resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Block all public access (very important for security)
resource "aws_s3_bucket_public_access_block" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --------------------------------------------
# DynamoDB Table - Used for State Locking
# --------------------------------------------
resource "aws_dynamodb_table" "terraform_locks" {
  name         = "cloudpilot-terraform-locks"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"

  attribute {
    name = "LockID"
    type = "S"
  }

  tags = {
    Project     = "CloudPilot"
    Environment = "global"
    ManagedBy   = "Terraform"
    Purpose     = "Terraform State Locking"
  }
}

# --------------------------------------------
# Outputs
# --------------------------------------------
output "state_bucket_name" {
  value = aws_s3_bucket.terraform_state.bucket
}

output "dynamodb_table_name" {
  value = aws_dynamodb_table.terraform_locks.name
}
