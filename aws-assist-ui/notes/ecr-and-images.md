# ECR and Images

Domain: performant

## ECR Repositories

Amazon Elastic Container Registry stores container images in repositories inside your account and Region. Access is
controlled by IAM (and optional repository policies for other accounts). Images can be scanned for known
vulnerabilities on push, tags can be made immutable, and lifecycle policies expire old images so storage does not
grow forever.

Store images close to where they run (same Region) to avoid cross-Region transfer charges; use ECR replication for
multi-Region deployments. Run containers without managing servers with ECS or EKS on Fargate; choose EKS when you
want Kubernetes APIs, ECS for a simpler AWS-native orchestrator.

## Image Lifecycle

Pin the base image by digest so a rebuild gets the same bytes; run as a non-root user; keep the build context small
(`.dockerignore`); install only what the application needs. The AWS assist UI's `Dockerfile` does all four, and its
pod also runs with a read-only root filesystem and every Linux capability dropped.

## This Cluster

`terraform/container-registry.tf` creates one repository per image the lab builds: `video-streaming`, `s3-storage`,
`gco` and `aws-assist-ui`, all with scan on push. The `gco` and `aws-assist-ui` repositories have lifecycle policies
that keep only the newest 30 and 10 images. The deploy workflow logs in to ECR, builds each image tagged with the Git
commit, pushes it, and the Kubernetes manifests run exactly that tag, so a rollout is traceable to a commit. The nodes
pull from ECR with their node role, which carries the AWS-managed read-only ECR policy.
