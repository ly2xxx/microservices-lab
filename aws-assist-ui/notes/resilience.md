# Resilience

Domain: resilient

## Multi-AZ Design

A Region has several Availability Zones: separate data centres with independent power and networking, close enough
for synchronous replication. Spreading a workload across at least two AZs survives the loss of one. Multi-Region
designs protect against a Region-wide outage and cost more.

Queues (SQS) and topics (SNS, EventBridge) let one part of a system slow down or fail without taking the rest with it.
Auto Scaling groups replace unhealthy instances. Health checks plus load balancers route around failures.

Highly available database: RDS Multi-AZ (a synchronous standby in another AZ, automatic failover); read scaling:
read replicas. Aurora keeps six copies of data across three AZs. Stateless application tiers behind a load balancer
in an Auto Scaling group across AZs are the standard resilient pattern.

## Backups and Recovery

Recovery Time Objective (RTO) is how long you can be down; Recovery Point Objective (RPO) is how much data you can
lose. From cheapest and slowest to most expensive and fastest: backup and restore, pilot light, warm standby, and
multi-site active/active.

## This Cluster

The EKS control plane runs across AZs, and Terraform refuses a Region without public default subnets in at least two
AZs. The node group scales between a minimum and maximum, and the cluster autoscaler adds nodes when pods cannot be
scheduled. LiteLLM's Postgres has a single replica on an AZ-bound EBS volume: a single point of failure that is fine
for a lab. The tutor's history uses backup and restore (a dump to S3 at destroy, restored at deploy), so its RPO is
"since the last destroy". The `s3-storage` service has a circuit breaker (`s3-storage/demo/README.md`): when S3 keeps
failing it stops calling it for a while and fails fast, instead of piling up slow requests.
