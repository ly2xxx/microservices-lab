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

    def more(self, action, form, request):
        if action in ("DescribeLoadBalancers", "DescribeTags", "DescribeTargetGroups", "DescribeTargetHealth"):
            return 200, self.elb(action, form), "text/xml"
        return self.later(action, form, request)

    ENIS = {"eni-nlb-1": ("ELB net/nlb-a/50dc6c495c0c9188", ""), "eni-nlb-2": ("ELB net/nlb-a/50dc6c495c0c9188", ""),
            "eni-nlb-3": ("ELB net/nlb-a/50dc6c495c0c9188", ""), "eni-nat": ("Interface for NAT Gateway nat-1", ""),
            "eni-instance": ("primary", "i-healthy")}
    CLUSTER_PAGES = [{"clusters": ["cluster-a"]}]

    def later(self, action, form, request):
        if action == "DescribeNetworkInterfaces":
            wanted = [v for k, v in sorted(form.items(), key=lambda kv: kv[0]) if k.startswith("NetworkInterfaceId.")]
            items = "".join(
                f"<item><networkInterfaceId>{eni}</networkInterfaceId><description>{self.ENIS[eni][0]}</description>"
                + (f"<attachment><instanceId>{self.ENIS[eni][1]}</instanceId></attachment>" if self.ENIS[eni][1] else "")
                + "</item>" for eni in wanted if eni in self.ENIS)
            return 200, (f"<DescribeNetworkInterfacesResponse{EC2}><networkInterfaceSet>{items}</networkInterfaceSet>"
                         "</DescribeNetworkInterfacesResponse>"), "text/xml"
        if action.startswith("/clusters"):
            page = 1 if "nextToken=" in action else 0
            return 200, json.dumps(self.CLUSTER_PAGES[page]), "application/json"
        return _error("Unknown", f"unexpected call {action}")

    # ---- load balancers
    V2 = [[("nlb-a", "network", "internet-facing"), ("nlb-no-targets", "network", "internet-facing")],
          [("alb-internal", "application", "internal")]]
    V2_TAGS = {"nlb-a": {"kubernetes.io/service-name": "default/web", "elbv2.k8s.aws/cluster": "cluster-a"}}
    CLASSIC = [("classic-a", "internet-facing", ["i-classic"]), ("classic-empty", "internal", [])]
    CLASSIC_TAGS = {"classic-a": {"kubernetes.io/service-name": "default/classic"}}
    TARGET_GROUPS = [("tg-healthy", "nlb-a", "30080")]
    HEALTH = {"tg-healthy": [("i-healthy", "8080", "healthy"), ("i-unhealthy", "8081", "unhealthy")]}

    @staticmethod
    def arn(kind, name):
        return f"arn:aws:elasticloadbalancing:eu-west-1:1:{kind}/{name}"

    def elb(self, action, form):
        v2 = form["Version"] == "2015-12-01"
        ns = ' xmlns="http://elasticloadbalancing.amazonaws.com/doc/%s/"' % form["Version"]
        wrap = lambda inner: f"<{action}Response{ns}><{action}Result>{inner}</{action}Result></{action}Response>"  # noqa: E731
        if action == "DescribeLoadBalancers" and v2:
            page = 1 if form.get("Marker") == "lb-page-2" else 0
            members = "".join(
                f"<member><LoadBalancerArn>{self.arn('loadbalancer/net', n)}</LoadBalancerArn><LoadBalancerName>{n}"
                f"</LoadBalancerName><Type>{kind}</Type><Scheme>{scheme}</Scheme><DNSName>{n}.elb.local</DNSName>"
                f"<State><Code>active</Code></State></member>" for n, kind, scheme in self.V2[page])
            marker = "" if page or len(self.V2) == 1 else "<NextMarker>lb-page-2</NextMarker>"
            return wrap(f"<LoadBalancers>{members}</LoadBalancers>{marker}")
        if action == "DescribeLoadBalancers":
            members = "".join(
                f"<member><LoadBalancerName>{n}</LoadBalancerName><DNSName>{n}.elb.local</DNSName><Scheme>{scheme}</Scheme>"
                "<Instances>" + "".join(f"<member><InstanceId>{i}</InstanceId></member>" for i in instances)
                + "</Instances></member>" for n, scheme, instances in self.CLASSIC)
            return wrap(f"<LoadBalancerDescriptions>{members}</LoadBalancerDescriptions>")
        if action == "DescribeTags":
            if v2:
                keys = [v for k, v in sorted(form.items()) if k.startswith("ResourceArns.member.")]
                pairs = [(k, self.V2_TAGS.get(k.rsplit("/", 1)[-1], {})) for k in keys]
                field = "ResourceArn"
            else:
                keys = [v for k, v in sorted(form.items()) if k.startswith("LoadBalancerNames.member.")]
                pairs = [(k, self.CLASSIC_TAGS.get(k, {})) for k in keys]
                field = "LoadBalancerName"
            members = "".join(f"<member><{field}>{k}</{field}><Tags>" + "".join(
                f"<member><Key>{tk}</Key><Value>{tv}</Value></member>" for tk, tv in tags.items()) + "</Tags></member>"
                for k, tags in pairs)
            return wrap(f"<TagDescriptions>{members}</TagDescriptions>")
        if action == "DescribeTargetGroups":
            members = "".join(
                f"<member><TargetGroupArn>{self.arn('targetgroup', tg)}</TargetGroupArn><TargetGroupName>{tg}"
                f"</TargetGroupName><Port>{port}</Port><TargetType>instance</TargetType><LoadBalancerArns><member>"
                f"{self.arn('loadbalancer/net', lb)}</member></LoadBalancerArns></member>"
                for tg, lb, port in self.TARGET_GROUPS)
            return wrap(f"<TargetGroups>{members}</TargetGroups>")
        if action == "DescribeTargetHealth":
            tg = form["TargetGroupArn"].rsplit("/", 1)[-1]
            members = "".join(f"<member><Target><Id>{i}</Id><Port>{port}</Port></Target><TargetHealth><State>{state}"
                              f"</State></TargetHealth></member>" for i, port, state in self.HEALTH.get(tg, []))
            return wrap(f"<TargetHealthDescriptions>{members}</TargetHealthDescriptions>")
        raise AssertionError(action)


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
        assert all(isinstance(node[k], str) for k in ("id", "kind", "label"))
        assert all(isinstance(k, str) and isinstance(v, str) for k, v in node["detail"].items())
        assert all(isinstance(f, str) for f in node["flags"])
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


# ---------------------------------------------------------------- phase 2: load balancers, tags and targets

def test_load_balancer_nodes_details_and_targets(fake):
    g = _build(fake)
    nodes, edges = _nodes(g), _edges(g)
    assert nodes["lb:nlb-a"]["detail"] == {"type": "network", "scheme": "internet-facing", "dns": "nlb-a.elb.local",
                                           "state": "active"}
    assert nodes["lb:classic-a"]["detail"] == {"type": "classic", "scheme": "internet-facing",
                                               "dns": "classic-a.elb.local", "state": ""}
    for lb in ("lb:alb-internal", "lb:nlb-no-targets", "lb:classic-empty"):
        assert nodes[lb]["flags"] == ["no targets"], lb
    assert nodes["i:i-unhealthy"]["flags"] == ["unhealthy"] and nodes["lb:nlb-a"]["flags"] == []
    for edge in (("lb:nlb-a", "svc:default/web", ""), ("lb:classic-a", "svc:default/classic", ""),
                 ("lb:nlb-a", "i:i-healthy", "8080 healthy"), ("lb:nlb-a", "i:i-unhealthy", "8081 unhealthy"),
                 ("lb:classic-a", "i:i-classic", "registered")):
        assert edge in edges, edge
    assert nodes["svc:default/web"]["kind"] == "k8s_service" and nodes["svc:default/web"]["label"] == "default/web"


def test_load_balancer_paging(fake):
    nodes = _nodes(_build(fake))
    v2 = [form for action, form in fake.respond.calls if action == "DescribeLoadBalancers" and form["Version"] == "2015-12-01"]
    assert "lb:alb-internal" in nodes and len(v2) == 2 and v2[1]["Marker"] == "lb-page-2"


class _TagBatchAccount(_GraphAccount):
    V2 = [[(f"v2-{n}", "network", "internal") for n in range(25)]]
    V2_TAGS = {f"v2-{n}": {"kubernetes.io/service-name": f"default/v2-{n}"} for n in range(25)}
    CLASSIC = [(f"classic-{n}", "internal", []) for n in range(25)]
    CLASSIC_TAGS = {f"classic-{n}": {"kubernetes.io/service-name": f"default/classic-{n}"} for n in range(25)}
    TARGET_GROUPS = []


def test_tag_batches_do_not_exceed_twenty(fake):
    fake.respond = _TagBatchAccount()
    g = _build(fake)
    nodes, edges = _nodes(g), _edges(g)
    tag_forms = [form for action, form in fake.respond.calls if action == "DescribeTags"]
    v2 = [f for f in tag_forms if f["Version"] == "2015-12-01"]
    classic = [f for f in tag_forms if f["Version"] == "2012-06-01"]
    for forms, prefix in ((v2, "ResourceArns.member."), (classic, "LoadBalancerNames.member.")):
        assert [sum(k.startswith(prefix) for k in f) for f in forms] == [20, 5]
        for f in forms:
            numbers = sorted(int(k[len(prefix):]) for k in f if k.startswith(prefix))
            assert numbers == list(range(1, len(numbers) + 1))
            assert set(f) - {"Action", "Version"} == {k for k in f if k.startswith(prefix)}
    for n in range(25):
        assert (f"lb:v2-{n}", f"svc:default/v2-{n}", "") in edges
        assert (f"lb:classic-{n}", f"svc:default/classic-{n}", "") in edges
    assert len([i for i in nodes if i.startswith("svc:")]) == 50


# ---------------------------------------------------------------- phase 3: cross-resource links and EKS

def test_eip_links_to_load_balancer_nat_and_instance(fake):
    edges = _edges(_build(fake))
    for edge in (("eip:eipalloc-1", "lb:nlb-a", ""), ("eip:eipalloc-2", "lb:nlb-a", ""), ("eip:eipalloc-3", "lb:nlb-a", ""),
                 ("eip:eipalloc-nat", "nat:nat-1", ""), ("eip:eipalloc-instance", "i:i-healthy", ""),
                 ("internet", "lb:nlb-no-targets", ""), ("internet", "lb:classic-a", ""),
                 ("i:i-healthy", "vol:vol-pvc", ""), ("i:i-healthy", "eks:cluster-a", ""),
                 ("i:i-unhealthy", "eks:cluster-a", "")):
        assert edge in edges, edge
    for edge in (("internet", "lb:nlb-a", ""), ("internet", "lb:alb-internal", ""), ("internet", "lb:classic-empty", "")):
        assert edge not in edges, edge
    assert not [e for e in edges if e[1] == "vol:vol-free"]


class _UnlinkedAccount(_GraphAccount):
    def answer(self, action, form, request):
        if action == "DescribeAddresses":
            return 200, (f"<DescribeAddressesResponse{EC2}><addressesSet>{_address('eipalloc-lonely', '3.0.9.9')}"
                         "</addressesSet></DescribeAddressesResponse>"), "text/xml"
        empty = {"DescribeInstances": "reservationSet", "DescribeVolumes": "volumeSet", "DescribeNatGateways": "natGatewaySet"}
        if action in empty:
            return 200, f"<{action}Response{EC2}><{empty[action]}/></{action}Response>", "text/xml"
        if action.startswith("/clusters"):
            return 200, '{"clusters": []}', "application/json"
        if action == "DescribeLoadBalancers":
            result = "LoadBalancers" if form["Version"] == "2015-12-01" else "LoadBalancerDescriptions"
            return 200, f"<{action}Response><{action}Result><{result}/></{action}Result></{action}Response>", "text/xml"
        return _error("Unknown", f"unexpected call {action}")


def test_eip_without_interface_remains_unconnected(fake):
    fake.respond = _UnlinkedAccount()
    g = _build(fake)
    nodes = _nodes(g)
    assert nodes["eip:eipalloc-lonely"]["flags"] == ["idle"]
    assert g["edges"] == [{"from": "internet", "to": "eip:eipalloc-lonely", "label": ""}]
    assert g["errors"] == []
    assert not [a for a, _ in fake.respond.calls if a in ("DescribeNetworkInterfaces", "DescribeTags", "DescribeTargetGroups")]


def test_network_interface_calls_only_for_eip_network_interfaces(fake):
    _build(fake)
    [form] = [f for a, f in fake.respond.calls if a == "DescribeNetworkInterfaces"]
    assert {k: v for k, v in form.items() if k.startswith("NetworkInterfaceId.")} == {
        "NetworkInterfaceId.1": "eni-nlb-1", "NetworkInterfaceId.2": "eni-nlb-2", "NetworkInterfaceId.3": "eni-nlb-3",
        "NetworkInterfaceId.4": "eni-nat", "NetworkInterfaceId.5": "eni-instance"}


class _EksPagingAccount(_GraphAccount):
    CLUSTER_PAGES = [{"clusters": ["cluster-a"], "nextToken": "next"}, {"clusters": ["cluster-b"]}]


def test_eks_list_clusters_pages(fake):
    fake.respond = _EksPagingAccount()
    nodes = _nodes(_build(fake))
    assert "eks:cluster-a" in nodes and "eks:cluster-b" in nodes
    paths = [a for a, _ in fake.respond.calls if a.startswith("/clusters")]
    assert paths == ["/clusters", "/clusters?nextToken=next"]


@pytest.mark.parametrize("description,name", [("ELB net/k8s-podinspe-podinspe-2245ea1e82/0123abcd", "k8s-podinspe-podinspe-2245ea1e82"),
                                              ("ELB app/my-alb/0123abcd", "my-alb"), ("ELB a20aa1fb0a2644a06890f84f51e78ec2",
                                                                                     "a20aa1fb0a2644a06890f84f51e78ec2"),
                                              ("Interface for NAT Gateway nat-1", ""), ("primary", ""), ("", "")])
def test_lb_name_from_eni_description(description, name):
    assert graph._lb_name_from_eni_description(description) == name


# ---------------------------------------------------------------- phase 4: collect and the whole account

def test_approved_fake_account_exact_edges_flags_and_unique_ids(fake):
    g = _build(fake)
    assert g["errors"] == []
    ids = [n["id"] for n in g["nodes"]]
    assert len(ids) == len(set(ids))
    assert set(ids) == {
        "internet", "eip:eipalloc-1", "eip:eipalloc-2", "eip:eipalloc-3", "eip:eipalloc-4", "eip:eipalloc-nat",
        "eip:eipalloc-instance", "nat:nat-1", "nat:nat-pending", "i:i-healthy", "i:i-unhealthy", "i:i-stopped",
        "i:i-classic", "vol:vol-pvc", "vol:vol-free", "lb:nlb-a", "lb:alb-internal", "lb:nlb-no-targets", "lb:classic-a",
        "lb:classic-empty", "svc:default/web", "svc:default/classic", "eks:cluster-a"}
    assert _edges(g) == {
        ("internet", "eip:eipalloc-1", ""), ("internet", "eip:eipalloc-2", ""), ("internet", "eip:eipalloc-3", ""),
        ("internet", "eip:eipalloc-4", ""), ("internet", "eip:eipalloc-nat", ""), ("internet", "eip:eipalloc-instance", ""),
        ("eip:eipalloc-1", "lb:nlb-a", ""), ("eip:eipalloc-2", "lb:nlb-a", ""), ("eip:eipalloc-3", "lb:nlb-a", ""),
        ("eip:eipalloc-nat", "nat:nat-1", ""), ("eip:eipalloc-instance", "i:i-healthy", ""),
        ("internet", "lb:nlb-no-targets", ""), ("internet", "lb:classic-a", ""),
        ("lb:nlb-a", "svc:default/web", ""), ("lb:classic-a", "svc:default/classic", ""),
        ("lb:nlb-a", "i:i-healthy", "8080 healthy"), ("lb:nlb-a", "i:i-unhealthy", "8081 unhealthy"),
        ("lb:classic-a", "i:i-classic", "registered"), ("i:i-healthy", "vol:vol-pvc", ""),
        ("i:i-healthy", "eks:cluster-a", ""), ("i:i-unhealthy", "eks:cluster-a", "")}
    assert len(g["edges"]) == len(_edges(g))  # no edge twice
    assert {n["id"]: n["flags"] for n in g["nodes"] if n["flags"]} == {
        "eip:eipalloc-4": ["idle"], "vol:vol-free": ["unattached"], "lb:alb-internal": ["no targets"],
        "lb:nlb-no-targets": ["no targets"], "lb:classic-empty": ["no targets"], "i:i-unhealthy": ["unhealthy"],
        "i:i-stopped": ["stopped"]}
    json.dumps(g)  # the route sends it as JSON


class _NoCallAccount:
    def __call__(self, request):
        raise AssertionError(f"unexpected AWS call {request['path']}")


def test_collect_empty_regions_makes_no_aws_calls(fake):
    fake.respond = _NoCallAccount()
    result = graph.collect(_client(fake), [])
    assert result["regions"] == [] and result["graphs"] == []
    assert datetime.fromisoformat(result["generated"]).tzinfo is not None
    assert fake.requests == []


def test_collect_returns_one_graph_per_region_in_order(fake):
    result = graph.collect(_client(fake), ["eu-west-1", "us-east-1"])
    assert set(result) == {"generated", "regions", "graphs"} and result["regions"] == ["eu-west-1", "us-east-1"]
    assert [g["region"] for g in result["graphs"]] == ["eu-west-1", "us-east-1"]
    assert datetime.fromisoformat(result["generated"]).tzinfo is not None


def test_collect_isolates_region_errors(fake):
    fake.respond.fail_region = "us-east-1"
    first, second = graph.collect(_client(fake), ["eu-west-1", "us-east-1"])["graphs"]
    assert first["errors"] == []
    assert [e["step"] for e in second["errors"]] == ["DescribeAddresses"] and isinstance(second["errors"][0]["error"], str)
    assert "i:i-healthy" in _nodes(second) and not [n for n in second["nodes"] if n["kind"] == "eip"]


# ---------------------------------------------------------------- review follow-ups

@pytest.mark.parametrize("failing", ["DescribeTargetGroups", "DescribeTargetHealth"])
def test_failed_target_calls_never_flag_no_targets(fake, failing):
    fake.respond.fail = {failing}
    g = _build(fake)
    nodes = _nodes(g)
    assert [e["step"] for e in g["errors"]] == [failing]
    assert "no targets" not in nodes["lb:nlb-a"]["flags"]
    if failing == "DescribeTargetGroups":  # no target group is known, so no v2 load balancer can be called empty
        assert "no targets" not in nodes["lb:nlb-no-targets"]["flags"]
    assert nodes["lb:classic-empty"]["flags"] == ["no targets"]  # Classic targets come from their own call


class _PagedHealthAccount(_GraphAccount):
    def elb(self, action, form):
        if action == "DescribeTargetHealth":
            second = form.get("Marker") == "h2"
            target = ("i-unhealthy", "8081", "unhealthy") if second else ("i-healthy", "8080", "healthy")
            marker = "" if second else "<NextMarker>h2</NextMarker>"
            return (f"<{action}Response><{action}Result><TargetHealthDescriptions><member><Target><Id>{target[0]}</Id>"
                    f"<Port>{target[1]}</Port></Target><TargetHealth><State>{target[2]}</State></TargetHealth></member>"
                    f"</TargetHealthDescriptions>{marker}</{action}Result></{action}Response>")
        return super().elb(action, form)


def test_target_health_follows_pages(fake):
    fake.respond = _PagedHealthAccount()
    edges = _edges(_build(fake))
    assert ("lb:nlb-a", "i:i-healthy", "8080 healthy") in edges and ("lb:nlb-a", "i:i-unhealthy", "8081 unhealthy") in edges


class _OddTagAccount(_GraphAccount):
    V2_TAGS = {"nlb-a": {"kubernetes.io/service-name": "a/b/c"}, "nlb-no-targets": {"kubernetes.io/service-name": "nons"}}


def test_only_namespace_slash_name_tags_make_services(fake):
    fake.respond = _OddTagAccount()
    assert not [n for n in _build(fake)["nodes"] if n["kind"] == "k8s_service" and not n["id"] == "svc:default/classic"]
