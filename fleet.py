"""Collect one snapshot. Only local configuration can select SSH destinations."""

import argparse
import concurrent.futures
import ipaddress
import json
import os
import re
import socket
import subprocess
import tempfile
from pathlib import Path

CONFIG = (
    Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "omarchy-fleet/hosts.json"
)
SOURCE = Path(__file__).with_name("sample.py").read_bytes()
SSH = [
    "ssh",
    "-T",
    "-oBatchMode=yes",
    "-oStrictHostKeyChecking=yes",
    "-oConnectTimeout=3",
    "-oClearAllForwardings=yes",
    "-oForwardAgent=no",
    "-oForwardX11=no",
    "-oUpdateHostKeys=no",
]


def read(command, data=None, limit=2**21):
    # head caps output even if a remote shell emits endless startup text.
    with tempfile.TemporaryFile() as source:
        if data:
            source.write(data)
            source.seek(0)
        return run_bounded(command, source, limit)


def run_bounded(command, source, limit):
    with subprocess.Popen(
        command,
        stdin=source,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            raw = subprocess.check_output(
                ["head", "-c", str(limit + 1)], stdin=proc.stdout, timeout=5
            )
            if len(raw) > limit or proc.wait(timeout=1):
                return None
            return json.loads(raw)
        finally:
            if proc.poll() is None:
                proc.kill()


def query(*args):
    try:
        return read(*args)
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return None


def optional(value, low, high):
    return value is None or (type(value) is int and low <= value <= high)


def valid_gpu(row):
    return (
        isinstance(row, list)
        and len(row) == 3
        and row[0] in ("AMD", "NVIDIA", "Intel")
        and optional(row[1], 0, 100)
        and optional(row[2], -40, 150)
    )


def connection_route(endpoints):
    """Check the local route for this SSH session's client and server IPs."""
    if not isinstance(endpoints, list) or len(endpoints) != 2:
        return "unknown"
    try:
        client, server = (
            ipaddress.ip_address(addr)
            for addr in endpoints
            if isinstance(addr, str) and "%" not in addr
        )
    except ValueError:
        return "unknown"
    if client.version != server.version:
        return "unknown"
    routes = query(["ip", "-j", "route", "get", str(server), "from", str(client)])
    if not routes or len(routes) != 1:
        return "unknown"
    route = routes[0]
    device = route.get("dev", "")
    if device == "tailscale0":
        return "tail"
    if (
        device
        and "gateway" not in route
        and (Path("/sys/class/net") / device / "device").exists()
    ):
        return "lan"
    return "unknown"


def valid_disks(rows):
    return (
        isinstance(rows, list)
        and len(rows) <= 32
        and all(
            isinstance(row, list)
            and len(row) == 2
            and isinstance(row[0], str)
            and row[0].startswith("/")
            and len(row[0]) <= 128
            and row[0].isprintable()
            and type(row[1]) is int
            and 0 <= row[1] <= 100
            for row in rows
        )
    )


def metrics(target, gpu="on", disk="root"):
    if gpu not in ("on", "off") or disk not in ("none", "root", "all"):
        raise ValueError("Invalid collection mode")
    cmd = ["python3", "-I", "-", gpu, disk]
    if target:
        cmd = SSH + ["--", target] + cmd
    result = query(cmd, SOURCE, 65536)
    if not isinstance(result, dict):
        return None
    values = result.get("values")
    if (
        isinstance(values, list)
        and len(values) == 7
        and valid_disks(values[2])
        and optional(values[5], -40, 150)
        and isinstance(values[6], list)
        and len(values[6]) <= 8
        and all(valid_gpu(gpu) for gpu in values[6])
        and all(
            type(v) is int and 0 <= v <= cap
            for v, cap in zip(values[:2] + values[3:5], [100, 100, 10**14, 10**14])
        )
    ):
        route = connection_route(result.get("endpoints")) if target else "local"
        return route, values


def hosts(path=CONFIG):
    if not path.exists():
        return {}
    with path.open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError()
    data = json.loads(raw)
    if not isinstance(data, dict) or len(data) > 16:
        raise ValueError()
    for name, spec in data.items():
        if not (
            isinstance(spec, dict)
            and re.fullmatch(r"[\w .-]{1,48}", name)
            and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}", spec["ssh"])
            and isinstance(spec["addresses"], list)
            and 1 <= len(spec["addresses"]) <= 8
        ):
            raise ValueError()
        for addr in spec["addresses"]:
            if not isinstance(addr, str):
                raise TypeError()
            ipaddress.ip_address(addr)
    return data


def inventory(config, tail, lan):
    known = {ip for spec in config.values() for ip in spec["addresses"]}
    rows = []
    for peer in ((tail or {}).get("Peer") or {}).values():
        ips = peer.get("TailscaleIPs") or []
        if not ips or known.intersection(ips):
            continue
        name = (
            re.sub(
                r"[^\w .-]",
                "",
                (peer.get("DNSName", "").split(".")[0] or peer.get("HostName", ""))[
                    :48
                ],
            )
            or ips[0]
        )
        rows.append(
            [name, "tail", "online" if peer.get("Online") else "offline", ips[0]]
        )
    for item in lan or []:
        if (
            item["dst"] in known
            or not item.get("lladdr")
            or not (Path("/sys/class/net") / item["dev"] / "device").exists()
        ):
            continue
        status = "recent" if "REACHABLE" in item["state"] else "cached"
        rows.append([item["dst"], "lan", status, item["dev"][:16]])
    return rows


def snapshot(gpu="on", disk="root"):
    warnings = []
    try:
        config = hosts()
    except (ValueError, KeyError, OSError, TypeError, RecursionError):
        config = {}
        warnings.append("config")
    with concurrent.futures.ThreadPoolExecutor(max_workers=19) as pool:
        tail = pool.submit(query, ["tailscale", "status", "--json"])
        lan = pool.submit(query, ["ip", "-j", "-4", "neigh"])
        targets = [(socket.gethostname()[:48], None)] + [
            (n, s["ssh"]) for n, s in config.items()
        ]
        jobs = [
            (name, target, pool.submit(metrics, target, gpu, disk))
            for name, target in targets
        ]
        rows = []
        for name, target, job in jobs:
            result = job.result()
            route, values = result or ("unknown" if target else "local", None)
            rows.append(
                [name, route, "live" if result else "failed", target or "", values]
            )
        if not tail.result() or tail.result().get("BackendState") != "Running":
            warnings.append("tailError")
        if lan.result() is None:
            warnings.append("lanError")
        rows.extend(inventory(config, tail.result(), lan.result()))
    if len(rows) > 256:
        warnings.append("limit")
    return {"rows": rows[:256], "warnings": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", choices=["on", "off"], default="on")
    parser.add_argument("--disk", choices=["none", "root", "all"], default="root")
    args = parser.parse_args()
    print(json.dumps(snapshot(args.gpu, args.disk)))
