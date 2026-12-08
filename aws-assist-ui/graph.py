"""AWS assist UI: the cluster's AWS resources as a graph of real connections.

Every edge comes from an AWS record: an address's network interface, a target group, an attachment, a tag.
Nothing is inferred from names. Read-only, free calls only (no Cost Explorer). See README.md beside this file.
"""
from __future__ import annotations

import pathlib
import sys

try:
    from aws import AwsError
except ImportError:  # run from the repository: the AWS client is the pod inspector's
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "pod-inspector"))
    from aws import AwsError

EC2_VERSION = "2016-11-15"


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


PVC_NAMESPACE = "kubernetes.io/created-for/pvc/namespace"
PVC_NAME = "kubernetes.io/created-for/pvc/name"


def build_graph(client, region: str) -> dict:
    errors, nodes, edges, seen = [], {}, [], set()
    addresses = _fetch_addresses(client, region, errors)
    instances = _fetch_instances(client, region, errors)
    volumes = _fetch_volumes(client, region, errors)
    nat_gateways = _fetch_nat_gateways(client, region, errors)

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

    for a in addresses:
        _add_edge(nodes, edges, seen, "internet", f"eip:{a['allocation_id']}")
    return {"region": region, "nodes": list(nodes.values()), "edges": edges, "errors": errors}
