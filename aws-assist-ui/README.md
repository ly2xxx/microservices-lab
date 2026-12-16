# AWS assist UI

A small, self-contained web page, **read-only** toward AWS, that draws the cluster's AWS infrastructure as a diagram of real
connections: the internet, public IPs, load balancers and the Kubernetes Services they serve, NAT gateways, nodes,
their volumes and the EKS cluster. Open it side by side with the pod inspector to see what each pod runs behind.

Every line in the diagram is a link AWS records, never a guess from names: a public IP's network interface (whose
description names the load balancer or NAT gateway that owns it), a target group's registered targets and their
health, a Classic ELB's instances, a volume's attachment, and the `kubernetes.io/service-name` and `eks:cluster-name`
tags. Something nothing links to is still drawn, unconnected. Flags mark what bills without doing anything: an idle
public IP, an unattached volume, a load balancer with no targets, an unhealthy target, a stopped instance. It makes
no AWS writes.

It ships as an image built from `aws-assist-ui/Dockerfile` (the repository root is the build context): the web
server is Python's `http.server` (`app.py`), `graph.py` collects and builds the graph, `index.html` is the page (inline
HTML, CSS, JavaScript and SVG, no CDN), and the AWS client (SigV4, credentials) is the pod inspector's
`pod-inspector/aws.py`, copied in. Its only dependencies are `aws-assist-ui/requirements.txt`: `pydantic==2.14.4`
(`models.py`) and `psycopg[binary]==3.3.9` (`store.py`). The image runs as `USER 65534` on a read-only root
filesystem.

## Learners and their history

The tutor (docs/aws-assist-tutor.md) keeps learners and their conversations in Postgres: the database and role
`aws_assist` in the LiteLLM Postgres (`aws-assist-ui/deploy/db.sh`). `schema.sql`, copied into the image, is applied
at start; row-level security keeps every learner to their own rows. Every account, learner or admin, has a role and a token,
shown once and stored only as SHA-256, and logs in with its name and that token; an admin creates the other
accounts. Without `DATABASE_URL` the learner and history routes answer `503 {"error": "history store unavailable"}`;
`/` and `/api/graph` still work.

## Run it locally

With read-only AWS keys in the environment (`AWS_SESSION_TOKEN` too, for temporary keys):

```bash
pip install -r aws-assist-ui/requirements.txt
AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 aws-assist-ui/app.py   # add DATABASE_URL=postgresql://… for learners
# open http://127.0.0.1:8080/
```

## Backup and restore history

A destroy deletes the LiteLLM Postgres with its volume, so the tutor's history would go with it. Right after the
destroy job sets up kubectl, and before anything is deleted, its step `Back up AWS assist history` runs
`aws-assist-ui/deploy/backup.sh`: a `pg_dump` of `aws_assist` to
`s3://$S3_BUCKET/aws-assist-backups/aws_assist-<UTC time>.dump` and `latest.dump` (region `S3_AWS_REGION`), keeping
the newest 10. A failed backup (or a failed check for Postgres) warns and the destroy goes on. On the next deploy, `aws-assist-ui/deploy/up.sh` runs
`aws-assist-ui/deploy/restore.sh` right after creating the database and before the Deployment, when `S3_BUCKET` is
set: it restores `latest.dump` only into an empty database, in one transaction, so a running cluster's history is never
overwritten and a failed restore is tried again on the next deploy.
Both use the deploy workflow's AWS credentials; nothing in the cluster needs S3 access.

## Settings

| Name | Default | What it does |
| :-- | :-- | :-- |
| `PORT` | `8080` | Port the page is served on. |
| `ASSIST_UI_TOKEN` | empty (no login) | When set, `/` and `/api/graph` need HTTP Basic auth with this as the password (any user name). |
| `REGIONS` | `eu-west-1` | Regions to draw, comma-separated; checked like the pod inspector's `AUDIT_REGIONS`. |
| `DATABASE_URL` | empty (no history) | The history database; in the cluster from Secret `aws-assist-ui` key `database_url`, which `aws-assist-ui/deploy/up.sh` fills when the LiteLLM Postgres exists. |
| `AWS_ENDPOINT_URL` | none | Sends every AWS call to this address instead (tests and local fakes). |

## Routes

Any other method or path combination gets `405` (an unknown `GET` path, `404`). Errors are JSON `{"error": "..."}`.

| Route | Answer |
| :-- | :-- |
| `GET /healthz` | `{"status": "ok"}`, never needs a login |
| `GET /` | the page |
| `GET /api/graph` | `{"generated", "regions", "graphs": [{"region", "nodes", "edges", "errors"}]}`; cached 60 seconds, `refresh=1` collects again; `503` when no collector is configured |
| `POST /api/login` | body `{"name", "password"}` (the same as a Basic login): `200 {"name", "admin"}` + cookie `aws_assist_session` (HttpOnly, SameSite=Strict, 12 hours); `401` invalid credentials, `400` bad body, `503` no history store |
| `POST /api/logout` | ends the session in the cookie (if any) and clears the cookie: `200 {"ok": true}` |
| `GET /api/me` | `{"name": <learner or null>, "admin": bool}`; no login: `{"name": null, "admin": false}`; a login that matches nobody: `401` |
| `GET /api/admin/learners` | admin: `[{"name", "disabled", "role"}]`; a learner: `403`; no login: `401` |
| `POST /api/admin/learners` | admin, body `{"name", "role"?}` (`^[a-z][a-z0-9-]{1,31}$`; role `learner`, the default, or `admin`): `201 {"name", "token"}`; `409` duplicate, `400` bad name, role or JSON, `413` over 64 KiB |
| `POST /api/admin/learners/<name>/disable` | admin: `200 {"name", "disabled": true}`; `404` unknown learner; `409` your own account; the learner's login and sessions then end |
| `POST /api/admin/learners/<name>/token` | admin: `200 {"name", "token", "disabled": false}`: a new token, shown once; the old one stops working and a disabled learner is enabled again; `404` unknown learner, `409` your own account, `403` a learner, `401` no login, `503` no history store |


## Login and logout

Open `/` in a browser and sign in with your account's name and token (a learner or an admin). The machine
credential (`ASSIST_UI_TOKEN`) never logs in to the page. The form posts to `POST /api/login` and the
server sets the `aws_assist_session` cookie (12 hours). The page then reloads.

Click **Log out** to send `POST /api/logout`, end the browser session and return to the login form. A browser that
still remembers Basic credentials from before keeps sending them until it is closed.

Basic auth still works for scripts: send `Authorization: Basic ...` with an account's name and token, or
`admin:<ASSIST_UI_TOKEN>` for the machine credential (the `aws-assist-mcp` server and aws-assist-tools do). The
page's login form is only a convenience for people.

### The first admin

The machine credential is Basic-only: it is how tools, and you, create the first admin account. The deploy sets
`ASSIST_UI_TOKEN` from `AWS_ASSIST_UI_TOKEN` (the LiteLLM master key). With a port-forward
(`kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80`), create it with curl:

```bash
curl -u admin:"$AWS_ASSIST_UI_TOKEN" -H 'content-type: application/json' \
  -d '{"name": "victor", "role": "admin"}' http://127.0.0.1:8080/api/admin/learners
```

or call the MCP tool `create_learner("victor", "admin")`. The answer holds the new account's token, shown only once;
log in to the page with `victor` and that token. Leave `"role"` out (or send `"learner"`) to create a learner.

### HTTPS (ACM certificate)

The page is public only over HTTPS. Request an ACM certificate for a name you own, in the cluster's region, and set the
repository variable `AWS_ASSIST_UI_CERT_ARN` to its ARN. The next deploy (`DEPLOY_PROFILE` `dev`, with a token) gives
the UI an internet-facing NLB that terminates TLS on port 443 with that certificate, prints
`AWS assist UI: https://<host>/`, and marks the session cookie `Secure` (`ASSIST_UI_SECURE_COOKIE=1`). Add a DNS CNAME
from the certificate's name to that host. Without a certificate there is no public load balancer: use
`kubectl port-forward -n aws-assist svc/aws-assist-ui 8080:80` and open `http://127.0.0.1:8080/`, which stays on your
machine.

## AWS calls (the IAM actions it needs)

All read-only and free: EC2 `DescribeAddresses`, `DescribeNetworkInterfaces`, `DescribeInstances`,
`DescribeVolumes`, `DescribeNatGateways`; ELB v2 `DescribeLoadBalancers`, `DescribeTags`, `DescribeTargetGroups`,
`DescribeTargetHealth`; Classic ELB `DescribeLoadBalancers`, `DescribeTags`; EKS `ListClusters`. No Cost Explorer,
no Kubernetes API, no model. A failing call shows its error above the diagram and the rest is still drawn.

## Troubleshooting

Every request gets a JSON answer. A `503` with `{"error": "history store error: <Class>"}` means the history store
(Postgres) failed; a `500` with `{"error": "internal error: <Class>"}` means anything else failed. The page shows
that text; the reply names only the exception's class, and the full traceback is in the pod log:

```bash
kubectl logs -n aws-assist deploy/aws-assist-ui
```

A database that can't be reached fails a request after 10 seconds. `aws-assist-ui/deploy/db.sh` sets a new password
on every deploy; the Deployment carries a hash of the Secret's values (`aws-assist-ui/secret-sha256`), so a redeploy
restarts the pod when the Secret changes.

## Next

Admins can use this module's API (graph, search, learners, progress) from an MCP client through `aws-assist-mcp`
(aws-assist-mcp/README.md). Later: AWS documentation in the tutor's corpus, and more admin tools.
