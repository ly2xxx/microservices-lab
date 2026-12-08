"""Tests for platform/wait-for-endpoint.sh.

The script polls kubectl for a LoadBalancer ingress host, waits until the host
resolves and answers HTTP below 500, and then prints http://<host>. We drive it
with PATH-stubbed kubectl, getent, curl and sleep binaries so no real cluster or
network is needed.
"""

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "platform" / "wait-for-endpoint.sh"


def _posix_path(p: Path) -> str:
    """Convert a Windows path to a POSIX-style path for bash (WSL/Git Bash)."""
    s = str(p)
    if os.name != "nt":
        return s
    s = s.replace("\\", "/")
    drive, rest = s.split(":", 1)
    # WSL mounts Windows drives at /mnt/<drive>/...
    return f"/mnt/{drive.lower()}{rest}"


SCRIPT_BASH = _posix_path(SCRIPT)
REPO_ROOT_BASH = _posix_path(REPO_ROOT)


def run_script(env: dict[str, str], timeout: int = 15) -> subprocess.CompletedProcess[str]:
    """Run the wait-for-endpoint script with the given env.

    Because WSL bash.exe does not inherit subprocess.run(env=...), we build
    an explicit bash -c command that exports each variable and then runs the script.
    PATH and file-path vars are expected to already be WSL-style by the caller.
    """
    exports = []
    wanted_prefixes = (
        "SERVICE", "NAMESPACE", "TIMEOUT_SECONDS", "INTERVAL_SECONDS",
        "KUBECTL_LOG", "KUBECTL_COUNT_FILE", "SLEEP_LOG",
    )
    wanted_vars = {k: v for k, v in env.items() if k.startswith(wanted_prefixes)}
    if "PATH" in env:
        wanted_vars["PATH"] = env["PATH"]

    for key, value in wanted_vars.items():
        escaped = value.replace("'", "'\\''")
        exports.append(f"{key}='{escaped}'")

    export_cmd = " ".join(f"export {e};" for e in exports)
    bash_cmd = f"{export_cmd} bash '{SCRIPT_BASH}'"

    return subprocess.run(
        ["bash", "-c", bash_cmd],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _write_script(path: Path, content: str) -> Path:
    """Write a bash script with Unix line endings and make it executable."""
    path.write_text(content, newline="\n")
    path.chmod(0o755)
    return path


def write_kubectl_stub(tmp_path: Path, mode: str, host: str = "example.elb.amazonaws.com") -> Path:
    """Write an executable kubectl stub script.

    mode:
      'host'   -> prints host, exits 0
      'empty'  -> prints nothing, exits 0
      'fail'   -> prints error to stderr, exits 1
      'second' -> prints host only on the second call, nothing before
    """
    if mode == "host":
        body = (
            "#!/usr/bin/env bash\n"
            'echo "$*" >> "$KUBECTL_LOG"\n'
            f'echo "{host}"\n'
            "exit 0\n"
        )
    elif mode == "empty":
        body = (
            "#!/usr/bin/env bash\n"
            'echo "$*" >> "$KUBECTL_LOG"\n'
            "exit 0\n"
        )
    elif mode == "fail":
        body = (
            "#!/usr/bin/env bash\n"
            'echo "$*" >> "$KUBECTL_LOG"\n'
            'echo "Error from server (NotFound)" >&2\n'
            "exit 1\n"
        )
    elif mode == "second":
        body = (
            "#!/usr/bin/env bash\n"
            'echo "$*" >> "$KUBECTL_LOG"\n'
            'count_file="$KUBECTL_COUNT_FILE"\n'
            "count=0\n"
            "if [ -f \"$count_file\" ]; then\n"
            '  count=$(cat "$count_file")\n'
            "fi\n"
            "count=$((count + 1))\n"
            'echo "$count" > "$count_file"\n'
            'if [ "$count" -ge 2 ]; then\n'
            f'  echo "{host}"\n'
            "fi\n"
            "exit 0\n"
        )
    return _write_script(tmp_path / "kubectl", body)


def write_sleep_stub(tmp_path: Path) -> Path:
    """Write an executable sleep stub that records its argument."""
    body = (
        "#!/usr/bin/env bash\n"
        'echo "$*" >> "$SLEEP_LOG"\n'
        "exit 0\n"
    )
    return _write_script(tmp_path / "sleep", body)


def write_endpoint_probe_stubs(tmp_path: Path, *, getent_failures: int = 0) -> None:
    """Write getent and curl stubs that answer the readiness probe.

    getent_failures > 0 makes the first N getent calls exit 1, simulating a
    hostname the controller has published but whose DNS record is not visible
    yet. curl always answers 404, which the script accepts (below 500).
    """
    count_file = _posix_path(tmp_path / "getent-count")
    getent_body = (
        "#!/usr/bin/env bash\n"
        f"count_file='{count_file}'\n"
        "count=0\n"
        'if [ -f "$count_file" ]; then count=$(cat "$count_file"); fi\n'
        "count=$((count + 1))\n"
        'echo "$count" > "$count_file"\n'
        f"if [ \"$count\" -le {getent_failures} ]; then exit 1; fi\n"
        'echo "$2 has address 203.0.113.10"\n'
        "exit 0\n"
    )
    _write_script(tmp_path / "getent", getent_body)
    _write_script(
        tmp_path / "curl",
        "#!/usr/bin/env bash\n"
        "printf '%s' 404\n"
        "exit 0\n",
    )


def env_for(tmp_path: Path, **overrides: str | None) -> dict[str, str]:
    """Build a dict of env vars to export in bash.

    All paths are WSL-style (e.g. /mnt/c/Users/...) because bash runs under WSL.
    """
    tmp_wsl = _posix_path(tmp_path)
    env: dict[str, str] = {}

    # PATH: prepend our stub directory to a WSL default PATH.
    env["PATH"] = (
        f"{tmp_wsl}:"
        "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:"
        "/usr/games:/usr/local/games:/usr/lib/wsl/lib"
    )

    # KUBECTL_LOG is a file path bash will write to; must be WSL path
    env["KUBECTL_LOG"] = _posix_path(tmp_path / "kubectl.log")

    for key in ("SERVICE", "NAMESPACE", "TIMEOUT_SECONDS", "INTERVAL_SECONDS"):
        env.pop(key, None)

    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            if os.name == "nt" and "\\" in value and key not in ("SERVICE", "NAMESPACE"):
                value = _posix_path(Path(value))
            env[key] = value
    return env


def test_script_syntax_is_valid():
    """bash -n must accept the script without parse errors."""
    result = subprocess.run(
        ["bash", "-n", SCRIPT_BASH],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, f"bash -n failed: {result.stderr}"


def test_missing_service_exits_nonzero_without_stdout(tmp_path):
    """Running with no SERVICE must print SERVICE to stderr, exit non-zero."""
    env = env_for(tmp_path)
    result = run_script(env, timeout=10)
    assert result.returncode != 0, f"Expected non-zero exit, got {result.returncode}"
    assert result.stdout == "", f"Expected empty stdout, got: {result.stdout!r}"
    assert "SERVICE" in result.stderr, f"Expected SERVICE in stderr, got: {result.stderr!r}"


def test_queries_default_namespace_and_prints_only_url(tmp_path):
    """With no NAMESPACE, must query --namespace default and print http://<host>."""
    write_kubectl_stub(tmp_path, "host")
    write_endpoint_probe_stubs(tmp_path)
    env = env_for(tmp_path, SERVICE="video-streaming")
    result = run_script(env, timeout=10)
    assert result.returncode == 0, f"Exit code {result.returncode}, stderr: {result.stderr}"
    assert result.stdout == "http://example.elb.amazonaws.com\n", f"stdout: {result.stdout!r}"
    assert result.stderr == "", f"Expected empty stderr, got: {result.stderr!r}"
    kubectl_call = (tmp_path / "kubectl.log").read_text().strip()
    assert (
        "get svc video-streaming" in kubectl_call
    ), f"Expected service name in kubectl call: {kubectl_call!r}"
    assert (
        "--namespace default" in kubectl_call
    ), f"Expected --namespace default in kubectl call: {kubectl_call!r}"


def test_default_interval_is_15_seconds(tmp_path):
    """When first kubectl returns empty, sleep must be called with INTERVAL_SECONDS default 15."""
    write_kubectl_stub(tmp_path, "second")
    write_sleep_stub(tmp_path)
    write_endpoint_probe_stubs(tmp_path)
    env = env_for(
        tmp_path,
        SERVICE="video-streaming",
        KUBECTL_COUNT_FILE=str(tmp_path / "kubectl-count"),
        SLEEP_LOG=str(tmp_path / "sleep.log"),
    )
    result = run_script(env, timeout=10)
    assert result.returncode == 0, f"Exit code {result.returncode}, stderr: {result.stderr}"
    assert result.stdout == "http://example.elb.amazonaws.com\n", f"stdout: {result.stdout!r}"
    sleep_arg = (tmp_path / "sleep.log").read_text().strip()
    assert sleep_arg == "15", f"Expected sleep 15, got: {sleep_arg!r}"


def test_default_timeout_constant_is_600():
    """The script must declare TIMEOUT_SECONDS with a default of 600."""
    text = SCRIPT.read_text()
    assert (
        'TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-600}"' in text
    ), "TIMEOUT_SECONDS default must be 600"


def test_polls_again_after_empty_host(tmp_path):
    """If first kubectl returns empty, script must poll again and succeed on second call."""
    write_kubectl_stub(tmp_path, "second")
    write_endpoint_probe_stubs(tmp_path)
    env = env_for(
        tmp_path,
        SERVICE="video-streaming",
        INTERVAL_SECONDS="1",
        KUBECTL_COUNT_FILE=str(tmp_path / "kubectl-count"),
    )
    result = run_script(env, timeout=10)
    assert result.returncode == 0, f"Exit code {result.returncode}, stderr: {result.stderr}"
    assert result.stdout == "http://example.elb.amazonaws.com\n", f"stdout: {result.stdout!r}"
    lines = (tmp_path / "kubectl.log").read_text().splitlines()
    assert len(lines) == 2, f"Expected 2 kubectl calls, got {len(lines)}"


def test_timeout_exits_one_without_stdout(tmp_path):
    """TIMEOUT_SECONDS=2 with an always-empty stub must exit 1, empty stdout, timeout in stderr."""
    write_kubectl_stub(tmp_path, "empty")
    env = env_for(
        tmp_path,
        SERVICE="video-streaming",
        TIMEOUT_SECONDS="2",
        INTERVAL_SECONDS="1",
    )
    result = run_script(env, timeout=15)
    assert result.returncode == 1, f"Expected exit 1, got {result.returncode}"
    assert result.stdout == "", f"Expected empty stdout, got: {result.stdout!r}"
    assert "timed out" in result.stderr.lower(), f"Expected timeout in stderr, got: {result.stderr!r}"


def test_kubectl_failure_exits_one_without_stdout(tmp_path):
    """A kubectl stub that exits non-zero must cause the script to exit 1 with no stdout."""
    write_kubectl_stub(tmp_path, "fail")
    env = env_for(tmp_path, SERVICE="video-streaming")
    result = run_script(env, timeout=10)
    assert result.returncode == 1, f"Expected exit 1, got {result.returncode}"
    assert result.stdout == "", f"Expected empty stdout, got: {result.stdout!r}"
    assert result.stderr != "", f"Expected non-empty stderr"


def test_waits_until_the_host_resolves_before_printing(tmp_path):
    """A published host whose DNS record is not visible yet must not be printed."""
    write_kubectl_stub(tmp_path, "host")
    write_endpoint_probe_stubs(tmp_path, getent_failures=1)
    env = env_for(tmp_path, SERVICE="video-streaming", INTERVAL_SECONDS="1")
    result = run_script(env, timeout=15)
    assert result.returncode == 0, f"Exit code {result.returncode}, stderr: {result.stderr}"
    assert result.stdout == "http://example.elb.amazonaws.com\n", f"stdout: {result.stdout!r}"
    assert (tmp_path / "getent-count").read_text().strip() == "2", (
        "the script must poll again after a host that does not resolve"
    )


def test_timeout_when_host_never_answers(tmp_path):
    """A host that never resolves must time out, not print an unusable endpoint."""
    write_kubectl_stub(tmp_path, "host")
    write_endpoint_probe_stubs(tmp_path, getent_failures=10**6)
    env = env_for(
        tmp_path,
        SERVICE="video-streaming",
        TIMEOUT_SECONDS="2",
        INTERVAL_SECONDS="1",
    )
    result = run_script(env, timeout=20)
    assert result.returncode == 1, f"Expected exit 1, got {result.returncode}"
    assert result.stdout == "", f"Expected empty stdout, got: {result.stdout!r}"
    assert "timed out" in result.stderr.lower(), f"Expected timeout in stderr, got: {result.stderr!r}"
