# LiteLLM console

See the [settings reference](settings.md) (`docs/settings.md`) for every secret and variable the console and the
rest of the lab use.

The LiteLLM gateway (`docs/litellm-gateway.md`) works but is awkward: `gco dev` with `llm: litellm`
fails unless someone deployed the gateway first, and nobody can see its models or token usage. This
epic makes `gco dev` deploy the gateway itself, gives LiteLLM a Postgres database on an EBS volume,
and publishes its admin UI behind a CIDR-restricted load balancer. It is built in 4 pieces in
`ly2xxx/microservices-lab`, in order; every piece merges into `epic/litellm-console` and extends
the files earlier pieces made.

## Rules for every piece

- **`scripts/litellm-up.sh` is the one way to deploy the gateway.** The deploy job and `gco dev`
  both call it; it stays idempotent, safe to run twice at once, and never prints a secret value.
  Every setting it reads must be passed by both callers, or one caller would undo the other.
- **Names**: namespace `llm`; Deployment/Service `litellm` (port 4000); Secret `litellm-secrets`
  (keys `LITELLM_MASTER_KEY`, `OLLAMA_API_KEY`); repo secrets `LITELLM_MASTER_KEY`,
  `LITELLM_OLLAMA_API_KEY`. New: StatefulSet/Service `litellm-db` (port 5432), Secret `litellm-db`
  (keys `POSTGRES_PASSWORD`, `DATABASE_URL`), StorageClass `gp3`, Service `litellm-ui`, repo
  variable `LITELLM_UI_ALLOWED_CIDRS`.
- **Hardening as today**: every container runs non-root with a seccomp `RuntimeDefault` pod
  profile, `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities.drop:
  [ALL]`, requests set; writable paths are `emptyDir` mounts. Images are pinned by digest. New
  Trivy HIGH/CRITICAL findings fail the pipeline.
- **Tests**: pytest, no network, no cluster, no secrets. Read files as text; run scripts with fake
  `kubectl`/`aws` on `PATH` under `tmp_path`; `bash -n` every new script. Fake key values in tests
  are built at runtime (`"-".join(...)`) so gitleaks does not flag them. Existing tests are changed
  only where a piece section says so.
- **Never in scope**: TLS or a domain name for the UI, SSO, LiteLLM virtual keys created by code,
  RDS, changes in `ly2xxx/gco`, Karpenter, a second LiteLLM replica.

## Facts the plan must not guess

Read from the code and a spike on 2026-12-06. Use these exactly.

- `scripts/litellm-up.sh` today: requires `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY` (exit 2,
  `set <name>`); models default `gemma4:31b-cloud`; then `envsubst '${LITELLM_SCORECARD_MODEL}
  ${LITELLM_SUMMARY_MODEL}' < kubernetes/litellm.yaml | kubectl apply -f -`, then the Secret via
  `kubectl create secret … --dry-run=client -o yaml | kubectl apply -f -`, `kubectl rollout status
  deployment/litellm -n llm --timeout=300s`, `kubectl delete pod litellm-healthcheck …`, `kubectl
  run litellm-healthcheck --namespace llm --image=curlimages/curl:8.11.1 --restart=Never --rm -i
  --command -- curl -fsS http://litellm.llm.svc.cluster.local:4000/health/liveliness`.
- `kubernetes/litellm.yaml`: Namespace, ConfigMap `litellm-config` (`general_settings.master_key:
  os.environ/LITELLM_MASTER_KEY`), Deployment (probes have no delays), ClusterIP Service,
  NetworkPolicy `litellm` (ingress on 4000 from namespaces labelled `app.kubernetes.io/part-of:
  gco-dev` and from `llm`). On EKS the pod reached 1/1 Ready, so the VPC CNI lets kubelet probes in.
- `tests/test_litellm_gateway.py`: `document(text, kind, name)`, `deployment()`, `FAKE_KUBECTL`
  (records `args-<n>.txt` / `stdin-<n>.yaml` in `$RECORD_DIR`, fails a call containing
  `$FAIL_ON`), `_run_litellm_up(tmp_path, env, fail_on=None)`, `_recorded_calls(record_dir)`,
  `KEYS`, `_workflow_steps(text)`, `_deploy_job_steps()`, `_run_block(block)`. It pins the call
  order and `test_manifest_has_no_public_service` (no `LoadBalancer` in `kubernetes/litellm.yaml`).
- `.github/workflows/gco-dev.yaml`: conditions use `inputs.action` / `inputs.llm`; the gateway
  route is `inputs.llm != 'direct'`. Steps: … `Update kubeconfig`, `Destroy instance`, `Summarise
  destroy`, `Validate up inputs`, `Preflight LiteLLM gateway`, `Checkout gco source` (path
  `gco-src`), `Resolve gco commit`, `Login to Amazon ECR`, `Build and push gco image`, `Prepare
  instance settings`, `Start or update gco dev instance` (direct), `Start or update gco dev
  instance with LiteLLM`, `Wait for LoadBalancer endpoint`, `Smoke test instance`, `Write job
  summary` (must stay last). `tests/test_gco_dev_llm.py` pins the preflight;
  `tests/test_gco_dev_workflow.py::test_secrets_expressions_are_only_in_env_blocks` allows only
  the secrets it names. Workflow-level env has `AWS_REGION` and `EKS_CLUSTER_NAME`.
- `.github/workflows/deploy.yaml` deploy job: `Update kubeconfig for EKS`, `Deploy cluster
  autoscaler`, `Deploy to EKS`, `Deploy LiteLLM gateway` (adjacent, pinned by tests; it skips
  with a notice when `LITELLM_MASTER_KEY` is empty). Destroy job: `Update kubeconfig for EKS
  (tolerate a missing cluster)`, `Delete gco dev instances (releases their load balancers)`,
  `Delete application resources (releases the LoadBalancer)` (adjacent, pinned), `Sweep orphaned
  Kubernetes Classic ELBs`, `Delete node groups (EKS refuses to delete a cluster that has them)`
  (immediately before `Set up Terraform`, pinned), `Terraform init`, `Terraform destroy`,
  `Diagnostics` (last, pinned). `tests/test_eks_cleanup.py` has `job_block`, `step_names`,
  `step_block`.
- Terraform: AWS provider `~> 5.70`; `aws_eks_addon.vpc_cni` and `aws_eks_addon.pod_identity`
  in `terraform/kubernetes-cluster.tf`; the autoscaler's role, inline policy and
  `aws_eks_pod_identity_association` (trust `pods.eks.amazonaws.com`, `sts:AssumeRole` +
  `sts:TagSession`) in `terraform/iam.tf`, named `${var.app_name}-…`. `tests/test_cluster_autoscaler.py`
  has `block(text, header)` for HCL. Nodes: `c7i-flex.large`, 1–3, several AZs.
- Spike (LiteLLM 1.112.2 + Postgres, both read-only root): `postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`
  runs as uid/gid 70 with writable `/var/run/postgresql` and `/tmp` and `PGDATA` in a subdirectory
  of the volume. LiteLLM needs only `/tmp` writable: with env `DATABASE_URL` and
  `STORE_MODEL_IN_DB=True` it applies its migrations itself, is ready in about 25 s, and
  `/health/readiness` returns `{"status":"healthy","db":"connected"}`. A call appears in
  `/spend/logs` with its tokens. `/ui` serves the admin UI; `POST /login` with `username=admin`,
  `password=<master key>` returns 303. LiteLLM uses about 1.03 GiB, Postgres about 50 MiB.
- `scripts/wait-for-endpoint.sh` waits until `http://<host>/` answers; a CIDR-restricted load
  balancer never answers a GitHub runner, so the UI must not use it.

## Done

- Piece 1 (#127): `scripts/litellm-up.sh` applies namespace (`kubectl create namespace llm
  --dry-run=client -o yaml | kubectl apply -f -`), Secret, manifest (envsubst list adds
  `${LITELLM_CONFIG_CHECKSUM}`), rollout, then `kubectl run litellm-healthcheck-<epoch>-<random>`;
  7 kubectl calls in that order (pinned by `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck`;
  helper `_manifest_call(calls)` finds the manifest apply by content). The Deployment has a
  `startupProbe` and `checksum/config`. `gco-dev.yaml` gateway route: `Validate up inputs` checks both
  LiteLLM secrets; `Check gco supports LiteLLM` and `Deploy LiteLLM gateway` follow `Checkout gco
  source`; `Check instance reaches LiteLLM` follows `Smoke test instance`. `tests/test_gco_dev_llm.py`
  has `_step_names`, `_fake_kubectl`, `_run`, `GATEWAY_STEPS`; README documents the route
  (`tests/test_readme_personal_instances.py`).

- Piece 2 (#133): Terraform `aws_eks_addon.ebs_csi`, `aws_iam_role.ebs_csi` (+ `AmazonEBSCSIDriverPolicy`
  attachment), `aws_eks_pod_identity_association.ebs_csi` (`kube-system/ebs-csi-controller-sa`).
  `scripts/litellm-down.sh` (deletes namespace `llm`, waits for PVs with `spec.claimRef.namespace=="llm"`)
  and `scripts/sweep-ebs-volumes.sh` (available volumes tagged `microservices-lab/cluster=$EKS_CLUSTER_NAME`).
  Destroy job: `Delete LiteLLM (releases its volume and load balancer)` after `Delete application
  resources …`; `Sweep orphaned EBS volumes` (`if: always()`) after `Terraform destroy`. Tests
  `tests/test_litellm_storage.py` (`block`, `_compact`, `_run_script`, `_job_block`, `_step_names`).

- Piece 3 (#139): `kubernetes/storage-class.yaml` (`gp3`), `kubernetes/litellm-db.yaml` (StatefulSet,
  Service, NetworkPolicy `litellm-db`); LiteLLM gets `DATABASE_URL` from Secret `litellm-db` and
  `STORE_MODEL_IN_DB`. `scripts/litellm-up.sh` now requires `EKS_CLUSTER_NAME` (both workflows pass it) and
  runs 12 kubectl calls: namespace create/apply, StorageClass apply, `litellm-secrets` create/apply, `get
  secret litellm-db` (+ create when missing), `apply -f kubernetes/litellm-db.yaml`, statefulset rollout,
  LiteLLM apply, rollout, then `kubectl run litellm-healthcheck-…` capturing `/health/readiness`, which
  must contain `"db":"connected"`. Fakes: `tests/test_litellm_gateway.py` `FAKE_KUBECTL` (reads stdin only
  for `-f -`, numbers calls under `flock`, `DB_SECRET_EXISTS`, prints a readiness body) and
  `tests/test_litellm_db.py` `_fake_script_env`/`_run_up(tmp_path, **env)` (`DB_CONNECTED`). Changing the
  call sequence means updating `test_script_applies_namespace_secret_manifest_rollout_then_healthcheck`
  (exact 12) and `test_script_orders_storage_database_and_litellm`.

- Piece 4 (#145, follow-up #146): `kubernetes/litellm-ui.yaml` (NLB Service `litellm-ui`, port 80 → 4000,
  `externalTrafficPolicy: Local`, NetworkPolicy `litellm-ui` with an `ipBlock` per CIDR), rendered by
  `scripts/litellm-up.sh` from `LITELLM_UI_ALLOWED_CIDRS` (every `/0` and leading-zero octets refused) and
  applied after the readiness check, or deleted when empty; the console line goes to stdout and the job
  summary. Both workflows pass `vars.LITELLM_UI_ALLOWED_CIDRS` to `Deploy LiteLLM gateway`.
  `scripts/sweep-litellm-ui-lb.sh` and the destroy step `Sweep orphaned LiteLLM UI load balancer`. README
  `## LiteLLM console`. Tests `tests/test_litellm_ui.py`.

## Piece 1: gco dev deploys the gateway

`gco dev` with `llm: litellm` deploys or updates the gateway itself, and fails early and clearly
when the instance could not use it.

- `kubernetes/litellm.yaml`: a `startupProbe` (`httpGet /health/liveliness` port 4000,
  `periodSeconds: 5`, `failureThreshold: 60`); pod template annotation `checksum/config:
  "${LITELLM_CONFIG_CHECKSUM}"`.
- `scripts/litellm-up.sh`: order becomes namespace (`kubectl create namespace llm --dry-run=client
  -o yaml | kubectl apply -f -`), Secret, manifest, rollout. `LITELLM_CONFIG_CHECKSUM` = first 16
  hex of `sha256sum` over the two model names and both keys, added to the envsubst list, so a new
  key or model rolls the pods. The smoke-test pod is `litellm-healthcheck-<unique suffix>` (for
  example `$(date +%s)-$RANDOM`), so concurrent runs never collide; drop the fixed-name delete.
- `gco-dev.yaml` (gateway route only):
  - `Validate up inputs` also fails with `::error::Add the LITELLM_MASTER_KEY and
    LITELLM_OLLAMA_API_KEY repository secrets, or use llm: direct.` when either is empty
    (env `LLM_ROUTE: ${{ inputs.llm }}` and both secrets).
  - `Preflight LiteLLM gateway` is replaced by `Check gco supports LiteLLM` right after `Checkout
    gco source`: fails with `::error::gco ref <ref> has no llm_route.py, so it cannot use LiteLLM;
    build a newer ref or use llm: direct.` unless `gco-src/llm_route.py` exists.
  - `Deploy LiteLLM gateway` right after that check: env both secrets, `run: bash
    ./scripts/litellm-up.sh`.
  - `Check instance reaches LiteLLM` right after `Smoke test instance`: `kubectl exec -n
    "$NAMESPACE" deploy/gco -- python -c` opening
    `http://litellm.llm.svc.cluster.local:4000/health/liveliness` (timeout 10 s); on failure
    `::error::The instance cannot reach the LiteLLM gateway.` and exit 1.
- README `## Personal gco instances`: the `llm` input, that it deploys the gateway, the two secrets.
- Tests: update `tests/test_litellm_gateway.py` (order, unique pod, checksum changes with a key,
  startup probe), `tests/test_gco_dev_llm.py` (the new steps replace the preflight tests; run the
  check and reach blocks with fake `kubectl`/files), and add `LITELLM_OLLAMA_API_KEY` to the
  allowed set in `tests/test_gco_dev_workflow.py`.

## Piece 2: EBS volumes and their clean-up

The cluster can create encrypted gp3 volumes, and destroying it removes LiteLLM and every volume.

- Terraform: `aws_eks_addon.ebs_csi` (`aws-ebs-csi-driver`, `OVERWRITE` like the others,
  `depends_on` the association); `aws_iam_role.ebs_csi` (`${var.app_name}-ebs-csi`, same trust as
  the autoscaler role) with `aws_iam_role_policy_attachment.ebs_csi` to
  `arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy`;
  `aws_eks_pod_identity_association.ebs_csi` (`kube-system`, `ebs-csi-controller-sa`).
- `scripts/litellm-down.sh`: `kubectl delete namespace llm --ignore-not-found --wait=true
  --timeout=600s`, then waits (up to 300 s, every 10 s) until no PersistentVolume has
  `claimRef.namespace` `llm`; exit 1 with a message on timeout.
- `scripts/sweep-ebs-volumes.sh`: `aws ec2 describe-volumes` filtered on tag
  `microservices-lab/cluster=$EKS_CLUSTER_NAME` and `status=available`; deletes each, one line per
  volume; nothing found is success. Piece 3's StorageClass sets that tag.
- Destroy job: `Delete LiteLLM (releases its volume and load balancer)` right after `Delete
  application resources (releases the LoadBalancer)`, `run: bash ./scripts/litellm-down.sh ||
  echo "No LiteLLM to delete."`; `Sweep orphaned EBS volumes` (`if: always()`) right after
  `Terraform destroy`, before `Diagnostics`.
- Tests `tests/test_litellm_storage.py`.

## Piece 3: LiteLLM keeps its data in Postgres

Token usage and models edited in the UI survive LiteLLM restarts.

- `kubernetes/storage-class.yaml`: StorageClass `gp3`, `ebs.csi.aws.com`, `type: gp3`,
  `encrypted: "true"`, `tagSpecification_1: "microservices-lab/cluster=${EKS_CLUSTER_NAME}"`,
  `reclaimPolicy: Delete`, `volumeBindingMode: WaitForFirstConsumer`, `allowVolumeExpansion: true`.
- `kubernetes/litellm-db.yaml`: StatefulSet `litellm-db` (1 replica, the pinned image, uid/gid/
  fsGroup 70, env `POSTGRES_USER=litellm`, `POSTGRES_DB=litellm`, `PGDATA=/var/lib/postgresql/data/pgdata`,
  `POSTGRES_PASSWORD` from Secret `litellm-db`, readiness `pg_isready -U litellm -d litellm`, pod
  annotation `cluster-autoscaler.kubernetes.io/safe-to-evict: "false"` because the volume is tied
  to one AZ, requests 50m/128Mi, limit 512Mi, `volumeClaimTemplates` `data` 1Gi `gp3`); ClusterIP
  Service `litellm-db`; NetworkPolicy `litellm-db` (5432 only from pods `app: litellm`).
- `kubernetes/litellm.yaml`: env `DATABASE_URL` from Secret `litellm-db` key `DATABASE_URL`,
  `STORE_MODEL_IN_DB: "True"`; config `general_settings.database_url: os.environ/DATABASE_URL`.
- `scripts/litellm-up.sh` also requires `EKS_CLUSTER_NAME`; applies the StorageClass; creates
  Secret `litellm-db` only when missing (password `openssl rand -hex 24`, `DATABASE_URL`
  `postgresql://litellm:<password>@litellm-db.llm.svc.cluster.local:5432/litellm`), so an existing
  database keeps its password; applies `litellm-db.yaml`, waits `kubectl rollout status
  statefulset/litellm-db -n llm --timeout=300s`, then LiteLLM as before; the smoke test also
  requires `"db":"connected"` from `/health/readiness`. Both workflows pass `EKS_CLUSTER_NAME`.
- Tests `tests/test_litellm_db.py`; update the order tests in `tests/test_litellm_gateway.py`.

## Piece 4: The admin UI behind a restricted load balancer

People on allowed networks open `http://<host>/ui` and log in as `admin` with the master key.

- `kubernetes/litellm-ui.yaml` (rendered by the script): Service `litellm-ui`, type
  `LoadBalancer`, annotation `service.beta.kubernetes.io/aws-load-balancer-type: nlb`,
  `externalTrafficPolicy: Local` (keeps the client address), port 80 → 4000, selector `app:
  litellm`, `loadBalancerSourceRanges` = the CIDRs; NetworkPolicy `litellm-ui` allowing 4000 from an
  `ipBlock` per CIDR.
- `scripts/litellm-up.sh` reads `LITELLM_UI_ALLOWED_CIDRS` (comma-separated IPv4 CIDRs; exit 2 on
  a malformed one or `0.0.0.0/0`). Set: apply the UI, poll the hostname (up to 300 s), print
  `LiteLLM console: http://<host>/ui` and append it to `$GITHUB_STEP_SUMMARY` when set. Empty:
  `kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found`.
- Both workflows pass `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`.
- `scripts/sweep-litellm-ui-lb.sh` deletes NLBs tagged `kubernetes.io/service-name=llm/litellm-ui`;
  destroy step `Sweep orphaned LiteLLM UI load balancer` right after `Sweep orphaned Kubernetes
  Classic ELBs`.
- README `## LiteLLM console`: set the variable, the URL, login, what it shows (models, usage,
  keys), plain HTTP so keep the CIDRs tight, and the fallback `kubectl port-forward -n llm
  svc/litellm 4000:4000` → `http://localhost:4000/ui`.
- Tests `tests/test_litellm_ui.py`.

## Follow-up: the AWS Load Balancer Controller is Terraform-managed

Piece 4's NLB needs the AWS Load Balancer Controller (the in-tree cloud provider would keep it
internal by default). The controller was first installed imperatively (Helm release, an IAM role,
and a Pod Identity association created by hand), which meant `terraform destroy` left orphan IAM
behind. This follow-up brings it under Terraform and removes the broken predecessor.

- `terraform/iam.tf` now manages `aws_iam_role.aws_load_balancer_controller`
  (`${var.app_name}-aws-load-balancer-controller`, Pod Identity trust),
  `aws_iam_policy.aws_load_balancer_controller` (`AWSLoadBalancerControllerIAMPolicy`, the official
  controller policy kept verbatim in `terraform/aws-load-balancer-controller-policy.json`),
  `aws_iam_role_policy_attachment.aws_load_balancer_controller`, and
  `aws_eks_pod_identity_association.aws_load_balancer_controller` (`kube-system`,
  `aws-load-balancer-controller`, `depends_on` the `pod_identity` add-on) — mirroring the
  autoscaler and EBS CSI blocks. `terraform destroy` now removes all of them.
- `kubernetes/litellm-ui.yaml` keeps the annotation
  `service.beta.kubernetes.io/aws-load-balancer-scheme: internet-facing` so the controller builds
  an internet-facing NLB (without it the controller defaults to internal and finds no subnets).
- `scripts/aws-load-balancer-controller-up.sh` installs the controller from the `eks` Helm chart,
  pinned to chart `3.7.1` / app `v3.7.1`, with `clusterName`, `region`, `vpcId` (discovered from
  the cluster), `logLevel=info`, and `serviceAccount.name=aws-load-balancer-controller`. It is
  idempotent (`helm upgrade --install`) and runs in the deploy job as
  `Install AWS Load Balancer Controller`, right after `Deploy to EKS` and before
  `Deploy LiteLLM gateway`. The controller itself dies with the cluster; only its IAM is
  Terraform-managed.
- `scripts/sweep-legacy-lbc-iam.sh` deletes the legacy role `aws-load-balancer-controller` (an
  earlier IRSA attempt whose trust policy matches on `:aud` instead of `:sub`, so it never worked)
  after detaching the policy it holds. It is idempotent and runs in the destroy job as
  `Delete legacy AWS Load Balancer Controller IAM`, immediately before `Terraform destroy` — the
  role must be gone first or Terraform cannot delete the shared policy. It is a normal (non-`always`)
  step: if the role cannot be removed, destroy is skipped rather than leaving the policy half-deleted.

### One-time adoption for the already-deployed cluster

The resources above already exist in AWS (created before this change). On the first apply after
merging, import them into Terraform state so it adopts the live resources instead of trying to
create duplicates (run from `terraform/`, with the cluster's kubeconfig):

```
terraform import aws_iam_role.aws_load_balancer_controller flixtube-aws-load-balancer-controller
terraform import aws_iam_policy.aws_load_balancer_controller arn:aws:iam::940104440342:policy/AWSLoadBalancerControllerIAMPolicy
terraform import aws_iam_role_policy_attachment.aws_load_balancer_controller "flixtube-aws-load-balancer-controller/arn:aws:iam::940104440342:policy/AWSLoadBalancerControllerIAMPolicy"
terraform import aws_eks_pod_identity_association.aws_load_balancer_controller flixtube,a-js3643omxkarfnju3
```

(Resolve the current association id with `aws eks list-pod-identity-associations --cluster-name
flixtube --query 'associations[?serviceAccount==\`aws-load-balancer-controller\`].associationId'
--output text`.) After the imports, `terraform plan` should show only the default tags being added
(`ManagedBy=Terraform`, `Application=flixtube`); approve and apply. Then remove the broken legacy
role once with `bash scripts/sweep-legacy-lbc-iam.sh` (or let the next destroy do it). A fresh
cluster needs none of this — Terraform creates everything from scratch.
