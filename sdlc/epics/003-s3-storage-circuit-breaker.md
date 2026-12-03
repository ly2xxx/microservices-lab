# Circuit breaker for s3-storage: status

Design: [`docs/s3-storage-circuit-breaker.md`](../../docs/s3-storage-circuit-breaker.md) · Base branch: `main` · State: complete

| Piece | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- |
| 1: Circuit breaker module | 005-circuit-breaker-piece-1-circuit-breaker | #27 | #29 | merged |
| 2: Use the breaker in the /video route | 006-circuit-breaker-piece-2-use-the | #31 | #34 | merged |
| 3: Cluster configuration and NetworkPolicy outage demo | 007-circuit-breaker-piece-3-networkpolicy-ou | #37 | #42 | merged |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged`.

## Next

Epic complete. On `main` after #42: s3-storage 28/28, video-streaming 2/2,
`python -m pytest tests -q` 43 passed (clean checkout). Outstanding: the live
checks in the closing checklist below.

## Closing checklist (what the pipeline's checks couldn't do)

1. Run the `deploy.yaml` workflow and approve `setup`, so Terraform applies the
   `vpc_cni` addon. `terraform validate`/`plan` was never run in this epic (no CLI
   here). The plan shows the addon taking over the unmanaged VPC CNI with `OVERWRITE`.
2. Confirm `aws eks describe-addon --cluster-name flixtube --addon-name vpc-cni
   --query addon.configurationValues` contains `"enableNetworkPolicy":"true"`.
3. Let `deploy` roll out the new `s3-storage` image; check its log for
   `Microservice online` and the e2e checks passing.
4. Run the demo in `s3-storage/demo/README.md` end to end. It is the only runtime
   check of the real S3 timeouts, the non-default env values and the
   `Circuit breaker <from> -> <to>.` log line. Delete the policy at the end.
5. Optional follow-ups: test invalid env values `0`, `-1`, `1.5`, `""`; make an
   `onStateChange` that throws harmless; assert the demo README's
   troubleshooting/safety sections in `tests/test_s3_storage_demo.py`.

## Deviations and follow-ups

- Piece 1, phase 1: "if the state was CLOSED" is implemented as "the state is still CLOSED
  when the call settles" (half-open trial in its own `runTrial`), so a call that
  started before the breaker opened can't change an open breaker's count.
- Piece 1, Ollama review concerns (advisory, not fixed): an `onStateChange` callback
  that throws could corrupt state or replace the original error; `exec` reads
  `now()` twice in the OPEN branch. Low risk because the only planned callback is a
  log line. The design now says `onStateChange` only logs.
- Piece 2, phase 1: the 4xx test's `NoSuchKey` error carries `$metadata.httpStatusCode: 404`
  (as real S3 errors do); a bare error with no HTTP status counts as a failure under
  piece 1's `isCircuitFailure`. Phase 1's stream-error test writes one chunk before
  failing so the response headers are sent.
- Piece 2, phase 2: the new child-process test reuses the existing `spawnSync`/`join`
  imports instead of importing them again, which wouldn't compile.
- Piece 2, Ollama review concerns (advisory): non-default `CB_*`/`S3_*` values and the
  state-change log are checked only by reading the source, not at runtime; invalid
  values are tested only as `"abc"` (not `0`, `-1`, `1.5`, `""`). Follow-up: the
  live demo in piece 3 is the runtime check.
- Piece 3, phase 1: a comment above the `vpc_cni` resource; `terraform validate` not run
  (no Terraform CLI here).
- Piece 3, phase 3: the demo README departs from the plan's template where the
  template was wrong or unusable (the `curl -w` format contradicted the test; video
  bytes printed to the terminal; a foreground port-forward). Every string the test
  requires is kept. Extra content: the fig. 11.16 table, more log lines, `--region`.
- Piece 3, bug outside the plan: `python -m pytest tests` failed on a fresh runner
  (e2e harness, exit 127, `e2e/node_modules` missing). Fixed on `main` in #41 with
  the user's OK and merged into the feature branch.
- Piece 3, Ollama review concerns (advisory): the README test doesn't assert the
  troubleshooting/safety text; the extra README content is outside the template.
