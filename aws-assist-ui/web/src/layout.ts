const COLUMN_ORDER = ["internet", "eip", "load_balancer", "nat_gateway", "k8s_service", "instance", "volume", "eks_cluster"];

const COLUMN_TITLES: Record<string, string> = { internet: "Internet", eip: "Public IPs", load_balancer: "Load balancers", nat_gateway: "NAT gateways",
  k8s_service: "Kubernetes Services", instance: "Nodes", volume: "Volumes", eks_cluster: "EKS" };

const NODE_WIDTH = 180;

const NODE_HEIGHT = 44;

const COLUMN_GAP = 64;

const ROW_GAP = 24;

const MARGIN = 24;

const HEADER = 24;  // room for the column titles

const SVG_NS = "http://www.w3.org/2000/svg";

// What layout() returns: boxes and curves in SVG coordinates.
interface PlacedNode {
  id: string;
  kind: string;
  label: string;
  x: number;
  y: number;
  flags: string[];
  detail: Record<string, any>;
}

interface PlacedEdge {
  from: string;
  to: string;
  label: string;
  d: string;
  labelX: number;
  labelY: number;
}

interface ColumnTitle {
  kind: string;
  x: number;
}

interface Layout {
  width: number;
  height: number;
  nodeWidth: number;
  nodeHeight: number;
  nodes: PlacedNode[];
  edges: PlacedEdge[];
  titles: ColumnTitle[];
}

// Positions for every node (one column per kind that has nodes, in COLUMN_ORDER, sorted by label) and a curve per edge.
function layout(graph: Graph): Layout {
  const columns = COLUMN_ORDER.map((kind) => (graph.nodes || []).filter((n) => n.kind === kind)
    .sort((a, b) => String(a.label).localeCompare(String(b.label)) || String(a.id).localeCompare(String(b.id))))
    .filter((column) => column.length);
  const nodes: PlacedNode[] = [];
  const titles: ColumnTitle[] = [];
  columns.forEach((column, columnIndex) => {
    const x = MARGIN + NODE_WIDTH / 2 + columnIndex * (NODE_WIDTH + COLUMN_GAP);
    titles.push({ kind: column[0].kind, x });
    column.forEach((node, rowIndex) => {
      nodes.push({ id: node.id, kind: node.kind, label: node.label, x,
        y: MARGIN + HEADER + NODE_HEIGHT / 2 + rowIndex * (NODE_HEIGHT + ROW_GAP),
        flags: node.flags || [], detail: node.detail || {} });
    });
  });
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const edges: PlacedEdge[] = [];
  for (const edge of graph.edges || []) {
    const a = byId.get(edge.from);
    const b = byId.get(edge.to);
    if (!a || !b) continue;
    const bend = Math.max(40, Math.abs(b.x - a.x) / 2);
    edges.push({ from: edge.from, to: edge.to, label: edge.label || "",
      d: `M ${a.x} ${a.y} C ${a.x + bend} ${a.y}, ${b.x - bend} ${b.y}, ${b.x} ${b.y}`,
      labelX: (a.x + b.x) / 2, labelY: (a.y + b.y) / 2 - 4 });
  }
  const rows = Math.max(0, ...columns.map((c) => c.length));
  return { width: columns.length ? 2 * MARGIN + columns.length * NODE_WIDTH + (columns.length - 1) * COLUMN_GAP : 0,
           height: rows ? 2 * MARGIN + HEADER + rows * NODE_HEIGHT + (rows - 1) * ROW_GAP : 0,
           nodeWidth: NODE_WIDTH, nodeHeight: NODE_HEIGHT, nodes, edges, titles };
}

// Ids connected to a node, in either direction.
function neighbours(graph: Graph, id: string): string[] {
  const ids = new Set<string>();
  for (const edge of graph.edges || []) {
    if (edge.from === id) ids.add(edge.to);
    if (edge.to === id) ids.add(edge.from);
  }
  return Array.from(ids);
}

function graphForRegion(data: GraphData, region: string | null): Graph | null {
  if (Array.isArray(data.graphs)) {
    return data.graphs.find((g) => g.region === region) || data.graphs[(data.regions || []).indexOf(region as string)] || null;
  }
  return (data.graphs && (data.graphs as Record<string, Graph>)[region as string]) || null;
}

// The second line of a box: what kind of thing it is, and its flags.
function subtitle(node: { kind: string; flags?: string[]; detail?: Record<string, any> }): string {
  const d = node.detail || {};
  const what = ({ internet: "", eip: "public IP", load_balancer: d.type ? d.type + " · " + (d.scheme || "") : "load balancer",
    nat_gateway: "NAT gateway", k8s_service: "Service", instance: [d.type, d.state].filter(Boolean).join(" · "),
    volume: [d.size_gib ? d.size_gib + " GiB" : "", d.type].filter(Boolean).join(" · "), eks_cluster: "EKS cluster" } as Record<string, string>)[node.kind] || node.kind;
  return node.flags && node.flags.length ? node.flags.join(", ") : what;
}

function shorten(text: any, max: number): string {
  text = String(text);
  return text.length > max ? text.slice(0, max - 1) + "…" : text;
}

// What the page says once a conversation is anchored to a diagram box.
function nodeAnchorText(node: { label: string }): string {
  return "Selected " + node.label;
}

// The region whose graph has the node, or null.
function regionOfNode(data: GraphData | null, id: string): string | null {
  for (const graph of (data && data.graphs as Graph[]) || []) {
    if ((graph.nodes || []).some((n) => n.id === id)) return graph.region as string;
  }
  return null;
}
