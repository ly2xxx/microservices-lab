# Creates the EKS control plane.

resource "aws_eks_cluster" "cluster" {
  name     = var.app_name
  version  = var.kubernetes_version
  role_arn = aws_iam_role.cluster.arn

  access_config {
    authentication_mode                         = "API_AND_CONFIG_MAP"
    bootstrap_cluster_creator_admin_permissions = true
  }

  vpc_config {
    subnet_ids              = data.aws_subnets.default_public.ids
    endpoint_public_access  = true
    endpoint_private_access = false
  }

  lifecycle {
    precondition {
      condition     = length(data.aws_subnets.default_public.ids) >= 2
      error_message = "The selected region must have a default VPC with at least two public default subnets in different availability zones."
    }
  }

  depends_on = [aws_iam_role_policy_attachment.cluster_policy]
}

# Creates the equivalent of the AKS default node pool.

resource "aws_eks_node_group" "default" {
  cluster_name    = aws_eks_cluster.cluster.name
  node_group_name = "default"
  node_role_arn   = aws_iam_role.nodes.arn
  subnet_ids      = data.aws_subnets.default_public.ids

  instance_types = [var.node_instance_type]
  capacity_type  = "ON_DEMAND"

  scaling_config {
    desired_size = var.node_count
    min_size     = var.node_min_count
    max_size     = var.node_max_count
  }

  # The Cluster Autoscaler owns the desired size once the group exists.
  lifecycle {
    ignore_changes = [scaling_config[0].desired_size]
  }

  update_config {
    max_unavailable = 1
  }

  # Shorter than the workflow job's timeout, so a node group that can't launch makes
  # Terraform fail (and record it in state) instead of being killed mid-create.
  timeouts {
    create = "15m"
    update = "20m"
    delete = "15m"
  }

  depends_on = [
    aws_iam_role_policy_attachment.worker_policy,
    aws_iam_role_policy_attachment.cni_policy,
    aws_iam_role_policy_attachment.ecr_readonly,
  ]
}

# Manages the VPC CNI as an EKS addon so NetworkPolicy is enforced (used by the
# s3-storage outage demo in s3-storage/demo/).

resource "aws_eks_addon" "vpc_cni" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "vpc-cni"
  configuration_values        = jsonencode({ enableNetworkPolicy = "true" })
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
}

# Lets pods get AWS credentials through EKS Pod Identity (used by the Cluster Autoscaler).
resource "aws_eks_addon" "pod_identity" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "eks-pod-identity-agent"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
}

# Manages the EBS CSI driver as an EKS addon so PVCs can create gp3 volumes (LiteLLM's Postgres).
# Its controller gets AWS credentials through the Pod Identity association in iam.tf.
resource "aws_eks_addon" "ebs_csi" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "aws-ebs-csi-driver"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"

  depends_on = [aws_eks_pod_identity_association.ebs_csi]
}
