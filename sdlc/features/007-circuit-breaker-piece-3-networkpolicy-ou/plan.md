<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/s3-storage-circuit-breaker.md#rules-for-every-piece,docs/s3-storage-circuit-breaker.md#facts-the-plan-must-not-guess,docs/s3-storage-circuit-breaker.md#done,docs/s3-storage-circuit-breaker.md#piece-3@4c65e19 -->
## Approach
Make the smallest configuration-and-documentation change set: add four literal breaker env entries to `kubernetes/deploy.yaml`, add one `aws_eks_addon` `vpc_cni` resource, create the outage NetworkPolicy and demo README, add one root README link, and add text-only pytest contract checks. Split into three reviewable phases: config, policy, then documentation plus the complete test/verify contract.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `kubernetes/deploy.yaml` gives the `s3-storage` container the literal env values `CB_FAILURE_THRESHOLD="5"`, `CB_RESET_TIMEOUT_MS="15000"`, `S3_CONNECTION_TIMEOUT_MS="1000"`, and `S3_REQUEST_TIMEOUT_MS="3000"`, with no other changes in that file. | 1, 2 | Phase 1 |
| `terraform/kubernetes-cluster.tf` includes an `aws_eks_addon` `vpc_cni` for `aws_eks_cluster.cluster.name` with `addon_name = "vpc-cni"`, `enableNetworkPolicy = "true"` in `configuration_values`, create/update conflict resolution `OVERWRITE`, and no version pin. | 3, 4 | Phase 1 |
| `s3-storage/demo/s3-outage-networkpolicy.yaml` exists as a `networking.k8s.io/v1` `NetworkPolicy` named `s3-storage-outage`, selects `app: s3-storage`, has only `Egress` in `policyTypes`, allows only port 53 over UDP and TCP, and has a top comment explaining what it does plus the apply/delete commands. | 5, 6, 7, 8 | Phase 2 |
| `s3-storage/demo/README.md` explains the fig. 11.16 demo mapped to CLOSED/OPEN/HALF_OPEN, prerequisites including how to check/enable the VPC CNI NetworkPolicy setting with the one-off `aws eks` commands, three terminals, the step table, expected log lines, troubleshooting, and safety, and names the YAML file, `kubectl apply -f`, `kubectl delete -f`, and `/health/circuit`; the root `README.md` has one short section linking to it. | 9, 10, 11, 12, 13, 14, 15, 16 | Phase 3 |
| `tests/test_s3_storage_demo.py` text-checks the policy kind/name/selector/Egress-only/port-53 rule, the four deploy env values, the `vpc_cni` addon with `enableNetworkPolicy`, and the demo README references; verify runs the s3-storage suite itself and `python -m pytest tests -q`. | 17, 18, 19 | Phase 3 |
| The existing tests still pass. | 19 | Phase 1–3 |

## Phase 1: Deployment breaker settings and VPC CNI addon
<!-- phase: 1 -->
<!-- targets: kubernetes/deploy.yaml, terraform/kubernetes-cluster.tf, tests/test_s3_storage_demo.py -->
<!-- frozen: tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, s3-storage/package.json, s3-storage/package-lock.json, s3-storage/src/index.ts, s3-storage/src/circuit-breaker.ts, s3-storage/src/index.test.ts, s3-storage/src/circuit-breaker.test.ts, README.md -->

**Goal:** The `s3-storage` deployment carries exactly the four new literal breaker env entries, and Terraform declares an unpinned `vpc_cni` addon with NetworkPolicy enabled.

**Changes:**
- `kubernetes/deploy.yaml`: in the `s3-storage` Deployment’s `s3-storage` container `env` list, insert these four literal entries immediately after the existing `S3_KEY_PREFIX` entry and before the existing `AWS_ACCESS_KEY_ID` secret reference. Do not change any other line in the file:
  ```yaml
              - name: CB_FAILURE_THRESHOLD
                value: "5"
              - name: CB_RESET_TIMEOUT_MS
                value: "15000"
              - name: S3_CONNECTION_TIMEOUT_MS
                value: "1000"
              - name: S3_REQUEST_TIMEOUT_MS
                value: "3000"
  ```
  All four values are literal strings, not `${...}` placeholders. The existing env entries `PORT`, `AWS_REGION`, `S3_BUCKET`, `S3_KEY_PREFIX`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` remain unchanged, and no other env entry is added.
- `terraform/kubernetes-cluster.tf`: append exactly this Terraform resource after `aws_eks_node_group.default`, with no `version` argument and no `depends_on`:
  ```hcl
  resource "aws_eks_addon" "vpc_cni" {
    cluster_name                = aws_eks_cluster.cluster.name
    addon_name                  = "vpc-cni"
    configuration_values        = jsonencode({ enableNetworkPolicy = "true" })
    resolve_conflicts_on_create = "OVERWRITE"
    resolve_conflicts_on_update = "OVERWRITE"
  }
  ```
- `tests/test_s3_storage_demo.py`: create this new pytest module with `import pathlib`, `import re`, plus:
  ```python
  ROOT = pathlib.Path(__file__).resolve().parent.parent
  DEPLOY = ROOT / "kubernetes" / "deploy.yaml"
  TERRAFORM = ROOT / "terraform" / "kubernetes-cluster.tf"

  def _read(path: pathlib.Path) -> str:
      assert path.exists(), f"{path} is missing"
      text = path.read_text()
      assert text.strip(), f"{path} is empty"
      return text
  ```
  Add `test_deploy_has_literal_circuit_breaker_env_values()`:
  - read `DEPLOY` with `_read`;
  - isolate the `s3-storage` container block with `start = text.index("        - name: s3-storage")` and `end = text.index("\n---", start)`;
  - assert `re.findall(r"^\s{12}- name: ([A-Z0-9_]+)$", block, re.MULTILINE)` equals exactly `["PORT", "AWS_REGION", "S3_BUCKET", "S3_KEY_PREFIX", "CB_FAILURE_THRESHOLD", "CB_RESET_TIMEOUT_MS", "S3_CONNECTION_TIMEOUT_MS", "S3_REQUEST_TIMEOUT_MS", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]`;
  - assert each of `CB_FAILURE_THRESHOLD`/`"5"`, `CB_RESET_TIMEOUT_MS`/`"15000"`, `S3_CONNECTION_TIMEOUT_MS`/`"1000"`, `S3_REQUEST_TIMEOUT_MS`/`"3000"` appears as `- name: <name>\n              value: "<value>"` in the block;
  - assert `block.count("name: s3-storage-secrets") == 2` and `"secretKeyRef:" in block`.
  Add `test_terraform_enables_vpc_cni_network_policy()`:
  - read `TERRAFORM` with `_read`;
  - isolate `resource "aws_eks_addon" "vpc_cni" {` through its matching closing `}`;
  - assert the block is exactly the five-line resource shown above;
  - assert `re.search(r"^\s*version\s*=", block, re.MULTILINE) is None`.

**Definition of done:**
- [ ] `tests/test_s3_storage_demo.py`, test `test_deploy_has_literal_circuit_breaker_env_values`: proves spec behaviours 1 and 2 with a text-only read of `kubernetes/deploy.yaml`; isolates the `s3-storage` container env, asserts the exact 10 env names in order, the four new literal name/value pairs, both existing secret refs, and no extra env names. No teardown/cleanup is needed because the test only reads files.
- [ ] `tests/test_s3_storage_demo.py`, test `test_terraform_enables_vpc_cni_network_policy`: proves spec behaviours 3 and 4 with a text-only read of `terraform/kubernetes-cluster.tf`; isolates the `vpc_cni` resource, asserts the exact resource block, and asserts no `version` argument. No teardown/cleanup is needed.
- [ ] Observable check: `npm --prefix s3-storage ci && npm --prefix s3-storage test` exits 0, proving the existing s3-storage suite still passes; `python -m pytest tests/test_s3_storage_demo.py -v` exits 0, proving the new Phase 1 tests.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test
python -m pytest tests/test_s3_storage_demo.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: S3 outage NetworkPolicy and policy tests
<!-- phase: 2 -->
<!-- targets: s3-storage/demo/s3-outage-networkpolicy.yaml, tests/test_s3_storage_demo.py -->
<!-- frozen: kubernetes/deploy.yaml, terraform/kubernetes-cluster.tf, README.md, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, s3-storage/package.json, s3-storage/package-lock.json, s3-storage/src/index.ts, s3-storage/src/circuit-breaker.ts, s3-storage/src/index.test.ts, s3-storage/src/circuit-breaker.test.ts -->

**Goal:** The repo contains the exact `s3-storage-outage` NetworkPolicy file and the pytest suite proves its kind, name, selector, Egress-only policy type, DNS-only port 53 UDP/TCP rule, and top comment.

**Changes:**
- `s3-storage/demo/s3-outage-networkpolicy.yaml`: create the file with exactly this content:
  ```yaml
  # Simulates S3 becoming unreachable for the s3-storage pod by limiting its
  # egress to DNS only. While this policy is applied, S3 calls time out and the
  # circuit breaker opens; delete it to restore access.
  #
  # Apply:  kubectl apply -f s3-storage/demo/s3-outage-networkpolicy.yaml
  # Delete: kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml
  apiVersion: networking.k8s.io/v1
  kind: NetworkPolicy
  metadata:
    name: s3-storage-outage
  spec:
    podSelector:
      matchLabels:
        app: s3-storage
    policyTypes:
      - Egress
    egress:
      - ports:
          - protocol: UDP
            port: 53
          - protocol: TCP
            port: 53
  ```
  Keep exactly one `spec.egress` rule, with no `to`, no `Ingress` policy type, and no protocol/port entries other than UDP/53 and TCP/53.
- `tests/test_s3_storage_demo.py`: extend the existing module by adding:
  ```python
  POLICY = ROOT / "s3-storage" / "demo" / "s3-outage-networkpolicy.yaml"
  ```
  Add `test_network_policy_shape_and_dns_only_egress()`:
  - read `POLICY` with `_read`;
  - assert `text.startswith("#")`, and let `comment = text[:text.index("apiVersion:")]`;
  - assert `"apiVersion: networking.k8s.io/v1" in text`, `"kind: NetworkPolicy" in text`, `"metadata:\n  name: s3-storage-outage" in text`, and `"podSelector:\n    matchLabels:\n      app: s3-storage" in text`;
  - let `policy_types = text[text.index("  policyTypes:"):text.index("  egress:")]`;
  - assert `re.findall(r"^\s+- (\w+)$", policy_types, re.MULTILINE) == ["Egress"]`;
  - let `egress = text[text.index("  egress:"):]`;
  - assert `egress.count("    - ports:") == 1` and `re.findall(r"- protocol: ([A-Z]+)\n\s+port: (\d+)", egress) == [("UDP", "53"), ("TCP", "53")]`;
  - assert `"S3 becoming unreachable" in comment`, `"egress to DNS only" in comment`, `"kubectl apply -f s3-storage/demo/s3-outage-networkpolicy.yaml" in comment`, and `"kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml" in comment`.

**Definition of done:**
- [ ] `tests/test_s3_storage_demo.py`, test `test_network_policy_shape_and_dns_only_egress`: proves spec behaviours 5, 6, 7, and 8 with a text-only read of `s3-storage/demo/s3-outage-networkpolicy.yaml`; asserts the policy comment contains both apply/delete commands, the API version, kind, name, selector, exactly one `Egress` policy type, one egress rule, and exactly the UDP/53 and TCP/53 protocol/port pairs. No teardown/cleanup is needed.
- [ ] Observable check: `npm --prefix s3-storage ci && npm --prefix s3-storage test` exits 0, and `python -m pytest tests/test_s3_storage_demo.py -v` exits 0 with both Phase 1 and Phase 2 tests passing.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test
python -m pytest tests/test_s3_storage_demo.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Demo README, root README link, and final test/verify contract
<!-- phase: 3 -->
<!-- targets: s3-storage/demo/README.md, README.md, tests/test_s3_storage_demo.py -->
<!-- frozen: kubernetes/deploy.yaml, terraform/kubernetes-cluster.tf, s3-storage/demo/s3-outage-networkpolicy.yaml, tests/test_deploy_workflow.py, tests/test_e2e_harness.py, tests/test_s3_storage_circuit_breaker.py, tests/test_s3_storage_dockerfile.py, tests/test_s3_storage_entrypoint.py, tests/test_s3_storage_typescript.py, tests/test_wait_for_endpoint.py, s3-storage/package.json, s3-storage/package-lock.json, s3-storage/src/index.ts, s3-storage/src/circuit-breaker.ts, s3-storage/src/index.test.ts, s3-storage/src/circuit-breaker.test.ts -->

**Goal:** The operator demo README and root README link complete the feature, and `python -m pytest tests -q` plus the s3-storage suite prove all new and existing tests pass.

**Changes:**
- `s3-storage/demo/README.md`: create the file with this content, preserving all required literal strings:
  ```markdown
  # S3 outage demo: circuit breaker CLOSED, OPEN, HALF_OPEN

  This demo reproduces fig. 11.16 on a real cluster. The `s3-storage` circuit
  breaker starts in `CLOSED`, opens to `OPEN` when S3 is unreachable, and moves
  to `HALF_OPEN` for a trial request after `CB_RESET_TIMEOUT_MS` (15 s), then back
  to `CLOSED` when S3 is reachable again.

  ## Prerequisites

  - The cluster is deployed and `kubectl` points at it.
  - NetworkPolicy is enforced. The Terraform in this repository creates the
    `vpc-cni` addon with `enableNetworkPolicy = "true"`.

  Check the addon configuration:

  ```bash
  aws eks describe-addon \
    --cluster-name flixtube \
    --addon-name vpc-cni \
    --query 'addon.configurationValues'
  ```

  The value must contain `"enableNetworkPolicy":"true"`. If the cluster was not
  created from this repository's Terraform, enable it once with:

  ```bash
  aws eks update-addon \
    --cluster-name flixtube \
    --addon-name vpc-cni \
    --configuration-values '{"enableNetworkPolicy":"true"}' \
    --resolve-conflicts OVERWRITE
  ```

  For a cluster without the addon at all, use:

  ```bash
  aws eks create-addon \
    --cluster-name flixtube \
    --addon-name vpc-cni \
    --configuration-values '{"enableNetworkPolicy":"true"}' \
    --resolve-conflicts OVERWRITE
  ```

  ## Three terminals

  Terminal 1 - watch the breaker logs:

  ```bash
  kubectl logs -f deploy/s3-storage
  ```

  Terminal 2 - watch the breaker state:

  ```bash
  kubectl port-forward svc/video-storage 8080:80
  curl localhost:8080/health/circuit
  ```

  Terminal 3 - request the seeded video through the load balancer:

  ```bash
  ENDPOINT=$(kubectl get svc video-streaming -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
  while true; do curl -r 0-1023 -w "%{http_code} %{time_total}s\n" "http://${ENDPOINT}/video?id=5d9e690ad76fe06a3d7ae416"; sleep 1; done
  ```

  ## Steps

  | Step | Action | Expected result |
  |---|---|---|
  | 1 | Normal request | `206` from the video stream. |
  | 2 | Apply the outage policy: `kubectl apply -f s3-storage/demo/s3-outage-networkpolicy.yaml` | The next requests fail. |
  | 3 | First five failures | Five `500`s, about `1 s` each (`~3 s` on a reused keep-alive connection). |
  | 4 | Breaker opens | Fast `503`s while `/health/circuit` shows `OPEN`. |
  | 5 | Trial request | Every `15 s` one request is tried in `HALF_OPEN`; it still fails while the policy is applied. |
  | 6 | Delete the policy: `kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml` | The next trial succeeds and the breaker returns to `CLOSED`. |
  | 7 | Normal request again | `206` from the video stream. |

  The same sequence is the fig. 11.16 demo: `CLOSED` -> `OPEN` -> `HALF_OPEN` ->
  `CLOSED`.

  ## Expected log lines

  During the failures:

  ```text
  Failed to stream video from S3.
  ```

  When the breaker opens:

  ```text
  Circuit breaker CLOSED -> OPEN.
  ```

  While it is open, each rejected request logs:

  ```text
  Circuit breaker is OPEN: not calling S3 for <key>.
  ```

  ## Troubleshooting

  - Still seeing `206` after applying the policy: NetworkPolicy is not enforced,
    or the client is reusing a keep-alive connection. Check the `vpc-cni` addon
    configuration and retry with a fresh connection.
  - Seeing `503` for up to `15 s` after deleting the policy: this is expected
    while the breaker waits for the next `HALF_OPEN` trial.

  ## Safety

  - Only this pod's egress changes; S3 and IAM are untouched.
  - Always delete the policy at the end: `kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml`.
  - If you lose your terminal, delete the policy by name from
    `s3-outage-networkpolicy.yaml` before leaving the demo.
  ```
- `README.md`: add one short section immediately after the `Layout` code block and before `## Prerequisites`:
  ```markdown
  ## S3 outage demo

  See [s3-storage/demo/README.md](s3-storage/demo/README.md) to simulate an S3 outage and watch the circuit breaker move through CLOSED, OPEN, and HALF_OPEN.
  ```
  Do not change any other root README content.
- `tests/test_s3_storage_demo.py`: extend the existing module by adding:
  ```python
  DEMO_README = ROOT / "s3-storage" / "demo" / "README.md"
  ROOT_README = ROOT / "README.md"
  ```
  Add `test_required_demo_files_exist_and_are_not_empty()`: for `path in (POLICY, DEMO_README)`, assert `path.exists()` and `path.read_text().strip()`.
  Add `test_demo_readme_documents_network_policy_outage()`:
  - read `DEMO_README` with `_read`;
  - assert each of these strings is present: `"s3-outage-networkpolicy.yaml"`, `"kubectl apply -f"`, `"kubectl delete -f"`, `"/health/circuit"`, `"CLOSED"`, `"OPEN"`, `"HALF_OPEN"`, `"fig. 11.16"`, `"vpc-cni"`, `"--configuration-values '{\"enableNetworkPolicy\":\"true\"}'"`, `"kubectl logs -f deploy/s3-storage"`, `"kubectl port-forward svc/video-storage 8080:80"`, `"curl localhost:8080/health/circuit"`, `"curl -r 0-1023 -w \"%{http_code} %{time_total}s\""`, `"5d9e690ad76fe06a3d7ae416"`, `"206"`, `"500"`, `"503"`, `"~1 s"`, `"~3 s"`, and `"15 s"`;
  - assert these step-table rows are present: `"| Step | Action | Expected result |"`, `"| 1 | Normal request | \`206\`"`, `"| 2 | Apply the outage policy"`, `"| 3 | First five failures"`, `"| 4 | Breaker opens"`, `"| 5 | Trial request"`, `"| 6 | Delete the policy"`, and `"| 7 | Normal request again | \`206\`"`.
  Add `test_root_readme_links_to_demo_readme()`: read `ROOT_README` with `_read` and assert `"](s3-storage/demo/README.md)" in text`.

**Definition of done:**
- [ ] `tests/test_s3_storage_demo.py`, test `test_required_demo_files_exist_and_are_not_empty`: proves spec behaviour 18 by checking both `s3-storage/demo/s3-outage-networkpolicy.yaml` and `s3-storage/demo/README.md` exist and are non-empty. No teardown/cleanup is needed.
- [ ] `tests/test_s3_storage_demo.py`, test `test_demo_readme_documents_network_policy_outage`: proves spec behaviours 9–15 by asserting the fig. 11.16 mapping, prerequisites and `vpc-cni` configuration commands, three-terminal commands, seeded id, step table, expected log lines, troubleshooting, safety, YAML filename, apply/delete commands, and `/health/circuit`. No teardown/cleanup is needed.
- [ ] `tests/test_s3_storage_demo.py`, test `test_root_readme_links_to_demo_readme`: proves spec behaviour 16 by asserting the root README has a Markdown link target `s3-storage/demo/README.md`. No teardown/cleanup is needed.
- [ ] Observable check: `npm --prefix s3-storage ci && npm --prefix s3-storage test` exits 0, and `python -m pytest tests -q` exits 0, proving spec behaviours 17 and 19 and that all existing tests still pass.

**Verify:**
```bash
npm --prefix s3-storage ci && npm --prefix s3-storage test
python -m pytest tests -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The automated tests are text-only, so they cannot prove live NetworkPolicy enforcement, real S3 timeouts, or Terraform provider validation. Phase 2 catches YAML shape/indentation and Phase 1 catches the Terraform resource text; the demo README documents operator troubleshooting.
- `npm --prefix s3-storage ci` needs access to the npm registry or a populated cache. Phase 1–3 verify blocks will fail if the runner cannot install dependencies; this is required by the approved verify contract.
- The deploy env test asserts exact env-name order and exact value indentation. Phase 1 freezes `kubernetes/deploy.yaml` after the change and the test failure will point directly at the file.
- Applying the `vpc_cni` addon to an existing cluster can conflict with an unmanaged addon. The Terraform resource uses `OVERWRITE` as approved, but the plan does not run Terraform against a live cluster; the README tells operators how to check and enable the setting manually.
- Adding the root README section can conflict with unrelated README edits. Phase 3 asserts the link target and freezes all other Phase 1/2 files.

## Open questions
- Where exactly to place the root README section is not specified; assumed immediately after the `Layout` code block and before `## Prerequisites`, with heading `## S3 outage demo`.
- Exact prose for `s3-storage/demo/README.md` and the NetworkPolicy top comment is not prescribed; assumed the templates in Phase 2 and Phase 3, with tests asserting the required substrings.
- The pipeline verify configuration is assumed to run the Phase 3 commands. No `.github/workflows/` file is edited, matching the approved out-of-scope list.
- Terraform and NetworkPolicy are text-checked only; no live `terraform validate`, `kubectl apply`, or cluster contact happens in automated tests.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/007-circuit-breaker-piece-3-networkpolicy-ou/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/007-circuit-breaker-piece-3-networkpolicy-ou`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

