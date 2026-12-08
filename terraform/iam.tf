# EKS uses separate IAM roles for the control plane and worker nodes.

resource "aws_iam_role" "cluster" {
  name = "${var.app_name}-eks-cluster-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        Service = "eks.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "cluster_policy" {
  role       = aws_iam_role.cluster.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

resource "aws_iam_role" "nodes" {
  name = "${var.app_name}-eks-node-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        Service = "ec2.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "worker_policy" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy"
}

resource "aws_iam_role_policy_attachment" "cni_policy" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy"
}

# Allows every worker using this role to pull private images from ECR.
resource "aws_iam_role_policy_attachment" "ecr_readonly" {
  role       = aws_iam_role.nodes.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

# The Cluster Autoscaler's AWS permissions, given to its pod through EKS Pod Identity.
resource "aws_iam_role" "cluster_autoscaler" {
  name = "${var.app_name}-cluster-autoscaler-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sts:AssumeRole",
        "sts:TagSession",
      ]
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy" "cluster_autoscaler" {
  name = "${var.app_name}-cluster-autoscaler-policy"
  role = aws_iam_role.cluster_autoscaler.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "autoscaling:Describe*",
        "autoscaling:SetDesiredCapacity",
        "autoscaling:TerminateInstanceInAutoScalingGroup",
        "ec2:DescribeLaunchTemplateVersions",
        "ec2:DescribeInstanceTypes",
        "ec2:DescribeImages",
        "ec2:GetInstanceTypesFromInstanceRequirements",
        "eks:DescribeNodegroup",
      ]
      Resource = "*"
    }]
  })
}

resource "aws_eks_pod_identity_association" "cluster_autoscaler" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "kube-system"
  service_account = "cluster-autoscaler"
  role_arn        = aws_iam_role.cluster_autoscaler.arn

  depends_on = [aws_eks_addon.pod_identity]
}

# The pod inspector's AWS cost audit (pod-inspector/audit.py), given through EKS Pod Identity: read-only calls
# only. A new audit check adds its action here.
resource "aws_iam_role" "pod_inspector" {
  name = "${var.app_name}-pod-inspector-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
      Action = [
        "sts:AssumeRole",
        "sts:TagSession"
      ]
    }]
  })
}

resource "aws_iam_role_policy" "pod_inspector" {
  name = "${var.app_name}-pod-inspector-policy"
  role = aws_iam_role.pod_inspector.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sts:GetCallerIdentity",
        "ce:GetCostAndUsage",
        "ec2:DescribeInstances",
        "ec2:DescribeVolumes",
        "ec2:DescribeAddresses",
        "ec2:DescribeNatGateways",
        "elasticloadbalancing:DescribeLoadBalancers",
        "eks:ListClusters"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_eks_pod_identity_association" "pod_inspector" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "pod-inspector"
  service_account = "pod-inspector"
  role_arn        = aws_iam_role.pod_inspector.arn

  depends_on = [aws_eks_addon.pod_identity]
}

# The AWS assist UI's diagram (aws-assist-ui/graph.py), given through EKS Pod Identity: read-only Describe and List
# calls only. A new kind of resource in the diagram adds its action here.
resource "aws_iam_role" "aws_assist_ui" {
  name = "${var.app_name}-aws-assist-ui-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
      Action = [
        "sts:AssumeRole",
        "sts:TagSession"
      ]
    }]
  })
}

resource "aws_iam_role_policy" "aws_assist_ui" {
  name = "${var.app_name}-aws-assist-ui-policy"
  role = aws_iam_role.aws_assist_ui.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ec2:DescribeAddresses",
        "ec2:DescribeInstances",
        "ec2:DescribeNatGateways",
        "ec2:DescribeNetworkInterfaces",
        "ec2:DescribeVolumes",
        "elasticloadbalancing:DescribeLoadBalancers",
        "elasticloadbalancing:DescribeTags",
        "elasticloadbalancing:DescribeTargetGroups",
        "elasticloadbalancing:DescribeTargetHealth",
        "eks:ListClusters"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_eks_pod_identity_association" "aws_assist_ui" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "aws-assist"
  service_account = "aws-assist-ui"
  role_arn        = aws_iam_role.aws_assist_ui.arn

  depends_on = [aws_eks_addon.pod_identity]
}

# The EBS CSI controller's AWS permissions, given through EKS Pod Identity.
resource "aws_iam_role" "ebs_csi" {
  name = "${var.app_name}-ebs-csi"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sts:AssumeRole",
        "sts:TagSession",
      ]
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ebs_csi" {
  role       = aws_iam_role.ebs_csi.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
}

resource "aws_eks_pod_identity_association" "ebs_csi" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "kube-system"
  service_account = "ebs-csi-controller-sa"
  role_arn        = aws_iam_role.ebs_csi.arn

  depends_on = [aws_eks_addon.pod_identity]
}

# The AWS Load Balancer Controller's AWS permissions, given to its pod through
# EKS Pod Identity. The controller itself is installed from its Helm chart by
# platform/aws-load-balancer-controller-up.sh (the deploy job) and dies with the
# cluster; everything AWS-side below is Terraform-managed so `terraform destroy`
# removes it instead of leaving orphan IAM behind.
#
# These match the resources already deployed (created imperatively before they
# were brought under Terraform). On the first apply after this change, import
# them into state so Terraform adopts the live resources instead of trying to
# create duplicates:
#
#   terraform import aws_iam_role.aws_load_balancer_controller flixtube-aws-load-balancer-controller
#   terraform import aws_iam_policy.aws_load_balancer_controller arn:aws:iam::940104440342:policy/AWSLoadBalancerControllerIAMPolicy
#   terraform import aws_iam_role_policy_attachment.aws_load_balancer_controller "flixtube-aws-load-balancer-controller/arn:aws:iam::940104440342:policy/AWSLoadBalancerControllerIAMPolicy"
#   terraform import aws_eks_pod_identity_association.aws_load_balancer_controller flixtube,a-js3643omxkarfnju3
#
# (Get the current association id with `aws eks list-pod-identity-associations
# --cluster-name flixtube` if it differs.) The legacy, broken
# `aws-load-balancer-controller` role (an earlier IRSA attempt with a `:aud`
# trust condition) is removed by platform/sweep-legacy-lbc-iam.sh during destroy;
# it must be gone before Terraform deletes the shared policy above.
resource "aws_iam_role" "aws_load_balancer_controller" {
  name        = "${var.app_name}-aws-load-balancer-controller"
  description = "AWS Load Balancer Controller for ${var.app_name} (pod identity)"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "sts:AssumeRole",
        "sts:TagSession",
      ]
      Principal = {
        Service = "pods.eks.amazonaws.com"
      }
    }]
  })
}

# The policy keeps the official AWS-recommended name so the import above is a
# clean no-op; the document is the official controller policy, kept verbatim in
# aws-load-balancer-controller-policy.json.
resource "aws_iam_policy" "aws_load_balancer_controller" {
  name        = "AWSLoadBalancerControllerIAMPolicy"
  description = "AWSLoadBalancerControllerIAMPolicy"
  policy      = file("${path.module}/aws-load-balancer-controller-policy.json")
}

resource "aws_iam_role_policy_attachment" "aws_load_balancer_controller" {
  role       = aws_iam_role.aws_load_balancer_controller.name
  policy_arn = aws_iam_policy.aws_load_balancer_controller.arn
}

resource "aws_eks_pod_identity_association" "aws_load_balancer_controller" {
  cluster_name    = aws_eks_cluster.cluster.name
  namespace       = "kube-system"
  service_account = "aws-load-balancer-controller"
  role_arn        = aws_iam_role.aws_load_balancer_controller.arn

  depends_on = [aws_eks_addon.pod_identity]
}
