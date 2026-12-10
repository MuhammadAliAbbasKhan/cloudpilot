variable "name_prefix" {
  description = "Prefix applied to networking resources"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID for gateway endpoints and flow logs"
  type        = string
}

variable "aws_region" {
  description = "AWS region for the S3 VPC endpoint service name"
  type        = string
}

variable "route_table_ids" {
  description = "Route table IDs associated with the S3 Gateway Endpoint"
  type        = list(string)
}

variable "enable_flow_logs" {
  description = "Create a CloudWatch Log Group for VPC Flow Logs"
  type        = bool
  default     = true
}

variable "flow_log_retention_days" {
  description = "CloudWatch Log Group retention in days (short in lab to limit storage spend)"
  type        = number
  default     = 7
}
