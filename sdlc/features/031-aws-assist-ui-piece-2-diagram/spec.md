<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-ui.md#rules-for-every-piece,docs/aws-assist-ui.md#facts-the-plan-must-not-guess,docs/aws-assist-ui.md#done,docs/aws-assist-ui.md#piece-2@cce3266 -->
## Summary
The `aws-assist-ui` module gains a read-only diagram page for AWS operators. `app.py` serves the page and a cached `/api/graph` endpoint, `index.html` renders the collected graph as an interactive SVG, and `aws-assist-ui/README.md` documents local run, settings, routes and IAM actions. Tests cover the server, page logic and the existing suite.

## Behaviour
1. Given no `PORT` in the environment, when settings are loaded, then `Settings.port` is `8080`.
2. Given `PORT` is set, when settings are loaded, then `Settings.port` equals that value.
3. Given no `ASSIST_UI_TOKEN` in the environment, when settings are loaded, then `Settings.token` is an empty string.
4. Given `ASSIST_UI_TOKEN` is set, when settings are loaded, then `Settings.token` equals that value.
5. Given no `REGIONS` in the environment, when settings are loaded, then `Settings.regions` is `["eu-west-1"]`.
6. Given `REGIONS` is a valid comma-separated list, when settings are loaded, then `Settings.regions` is that list in order.
7. Given `REGIONS` does not match the pod inspector region check, when settings are loaded, then settings loading is rejected and the app does not start.
8. Given `settings.token` is empty, when `GET /` is made without authentication, then it returns 200 with the page HTML.
9. Given `settings.token` is empty and `collect` is provided, when `GET /api/graph` is made without authentication, then it returns 200 JSON.
10. Given `settings.token` is set, when `GET /healthz` is made without authentication, then it returns 200.
11. Given `settings.token` is set, when `GET /` is made without authentication, then it returns 401 with `WWW-Authenticate`.
12. Given `settings.token` is set, when `GET /api/graph` is made without authentication, then it returns 401 with `WWW-Authenticate`.
13. Given `settings.token` is set, when `GET /` is made with any username and the token as password, then it returns 200 with the page HTML.
14. Given `settings.token` is set, when `GET /api/graph` is made with any username and the token as password, then it returns 200 JSON.
15. Given a non-GET request, when any route is requested, then it returns 405.
16. Given an unknown path, when requested, then it returns 404 JSON.
17. Given any response, when inspected, then it includes `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`, including error responses.
18. Given a request is handled, when the access log line is emitted, then it shows the method, path without query, and status.
19. Given `settings.token` is set, when any response or access log is produced, then the token text never appears in the response body or access log.
20. Given `collect` is `None`, when an authorized `GET /api/graph` is made, then it returns 503.
21. Given `collect` returns a collection object, when the first authorized `GET /api/graph` is made, then it returns that object unchanged as JSON.
22. Given a successful `/api/graph` response is less than 60 seconds old, when another `GET /api/graph` is made without `refresh=1`, then `collect` is not called and the cached object is returned.
23. Given a cached response exists, when `GET /api/graph?refresh=1` is made, then `collect` is called and the cache is replaced with the new object.
24. Given a collection is already running, when another `/api/graph` request arrives, then `collect` is not called concurrently.
25. Given the page is loaded with a collection response, when it renders, then it shows the generated time and a region select containing the regions.
26. Given the selected region’s graph has `errors`, when the page renders that graph, then every `{"step", "error"}` entry is shown for that region and the region’s nodes and edges are still drawn.
27. Given a graph with no nodes and no edges, when the page renders it, then it shows an empty diagram without an error.
28. Given a graph with a node that has no edges, when the page renders it, then that node is drawn unconnected.
29. Given a node with a non-empty `flags` list, when the page renders it, then its outline uses the warning colour.
30. Given a graph, when `layout(graph)` is called, then each node is placed in its kind’s column in the approved order `internet`, `eip`, `load_balancer + nat_gateway`, `k8s_service`, `instance`, `volume`, `eks_cluster`.
31. Given nodes in one column, when `layout(graph)` is called, then the nodes are sorted by label and do not overlap.
32. Given an edge, when `layout(graph)` is called, then its path is a curve whose endpoints match the source and target node positions and its label is carried with the path.
33. Given a node id, when `neighbours(graph, id)` is called, then it returns the ids of nodes connected by an edge to that node.
34. Given a rendered node, when it is clicked, then its incident edges are highlighted and the side panel shows that node’s detail.
35. Given a rendered diagram, then a legend is present.
36. Given a phone-width viewport, then the SVG scrolls horizontally within the page.
37. Given `index.html`, when inspected, then it has no CDN reference and no `innerHTML`, and all dynamic values are written with `textContent`, including SVG text.
38. Given the Refresh control, when clicked, then the page requests `/api/graph?refresh=1` and updates the diagram.
39. Given `aws-assist-ui/README.md`, when read, then it documents what the page is, local run with `AWS_ACCESS_KEY_ID=… AWS_SECRET_ACCESS_KEY=… python3 aws-assist-ui/app.py` and `http://127.0.0.1:8080/`, settings `PORT`, `ASSIST_UI_TOKEN` and `REGIONS`, routes `/healthz`, `/` and `/api/graph`, the IAM actions named in the approved design, and that `aws-assist-mcp` comes next.
40. Given the offline test suite, when run without network access, secrets or manual steps, then `tests/test_aws_assist_ui_app.py` covers routes, login, cache, 503, region parsing, Node `layout` columns/no overlap/edge endpoints, Node `neighbours`, page text no CDN/no `innerHTML`, and the existing tests still pass.

## Interfaces

### `aws-assist-ui/app.py`
```
class Settings
    port: int
    token: str
    regions: list[str]

def load_settings(env) -> Settings

def make_handler(settings: Settings, page: str, collect=None)

def main() -> None
```

- `collect` is either `None` or a zero-argument callable returning the `collect` result from `aws-assist-ui/graph.py`: `{"generated", "regions", "graphs"}`.
- Routes:
  - `GET /healthz`: open, 200.
  - `GET /`: Basic auth when `settings.token` is non-empty; serves `page` as `text/html`.
  - `GET /api/graph`: Basic auth when `settings.token` is non-empty; optional `refresh=1`; returns JSON; 60-second cache; one collection at a time; 503 when `collect is None`.
  - Non-GET: 405.
  - Unknown path: 404 JSON.
- Every response carries `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`; 401 responses carry `WWW-Authenticate`.
- Access log format is method, path without query, status.

### `aws-assist-ui/index.html`
```
function layout(graph)
function neighbours(graph, id)
```

- Both functions take one Piece 1 graph object: `{"region", "nodes", "edges", "errors"}`.
- `layout(graph)` returns the page’s computed node positions and edge paths.
- `neighbours(graph, id)` returns the ids of nodes connected to `id`.
- Dynamic page values are written only with `textContent` and SVG `textContent`.
- No CDN assets and no `innerHTML`.

### `aws-assist-ui/graph.py`
No changes. The page consumes the existing interfaces unchanged:
```
def build_graph(client, region: str) -> dict
def collect(client, regions: list) -> dict
```

## Out of scope
- New AWS resource kinds or AWS calls.
- Cost Explorer, the Kubernetes API, or an LLM.
- CDN assets.
- New authentication.
- New GitHub secrets or variables.
- Changes to Piece 1’s graph shape, node kinds or edge rules.
- Moving `pod-inspector/aws.py` to a shared place in this piece.
- `aws-assist-mcp` itself.
- New deployment workflow, Terraform IAM, or Kubernetes manifest changes in this piece; it reuses the existing pod inspector deployment pattern.

## Open questions
- The approved design says `/api/graph` allows one run at a time but does not state the response for an overlapping `refresh=1`. Assumption: the later request waits for the in-flight run and returns that result; `collect` never runs concurrently.
- The approved design writes `load_balancer + nat_gateway` in the column order. Assumption: this means two adjacent columns, `load_balancer` then `nat_gateway`, because the same sentence says one column per kind.
- The exact JS field names returned by `layout` and `neighbours`, and the exact `/healthz` response body, are not specified. Assumption: both JS return shapes are internal to `index.html`, and `/healthz` only needs an open 200. `load_settings(env) -> Settings` is assumed from the pod inspector pattern.
