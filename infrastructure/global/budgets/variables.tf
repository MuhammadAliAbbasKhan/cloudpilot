variable "aws_region" {
  description = "AWS region for the provider configuration"
  type        = string
  default     = "eu-north-1"
}

variable "monthly_budget_limit" {
  description = "Maximum monthly AWS spend (in USD) before budget threshold is reached"
  type        = string
  default     = "10"
}

variable "alert_email" {
  description = "Email address that receives AWS Budget threshold alerts"
  type        = string
}
