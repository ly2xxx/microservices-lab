"""AWS assist UI: the cluster's AWS resources as a graph of real connections.

Every edge comes from an AWS record: an address's network interface, a target group, an attachment, a tag.
Nothing is inferred from names. Read-only, free calls only (no Cost Explorer). See README.md beside this file.
"""
from __future__ import annotations

import pathlib
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode

try:
    from aws import AwsError
except ImportError:  # run from the repository: the AWS client is the pod inspector's
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pod-inspector"))
    from aws import AwsError

EC2_VERSION = "2016-11-15"
ELBV2_VERSION = "2015-12-01"
ELB_CLASSIC_VERSION = "2012-06-01"
TAG_BATCH = 20  # DescribeTags takes at most 20 load balancers per call
SERVICE_TAG = "kubernetes.io/service-name"  # <namespace>/<name>, set on load balancers made for Services
_SERVICE_RE = re.compile(r"[^/\s]+/[^/\s]+")


# ---------------------------------------------------------------- XML helpers (namespaces ignored, direct children)

def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(element, name: str) -> list:
    return [] if element is None else [c for c in list(element) if _local(c.tag) == name]


def _child(element, name: str):
    found = _children(element, name)
    return found[0] if found else None


def _text(element, name: str) -> str:
    """Text of a direct child, or of a path such as "instanceState/name"."""
    for part in name.split("/"):
        element = _child(element, part)
    return (element.text or "").strip() if element is not None else ""


def _items(element, set_name: str, item: str = "item") -> list:
    return _children(_child(element, set_name), item)


def _tags(element, set_name: str = "tagSet", item: str = "item", key: str = "key", value: str = "value") -> dict:
    return {_text(tag, key): _text(tag, value) for tag in _items(element, set_name, item)}


# ---------------------------------------------------------------- graph building blocks

def _node(node_id: str, kind: str, label: str, detail: dict | None = None, flags: list | None = None) -> dict:
    return {"id": node_id, "kind": kind, "label": label, "detail": dict(detail or {}), "flags": list(flags or [])}


def _add_node(nodes: dict, node: dict) -> None:
    nodes.setdefault(node["id"], node)


def _flag(nodes: dict, node_id: str, flag: str) -> None:
    if node_id in nodes and flag not in nodes[node_id]["flags"]:
        nodes[node_id]["flags"].append(flag)


def _add_edge(nodes: dict, edges: list, seen: set, from_id: str, to_id: str, label: str = "") -> None:
    """An edge only between two drawn nodes, once."""
    if from_id in nodes and to_id in nodes and (from_id, to_id, label) not in seen:
        seen.add((from_id, to_id, label))
        edges.append({"from": from_id, "to": to_id, "label": label})


# ---------------------------------------------------------------- EC2

def _query_ec2_pages(client, region: str, action: str, extra: dict | None = None) -> list:
    params = {"Action": action, "Version": EC2_VERSION, **(extra or {})}
    roots = []
    while True:
        root = client.query("ec2", region, params)
        roots.append(root)
        token = _text(root, "nextToken")
        if not token:
            return roots
        params = {**params, "NextToken": token}


def _guarded(errors: list, step: str, fetch):
    try:
        return fetch()
    except AwsError as exc:
        errors.append({"step": step, "error": str(exc)})
        return []


def _fetch_addresses(client, region: str, errors: list) -> list:
    def fetch():
        return [{"allocation_id": _text(a, "allocationId"), "public_ip": _text(a, "publicIp"),
                 "association_id": _text(a, "associationId"), "network_interface_id": _text(a, "networkInterfaceId"),
                 "instance_id": _text(a, "instanceId")}
                for root in _query_ec2_pages(client, region, "DescribeAddresses") for a in _items(root, "addressesSet")]
    return _guarded(errors, "DescribeAddresses", fetch)


def _fetch_instances(client, region: str, errors: list) -> list:
    def fetch():
        found = []
        for root in _query_ec2_pages(client, region, "DescribeInstances"):
            for reservation in _items(root, "reservationSet"):
                for i in _items(reservation, "instancesSet"):
                    state = _text(i, "instanceState/name")
                    if state in ("running", "stopped"):
                        found.append({"instance_id": _text(i, "instanceId"), "instance_type": _text(i, "instanceType"),
                                      "state": state, "private_ip": _text(i, "privateIpAddress"), "tags": _tags(i)})
        return found
    return _guarded(errors, "DescribeInstances", fetch)


def _fetch_volumes(client, region: str, errors: list) -> list:
    def fetch():
        return [{"volume_id": _text(v, "volumeId"), "size": _text(v, "size"), "volume_type": _text(v, "volumeType"),
                 "status": _text(v, "status"),
                 "attachments": [_text(a, "instanceId") for a in _items(v, "attachmentSet")], "tags": _tags(v)}
                for root in _query_ec2_pages(client, region, "DescribeVolumes") for v in _items(root, "volumeSet")]
    return _guarded(errors, "DescribeVolumes", fetch)


def _fetch_nat_gateways(client, region: str, errors: list) -> list:
    def fetch():
        return [{"nat_gateway_id": _text(n, "natGatewayId"), "state": _text(n, "state"), "vpc_id": _text(n, "vpcId")}
                for root in _query_ec2_pages(client, region, "DescribeNatGateways") for n in _items(root, "natGatewaySet")
                if _text(n, "state") in ("available", "pending")]
    return _guarded(errors, "DescribeNatGateways", fetch)


# ---------------------------------------------------------------- load balancers

def _query_elb_pages(client, region: str, action: str, version: str, extra: dict | None = None) -> list:
    """Every page's *Result element (the answer's first child)."""
    params = {"Action": action, "Version": version, **(extra or {})}
    results = []
    while True:
        root = client.query("elasticloadbalancing", region, params)
        result = _child(root, f"{action}Result")
        results.append(result)
        marker = _text(result, "NextMarker")
        if not marker:
            return results
        params = {**params, "Marker": marker}


def _fetch_v2_load_balancers(client, region: str, errors: list) -> list:
    def fetch():
        return [{"arn": _text(lb, "LoadBalancerArn"), "name": _text(lb, "LoadBalancerName"),
                 "type": _text(lb, "Type").lower(), "scheme": _text(lb, "Scheme"), "dns": _text(lb, "DNSName"),
                 "state": _text(lb, "State/Code")}
                for result in _query_elb_pages(client, region, "DescribeLoadBalancers", ELBV2_VERSION)
                for lb in _items(result, "LoadBalancers", "member")]
    return _guarded(errors, "DescribeLoadBalancers", fetch)


def _fetch_classic_load_balancers(client, region: str, errors: list) -> list:
    def fetch():
        return [{"name": _text(lb, "LoadBalancerName"), "type": "classic", "scheme": _text(lb, "Scheme"),
                 "dns": _text(lb, "DNSName"), "state": "",
                 "instances": [_text(m, "InstanceId") for m in _items(lb, "Instances", "member")]}
                for result in _query_elb_pages(client, region, "DescribeLoadBalancers", ELB_CLASSIC_VERSION)
                for lb in _items(result, "LoadBalancerDescriptions", "member")]
    return _guarded(errors, "DescribeLoadBalancers (Classic)", fetch)


def _fetch_target_groups(client, region: str, errors: list) -> list:
    def fetch():
        return [{"arn": _text(tg, "TargetGroupArn"), "name": _text(tg, "TargetGroupName"), "port": _text(tg, "Port"),
                 "target_type": _text(tg, "TargetType"),
                 "load_balancer_arns": [(m.text or "").strip() for m in _items(tg, "LoadBalancerArns", "member")]}
                for result in _query_elb_pages(client, region, "DescribeTargetGroups", ELBV2_VERSION)
                for tg in _items(result, "TargetGroups", "member")]
    return _guarded(errors, "DescribeTargetGroups", fetch)


def _fetch_target_health(client, region: str, target_groups: list, errors: list) -> dict:
    """Target group ARN -> its targets; a group whose call failed is left out (its targets are unknown)."""
    health = {}
    for tg in target_groups:
        try:
            results = _query_elb_pages(client, region, "DescribeTargetHealth", ELBV2_VERSION, {"TargetGroupArn": tg["arn"]})
            health[tg["arn"]] = [{"target_id": _text(d, "Target/Id"), "port": _text(d, "Target/Port"),
                                  "health": _text(d, "TargetHealth/State")}
                                 for result in results for d in _items(result, "TargetHealthDescriptions", "member")]
        except AwsError as exc:
            errors.append({"step": "DescribeTargetHealth", "error": str(exc)})
    return health


def _batch(values: list, size: int = TAG_BATCH) -> list:
    return [values[i:i + size] for i in range(0, len(values), size)]


def _fetch_tags(client, region: str, keys: list, errors: list, *, version: str, param: str, key_field: str) -> dict:
    tags = {}
    for batch in _batch(keys):
        try:
            extra = {f"{param}.member.{n}": value for n, value in enumerate(batch, start=1)}
            for result in _query_elb_pages(client, region, "DescribeTags", version, extra):
                for d in _items(result, "TagDescriptions", "member"):
                    tags[_text(d, key_field)] = _tags(d, "Tags", "member", "Key", "Value")
        except AwsError as exc:
            errors.append({"step": "DescribeTags", "error": str(exc)})
    return tags


def _fetch_v2_tags(client, region: str, lbs: list, errors: list) -> dict:
    return _fetch_tags(client, region, [lb["arn"] for lb in lbs], errors,
                       version=ELBV2_VERSION, param="ResourceArns", key_field="ResourceArn")


def _fetch_classic_tags(client, region: str, lbs: list, errors: list) -> dict:
    return _fetch_tags(client, region, [lb["name"] for lb in lbs], errors,
                       version=ELB_CLASSIC_VERSION, param="LoadBalancerNames", key_field="LoadBalancerName")


# ---------------------------------------------------------------- network interfaces and EKS

ENI_NOT_FOUND = "InvalidNetworkInterfaceID.NotFound"


def _fetch_network_interfaces(client, region: str, addresses: list, errors: list) -> dict:
    ids = [a["network_interface_id"] for a in addresses if a["network_interface_id"]]
    if not ids:
        return {}

    def fetch(wanted: list) -> dict:
        extra = {f"NetworkInterfaceId.{n}": eni for n, eni in enumerate(wanted, start=1)}
        return {_text(i, "networkInterfaceId"): {"description": _text(i, "description"),
                                                 "attachment_instance_id": _text(i, "attachment/instanceId")}
                for root in _query_ec2_pages(client, region, "DescribeNetworkInterfaces", extra)
                for i in _items(root, "networkInterfaceSet")}

    def failed(exc: AwsError):
        def fail():
            raise exc
        return fail

    try:
        return fetch(ids)
    except AwsError as exc:
        if exc.code != ENI_NOT_FOUND:
            return _guarded(errors, "DescribeNetworkInterfaces", failed(exc)) or {}
    # An address's interface went away between the two calls, and one missing id fails the whole batch: ask one id at
    # a time and skip the missing ones.
    found = {}
    for eni in ids:
        try:
            found.update(fetch([eni]))
        except AwsError as exc:
            if exc.code != ENI_NOT_FOUND:
                _guarded(errors, "DescribeNetworkInterfaces", failed(exc))
    return found


def _fetch_eks_clusters(client, region: str, errors: list) -> list:
    def fetch():
        names, path = [], "/clusters"
        while True:
            data = client.rest("eks", region, path)
            names.extend(data.get("clusters") or [])
            if not data.get("nextToken"):
                return names
            path = "/clusters?" + urlencode({"nextToken": data["nextToken"]})
    return _guarded(errors, "ListClusters", fetch)


def _lb_name_from_eni_description(description: str) -> str:
    """ "ELB net/<name>/<id>" (NLB), "ELB app/<name>/<id>" (ALB) or "ELB <name>" (Classic) -> <name>."""
    match = re.fullmatch(r"ELB (?:(?:net|app)/([^/\s]+)/\S+|([^/\s]+))", description.strip())
    return (match.group(1) or match.group(2)) if match else ""


def _nat_id_from_eni_description(description: str) -> str:
    match = re.fullmatch(r"Interface for NAT Gateway (nat-\S+)", description.strip())
    return match.group(1) if match else ""


PVC_NAMESPACE = "kubernetes.io/created-for/pvc/namespace"
PVC_NAME = "kubernetes.io/created-for/pvc/name"


def build_graph(client, region: str) -> dict:
    errors, nodes, edges, seen = [], {}, [], set()
    addresses = _fetch_addresses(client, region, errors)
    instances = _fetch_instances(client, region, errors)
    volumes = _fetch_volumes(client, region, errors)
    nat_gateways = _fetch_nat_gateways(client, region, errors)
    v2_lbs = _fetch_v2_load_balancers(client, region, errors)
    classic_lbs = _fetch_classic_load_balancers(client, region, errors)
    groups_errors = len(errors)
    target_groups = _fetch_target_groups(client, region, errors) if v2_lbs else []
    targets_known = len(errors) == groups_errors  # a failed DescribeTargetGroups leaves every v2 target unknown
    health = _fetch_target_health(client, region, target_groups, errors)
    v2_tags = _fetch_v2_tags(client, region, v2_lbs, errors)
    classic_tags = _fetch_classic_tags(client, region, classic_lbs, errors)
    interfaces = _fetch_network_interfaces(client, region, addresses, errors)
    clusters = _fetch_eks_clusters(client, region, errors)

    _add_node(nodes, _node("internet", "internet", "internet"))
    for a in addresses:
        _add_node(nodes, _node(f"eip:{a['allocation_id']}", "eip", a["public_ip"] or a["allocation_id"],
                               {"allocation": a["allocation_id"]}, [] if a["association_id"] else ["idle"]))
    for i in instances:
        _add_node(nodes, _node(f"i:{i['instance_id']}", "instance", i["tags"].get("Name") or i["instance_id"],
                               {"type": i["instance_type"], "state": i["state"], "private_ip": i["private_ip"],
                                "nodegroup": i["tags"].get("eks:nodegroup-name", "")},
                               [] if i["state"] == "running" else ["stopped"]))
    for v in volumes:
        pvc = (v["tags"].get(PVC_NAMESPACE), v["tags"].get(PVC_NAME))
        _add_node(nodes, _node(f"vol:{v['volume_id']}", "volume", f"{pvc[0]}/{pvc[1]}" if all(pvc) else v["volume_id"],
                               {"size_gib": v["size"], "type": v["volume_type"]},
                               ["unattached"] if v["status"] == "available" else []))
    for n in nat_gateways:
        _add_node(nodes, _node(f"nat:{n['nat_gateway_id']}", "nat_gateway", n["nat_gateway_id"]))

    for lb in v2_lbs + classic_lbs:
        _add_node(nodes, _node(f"lb:{lb['name']}", "load_balancer", lb["name"],
                               {"type": lb["type"], "scheme": lb["scheme"], "dns": lb["dns"], "state": lb["state"]}))
    for name in clusters:
        _add_node(nodes, _node(f"eks:{name}", "eks_cluster", name))
    for lb, tags in [(lb, v2_tags.get(lb["arn"], {})) for lb in v2_lbs] + \
                    [(lb, classic_tags.get(lb["name"], {})) for lb in classic_lbs]:
        service = tags.get(SERVICE_TAG, "")
        if _SERVICE_RE.fullmatch(service):
            _add_node(nodes, _node(f"svc:{service}", "k8s_service", service))

    eip_linked_lbs = set()
    for a in addresses:
        eip = f"eip:{a['allocation_id']}"
        _add_edge(nodes, edges, seen, "internet", eip)
        eni = interfaces.get(a["network_interface_id"], {})
        lb = f"lb:{_lb_name_from_eni_description(eni.get('description', ''))}"
        if lb in nodes:
            _add_edge(nodes, edges, seen, eip, lb)
            eip_linked_lbs.add(lb)
        nat = f"nat:{_nat_id_from_eni_description(eni.get('description', ''))}"
        if nat in nodes:
            _add_edge(nodes, edges, seen, eip, nat)
        for instance_id in {a["instance_id"], eni.get("attachment_instance_id", "")} - {""}:
            _add_edge(nodes, edges, seen, eip, f"i:{instance_id}")
    for lb in v2_lbs + classic_lbs:
        if lb["scheme"] == "internet-facing" and f"lb:{lb['name']}" not in eip_linked_lbs:
            _add_edge(nodes, edges, seen, "internet", f"lb:{lb['name']}")
    for lb, tags in [(lb, v2_tags.get(lb["arn"], {})) for lb in v2_lbs] + \
                    [(lb, classic_tags.get(lb["name"], {})) for lb in classic_lbs]:
        if _SERVICE_RE.fullmatch(tags.get(SERVICE_TAG, "")):
            _add_edge(nodes, edges, seen, f"lb:{lb['name']}", f"svc:{tags[SERVICE_TAG]}")
    for lb in v2_lbs:
        groups = [tg for tg in target_groups if lb["arn"] in tg["load_balancer_arns"]]
        targets = [t for tg in groups for t in health.get(tg["arn"], [])]
        known = targets_known and all(tg["arn"] in health for tg in groups)
        if not targets and known:  # never "no targets" when a call failed: then they are unknown
            _flag(nodes, f"lb:{lb['name']}", "no targets")
        for target in targets:
            _add_edge(nodes, edges, seen, f"lb:{lb['name']}", f"i:{target['target_id']}",
                      f"{target['port']} {target['health']}")
            if target["health"] != "healthy":
                _flag(nodes, f"i:{target['target_id']}", "unhealthy")
    for v in volumes:
        for instance_id in v["attachments"]:
            _add_edge(nodes, edges, seen, f"i:{instance_id}", f"vol:{v['volume_id']}")
    for i in instances:
        if i["tags"].get("eks:cluster-name"):
            _add_edge(nodes, edges, seen, f"i:{i['instance_id']}", f"eks:{i['tags']['eks:cluster-name']}")
    for lb in classic_lbs:
        if not lb["instances"]:
            _flag(nodes, f"lb:{lb['name']}", "no targets")
        for instance_id in lb["instances"]:
            _add_edge(nodes, edges, seen, f"lb:{lb['name']}", f"i:{instance_id}", "registered")
    return {"region": region, "nodes": list(nodes.values()), "edges": edges, "errors": errors}


def collect(client, regions: list) -> dict:
    """One graph per region, in order; a failing call only adds to that region's errors."""
    return {"generated": datetime.now(timezone.utc).isoformat(), "regions": list(regions),
            "graphs": [build_graph(client, region) for region in regions]}
