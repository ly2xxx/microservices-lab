"""The pod inspector's AWS cost audit: what scripts/aws-cost-audit.ps1 shows, as one JSON report.

To add an inventory check, append one Check to CHECKS (its run(client, region) returns a list of dicts of
strings), add its IAM action to terraform/iam.tf (aws_iam_role_policy.pod_inspector), and the page shows it.
Every call is read-only. A failing call only fills that section's "error".
"""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, List

import aws

EC2 = "2016-11-15"
ELBV2 = "2015-12-01"
ELB_CLASSIC = "2012-06-01"
STS = "2011-06-15"
CE_TARGET = "AWSInsightsIndexService.GetCostAndUsage"
# Usage before credits: on an account with credits (the AWS Free plan), each service's usage is cancelled by an
# equal negative Credit record, so the unfiltered cost is about $0. credit_summary shows what the credits covered.
USAGE_ONLY = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}


@dataclass
class Check:
    id: str
    title: str
    run: Callable[["aws.AwsClient", str], List[Dict[str, str]]]


# ---------------------------------------------------------------- XML paging helpers

def _children(element, name) -> list:
    return [child for child in list(element) if aws._local(child.tag) == name]


def _child(element, name):
    found = _children(element, name)
    return found[0] if found else None


def _value(element, name) -> str:
    child = _child(element, name)
    return (child.text or "").strip() if child is not None else ""


def _path(element, *names) -> list:
    """Direct-child path, e.g. _path(root, "reservationSet", "item") -> every reservation item."""
    current = [element]
    for name in names:
        current = [child for parent in current for child in _children(parent, name)]
    return current


def _next_token(root) -> str:
    return _value(root, "nextToken") or _value(root, "NextToken")


def _ec2_pages(client, region, action, filters=None):
    params = {"Action": action, "Version": EC2}
    for index, (name, values) in enumerate((filters or {}).items(), start=1):
        params[f"Filter.{index}.Name"] = name
        for number, value in enumerate(values, start=1):
            params[f"Filter.{index}.Value.{number}"] = value
    while True:
        root = client.query("ec2", region, params)
        yield root
        token = _next_token(root)
        if not token:
            return
        params = {**params, "NextToken": token}


def _elb_pages(client, region, version, result):
    params = {"Action": "DescribeLoadBalancers", "Version": version}
    while True:
        root = client.query("elasticloadbalancing", region, params)
        yield _child(root, result)
        marker = aws.text(root, "NextMarker")
        if not marker:
            return
        params = {**params, "Marker": marker}


# ---------------------------------------------------------------- the checks

def ec2_running(client, region):
    items = []
    for root in _ec2_pages(client, region, "DescribeInstances", {"instance-state-name": ["running"]}):
        for instance in _path(root, "reservationSet", "item", "instancesSet", "item"):
            state = _child(instance, "instanceState")
            if state is None or _value(state, "name") != "running":
                continue
            name = next((_value(tag, "value") for tag in _path(instance, "tagSet", "item") if _value(tag, "key") == "Name"), "")
            items.append({"id": _value(instance, "instanceId"), "type": _value(instance, "instanceType"),
                          "name": name, "launched": _value(instance, "launchTime")})
    return items


def load_balancers(client, region):
    items = []
    for result in _elb_pages(client, region, ELBV2, "DescribeLoadBalancersResult"):
        for lb in _path(result, "LoadBalancers", "member") if result is not None else []:
            state = _child(lb, "State")
            items.append({"name": _value(lb, "LoadBalancerName"), "type": _value(lb, "Type"),
                          "scheme": _value(lb, "Scheme"), "state": _value(state, "Code") if state is not None else "",
                          "created": _value(lb, "CreatedTime")})
    return items


def classic_elbs(client, region):
    items = []
    for result in _elb_pages(client, region, ELB_CLASSIC, "DescribeLoadBalancersResult"):
        for lb in _path(result, "LoadBalancerDescriptions", "member") if result is not None else []:
            items.append({"name": _value(lb, "LoadBalancerName"), "created": _value(lb, "CreatedTime")})
    return items


def ebs_available(client, region):
    items = []
    for root in _ec2_pages(client, region, "DescribeVolumes", {"status": ["available"]}):
        for volume in _path(root, "volumeSet", "item"):
            if _value(volume, "status") != "available":
                continue
            items.append({"id": _value(volume, "volumeId"), "size_gib": _value(volume, "size"),
                          "type": _value(volume, "volumeType"), "created": _value(volume, "createTime")})
    return items


def elastic_ips(client, region):
    items = []
    for root in _ec2_pages(client, region, "DescribeAddresses"):
        for address in _path(root, "addressesSet", "item"):
            items.append({"ip": _value(address, "publicIp"), "allocation": _value(address, "allocationId"),
                          "idle": "no" if _value(address, "associationId") else "yes"})
    return items


def nat_gateways(client, region):
    items = []
    for root in _ec2_pages(client, region, "DescribeNatGateways", {"state": ["available", "pending"]}):
        for gateway in _path(root, "natGatewaySet", "item"):
            if _value(gateway, "state") not in ("available", "pending"):
                continue
            items.append({"id": _value(gateway, "natGatewayId"), "state": _value(gateway, "state"),
                          "vpc": _value(gateway, "vpcId")})
    return items


def eks_clusters(client, region):
    items, path = [], "/clusters"
    while True:
        page = client.rest("eks", region, path)
        items.extend({"name": name} for name in page.get("clusters") or [])
        token = page.get("nextToken")
        if not token:
            return items
        path = "/clusters?nextToken=" + urllib.parse.quote(token, safe="")


CHECKS = [
    Check("ec2_running", "Running EC2 instances", ec2_running),
    Check("load_balancers", "Load balancers", load_balancers),
    Check("classic_elbs", "Classic ELBs", classic_elbs),
    Check("ebs_available", "Available EBS volumes", ebs_available),
    Check("elastic_ips", "Elastic IPs", elastic_ips),
    Check("nat_gateways", "NAT gateways", nat_gateways),
    Check("eks_clusters", "EKS clusters", eks_clusters),
]


# ---------------------------------------------------------------- Cost Explorer and the report

def _iso(value) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def cost_rows(client, group_by, start, end, filter=None) -> list:
    body = {"TimePeriod": {"Start": _iso(start), "End": _iso(end)}, "Granularity": "DAILY",
            "Metrics": ["UnblendedCost"], "GroupBy": [{"Type": "DIMENSION", "Key": group_by}]}
    if filter is not None:
        body["Filter"] = filter
    rows = []
    while True:
        answer = client.json("ce", "us-east-1", CE_TARGET, body)
        for result in answer.get("ResultsByTime") or []:
            for group in result.get("Groups") or []:
                amount = group["Metrics"]["UnblendedCost"]["Amount"]
                if float(amount) != 0.0:
                    rows.append({"date": result["TimePeriod"]["Start"], "key": group["Keys"][0], "amount": amount})
        token = answer.get("NextPageToken")
        if not token:
            return rows
        body = {**body, "NextPageToken": token}


def _message(exc) -> str:
    """A section's error text: never empty, so the page always shows it as an error."""
    return str(exc) or type(exc).__name__


def credit_summary(client, start, end) -> dict:
    """Usage (every record type but Credit and Refund), credits, refunds, and net (what is paid) for the window."""
    totals = {"usage": 0.0, "credits": 0.0, "refunds": 0.0, "net": 0.0}
    for row in cost_rows(client, "RECORD_TYPE", start, end):
        amount = float(row["amount"])
        totals[{"Credit": "credits", "Refund": "refunds"}.get(row["key"], "usage")] += amount
        totals["net"] += amount
    return {key: round(value, 4) for key, value in totals.items()}


def _costs(client, group_by, start: date, end: date, filter=None) -> dict:
    # "end" is Cost Explorer's exclusive end; "days" lists every day shown, inclusive, so the page never shows "end".
    days = [(start + timedelta(days=n)).isoformat() for n in range(max(0, (end - start).days))]
    section = {"start": start.isoformat(), "end": end.isoformat(), "days": days, "rows": [], "error": None}
    try:
        section["rows"] = cost_rows(client, group_by, start, end, filter)
    except Exception as exc:  # noqa: BLE001 - one failing section never stops the report
        section["error"] = _message(exc)
    return section


def run_audit(client, regions, today) -> dict:
    identity = {"account": "", "arn": "", "error": None}
    try:
        root = client.query("sts", "us-east-1", {"Action": "GetCallerIdentity", "Version": STS})
        identity.update(account=aws.text(root, "Account"), arn=aws.text(root, "Arn"))
    except Exception as exc:  # noqa: BLE001
        identity["error"] = _message(exc)
    inventory = []
    for region in regions:
        checks = []
        for check in CHECKS:
            entry = {"id": check.id, "title": check.title, "count": 0, "items": [], "error": None}
            try:
                entry["items"] = check.run(client, region)
                entry["count"] = len(entry["items"])
            except Exception as exc:  # noqa: BLE001
                entry["error"] = _message(exc)
            checks.append(entry)
        inventory.append({"region": region, "checks": checks})
    service_start, service_end = today - timedelta(days=8), today + timedelta(days=1)
    service = _costs(client, "SERVICE", service_start, service_end, USAGE_ONLY)
    # Yesterday and today so far, in one request (DAILY rows carry their date).
    usage = _costs(client, "USAGE_TYPE", today - timedelta(days=1), today + timedelta(days=1), USAGE_ONLY)
    summary = {"start": service["start"], "end": service["end"], "usage": 0.0, "credits": 0.0, "refunds": 0.0,
               "net": 0.0, "error": None}
    try:
        summary.update(credit_summary(client, service_start, service_end))
    except Exception as exc:  # noqa: BLE001
        summary["error"] = _message(exc)
    return {
        "generated": datetime.now(timezone.utc).isoformat(),
        "today": today.isoformat(),
        "regions": list(regions),
        "identity": identity,
        "cost_by_service": service,
        "cost_by_usage_type": usage,
        "credit_summary": summary,
        "inventory": inventory,
    }
