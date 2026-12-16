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

The EKS cluster and ECR repositories are provisioned by the Terraform copied
into [`terraform/`](terraform) from
[chapter-7/example-3/aws](../../chapter-7-main/example-3/aws) (cluster name
`flixtube`, region `eu-west-1` by default). The pipeline's `setup` job can run
that Terraform for you; `destroy` tears it down again.

## Layout

```
microservices-lab/                  # one folder per component; scripts run from this root
├── .github/workflows/              # deploy.yaml (setup/deploy/destroy), gco-dev.yaml, gco-dev-sweep.yaml, sdlc.yml
├── terraform/                      # vendored copy of chapter-7/example-3/aws
│   ├── backend.tf                  # partial S3 backend (state shared by all jobs)
│   ├── backend.hcl                 # bucket/key/region for that backend
│   └── *.tf                        # cluster, IAM, ECR repos, network tags
├── flixtube/deploy/                # the FlixTube app's deploy files
│   ├── flixtube.yaml               # envsubst template: 3 Deployments + 3 Services
│   ├── build-images.sh             # builds video-streaming + s3-storage
│   ├── push-images.sh              # pushes both images to ECR
│   ├── up.sh                       # envsubst + kubectl apply, waits for rollout
│   ├── seed-db.sh                  # imports db-fixture/videos.json into Mongo
│   └── down.sh                     # tears down the app
├── video-streaming/                # app source (copied from chapter-4)
├── s3-storage/                     # app source (copied from chapter-4/azure-storage)
├── db-fixture/
│   └── videos.json                 # Mongo fixture imported by flixtube/deploy/seed-db.sh
├── litellm/deploy/                 # LiteLLM gateway: litellm*.yaml, up.sh, down.sh
├── gco-dev/deploy/                 # gco dev instances: gco-dev.yaml, up/down/namespace/db/smoke/sweep.sh
├── pod-inspector/                  # pod inspector app; deploy/ holds its manifests, up.sh, down.sh
├── aws-assist-ui/                  # AWS assist UI app; deploy/ holds its manifests, up.sh, down.sh
├── aws-assist-mcp/                 # MCP server for admins, run locally: server.py talks to the AWS assist UI API
├── platform/                       # cluster-wide pieces every component relies on
│   ├── verify-cluster.sh           # fails unless cluster + ECR repos exist
│   ├── wait-for-endpoint.sh        # waits for a Service's load balancer address
│   ├── cluster-autoscaler.yaml     # + cluster-autoscaler-up.sh
│   ├── aws-load-balancer-controller-up.sh
│   ├── preflight-node-type.sh, reconcile-nodegroups.sh, delete-nodegroups.sh, eks-diagnostics.sh
│   ├── storage-class.yaml          # gp3 StorageClass (applied by litellm/deploy/up.sh)
│   └── sweep-ebs-volumes.sh, sweep-legacy-lbc-iam.sh, sweep-service-nlb.sh   # destroy-time clean-up
├── tools/aws-cost-audit.ps1        # the cost audit as a PowerShell script, for your own machine
├── e2e/                            # Playwright checks run after a deploy
├── docs/                           # settings.md and the design documents
├── sdlc/                           # the SDLC pipeline's feature and epic records
└── tests/                          # pytest, offline
```

## S3 outage demo

See [s3-storage/demo/README.md](s3-storage/demo/README.md) to simulate an S3 outage and watch the circuit breaker move through CLOSED, OPEN, and HALF_OPEN.

## Pod inspector

The pod inspector is a read-only web page for browsing the cluster's namespaces, pods (status, ready,
restarts, age, node) and pod logs, current or previous, with a line filter and auto-refresh. It is the
`pod-inspector/` module: see [pod-inspector/README.md](pod-inspector/README.md).

Its second view, **AWS cost audit**, runs a read-only audit of the account when you click **Run audit**: the
identity, daily usage by service for the last 8 days and today so far, a
side-by-side usage-type table for yesterday and today so far (Cost Explorer,
**before credits**: on the AWS Free plan credits cancel each service's usage, so the bill alone would read $0), a summary line
`Usage … · credits … · refunds … · you pay …` for the same days (refunds only when non-zero), and for
each region (the deploy's `AWS_REGION` and `S3_AWS_REGION`) what bills by the hour: running EC2, load balancers,
Classic ELBs, unattached EBS volumes, Elastic IPs (idle ones flagged), NAT gateways and EKS clusters. Cost Explorer
charges **$0.01 per request** and a run makes 3 Cost Explorer requests ($0.03), so a report is kept for an hour
unless you click **Refresh audit**. In the cluster
the audit uses the read-only EKS Pod Identity role `aws_iam_role.pod_inspector` (`terraform/iam.tf`); there are no
AWS keys in the pod. The same checks as a PowerShell script: copy `tools/aws-cost-audit.ps1` and run it on your own machine
(it uses your AWS CLI login).
Dates are inclusive: every day in a section's window gets a column, `–` means no amount for that day, and today is
labelled **so far**; Cost Explorer updates a few times a day, so today's figures fill in.

Every **Deploy** run installs it (namespace `pod-inspector`, read-only RBAC) and **Destroy** removes it.
With `DEPLOY_PROFILE` `dev` (the default) and `LITELLM_MASTER_KEY` set, the deploy workflow exposes it through an
internet-facing NLB and prints the URL, `Pod inspector: http://<host>/`, in the log and the job summary, with a
warning that it is public over plain HTTP. Log in with any user name and `LITELLM_MASTER_KEY` as the password.
With `DEPLOY_PROFILE=production`, or without `LITELLM_MASTER_KEY`, there is no load balancer; reach it with:

```bash
kubectl port-forward -n pod-inspector svc/pod-inspector 8080:80   # then open http://127.0.0.1:8080/
```

To run it on your machine instead, start `kubectl proxy`, then
`K8S_API_URL=http://127.0.0.1:8001 python3 pod-inspector/app.py` and open `http://127.0.0.1:8080/`.

## AWS assist UI

The AWS assist UI is a read-only diagram of the cluster's AWS infrastructure, to open side by side with the pod
inspector: the internet, public IPs, load balancers and the Kubernetes Services they serve, NAT gateways, nodes,
their volumes and the EKS cluster. Every line is a link AWS records (a public IP's network interface, a load
balancer's targets and their health, a volume attachment, a tag), never a guess from names; idle IPs, unattached
volumes, load balancers with no targets, unhealthy targets and stopped instances are flagged. Click a box for its
details and connections. It is the `aws-assist-ui/` module: see [aws-assist-ui/README.md](aws-assist-ui/README.md).
Admins can also use its API from an MCP client (Claude Code, Claude Desktop) through the local `aws-assist-mcp`
server: see [aws-assist-mcp/README.md](aws-assist-mcp/README.md) for its six tools and setup.

Every **Deploy** run installs it in namespace `aws-assist` (`aws-assist-ui/deploy/up.sh`) and **Destroy** removes it
(`aws-assist-ui/deploy/down.sh`). Its AWS access is its own read-only EKS Pod Identity role
(`aws_iam_role.aws_assist_ui`); it never calls the Kubernetes API. It is public only over HTTPS: with
`DEPLOY_PROFILE` `dev` (the default), `LITELLM_MASTER_KEY` set and the variable `AWS_ASSIST_UI_CERT_ARN` naming an
ACM certificate, it gets an internet-facing NLB on port 443 with that certificate and the run prints
`AWS assist UI: https://<host>/`; create a DNS CNAME from the certificate's name to that host. Without a certificate
(or with `DEPLOY_PROFILE=production`) there is no public load balancer, and the run says so; reach it with
`kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`. The NLB costs about $0.40 a day plus its public IPs.


## Logs

The AWS assist UI (and, through the shared `pod-inspector/jsonlog.py`, the services that adopt it) writes one JSON
object per line to stdout; Kubernetes keeps stdout, so `kubectl logs`, the pod inspector and any collector read it.
The fields follow OpenTelemetry's names: `ts` (UTC, RFC 3339 with milliseconds), `level`, `service`, `logger`, `msg`;
a request's line has `msg` `"request"` and adds `request_id`, `method`, `path` (never the query), `status` and
`duration_ms`; a failure adds `error` (the exception class) and `traceback`. No header value, token, cookie or body
is logged.

Every response carries `X-Request-Id`, and the page shows it in every error as `(request <id>)`. To find that
request in the log:

```bash
kubectl logs -n aws-assist deploy/aws-assist-ui | grep <request id>
```

## Prerequisites

See the [settings reference](docs/settings.md) for every secret, variable and setting the lab uses: which are
required, their defaults, and which part of the lab reads them.

1. **Provision the cluster** — either from the pipeline or locally.

   *Option A — pipeline (recommended).* Push to `main` (or **Run workflow**),
   then approve the paused `setup` job in the run (see *Environments* below).
   It runs `terraform init/validate/plan/apply` against the copy vendored in
   [`terraform/`](terraform) — a mirror of `chapter-7/example-3/aws` — and
   `deploy` follows once setup succeeds. Because `setup` waits for a human,
   a commit never provisions anything on its own.

   *Option B — locally.*
   ```powershell
   cd h:/code/3rd/chapter-7-main/example-3/aws
   terraform init
   terraform validate
   terraform plan -out flixtube.tfplan
   terraform apply flixtube.tfplan
   ```

   Either way this creates the EKS cluster `flixtube`, the two ECR repositories
   `video-streaming` and `s3-storage`, and tags the default-VPC public subnets
   with `kubernetes.io/role/elb` so the public load balancer can be placed.

   > **One-time state migration — only if the cluster already exists from a
   > local `terraform apply` (Option B).** The pipeline keeps Terraform state in
   > S3 ([`terraform/backend.hcl`](terraform/backend.hcl)) so `setup`, `deploy`
   > and `destroy` see the same infrastructure. Move your local state there
   > once, otherwise the `setup` job will try to create a second cluster and
   > fail with "already exists":
   > ```powershell
   > Copy-Item h:/code/3rd/chapter-7-main/example-3/aws/terraform.tfstate `
   >           h:/code/3rd/chapter-8-example-3-main/microservices-lab/terraform/
   > cd h:/code/3rd/chapter-8-example-3-main/microservices-lab/terraform
   > terraform init "-backend-config=backend.hcl" -migrate-state
   > ```
   > Answer `yes` to copy the existing state, then delete the local
   > `terraform.tfstate`. (Quote the backend flag on PowerShell 5, as shown;
   > unquoted `-flag=value` is parsed as several arguments.)
   >
   > Skip this if you provisioned the cluster with the `setup` job — CI already
   > writes to that S3 state.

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
   >
   > The `setup` job additionally needs the permissions the chapter-7 stack
   > uses (EKS, IAM role create/attach, EC2 subnet tagging) plus
   > `s3:GetObject` / `s3:PutObject` / `s3:ListBucket` on the state bucket
   > `tfstate-940104440342-ap-east-1`.

4. **Environments** (Settings → Environments → *New environment*) — both jobs
   named below pause until a reviewer approves, provided you add **required
   reviewers**:

   | Environment | Used by | Why |
   |---|---|---|
   | `aws-setup` | `setup` | stops a push from provisioning (and paying for) infrastructure without a human |
   | `aws-destroy` | `destroy` | confirms the teardown was intentional |

   Without required reviewers the jobs do not pause.

## How the pipeline works (`deploy.yaml`)

The workflow is one connected chain — `setup` → `deploy` → `destroy`.
`setup` is Terraform-only and targets the `aws-setup` environment, so it **waits
for a human approval** before it runs; `deploy` starts only when `setup`
succeeded. Runs are serialised (`concurrency: flixtube-pipeline`) because they
share the Terraform state and the cluster.

| How it is started | `setup` | `deploy` | `destroy` |
|---|---|---|---|
| push to `main` | waits for approval, then terraform apply | runs after setup | — |
| Run workflow → `deploy` | waits for approval, then terraform apply | runs after setup | — |
| Run workflow → `destroy` + `confirm: destroy` | skipped | skipped | runs (pauses for approval) |

### `setup` — Terraform, paused for approval

1. **Approval gate** — the job sits in *Waiting for approval* on `aws-setup`.
   Reject/cancel and nothing is created.
2. **Terraform init** — `-backend-config=backend.hcl`, so state comes from S3.
3. **validate / plan / apply** — same result as the chapter-7 local workflow:
   EKS cluster, node group, IAM roles, two ECR repositories, subnet tags.
4. **Summary** — the terraform outputs are written to the run summary.

If the stack already exists, `apply` is a no-op apart from refreshing state.
No verification happens here — that lives at the start of `deploy`.

### `deploy` — only after `setup` succeeds

1. **Checkout** — pulls this repo so the Docker build contexts
   (`./video-streaming`, `./s3-storage`) and manifests are available.
2. **Configure AWS credentials** — `aws-actions/configure-aws-credentials`
   injects the static access-key secrets into the job environment for the AWS
   CLI and SDK calls.
3. **Preflight** — `platform/verify-cluster.sh` re-checks the cluster and both ECR
   repositories before anything is built, so a deploy can never run against a
   missing stack (safeguard in case the stack was deleted after `setup`).
4. **Login to Amazon ECR** — `aws-actions/amazon-ecr-login` authenticates Docker
   and exposes the registry hostname as `steps.login-ecr.outputs.registry`.
5. **Build images** — `flixtube/deploy/build-images.sh` runs `docker build` for both
   services, tagging each as `<registry>/<name>:${GITHUB_SHA}` plus `:latest`.
6. **Push images** — `flixtube/deploy/push-images.sh` pushes all four tags to ECR.
7. **Update kubeconfig** — `aws eks update-kubeconfig --name flixtube` points
   `kubectl` at the cluster.
8. **Deploy** — `flixtube/deploy/up.sh`:
   - creates/updates the `s3-storage-secrets` Secret (AWS creds for S3 access),
   - renders `flixtube/deploy/flixtube.yaml` with `envsubst` (registry, version, and S3
     config injected),
   - `kubectl apply`s it, then waits for the three rollouts.
9. **Seed database** — `flixtube/deploy/seed-db.sh` copies `db-fixture/videos.json` into
   the Mongo pod and `mongoimport`s it (idempotent upsert).

### `destroy` — manual only, last in the chain

1. **Trigger** — manual runs with `action: destroy` and `confirm: destroy`; a
   push never reaches this job.
2. **Environment** — the job waits on the `aws-destroy` environment; add
   required reviewers there for the pause.
3. **Release the load balancer** — `aws eks update-kubeconfig` (tolerating an
   already-deleted cluster), then `flixtube/deploy/down.sh` removes the workloads and
   the `video-streaming` Service, which deletes the classic ELB.
4. **Terraform destroy** — `terraform destroy -auto-approve`, removing the EKS
   cluster, node group, IAM roles and both ECR repositories (`force_delete`).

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

bash ./flixtube/deploy/build-images.sh
bash ./flixtube/deploy/push-images.sh
aws eks update-kubeconfig --region $env:AWS_REGION --name flixtube
bash ./flixtube/deploy/up.sh
bash ./flixtube/deploy/seed-db.sh
```

> On Windows PowerShell 5, call the scripts with `bash ./flixtube/deploy/...` (as shown)
> rather than `./flixtube/deploy/...`, and never pass `-out=...` with a bare `=` to
> terraform — use the space form `-out flixtube.tfplan`.

## Teardown

**From the pipeline** — Actions → *Deploy microservices to AWS (EKS + ECR)* →
**Run workflow** → `action: destroy` and type `destroy` in `confirm` → *Run*.
The `destroy` job removes the workloads (releasing the load balancer), then
destroys the whole Terraform stack, including the EKS cluster and both ECR
repositories. A normal push never runs this job.

Remove only the application from the cluster (keeps the cluster and ECR images):

```powershell
bash ./flixtube/deploy/down.sh
```

To remove **everything** from your machine instead, point Terraform at the same
S3 state and destroy:

```powershell
cd h:/code/3rd/chapter-8-example-3-main/microservices-lab/terraform
terraform init "-backend-config=backend.hcl"
terraform destroy
```

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Pod `ImagePullBackOff` | ECR repo missing, wrong image tag, or the EKS node role lacks `ecr:BatchCheckLayerAvailability`. Re-run `terraform apply` to ensure repos exist; chapter-7 attaches `AmazonEC2ContainerRegistryReadOnly` to the node role. |
| `video-streaming` Service stays `<pending>` | Load balancer can't find subnets. Chapter-7 tags the default-VPC public subnets with `kubernetes.io/role/elb=1`; verify with `kubectl get events --field-selector involvedObject.name=video-streaming`. |
| `/video` returns 500 | Mongo isn't seeded (run `flixtube/deploy/seed-db.sh`) or the S3 object/path doesn't exist. Check `kubectl logs deploy/video-streaming` and `deploy/s3-storage`. |
| `/video` returns 404 | The id isn't in the `videos` collection or the S3 key (`S3_KEY_PREFIX + videoPath`) is missing. |
| `kubectl rollout status` times out for `s3-storage` | Invalid/missing AWS creds or S3 bucket region; the pod crashes because `AWS_REGION`/`S3_BUCKET` are required. |
| `setup` fails: "cluster already exists" / "already exists" on IAM roles | Terraform state in S3 is empty while the stack exists from a local `apply`. Run the one-time state migration in Prerequisites. |
| `setup` fails at `terraform init`: AccessDenied on the backend | The access key lacks `s3:GetObject`/`PutObject`/`ListBucket` on `tfstate-940104440342-ap-east-1`, or `terraform/backend.hcl` points at the wrong bucket/region. |
| `destroy` ends with `DependencyViolation` / subnet or ELB still in use | The classic load balancer was not released yet. Re-run the `destroy` job after a few minutes; `flixtube/deploy/down.sh` deletes the Service that owns the ELB. |
| Push images fails with "repository with name 'video-streaming' does not exist" | The ECR repositories are gone (stack destroyed or never provisioned). `setup` now runs before `deploy` on every push, so re-run the workflow; if it persists, read the `setup` job log. |
| `deploy` at "Preflight — cluster and ECR repositories must exist" | The stack is missing even though `setup` succeeded (deleted afterwards?), or the `aws-setup` environment has no reviewers and `setup` was skipped. Re-run and approve `setup`; the preflight runs `platform/verify-cluster.sh`. |
| Run shows *Waiting for approval* | The `setup` (or `destroy`) job is paused on its environment. Open the run → **Review deployments** → approve. This is intentional: pushes never provision on their own. |
| `deploy` is skipped | `setup` did not succeed — open the `setup` job and fix that failure first (the dependency is intentional). |
| `destroy` reports there is no state to remove | The stack was never applied through this repo's S3 backend — nothing to destroy, or the migration step was skipped. |

## Differences from the Azure version

| Azure (chapter-8) | AWS (this lab) |
|---|---|
| Single service (`video-streaming`) only | Three services: `db`, `s3-storage`, `video-streaming` |
| Image pushed to ACR with username/password | Images pushed to ECR via `aws-actions/amazon-ecr-login` |
| `kubectl` auth via base64 `KUBE_CONFIG` secret | `kubectl` auth via `aws eks update-kubeconfig` (static IAM keys) |
| One manifest | One envsubst-templated manifest with all three services |
| — | Added `s3-storage-secrets` Kubernetes Secret and a `seed-db.sh` fixture import |

## Personal gco instances

Run the **gco dev** workflow from the Actions tab to start or stop a
personal gco instance. Use `action: up` with a `gco_ref` (the gco commit or
branch to run) and `ttl_hours` (1-72, default 8) to create it, and
`action: down` to delete it. The run summary shows the instance's URL.

The workflow requires the repository secret `GCO_DEV_ADMIN_TOKEN`. It can
optionally use the repository secret `GCO_OLLAMA_API_KEY` and the repository
variable `GCO_OLLAMA_MODEL`.

Choose how the instance reaches the LLM with the `llm` input:

- `llm`: set to `litellm` (default) or `direct`. With `litellm`, the run deploys the LiteLLM gateway before starting the instance; with `direct`, gco calls Ollama itself with `GCO_OLLAMA_API_KEY`.
- A `litellm` run deploys or updates the gateway with `litellm/deploy/up.sh` after checking out the `gco` source, then checks the instance can reach `http://litellm.llm.svc.cluster.local:4000/health/liveliness`.
- Gateway runs require the repository secrets `LITELLM_MASTER_KEY` and `LITELLM_OLLAMA_API_KEY`; a missing secret fails the run with actionable guidance.
- The `gco_ref` must include gco's `llm_route.py` (gco's LiteLLM support); an older ref fails with a message to build a newer one or use `llm: direct`.
- A `litellm` run also gives the instance its own checkpoint database in the gateway's Postgres (`gco-dev/deploy/db.sh`), for gco's scorecard submissions; `down` and the hourly sweep drop it.
- `GCO_LEAGUE_UPLOAD_CODE`: repository secret holding the league upload code written to each instance's `secrets.toml` (as `LEAGUE_UPLOAD_CODE`). With it, players can submit scorecards on the instance's League page and admins approve them there.

The EKS cluster must be up before you start an instance. An hourly sweep
deletes expired instances (and instances whose expiry label is missing or
invalid), so a forgotten instance does not keep its load balancer.

Each personal instance gets its own load balancer, so it costs roughly
$0.03/hour while it exists.

## LiteLLM console

The LiteLLM gateway (namespace `llm`) has an admin console for its models, token usage and spend, and
API keys. It keeps that data in Postgres on an encrypted EBS volume, so it survives restarts; destroying
the cluster deletes it. When the console is on, every **Deploy** and `llm: litellm` **gco dev** run prints
its address, `LiteLLM console: http://<host>/ui`, in the log and the job summary.

**Who can reach it** depends on two repository variables (Settings → Secrets and variables → Actions →
Variables; a GitHub Environment can override both): `DEPLOY_PROFILE` (`dev` when unset, or `production`)
and `LITELLM_UI_ALLOWED_CIDRS`.

| `LITELLM_UI_ALLOWED_CIDRS` | `DEPLOY_PROFILE=dev` (default) | `DEPLOY_PROFILE=production` |
| :-- | :-- | :-- |
| not set or blank | open to any machine (`0.0.0.0/0`), with a warning | console removed |
| `off` | console removed | console removed |
| CIDR list, e.g. `203.0.113.7/32,198.51.100.0/24` | restricted to the list | restricted to the list |
| `0.0.0.0/0`, alone or in a list | open to any machine, with a warning | refused: the run fails |

So a dev cluster needs nothing set: open the URL from any machine. **Restrict** it with a CIDR list (a `/32`
per person), or **remove** it with `off`. **Production fails closed**: with no CIDRs there is no console,
and `0.0.0.0/0` stops the run with `LITELLM_UI_ALLOWED_CIDRS=0.0.0.0/0 is not allowed with DEPLOY_PROFILE=production`.
Any other `/0`, a malformed CIDR, an empty list item, a leading-zero octet, an octet over 255, or another
`DEPLOY_PROFILE` value also stops the run (exit 2) before anything is changed in the cluster.

When the console is open, the run says so in an annotation:

```text
::warning title=LiteLLM console is public::The LiteLLM console is open to the internet (0.0.0.0/0, DEPLOY_PROFILE=dev) over plain HTTP. Set LITELLM_UI_ALLOWED_CIDRS to CIDRs to restrict it, or off to remove it.
```

and the job summary adds, under the console URL:

```text
⚠️ Open to the internet (0.0.0.0/0, dev profile): log in as admin with LITELLM_MASTER_KEY over plain HTTP.
```

**Log in** as `admin` with the master key (the `LITELLM_MASTER_KEY` repository secret). The console shows
the models and their routing (`scorecard-vision`, `summary`), usage and spend per model and key, and the
API keys; models added or edited there are stored in the database.

The console is plain HTTP and serves the whole LiteLLM API, so the master key crosses the network
unencrypted and anyone who has it can spend the Ollama credits: use a long random key, keep production
restricted (tight CIDRs, a `/32` per person) or off, and use the port-forward below when in doubt. The
load balancer costs roughly $0.03/hour while it exists.

**Fallback without the load balancer:** with AWS credentials and `kubectl` on your machine,

```bash
aws eks update-kubeconfig --region eu-west-1 --name flixtube
kubectl port-forward -n llm svc/litellm 4000:4000
```

then open `http://localhost:4000/ui`.

