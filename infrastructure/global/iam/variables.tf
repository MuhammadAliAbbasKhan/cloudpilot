variable "aws_region" {
  description = "AWS region where the Terraform state lock table lives"
  type        = string
  default     = "eu-north-1"
}

variable "lock_table_name" {
  description = "Name of the DynamoDB table used for Terraform state locking"
  type        = string
  default     = "cloudpilot-terraform-locks"
}
