"""LiteLLM console, piece 3: the gp3 StorageClass, Postgres for LiteLLM, and how litellm-up.sh provisions it."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STORAGE_CLASS = REPO_ROOT / "kubernetes" / "storage-class.yaml"
DB_MANIFEST = REPO_ROOT / "kubernetes" / "litellm-db.yaml"
POSTGRES_IMAGE = "postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _document(text: str, kind: str, name: str) -> str:
    for doc in re.split(r"(?m)^---\s*$", text):
        if re.search(rf"^kind: {kind}$", doc, re.M) and re.search(rf"^  name: {re.escape(name)}$", doc, re.M):
            return doc
    raise AssertionError(f"missing {kind}/{name}")


def test_storage_class_has_gp3_encryption_cluster_tag_and_retention():
    doc = _document(_read(STORAGE_CLASS), "StorageClass", "gp3")
    for part in ("apiVersion: storage.k8s.io/v1", "provisioner: ebs.csi.aws.com", "type: gp3", 'encrypted: "true"',
                 'tagSpecification_1: "microservices-lab/cluster=${EKS_CLUSTER_NAME}"', "reclaimPolicy: Delete",
                 "volumeBindingMode: WaitForFirstConsumer", "allowVolumeExpansion: true"):
        assert part in doc, part


def test_database_statefulset_is_pinned_hardened_and_uses_secret():
    doc = _document(_read(DB_MANIFEST), "StatefulSet", "litellm-db")
    for part in ("namespace: llm", "replicas: 1", "serviceName: litellm-db", f"image: {POSTGRES_IMAGE}",
                 "runAsUser: 70", "runAsGroup: 70", "fsGroup: 70", "runAsNonRoot: true", "type: RuntimeDefault",
                 "readOnlyRootFilesystem: true", "allowPrivilegeEscalation: false"):
        assert part in doc, part
    assert re.search(r"drop:\n\s+- ALL", doc)
    for name, value in (("POSTGRES_USER", "litellm"), ("POSTGRES_DB", "litellm"),
                        ("PGDATA", "/var/lib/postgresql/data/pgdata")):
        assert re.search(rf"- name: {name}\n\s+value: {re.escape(value)}\n", doc), name
    assert re.search(r"- name: POSTGRES_PASSWORD\n\s+valueFrom:\n\s+secretKeyRef:\n\s+name: litellm-db\n"
                     r"\s+key: POSTGRES_PASSWORD", doc)


def test_database_statefulset_probe_resources_and_claim():
    doc = _document(_read(DB_MANIFEST), "StatefulSet", "litellm-db")
    template = doc[doc.index("  template:"):doc.index("    spec:")]
    assert 'cluster-autoscaler.kubernetes.io/safe-to-evict: "false"' in template
    assert re.search(r"requests:\n\s+cpu: 50m\n\s+memory: 128Mi\n\s+limits:\n\s+memory: 512Mi", doc)
    assert re.search(r"readinessProbe:\n\s+exec:\n\s+command:\n\s+- sh\n\s+- -c\n\s+- pg_isready -U litellm -d litellm", doc)
    for name, path in (("data", "/var/lib/postgresql/data"), ("postgres-run", "/var/run/postgresql"), ("tmp", "/tmp")):
        assert re.search(rf"- name: {name}\n\s+mountPath: {re.escape(path)}\n", doc), name
    for name in ("postgres-run", "tmp"):
        assert re.search(rf"- name: {name}\n\s+emptyDir: {{}}", doc), name
    claims = doc[doc.index("volumeClaimTemplates:"):]
    for part in ("name: data", "- ReadWriteOnce", "storageClassName: gp3", "storage: 1Gi"):
        assert part in claims, part


def test_database_service_and_networkpolicy():
    text = _read(DB_MANIFEST)
    service = _document(text, "Service", "litellm-db")
    for part in ("namespace: llm", "type: ClusterIP", "app: litellm-db", "port: 5432", "targetPort: 5432"):
        assert part in service, part
    policy = _document(text, "NetworkPolicy", "litellm-db")
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm-db", policy)
    assert re.search(r"policyTypes:\n\s+- Ingress\n", policy)
    ingress = policy[policy.index("ingress:"):]
    assert ingress.count("- from:") == 1 and ingress.count("podSelector:") == 1
    assert re.search(r"podSelector:\n\s+matchLabels:\n\s+app: litellm\n", ingress)
    assert "namespaceSelector" not in ingress and "ipBlock" not in ingress
    assert re.search(r"- protocol: TCP\n\s+port: 5432", ingress)
