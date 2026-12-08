"""AWS assist UI's infrastructure graph (aws-assist-ui epic, piece 1).

AWS is the pod inspector tests' fake server on 127.0.0.1, reached through AWS_ENDPOINT_URL.
"""
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pod-inspector"))
from test_pod_inspector_aws import KEYS, _client, _FakeAws  # noqa: E402,F401

_SPEC = importlib.util.spec_from_file_location("aws_assist_ui_graph", ROOT / "aws-assist-ui" / "graph.py")
graph = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = graph
_SPEC.loader.exec_module(graph)

EC2 = ' xmlns="http://ec2.amazonaws.com/doc/2016-11-15/"'


# ---------------------------------------------------------------- a fake account

def _tag_set(tags):
    return "<tagSet>" + "".join(f"<item><key>{k}</key><value>{v}</value></item>" for k, v in tags.items()) + "</tagSet>"


def _instance(instance_id, state, kind, ip, tags):
    return (f"<item><instanceId>{instance_id}</instanceId><instanceType>{kind}</instanceType>"
            f"<instanceState><code>16</code><name>{state}</name></instanceState><privateIpAddress>{ip}</privateIpAddress>"
            f"<groupSet><item><groupId>sg-1</groupId></item></groupSet>{_tag_set(tags)}</item>")


EKS_TAGS = {"eks:cluster-name": "cluster-a", "eks:nodegroup-name": "ng-a"}
INSTANCE_PAGES = [
    [_instance("i-healthy", "running", "t3.micro", "10.0.1.11", {"Name": "web-1", **EKS_TAGS}),
     _instance("i-unhealthy", "running", "t3.small", "10.0.1.12", {"Name": "web-2", **EKS_TAGS})],
    [_instance("i-stopped", "stopped", "t3.nano", "10.0.1.13", {"Name": "idle-box"}),
     _instance("i-classic", "running", "t3.micro", "10.0.1.14", {"Name": "classic-target"}),
     _instance("i-terminated", "terminated", "t3.micro", "10.0.1.15", {})],
]
VOLUMES = ("<item><volumeId>vol-pvc</volumeId><size>10</size><volumeType>gp3</volumeType><status>in-use</status>"
           "<attachmentSet><item><instanceId>i-healthy</instanceId><device>/dev/xvdba</device></item></attachmentSet>"
           + _tag_set({"kubernetes.io/created-for/pvc/namespace": "default", "kubernetes.io/created-for/pvc/name": "data"})
           + "</item><item><volumeId>vol-free</volumeId><size>20</size><volumeType>gp2</volumeType>"
           "<status>available</status><attachmentSet/></item>")


def _address(allocation, ip, association="", eni="", instance=""):
    return (f"<item><publicIp>{ip}</publicIp><allocationId>{allocation}</allocationId>"
            + (f"<associationId>{association}</associationId>" if association else "")
            + (f"<networkInterfaceId>{eni}</networkInterfaceId>" if eni else "")
            + (f"<instanceId>{instance}</instanceId>" if instance else "") + "<domain>vpc</domain></item>")


ADDRESSES = [_address("eipalloc-1", "3.0.0.1", "eipassoc-1", "eni-nlb-1"),
             _address("eipalloc-2", "3.0.0.2", "eipassoc-2", "eni-nlb-2"),
             _address("eipalloc-3", "3.0.0.3", "eipassoc-3", "eni-nlb-3"),
             _address("eipalloc-4", "3.0.0.4"),
             _address("eipalloc-nat", "3.0.0.5", "eipassoc-5", "eni-nat"),
             _address("eipalloc-instance", "3.0.0.6", "eipassoc-6", "eni-instance")]
NATS = ("<item><natGatewayId>nat-1</natGatewayId><state>available</state><vpcId>vpc-1</vpcId></item>"
        "<item><natGatewayId>nat-pending</natGatewayId><state>pending</state><vpcId>vpc-1</vpcId></item>"
        "<item><natGatewayId>nat-deleted</natGatewayId><state>deleted</state><vpcId>vpc-1</vpcId></item>")


def _error(code="InternalError", message="boom"):
    return 500, f"<Response><Errors><Error><Code>{code}</Code><Message>{message}</Message></Error></Errors></Response>", "text/xml"


class _GraphAccount:
    """Answers every call the graph makes; records (action or path, form)."""

    def __init__(self):
        self.calls, self.fail, self.fail_region = [], set(), None

    def __call__(self, request):
        form = request["form"]
        action = form.get("Action") or request["path"]
        self.calls.append((action, dict(form)))
        if action in self.fail or (self.fail_region and action == "DescribeAddresses"
                                   and f"/{self.fail_region}/" in request["headers"].get("Authorization", "")):
            return _error()
        return self.answer(action, form, request)

    def answer(self, action, form, request):
        xml = lambda body: (200, body, "text/xml")  # noqa: E731
        if action == "DescribeAddresses":
            return xml(f"<DescribeAddressesResponse{EC2}><addressesSet>{''.join(ADDRESSES)}</addressesSet></DescribeAddressesResponse>")
        if action == "DescribeInstances":
            page = 1 if form.get("NextToken") == "page-2" else 0
            token = "" if page else "<nextToken>page-2</nextToken>"
            return xml(f"<DescribeInstancesResponse{EC2}><reservationSet><item><instancesSet>{''.join(INSTANCE_PAGES[page])}"
                       f"</instancesSet></item></reservationSet>{token}</DescribeInstancesResponse>")
        if action == "DescribeVolumes":
            return xml(f"<DescribeVolumesResponse{EC2}><volumeSet>{VOLUMES}</volumeSet></DescribeVolumesResponse>")
        if action == "DescribeNatGateways":
            return xml(f"<DescribeNatGatewaysResponse{EC2}><natGatewaySet>{NATS}</natGatewaySet></DescribeNatGatewaysResponse>")
        return self.more(action, form, request)

    def more(self, action, form, request):  # later phases answer the rest
        return _error("Unknown", f"unexpected call {action}")


@pytest.fixture
def fake():
    server = _FakeAws()
    server.respond = _GraphAccount()
    yield server
    server.close()


def _build(fake, region="eu-west-1"):
    return graph.build_graph(_client(fake), region)


def _nodes(g):
    return {n["id"]: n for n in g["nodes"]}


def _edges(g):
    return {(e["from"], e["to"], e["label"]) for e in g["edges"]}


# ---------------------------------------------------------------- phase 1: EC2 resources

def test_build_graph_shape_and_ec2_nodes(fake):
    g = _build(fake)
    assert set(g) == {"region", "nodes", "edges", "errors"} and g["region"] == "eu-west-1"
    assert isinstance(g["nodes"], list) and isinstance(g["edges"], list) and isinstance(g["errors"], list)
    for node in g["nodes"]:
        assert set(node) == {"id", "kind", "label", "detail", "flags"}
        assert isinstance(node["detail"], dict) and isinstance(node["flags"], list)
    ids = [n["id"] for n in g["nodes"]]
    assert len(ids) == len(set(ids))
    for edge in g["edges"]:
        assert set(edge) == {"from", "to", "label"} and all(isinstance(v, str) for v in edge.values())
    for expected in ("internet", "eip:eipalloc-1", "eip:eipalloc-4", "nat:nat-1", "nat:nat-pending", "i:i-healthy",
                     "i:i-stopped", "vol:vol-pvc", "vol:vol-free"):
        assert expected in ids, expected
    assert "i:i-terminated" not in ids and "nat:nat-deleted" not in ids
    edges = _edges(g)
    for node_id in ids:
        if node_id.startswith("eip:"):
            assert ("internet", node_id, "") in edges
    assert g["errors"] == []


def test_instance_and_volume_labels_details_and_flags(fake):
    nodes = _nodes(_build(fake))
    assert nodes["i:i-healthy"]["label"] == "web-1"
    assert nodes["i:i-healthy"]["detail"] == {"type": "t3.micro", "state": "running", "private_ip": "10.0.1.11",
                                              "nodegroup": "ng-a"}
    assert nodes["i:i-stopped"]["flags"] == ["stopped"]
    assert nodes["vol:vol-pvc"]["label"] == "default/data"
    assert nodes["vol:vol-pvc"]["detail"] == {"size_gib": "10", "type": "gp3"}
    assert nodes["vol:vol-free"]["label"] == "vol-free" and nodes["vol:vol-free"]["flags"] == ["unattached"]
    assert nodes["eip:eipalloc-4"]["flags"] == ["idle"]
    assert nodes["eip:eipalloc-1"]["label"] == "3.0.0.1" and nodes["eip:eipalloc-1"]["detail"]["allocation"] == "eipalloc-1"
    assert nodes["vol:vol-pvc"]["flags"] == [] and nodes["internet"]["flags"] == []


def test_describe_instances_pages_and_filters(fake):
    nodes = _nodes(_build(fake))
    forms = [form for action, form in fake.respond.calls if action == "DescribeInstances"]
    assert len(forms) == 2 and "NextToken" not in forms[0] and forms[1]["NextToken"] == "page-2"
    assert "i:i-stopped" in nodes and "i:i-classic" in nodes and "i:i-terminated" not in nodes


def test_error_isolation_keeps_other_ec2_nodes(fake):
    fake.respond.fail = {"DescribeInstances"}
    g = _build(fake)
    errors = [e for e in g["errors"] if e["step"] == "DescribeInstances"]
    assert len(errors) == 1 and isinstance(errors[0]["error"], str)
    kinds = {n["kind"] for n in g["nodes"]}
    assert "eip" in kinds and "volume" in kinds and "instance" not in kinds
