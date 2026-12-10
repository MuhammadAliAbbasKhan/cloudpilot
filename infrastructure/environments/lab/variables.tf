variable "aws_region" {
  description = "AWS region for the lab environment"
  type        = string
  default     = "eu-north-1"
}

variable "environment" {
  description = "Environment name used for tagging and resource naming"
  type        = string
  default     = "lab"
}
