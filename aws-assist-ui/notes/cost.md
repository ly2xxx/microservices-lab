# Cost

Domain: cost

## Cost Drivers

Cost Explorer shows cost and usage by service, usage type, tag and more, by day or month (each API request costs
$0.01). AWS Budgets alerts you when actual or forecast spend crosses a threshold. Cost allocation tags let you split
the bill by project or team. The Cost and Usage Report is the most detailed export.

Running EC2 instances, NAT gateways (plus per-GB processing), load balancers, EKS clusters (per cluster-hour), public
IPv4 addresses (every one, attached or not) and EBS volumes (per GB-month, attached or not). Idle resources of these
kinds are the usual surprise on a bill.

## Savings Plans and Spot

On-Demand: pay by the second or hour, no commitment. Savings Plans and Reserved Instances: up to about 72% off for a
1- or 3-year commitment. Spot Instances: up to about 90% off for capacity AWS can reclaim with two minutes' warning,
good for fault-tolerant, stateless work such as batch jobs or extra Kubernetes nodes.

Right-size first, then commit (Savings Plans) for the steady baseline, and use Spot for interruptible work. Move cold
data to cheaper S3 classes with lifecycle rules. Use VPC gateway endpoints for S3 traffic instead of a NAT gateway.
Delete what is idle: unattached volumes, idle Elastic IPs, unused load balancers.

## This Cluster

The pod inspector's AWS cost audit (`pod-inspector/audit.py`) shows daily usage by service and by usage type, before
credits, because on the AWS Free plan credits cancel each service's usage and the bill alone reads $0. It also lists
what bills by the hour in each region. The AWS assist UI's diagram flags the same idle things: an idle public IP, an
unattached volume, a load balancer with no targets. The destroy job sweeps load balancers and volumes that Kubernetes
left behind. The lab avoids a NAT gateway entirely by putting nodes in public subnets.
