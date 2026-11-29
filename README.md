# microservices-lab — Deploy to AWS (EKS + ECR) via GitHub Actions

A CI/CD pipeline that builds, pushes, and deploys the three-microservice video
application from [chapter-4/example-3](../../chapter-4-main/example-3) to an AWS
EKS cluster, adapting the Azure pipeline in
[chapter-8-example-3](../) for AWS.

The application (matching the chapter-4 `docker-compose.yml`) is:

| Service | Image | Visibility | Purpose |
|---|---|---|---|
| `db` | `mongo:7.0.0` (public) | ClusterIP | Stores video metadata |
| `s3-storage` | built → ECR | ClusterIP | Streams video objects from S3 |
| `video-streaming` | built → ECR | **LoadBalancer** | Public entrypoint; looks up id in Mongo, forwards to `s3-storage` |

The EKS cluster and ECR repositories are provisioned by the Terraform in
[chapter-7/example-3/aws](../../chapter-7-main/example-3/aws) (cluster name
`flixtube`, region `eu-west-1` by default).

## Layout

```
microservices-lab/
├── .github/workflows/deploy.yaml   # GitHub Actions pipeline
├── scripts/
│   ├── build-images.sh             # builds video-streaming + s3-storage
│   ├── push-images.sh              # pushes both images to ECR
│   ├── deploy.sh                   # envsubst + kubectl apply, waits for rollout
│   ├── seed-db.sh                  # imports db-fixture/videos.json into Mongo
│   └── delete.sh                   # tears down the app
├── kubernetes/
│   └── deploy.yaml                 # envsubst template: 3 Deployments + 3 Services
├── video-streaming/                # app source (copied from chapter-4)
├── s3-storage/                     # app source (copied from chapter-4/azure-storage)
└── db-fixture/
    └── videos.json                 # Mongo fixture imported by seed-db.sh
```

## Prerequisites

1. **Provision the cluster** with Terraform from
   `chapter-7/example-3/aws`:
   ```powershell
   cd h:/code/3rd/chapter-7-main/example-3/aws
   terraform init
   terraform validate
   terraform plan -out flixtube.tfplan
   terraform apply flixtube.tfplan
   ```
   This creates the EKS cluster `flixtube`, the two ECR repositories
   `video-streaming` and `s3-storage`, and tags the default-VPC public subnets
   with `kubernetes.io/role/elb` so the public LoadBalancer can be placed.

2. **S3 bucket** with the sample video objects under the key prefix
   `ai-agents-on-eks/` (matching the chapter-4 compose values). The fixture id
   `5d9e690ad76fe06a3d7ae416` references `videoPath` values that resolve to keys
   in that bucket.

3. **GitHub repository secrets** (Settings → Secrets and variables → Actions):

   Non-sensitive values (`AWS_REGION`, `EKS_CLUSTER_NAME`, `S3_*`) may be set as
   either repository **variables** or **secrets** — the workflow reads both,
   with the defaults below as fallback. Only the two access keys must be secrets.

   | Name | Value | Required? |
   |---|---|---|
   | `AWS_ACCESS_KEY_ID` | IAM access key with ECR push + EKS access (**secret**) | yes |
   | `AWS_SECRET_ACCESS_KEY` | matching secret key (**secret**) | yes |
   | `AWS_REGION` | cluster/ECR region (default `eu-west-1`) | no |
   | `EKS_CLUSTER_NAME` | (default `flixtube`) | no |
   | `S3_AWS_REGION` | region of the S3 bucket (default `ap-east-1`) | no |
   | `S3_BUCKET` | bucket name (default `tfstate-940104440342-ap-east-1`) | no |
   | `S3_KEY_PREFIX` | object key prefix (default `ai-agents-on-eks/`) | no |

   > The IAM principal behind `AWS_ACCESS_KEY_ID` must be able to:
   > push to ECR (`ecr:GetAuthorizationToken`, `ecr:BatchCheckLayerAvailability`,
   > `ecr:PutImage`, `ecr:InitiateLayerUpload`, `ecr:UploadLayerPart`,
   > `ecr:CompleteLayerUpload`) and access the cluster. Because the chapter-7
   > cluster is created with `bootstrap_cluster_creator_admin_permissions = true`,
   > the same identity that ran `terraform apply` has cluster admin access.

## How the pipeline works (`deploy.yaml`)

Each push to `main` (or manual run) executes the `deploy` job on
`ubuntu-latest`:

1. **Checkout** — pulls this repo so the Docker build contexts
   (`./video-streaming`, `./s3-storage`) and manifests are available.
2. **Configure AWS credentials** — `aws-actions/configure-aws-credentials`
   injects the static access-key secrets into the job environment for the AWS
   CLI and SDK calls.
3. **Login to Amazon ECR** — `aws-actions/amazon-ecr-login` authenticates Docker
   and exposes the registry hostname as `steps.login-ecr.outputs.registry`.
4. **Build images** — `scripts/build-images.sh` runs `docker build` for both
   services, tagging each as `<registry>/<name>:${GITHUB_SHA}` plus `:latest`.
5. **Push images** — `scripts/push-images.sh` pushes all four tags to ECR.
6. **Update kubeconfig** — `aws eks update-kubeconfig --name flixtube` points
   `kubectl` at the cluster.
7. **Deploy** — `scripts/deploy.sh`:
   - creates/updates the `s3-storage-secrets` Secret (AWS creds for S3 access),
   - renders `kubernetes/deploy.yaml` with `envsubst` (registry, version, and S3
     config injected),
   - `kubectl apply`s it, then waits for the three rollouts.
8. **Seed database** — `scripts/seed-db.sh` copies `db-fixture/videos.json` into
   the Mongo pod and `mongoimport`s it (idempotent upsert).

## Testing

After the workflow succeeds, get the public endpoint:

```powershell
kubectl get svc video-streaming
# EXTERNAL-IP: k8s-default-videostr-xxxxxxxx.elb.eu-west-1.amazonaws.com
```

Open in a browser (use the id from the fixture):

```
http://<EXTERNAL-IP>/video?id=5d9e690ad76fe06a3d7ae416
```

The LoadBalancer may take several minutes to become reachable after the Service
is created (NLB/CLB cold start).

## Running locally (manual deployment, no GitHub Actions)

From this directory, with AWS credentials configured and `kubectl` pointed at
the cluster:

```powershell
$env:VERSION = "local-1"
$env:AWS_REGION = "eu-west-1"
$env:S3_AWS_REGION = "ap-east-1"
$env:S3_BUCKET = "tfstate-940104440342-ap-east-1"
$env:S3_KEY_PREFIX = "ai-agents-on-eks/"

# Registry comes from the chapter-7 terraform output `ecr_registry_url`
$env:ECR_REGISTRY = "940104440342.dkr.ecr.eu-west-1.amazonaws.com"

# Authenticate Docker to ECR (re-runs every 12h when the token expires)
aws ecr get-login-password --region $env:AWS_REGION |
  docker login --username AWS --password-stdin $env:ECR_REGISTRY

bash ./scripts/build-images.sh
bash ./scripts/push-images.sh
aws eks update-kubeconfig --region $env:AWS_REGION --name flixtube
bash ./scripts/deploy.sh
bash ./scripts/seed-db.sh
```

> On Windows PowerShell 5, call the scripts with `bash ./scripts/...` (as shown)
> rather than `./scripts/...`, and never pass `-out=...` with a bare `=` to
> terraform — use the space form `-out flixtube.tfplan`.

## Teardown

Remove the application from the cluster (keeps the cluster and ECR images):

```powershell
bash ./scripts/delete.sh
```

To remove **everything** including the cluster and ECR repositories, destroy the
Terraform stack from `chapter-7/example-3/aws`:

```powershell
terraform destroy
```

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Pod `ImagePullBackOff` | ECR repo missing, wrong image tag, or the EKS node role lacks `ecr:BatchCheckLayerAvailability`. Re-run `terraform apply` to ensure repos exist; chapter-7 attaches `AmazonEC2ContainerRegistryReadOnly` to the node role. |
| `video-streaming` Service stays `<pending>` | Load balancer can't find subnets. Chapter-7 tags the default-VPC public subnets with `kubernetes.io/role/elb=1`; verify with `kubectl get events --field-selector involvedObject.name=video-streaming`. |
| `/video` returns 500 | Mongo isn't seeded (run `seed-db.sh`) or the S3 object/path doesn't exist. Check `kubectl logs deploy/video-streaming` and `deploy/s3-storage`. |
| `/video` returns 404 | The id isn't in the `videos` collection or the S3 key (`S3_KEY_PREFIX + videoPath`) is missing. |
| `kubectl rollout status` times out for `s3-storage` | Invalid/missing AWS creds or S3 bucket region; the pod crashes because `AWS_REGION`/`S3_BUCKET` are required. |

## Differences from the Azure version

| Azure (chapter-8) | AWS (this lab) |
|---|---|
| Single service (`video-streaming`) only | Three services: `db`, `s3-storage`, `video-streaming` |
| Image pushed to ACR with username/password | Images pushed to ECR via `aws-actions/amazon-ecr-login` |
| `kubectl` auth via base64 `KUBE_CONFIG` secret | `kubectl` auth via `aws eks update-kubeconfig` (static IAM keys) |
| One manifest | One envsubst-templated manifest with all three services |
| — | Added `s3-storage-secrets` Kubernetes Secret and a `seed-db.sh` fixture import |
