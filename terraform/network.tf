# Discovers the existing default network. This example deliberately does not
# create a VPC, NAT gateway, or other network infrastructure.

data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default_public" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }

  filter {
    name   = "default-for-az"
    values = ["true"]
  }

  filter {
    name   = "map-public-ip-on-launch"
    values = ["true"]
  }
}

# Tag the default-VPC public subnets so the AWS cloud controller can place
# public (internet-facing) LoadBalancer services into them. Without the
# kubernetes.io/role/elb tag, a Service of type LoadBalancer stays <pending>.
resource "aws_ec2_tag" "elb_role" {
  for_each = toset(data.aws_subnets.default_public.ids)

  resource_id = each.value
  key         = "kubernetes.io/role/elb"
  value       = "1"
}

# Marks the subnets as shared with this cluster. Needed by the legacy in-tree
# cloud provider and the AWS Load Balancer Controller; harmless on EKS Auto Mode.
resource "aws_ec2_tag" "cluster_shared" {
  for_each = toset(data.aws_subnets.default_public.ids)

  resource_id = each.value
  key         = "kubernetes.io/cluster/${var.app_name}"
  value       = "shared"
}
