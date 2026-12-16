# Settings reference

Every secret, variable and setting the lab reads, whether you must set it, its default, and which part of the
lab uses it. A test (`tests/test_settings_doc.py`) fails when a workflow, Terraform, a service manifest or the
gco dev instance starts reading a name this page doesn't list, so keep it up to date in the same change.

**Where to set them.** Repository secrets and repository variables go in GitHub: **Settings → Secrets and
variables → Actions** (the *Secrets* and *Variables* tabs). GitHub Environments (Settings → Environments) can
override both, per environment, for the jobs that name that environment, for example a `production`
environment with its own `DEPLOY_PROFILE` and `LITELLM_UI_ALLOWED_CIDRS`. Terraform inputs go in
`terraform/terraform.tfvars` or `-var name=value`; every one has a default. Secrets are write-only: GitHub
never shows a value again, so keep your own copy, and overwrite a secret to change it. Where a row says a
name *may be a variable or a secret*, the workflow reads the variable first, then the secret, then the default.

**Used by** names the part of the lab: `infrastructure` (Terraform, EKS, ECR), `deploy` (the deploy
workflow), `video-streaming`, `s3-storage`, `db` (MongoDB), `litellm` (the LiteLLM gateway and its console),
`gco-dev` (personal gco instances and their hourly sweep), `sdlc` (the SDLC pipeline).

## GitHub secrets

| Name | Required | Default | Used by | What it does |
| :-- | :-- | :-- | :-- | :-- |
| `AWS_ACCESS_KEY_ID` | yes | none | infrastructure, deploy, gco-dev | AWS access key for Terraform, EKS, ECR and the gco dev workflows. |
| `AWS_SECRET_ACCESS_KEY` | yes | none | infrastructure, deploy, gco-dev | Secret for `AWS_ACCESS_KEY_ID`. |
| `LITELLM_MASTER_KEY` | for the LiteLLM gateway | none | deploy, litellm, gco-dev, pod-inspector, aws-assist-ui | The gateway's master key, also the console login (`admin` + this key) and the pod inspector's password (any user name). Without it the deploy skips the gateway and `gco dev` needs `llm: direct`. Use a long random value. |
| `LITELLM_OLLAMA_API_KEY` | for the LiteLLM gateway | none | deploy, litellm, gco-dev | ollama.com key the gateway uses upstream. `litellm/deploy/up.sh` exits without it. |
| `GCO_DEV_ADMIN_TOKEN` | for gco dev instances | none | gco-dev | Admin token written to each instance's `secrets.toml` (open the instance with `?admin=<token>`). |
| `GCO_OLLAMA_API_KEY` | no | none | gco-dev | ollama.com key for an instance started with `llm: direct`. |
| `GCO_LEAGUE_UPLOAD_CODE` | no | none | gco-dev | League upload code for gco's scorecard submissions on an `llm: litellm` instance; without it the feature stays off. |
| `OLLAMA_API_KEY` | for the SDLC pipeline | none | sdlc | ollama.com key (or an SDLC gateway token) for the pipeline's writers and reviewer. |
| `LLM_API_KEY` | no | none | sdlc | Key for another model provider, used only through an SDLC gateway (`OLLAMA_MODEL` names the model). |
| `SDLC_PR_TOKEN` | no | none | sdlc | Token that lets the pipeline open its pull request itself, when Actions may not create pull requests. |

## GitHub variables

| Name | Required | Default | Used by | What it does |
| :-- | :-- | :-- | :-- | :-- |
| `AWS_REGION` | no | `eu-west-1` | infrastructure, deploy, gco-dev | May be a variable or a secret. Region of the EKS cluster and ECR. |
| `EKS_CLUSTER_NAME` | no | `flixtube` | infrastructure, deploy, gco-dev | May be a variable or a secret. Name of the EKS cluster. |
| `S3_AWS_REGION` | no | `ap-east-1` | deploy, s3-storage | May be a variable or a secret. Region of the bucket s3-storage serves videos from. |
| `S3_BUCKET` | no | `tfstate-940104440342-ap-east-1` | deploy, s3-storage | May be a variable or a secret. Bucket s3-storage serves videos from. |
| `S3_KEY_PREFIX` | no | `ai-agents-on-eks/` | deploy, s3-storage | May be a variable or a secret. Key prefix of the videos in the bucket. |
| `FREE_TIER_ONLY` | no | `true` | infrastructure, deploy | Unless `false`, the setup job's preflight (`platform/preflight-node-type.sh`) refuses a node instance type that isn't free-tier eligible (an AWS Free plan account can launch nothing else). |
| `DEPLOY_PROFILE` | no | `dev` | deploy, litellm, gco-dev, pod-inspector, aws-assist-ui | `dev` or `production`. Decides the LiteLLM console's default: dev opens it to the internet (with a warning), production fails closed. See README `## LiteLLM console`. Also the pod inspector's: dev (with `LITELLM_MASTER_KEY`) gets a public load balancer, production none (README `## Pod inspector`). |
| `LITELLM_UI_ALLOWED_CIDRS` | no | blank | deploy, litellm, gco-dev | Who reaches the LiteLLM console: blank (dev: open to `0.0.0.0/0`; production: removed), `off` (removed), or comma-separated CIDRs (restricted). |
| `AWS_ASSIST_UI_CERT_ARN` | no | blank | deploy, aws-assist-ui | The ARN of an ACM certificate for the AWS assist UI's public HTTPS load balancer (`arn:aws:acm:<region>:<account>:certificate/<id>`). With it and `DEPLOY_PROFILE` `dev`, `aws-assist-ui/deploy/up.sh` creates an internet-facing NLB on port 443 and the session cookie is `Secure`; point a DNS CNAME for the certificate's name at the NLB. Blank: no public load balancer, reach the UI with `kubectl port-forward` (README `## AWS assist UI`). |
| `GCO_OLLAMA_MODEL` | no | none | gco-dev | Model for an instance started with `llm: direct`. |
| `OLLAMA_MODEL` | no | the pipeline's default | sdlc | Model the SDLC pipeline uses. |
| `OLLAMA_THINK` | no | none | sdlc | Thinking setting for the SDLC pipeline's model calls. |
| `OLLAMA_HOST` | no | blank (`https://ollama.com`) | sdlc | Model host for the SDLC pipeline; set it to an SDLC gateway's address to go through one. |

## Terraform variables

| Name | Required | Default | Used by | What it does |
| :-- | :-- | :-- | :-- | :-- |
| `app_name` | no | `flixtube` | infrastructure | Prefix for the cluster, node group, IAM roles and related resources. |
| `aws_region` | no | `eu-west-1` | infrastructure | Region Terraform creates everything in. |
| `kubernetes_version` | no | `1.37` | infrastructure | EKS minor version. |
| `ecr_repositories` | no | `["video-streaming", "s3-storage", "gco"]` | infrastructure | ECR repositories to create. |
| `node_instance_type` | no | `c7i-flex.large` | infrastructure | EC2 type of the default node group (checked by the free-tier preflight). |
| `node_count` | no | `1` | infrastructure | Node count when the group is created; the Cluster Autoscaler changes it afterwards. |
| `node_min_count` | no | `1` | infrastructure | Fewest nodes the autoscaler keeps. |
| `node_max_count` | no | `3` | infrastructure | Most nodes the autoscaler adds (the cost cap). |

## Service environment

Set in `flixtube/deploy/flixtube.yaml`; the deploy renders the `S3_*` values from the GitHub settings above. The pod
inspector's are set in `pod-inspector/deploy/pod-inspector.yaml` (see `pod-inspector/README.md`).

| Name | Required | Default | Used by | What it does |
| :-- | :-- | :-- | :-- | :-- |
| `PORT` | yes | `80` (manifest) | video-streaming, s3-storage, pod-inspector, aws-assist-ui | Port the service listens on (the pod inspector's default is `8080`). |
| `AWS_REGION` | yes | from `S3_AWS_REGION` | s3-storage | May be a variable or a secret (through `S3_AWS_REGION`). Region of the video bucket. |
| `S3_BUCKET` | yes | from `S3_BUCKET` | s3-storage | May be a variable or a secret. Bucket the videos are read from. |
| `S3_KEY_PREFIX` | no | from `S3_KEY_PREFIX` | s3-storage | May be a variable or a secret. Key prefix of the videos. |
| `CB_FAILURE_THRESHOLD` | no | `5` (manifest) | s3-storage | Consecutive S3 failures before the circuit breaker opens. |
| `CB_RESET_TIMEOUT_MS` | no | `15000` (manifest) | s3-storage | How long the open circuit breaker waits before trying S3 again. |
| `S3_CONNECTION_TIMEOUT_MS` | no | `1000` (manifest) | s3-storage | Timeout for connecting to S3. |
| `S3_REQUEST_TIMEOUT_MS` | no | `3000` (manifest) | s3-storage | Timeout for one S3 request. |
| `AWS_ACCESS_KEY_ID` | yes | from Secret `s3-storage-secrets` | s3-storage | The key s3-storage reads the bucket with; `flixtube/deploy/up.sh` makes the Secret from the deploy's AWS credentials. |
| `AWS_SECRET_ACCESS_KEY` | yes | from Secret `s3-storage-secrets` | s3-storage | Secret for that key, from the same Secret. |
| `DBHOST` | yes | `mongodb://db:27017` (manifest) | video-streaming, db | MongoDB address. |
| `DBNAME` | yes | `video-streaming` (manifest) | video-streaming, db | MongoDB database. |
| `VIDEO_STORAGE_HOST` | yes | `video-storage` (manifest) | video-streaming, s3-storage | Host of the storage service. |
| `VIDEO_STORAGE_PORT` | yes | `80` (manifest) | video-streaming, s3-storage | Port of the storage service. |
| `INSPECTOR_TOKEN` | no | none (no login) | pod-inspector, aws-assist-tools | Login password for the pod inspector (HTTP Basic, any user name); the deploy workflow sets it from `LITELLM_MASTER_KEY` through Secret `pod-inspector`. The tools server reads the same value from its own Secret `aws-assist-tools`, key `inspector_token`, which `aws-assist-tools/deploy/up.sh` writes (the deploy sets it from `LITELLM_MASTER_KEY`), and uses it as the pod inspector's admin password. |
| `K8S_API_URL` | no | `https://$KUBERNETES_SERVICE_HOST:$KUBERNETES_SERVICE_PORT` | pod-inspector | Kubernetes API base URL for the pod inspector (`http://127.0.0.1:8001` behind `kubectl proxy`). |
| `K8S_TOKEN_FILE` | no | `/var/run/secrets/kubernetes.io/serviceaccount/token` | pod-inspector | Service-account token file for the Kubernetes API, read on every call; skipped when missing. |
| `K8S_CA_FILE` | no | `/var/run/secrets/kubernetes.io/serviceaccount/ca.crt` | pod-inspector | Service-account CA file for the Kubernetes API; the system CAs when missing. |
| `AUDIT_REGIONS` | no | `eu-west-1` (the deploy passes `AWS_REGION`,`S3_AWS_REGION`) | pod-inspector | Comma-separated regions of the AWS cost audit's inventory. |
| `AWS_ENDPOINT_URL` | no | none (real AWS) | pod-inspector, aws-assist-ui | Replaces every AWS host of the cost audit; used by tests with a fake AWS server. In the cluster the audit's credentials come from EKS Pod Identity. |
| `ASSIST_UI_TOKEN` | no | none (no login) | aws-assist-ui, aws-assist-tools | Login password for the AWS assist UI (HTTP Basic, any user name); the deploy workflow sets it from `LITELLM_MASTER_KEY` through Secret `aws-assist-ui`, and the tools server reads the same key as its admin password. |
| `REGIONS` | no | `eu-west-1` (the deploy passes `AWS_REGION`,`S3_AWS_REGION`) | aws-assist-ui | Comma-separated regions the AWS assist UI draws. |
| `DATABASE_URL` | no | empty (no history) | aws-assist-ui | The tutor's history database (learners, conversations), from Secret `aws-assist-ui` key `database_url`, which `aws-assist-ui/deploy/up.sh` fills (database and role `aws_assist`) when the LiteLLM Postgres exists. Empty: the learner and history routes answer `503`; the diagram still works. |
| `LITELLM_URL` | no | `http://litellm.llm.svc.cluster.local:4000` (manifest); empty (no tutor) | aws-assist-ui | Where the tutor asks its model (LiteLLM's OpenAI-compatible `/v1/chat/completions`). Empty: questions answer `502`. |
| `LITELLM_API_KEY` | no | from Secret `aws-assist-ui` key `token` | aws-assist-ui | The key the tutor sends LiteLLM (`LITELLM_MASTER_KEY`); each learner is recorded as the request's end user. |
| `TUTOR_MODEL` | no | `summary` | aws-assist-ui | The LiteLLM model alias the tutor asks. |
| `TUTOR_DAILY_LIMIT` | no | `50` | aws-assist-ui | Questions one learner may ask per UTC day; more answer `429`. |
| `AWS_ASSIST_URL` | no | `http://aws-assist-ui.aws-assist.svc.cluster.local` | aws-assist-tools | The AWS assist UI's base URL the tools server reads the cluster graph and the notes from. |
| `ASSIST_TOOLS_URL` | no | none (no tools) | aws-assist-ui | The tools server's MCP endpoint; the manifest (`aws-assist-ui/deploy/aws-assist-ui.yaml`) sets it to `http://aws-assist-tools.aws-assist.svc.cluster.local/mcp`. Unset, the tutor answers without live evidence. |
| `POD_INSPECTOR_URL` | no | `http://pod-inspector.pod-inspector.svc.cluster.local` | aws-assist-tools | The pod inspector's base URL the tools server reads logs and the cost audit from. |
| `AWS_ASSIST_TOOLS_IMAGE` | for the tools server | none | deploy, aws-assist-tools | Tools server image reference built by the deploy workflow (`$ECR_REGISTRY/aws-assist-tools:$VERSION`), passed to `aws-assist-tools/deploy/up.sh` to replace `__IMAGE__`. |
| `AWS_ASSIST_UI_IMAGE` | yes | set by the deploy | deploy, aws-assist-ui | Not a setting: the versioned ECR image the deploy workflow builds and pushes (step `Build and push AWS assist UI image`) and `aws-assist-ui/deploy/up.sh` runs. |

## gco dev instance settings

Written by `gco-dev/deploy/up.sh` into each instance's `secrets.toml` (Secret `gco-secrets`), from the GitHub
settings above; only non-empty values are written. Read them back with
`kubectl get secret gco-secrets -n gco-<user> -o jsonpath='{.data.secrets\.toml}' | base64 -d`.

| Name | Required | Default | Used by | What it does |
| :-- | :-- | :-- | :-- | :-- |
| `ADMIN_TOKEN` | yes | none | gco-dev | From `GCO_DEV_ADMIN_TOKEN`: the instance's admin token. |
| `OLLAMA_API_KEY` | no | none | gco-dev | From `GCO_OLLAMA_API_KEY` (`llm: direct` only). |
| `OLLAMA_MODEL` | no | none | gco-dev | From `GCO_OLLAMA_MODEL` (`llm: direct` only). |
| `LITELLM_API_KEY` | for the LiteLLM route | none | gco-dev, litellm | From `LITELLM_MASTER_KEY` (`llm: litellm`): the key gco presents to the gateway. |
| `LITELLM_BASE_URL` | for the LiteLLM route | none | gco-dev, litellm | `http://litellm.llm.svc.cluster.local:4000` on `llm: litellm`. |
| `GCO_CHECKPOINT_DB_URL` | for scorecard submissions | none | gco-dev, litellm | The instance's own database in the shared Postgres (`gco-dev/deploy/db.sh`), made by each `llm: litellm` run. |
| `LEAGUE_UPLOAD_CODE` | for scorecard submissions | none | gco-dev | From `GCO_LEAGUE_UPLOAD_CODE`; with `GCO_CHECKPOINT_DB_URL` it turns scorecard submissions on. |
