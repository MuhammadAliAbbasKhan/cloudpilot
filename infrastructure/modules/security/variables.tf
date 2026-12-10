variable "name_prefix" {
  description = "Prefix applied to security group names"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID where security groups will be created"
  type        = string
}

variable "allowed_https_cidrs" {
  description = "CIDR blocks permitted to reach HTTPS (443)"
  type        = list(string)
  default     = []
}

variable "allowed_ssh_cidrs" {
  description = "CIDR blocks permitted for SSH (22); defaults to empty for zero-trust posture"
  type        = list(string)
  default     = []
}
