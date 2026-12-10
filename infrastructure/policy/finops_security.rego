package cloudpilot.terraform

import rego.v1

# Deny any EC2 instance without IMDSv2 enforced
deny contains msg if {
  some rc in input.resource_changes
  rc.type == "aws_instance"
  rc.change.actions[_] != "delete"
  meta := rc.change.after.metadata_options[_]
  meta.http_tokens != "required"
  msg := sprintf("SECURITY: %s must enforce IMDSv2 (http_tokens = 'required')", [rc.address])
}

# Deny unencrypted root EBS volumes
deny contains msg if {
  some rc in input.resource_changes
  rc.type == "aws_instance"
  rc.change.actions[_] != "delete"
  vol := rc.change.after.root_block_device[_]
  vol.encrypted != true
  msg := sprintf("SECURITY: %s root_block_device must have encrypted = true", [rc.address])
}

# Deny legacy gp2 root volumes (FinOps standard: gp3 saves ~20%)
deny contains msg if {
  some rc in input.resource_changes
  rc.type == "aws_instance"
  rc.change.actions[_] != "delete"
  vol := rc.change.after.root_block_device[_]
  vol.volume_type == "gp2"
  msg := sprintf("FINOPS: %s uses gp2 storage; migrate to gp3 for ~20%% lower cost", [rc.address])
}

# Deny SSH (port 22) exposed to the entire internet
deny contains msg if {
  some rc in input.resource_changes
  rc.type == "aws_security_group"
  rc.change.actions[_] != "delete"
  rule := rc.change.after.ingress[_]
  rule.from_port <= 22
  rule.to_port >= 22
  rule.cidr_blocks[_] == "0.0.0.0/0"
  msg := sprintf("SECURITY: %s exposes SSH (22) to 0.0.0.0/0", [rc.address])
}

# Deny oversized EC2 instances in lab environment
deny contains msg if {
  some rc in input.resource_changes
  rc.type == "aws_instance"
  rc.change.actions[_] != "delete"
  rc.change.after.tags.Environment == "lab"
  contains(rc.change.after.instance_type, "xlarge")
  msg := sprintf("FINOPS: %s uses oversized instance %s in lab", [rc.address, rc.change.after.instance_type])
}
