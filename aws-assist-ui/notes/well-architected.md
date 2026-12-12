# Well-Architected

Domain: resilient

## Operational Excellence

Operational excellence is running and improving a workload: perform operations as code, make frequent, small,
reversible changes, anticipate failure, and learn from every operational event.

The AWS Well-Architected Framework judges a design against six pillars: operational excellence, security,
reliability, performance efficiency, cost optimization and sustainability. Most architecture questions on the exam
are a trade-off between two of them, for example reliability against cost.

To read an exam question, find the constraint that decides it: "most cost-effective", "least operational overhead", "highly available",
"without managing servers". Eliminate answers that break it, then pick the managed service that meets it with the
fewest moving parts.

## Reliability and Security

Reliability is a workload's ability to recover from failure and meet demand: test recovery procedures, recover
automatically, scale horizontally, stop guessing capacity, and manage change through automation. Security protects
data and systems: a strong identity foundation with least privilege, traceability, security at every layer,
automated security controls, and encryption in transit and at rest.

The SAA-C03 exam has four domains: design secure architectures (30%), design resilient architectures (26%), design high-performing architectures (24%)
and design cost-optimized architectures (20%). The tutor tags each answer with one of these domains.

## This Cluster

Operational excellence: everything is code (Terraform, manifests, scripts) and deployed by one workflow, with a plan
to review before apply. Security: least-privilege IAM roles per module through EKS Pod Identity, no keys in pods,
non-root containers with read-only file systems, row-level security in the tutor's database. Reliability: multi-AZ
control plane, autoscaling nodes, health checks, a circuit breaker in `s3-storage`. Performance efficiency: the node
instance type is a variable, checked before every plan. Cost optimization: no NAT gateway, sweeps of idle load
balancers and volumes, a daily cost audit. Sustainability: the whole cluster is destroyed when not in use.
