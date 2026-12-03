# S3 outage demo: circuit breaker CLOSED, OPEN, HALF_OPEN

This demo reproduces fig. 11.16 (*Microservices*, ch. 11) on a real cluster.
The `s3-storage` circuit breaker starts in `CLOSED`, opens to `OPEN` when S3 is
unreachable, and moves to `HALF_OPEN` for a trial request after
`CB_RESET_TIMEOUT_MS` (15 s), then back to `CLOSED` when S3 is reachable again.

| fig. 11.16 | Breaker state | What `s3-storage` does |
| :-- | :-- | :-- |
| 1. 断路器状态为开 (normal) | `CLOSED` | Calls S3; counts consecutive failures |
| 2. 外部服务停止响应 | `CLOSED` | Each S3 call times out (`500`) |
| 3. 断路器切换到关 | `OPEN` | Answers `503` at once without calling S3 |
| 4. 断路器最后切换回开 | `HALF_OPEN` → `CLOSED` | Lets one trial through; closes when S3 answers |

The outage is real: `s3-outage-networkpolicy.yaml` limits the pod's egress to
DNS only, so its connections to S3 time out. Nothing in S3 or IAM changes.

## Prerequisites

- The cluster is deployed (pipeline `setup` + `deploy`) and `kubectl` points at
  it, with the seeded database.
- NetworkPolicy is enforced. The Terraform in this repository creates the
  `vpc-cni` addon with `enableNetworkPolicy = "true"`; it takes effect once an
  approved `setup` job has applied it.

Check the addon configuration:

```bash
aws eks describe-addon \
  --region "${AWS_REGION:-eu-west-1}" \
  --cluster-name flixtube \
  --addon-name vpc-cni \
  --query 'addon.configurationValues'
```

The value must contain `"enableNetworkPolicy":"true"`. If the cluster was not
created from this repository's Terraform, enable it once with:

```bash
aws eks update-addon \
  --region "${AWS_REGION:-eu-west-1}" \
  --cluster-name flixtube \
  --addon-name vpc-cni \
  --configuration-values '{"enableNetworkPolicy":"true"}' \
  --resolve-conflicts OVERWRITE
```

For a cluster without the addon at all, use:

```bash
aws eks create-addon \
  --region "${AWS_REGION:-eu-west-1}" \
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

Terminal 2 - watch the breaker state (the port-forward runs in the background):

```bash
kubectl port-forward svc/video-storage 8080:80 &
while true; do curl localhost:8080/health/circuit; echo; sleep 1; done
```

Terminal 3 - request the first 1 KB of the seeded video through the load
balancer, once a second, printing the status code and the time taken:

```bash
ENDPOINT=$(kubectl get svc video-streaming -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
while true; do curl -r 0-1023 -w "%{http_code} %{time_total}s" -s -o /dev/null "http://${ENDPOINT}/video?id=5d9e690ad76fe06a3d7ae416"; echo; sleep 1; done
```

## Steps

| Step | Action | Expected result |
|---|---|---|
| 1 | Normal request | `206` from the video stream. |
| 2 | Apply the outage policy: `kubectl apply -f s3-storage/demo/s3-outage-networkpolicy.yaml` | The next requests fail. |
| 3 | First five failures | Five `500`s, `~1 s` each (the connection timeout; `~3 s` on a reused keep-alive connection to S3). |
| 4 | Breaker opens | Fast `503`s (a few ms) while `/health/circuit` shows `OPEN`. |
| 5 | Trial request | Every `15 s` one request is tried in `HALF_OPEN`; it still fails (`500`, `~1 s`) while the policy is applied, and the breaker opens again. |
| 6 | Delete the policy: `kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml` | The next trial succeeds and the breaker returns to `CLOSED`. |
| 7 | Normal request again | `206` from the video stream. |

The same sequence is the fig. 11.16 demo: `CLOSED` -> `OPEN` -> `HALF_OPEN` ->
`CLOSED`. Compare the times in terminal 3: `~1 s` per failed request while the
breaker is `CLOSED`, a few milliseconds while it is `OPEN`. That difference is
the latency the breaker saves.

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

On each trial (every 15 s while a request arrives), then either reopening
while the policy is still applied, or recovering once it is deleted:

```text
Circuit breaker OPEN -> HALF_OPEN.
Circuit breaker HALF_OPEN -> OPEN.
Circuit breaker HALF_OPEN -> CLOSED.
```

## Troubleshooting

- Still seeing `206` after applying the policy: NetworkPolicy is not enforced
  (check the `vpc-cni` addon configuration above), or `s3-storage` is still
  using a keep-alive connection to S3 opened before the policy. The next
  requests on a new connection fail.
- Seeing `503` for up to `15 s` after deleting the policy: this is expected
  while the breaker waits for the next `HALF_OPEN` trial.
- `/health/circuit` shows `OPEN` after the reset timeout has passed: the state
  only changes on the next request; the trial happens when one arrives.

## Safety

- Only this pod's egress changes; S3 and IAM are untouched. (The video bucket
  is also the Terraform state bucket, which is one reason the demo blocks the
  network instead of changing bucket permissions.)
- Always delete the policy at the end: `kubectl delete -f s3-storage/demo/s3-outage-networkpolicy.yaml`.
- If you lose your terminal, delete the policy by name
  (`kubectl delete networkpolicy s3-storage-outage`) before leaving the demo.
