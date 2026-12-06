<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/litellm-console.md#rules-for-every-piece,docs/litellm-console.md#facts-the-plan-must-not-guess,docs/litellm-console.md#done,docs/litellm-console.md#piece-4@9f65bd3 -->
## Summary
Expose the LiteLLM admin console through a CIDR-restricted AWS NLB Service `litellm-ui` and matching NetworkPolicy, controlled by `LITELLM_UI_ALLOWED_CIDRS`. `scripts/litellm-up.sh` renders/applies or deletes the UI resources, both workflows pass the repo variable, the destroy job sweeps orphaned UI NLBs, and the README documents the console for operators on approved networks.

## Behaviour
1. Given `LITELLM_UI_ALLOWED_CIDRS` contains one or more comma-separated IPv4 CIDRs, when `scripts/litellm-up.sh` runs, then it applies `kubernetes/litellm-ui.yaml` with Service `litellm-ui` `spec.loadBalancerSourceRanges` equal to those CIDRs.
2. Given `kubernetes/litellm-ui.yaml` is applied, when Service `litellm-ui` in namespace `llm` is inspected, then it is `type: LoadBalancer`, has annotation `service.beta.kubernetes.io/aws-load-balancer-type: nlb`, `externalTrafficPolicy: Local`, selector `app: litellm`, and one TCP port 80 targeting 4000.
3. Given `kubernetes/litellm-ui.yaml` is applied, when NetworkPolicy `litellm-ui` in namespace `llm` is inspected, then it allows TCP 4000 ingress from one `ipBlock` per allowed CIDR.
4. Given `LITELLM_UI_ALLOWED_CIDRS` is unset or empty, when `scripts/litellm-up.sh` runs, then it deletes Service and NetworkPolicy `litellm-ui` with `kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found`.
5. Given `LITELLM_UI_ALLOWED_CIDRS` contains a malformed IPv4 CIDR or `0.0.0.0/0`, when `scripts/litellm-up.sh` runs, then it exits 2.
6. Given `LITELLM_UI_ALLOWED_CIDRS` contains valid CIDRs, when `scripts/litellm-up.sh` has applied the UI Service, then it polls for the `litellm-ui` load-balancer hostname for up to 300 seconds.
7. Given the `litellm-ui` load-balancer hostname appears within 300 seconds, when the wait completes, then `scripts/litellm-up.sh` prints exactly `LiteLLM console: http://<host>/ui` and, when `GITHUB_STEP_SUMMARY` is set, appends the same line to that file.
8. Given `.github/workflows/deploy.yaml` is inspected, when the env of the step that invokes `scripts/litellm-up.sh` is read, then it includes `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`.
9. Given `.github/workflows/gco-dev.yaml` is inspected, when the env of the step that invokes `scripts/litellm-up.sh` is read, then it includes `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}`.
10. Given the `.github/workflows/deploy.yaml` destroy job is inspected, when step names are read, then `Sweep orphaned LiteLLM UI load balancer` appears immediately after `Sweep orphaned Kubernetes Classic ELBs`.
11. Given the `Sweep orphaned LiteLLM UI load balancer` step is inspected, when its run block is read, then it invokes `scripts/sweep-litellm-ui-lb.sh`.
12. Given fake AWS returns NLBs tagged `kubernetes.io/service-name=llm/litellm-ui`, when `scripts/sweep-litellm-ui-lb.sh` runs, then it deletes each matching NLB.
13. Given fake AWS returns no NLB tagged `kubernetes.io/service-name=llm/litellm-ui`, when `scripts/sweep-litellm-ui-lb.sh` runs, then it exits 0 without issuing a delete.
14. Given `README.md` is read, when the `## LiteLLM console` section is inspected, then it documents `LITELLM_UI_ALLOWED_CIDRS`, the URL `http://<host>/ui`, and logging in as `admin` with the master key.
15. Given the `## LiteLLM console` section is read, when its description of the UI is inspected, then it states the UI shows models, usage, and keys.
16. Given the `## LiteLLM console` section is read, when its security warning is inspected, then it states the console is plain HTTP so the CIDRs must stay tight.
17. Given the `## LiteLLM console` section is read, when its fallback is inspected, then it contains `kubectl port-forward -n llm svc/litellm 4000:4000` and `http://localhost:4000/ui`.
18. Given the test suite runs with no network, cluster, or secrets, when `pytest` executes, then `tests/test_litellm_ui.py` verifies the UI manifest, script behavior, workflow wiring, destroy sweep step, and README, and the pre-existing tests still pass.
19. Given the new `scripts/sweep-litellm-ui-lb.sh` and the changed `scripts/litellm-up.sh`, when `bash -n` runs on them, then it exits 0.

## Interfaces
- `kubernetes/litellm-ui.yaml` (new): `v1/Service` named `litellm-ui` in namespace `llm` with `spec.type: LoadBalancer`, annotation `service.beta.kubernetes.io/aws-load-balancer-type: nlb`, `spec.externalTrafficPolicy: Local`, `spec.selector: {app: litellm}`, `spec.ports: [{protocol: TCP, port: 80, targetPort: 4000}]`, and `spec.loadBalancerSourceRanges` populated from `LITELLM_UI_ALLOWED_CIDRS`; `networking.k8s.io/v1/NetworkPolicy` named `litellm-ui` in namespace `llm` allowing TCP 4000 ingress from one `ipBlock` per allowed CIDR.
- `scripts/litellm-up.sh`: add optional environment variable `LITELLM_UI_ALLOWED_CIDRS` (string, comma-separated IPv4 CIDRs, default empty); existing required `LITELLM_MASTER_KEY`, `LITELLM_OLLAMA_API_KEY`, and `EKS_CLUSTER_NAME` are unchanged; no positional parameters; exit 2 on a malformed CIDR or `0.0.0.0/0`; on unset/empty, run `kubectl delete service,networkpolicy litellm-ui -n llm --ignore-not-found`; on non-empty, apply `kubernetes/litellm-ui.yaml`, wait up to 300 seconds for the hostname, print `LiteLLM console: http://<host>/ui`, and append that line to `GITHUB_STEP_SUMMARY` when set.
- `scripts/sweep-litellm-ui-lb.sh` (new): executable Bash script with no positional parameters; uses the destroy job’s AWS credentials and workflow-level `AWS_REGION`; deletes NLBs tagged `kubernetes.io/service-name=llm/litellm-ui`; exits 0 when none match or all deletes succeed, and nonzero when an AWS call fails.
- `.github/workflows/deploy.yaml`: add `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` to the env of `Deploy LiteLLM gateway`; in the destroy job add step `Sweep orphaned LiteLLM UI load balancer` immediately after `Sweep orphaned Kubernetes Classic ELBs`, running `scripts/sweep-litellm-ui-lb.sh`.
- `.github/workflows/gco-dev.yaml`: add `LITELLM_UI_ALLOWED_CIDRS: ${{ vars.LITELLM_UI_ALLOWED_CIDRS }}` to the env of `Start or update gco dev instance with LiteLLM`.
- `README.md`: add section `## LiteLLM console` documenting the variable, URL, admin login with the master key, what the UI shows, the plain-HTTP CIDR warning, and the `kubectl port-forward -n llm svc/litellm 4000:4000` fallback.
- `tests/test_litellm_ui.py` (new): pytest module; uses the existing fake-`kubectl`/fake-`aws` test style and helpers such as `document`, `job_block`, `step_names`, and `step_block`; no new production Python callable is added.

## Out of scope
- TLS, a domain name, SSO, or any public/unrestricted exposure of the UI.
- Creating LiteLLM virtual keys by code.
- RDS, Karpenter, changes in `ly2xxx/gco`, or a second LiteLLM replica.
- Changes to the existing LiteLLM gateway Service or database beyond what the admin UI needs.

## Open questions
- The approved design does not name the template placeholder tokens used to render `loadBalancerSourceRanges` and the per-CIDR `ipBlock` list in `kubernetes/litellm-ui.yaml`; assumption: they are internal to the script/manifest and add no new required caller variable.
- The NetworkPolicy pod selector is not stated; assumption: it selects `app: litellm`, matching the LiteLLM Service and Deployment labels.
- The exit status when no load-balancer hostname appears within 300 seconds is not stated; assumption: non-zero (1) and no console line.
- The sweep script’s required AWS environment is not stated; assumption: it uses the workflow-level `AWS_REGION` and exits 2 when it is unset.
- The existing `tests/test_litellm_gateway.py::test_script_applies_namespace_secret_manifest_rollout_then_healthcheck` pins exactly 12 kubectl calls; the empty-input path adds a UI delete call. Assumption: that existing assertion is updated to the new call sequence or otherwise excludes the UI call so the suite still passes.
