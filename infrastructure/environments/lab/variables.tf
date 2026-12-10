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

variable "enable_workloads" {
  description = "Set true to provision VPC, security, compute, monitoring, and cost modules in lab"
  type        = bool
  default     = false
}

variable "instance_type" {
  description = "EC2 instance type for lab workload experiments"
  type        = string
  default     = "t3.micro"
}

variable "alert_email" {
  description = "Optional email for Cost Anomaly Detection alerts in lab"
  type        = string
  default     = ""
}
