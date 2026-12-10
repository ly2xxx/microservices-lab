# EKS and IAM

Domain: secure

## EKS Control Plane and Nodes

Amazon EKS runs the Kubernetes control plane for you across several AZs; you run the worker nodes (managed node
groups, self-managed nodes, or Fargate). The cluster autoscaler or Karpenter adds and removes nodes as pods need room.

IAM decides who can do what. Users and roles get permissions from policies (JSON documents of allowed or denied
actions on resources); an explicit deny always wins, and anything not allowed is denied. Roles have no long-term
credentials: whoever is trusted by the role's trust policy assumes it and receives temporary credentials from STS.
Least privilege means granting only the actions a workload actually calls.

## IAM Roles for Service Accounts

A pod should never carry long-term AWS keys. EKS Pod Identity associates a Kubernetes service account with an IAM role;
the Pod Identity agent hands pods of that service account temporary credentials for the role. IAM Roles for Service
Accounts (IRSA, through the cluster's OIDC provider) is the older mechanism that does the same.

Applications on EC2 get credentials from an instance profile (a role), never from keys in code or AMIs. Cross-account
access is a role in the target account that trusts the source account. Use permission boundaries and Service Control
Policies (in AWS Organizations) to cap what even an administrator can grant.

## This Cluster

`terraform/iam.tf` gives each module its own role through `aws_eks_pod_identity_association`: the pod inspector's role
allows Cost Explorer and a few read-only `Describe` calls, and the AWS assist UI's role allows only the free, read-only
calls `graph.py` makes. Neither pod has an AWS key. The deploy workflow itself uses access keys from GitHub secrets,
which is the part a production setup would replace with GitHub's OIDC federation to an IAM role.
