"""Run a single exact pytest node offline, without a bind mount or a host fallback."""
from dataclasses import dataclass
import os
import json
import re
import selectors
import subprocess
import time
from typing import BinaryIO
from uuid import uuid4


IMAGE = "vulntrace-pytest:m5"
LIMITS = ("--network=none", "--read-only", "--user=65534:65534", "--cap-drop=ALL",
          "--security-opt=no-new-privileges", "--pids-limit=64", "--memory=256m",
          "--memory-swap=256m", "--cpus=1", "--tmpfs=/tmp:rw,nosuid,nodev,size=96m",
          "--ulimit=nofile=256:256", "--log-driver=none", "--no-healthcheck", "--hostname=vulntrace")


class RunnerError(ValueError):
    pass


def environment(image: str, timeout: int) -> dict:
    try:
        result = subprocess.run(["docker", "image", "inspect", "--format",
                                 "{{.Id}} {{.Os}}/{{.Architecture}}", "--", image],
                                capture_output=True, timeout=10, check=True, text=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunnerError("Runner image unavailable; build it locally and check Docker") from exc
    match = re.fullmatch(r"(sha256:[a-f0-9]{64}) (linux/[\w-]+)", result.stdout.strip())
    if not match:
        raise RunnerError("Expected a local Linux image with an immutable image ID")
    return {"image_id": match[1], "platform": match[2], "policy": "pytest-single-v1",
            "docker_limits": list(LIMITS), "timeout_seconds": timeout}


@dataclass
class Result:
    exit_code: int | None
    xml: str = ""
    error: str = ""
    trace: dict | None = None


def execute(env: dict, archive: BinaryIO, node: str) -> Result:
    name = "vulntrace-" + uuid4().hex
    timeout = env["timeout_seconds"]
    command = ["docker", "run", "--name", name, "--rm", "-i", "--pull=never", *LIMITS,
               "--workdir=/tmp", "--platform", env["platform"], "--entrypoint=/usr/bin/env", env["image_id"],
               "-i", "HOME=/tmp", "LANG=C.UTF-8", "PATH=/usr/local/bin:/usr/bin:/bin",
               "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "/usr/bin/timeout", "-k", "2", str(timeout),
               "/usr/local/bin/python", "-I", "-B", "/opt/vulntrace/check.py", node]
    archive.seek(0)
    deadline = time.monotonic() + timeout + 12
    try:
        with subprocess.Popen(command, stdin=archive, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                data = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    while selector.select(max(0, deadline - time.monotonic())):
                        chunk = os.read(proc.stdout.fileno(), 65536)
                        if not chunk:
                            break
                        data.extend(chunk)
                        if len(data) > 262144 + 65536 + 16:
                            return Result(None, error="Runner output exceeds limit")
                    else:
                        return Result(None, error="Docker wall-clock deadline exceeded")
                code = proc.wait(timeout=max(0, deadline - time.monotonic()))
                if code == 124:
                    return Result(code, error="Check timed out")
                if code not in {0, 1} or not data:
                    return Result(code, error="Runner or collection error; no usable single-check report")
                trace = None
                if data.startswith(b"VT-DISPATCH/1\n"):
                    _, encoded, data = data.split(b"\n", 2)
                    if len(encoded) <= 65536:
                        try:
                            trace = json.loads(encoded)
                        except (ValueError, RecursionError):
                            # Optional profiling metadata is not the assertion artifact.
                            trace = None
                if len(data) > 262144:
                    return Result(None, error="Report exceeds 256 KiB")
                return Result(code, data.decode("utf-8"), trace=trace)
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as exc:
        return Result(None, error=f"Runner communication error: {type(exc).__name__}")
    finally:
        # --rm handles normal exits. Also stop the uniquely named container if
        # the attached client was killed, cancelled, or exceeded its output cap.
        try:
            subprocess.run(["docker", "rm", "-f", name], timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
