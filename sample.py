"""Self-contained Linux sampler. Also runs over ssh via stdin."""

import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def counters():
    with Path("/proc/stat").open() as stream:
        cpu = list(map(int, stream.readline().split()[1:9]))
    rx = tx = 0
    for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
        name, values = line.split(":")
        if name.strip().startswith(
            ("lo", "veth", "docker", "br-", "tailscale", "tun", "wg")
        ):
            continue
        fields = values.split()
        rx += int(fields[0])
        tx += int(fields[8])
    return sum(cpu), cpu[3] + cpu[4], rx, tx


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def number(raw, low, high, scale=1):
    try:
        value = float(raw) / scale
        return round(value) if low <= value <= high else None
    except ValueError:
        return None


def cpu_temp():
    readings = []
    for chip in Path("/sys/class/hwmon").glob("hwmon*"):
        if read(chip / "name") not in ("k10temp", "zenpower", "coretemp"):
            continue
        for label in chip.glob("temp*_label"):
            if read(label).startswith(("Package id", "Tctl", "Tdie")):
                value = number(
                    read(label.with_name(label.name.replace("_label", "_input"))),
                    -40,
                    150,
                    1000,
                )
                if value is not None:
                    readings.append(value)
    return max(readings, default=None)


def residency(card):
    if read(card / "power/rc6_enable") != "1":
        return None
    return number(read(card / "power/rc6_residency_ms"), 0, 2**63)


def awake(before, after, elapsed):
    if before is None or after is None or after < before:
        return None
    return max(0, round(100 * (1 - (after - before) / (elapsed * 1000))))


def nvidia():
    try:
        output = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=2,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return []
    rows = []
    for line in output.splitlines()[:8]:
        load, _, temp = line.partition(",")
        rows.append(["NVIDIA", number(load, 0, 100), number(temp, -40, 150)])
    return rows


def graphics(cards, initial, elapsed):
    rows = []
    for card, vendor in cards.items():
        if vendor == "0x8086":
            rows.append(["Intel", awake(initial[card], residency(card), elapsed), None])
        elif vendor == "0x1002":
            load = number(read(card / "device/gpu_busy_percent"), 0, 100)
            sensor = next(card.glob("device/hwmon/hwmon*/temp1_input"), None)
            temp = number(read(sensor), -40, 150, 1000) if sensor else None
            rows.append(["AMD", load, temp])
    if "0x10de" in cards.values():
        rows.extend(nvidia() or [["NVIDIA", None, None]])
    return rows[:8]


def disks(mode):
    if mode == "none":
        return []
    paths = ["/"]
    seen = set()
    if mode == "all":
        lines = read(Path("/proc/self/mountinfo")).splitlines()
        # Prefer / and full mounts over bind mounts of subdirectories.
        mounts = []
        for line in lines:
            left, _, right = line.partition(" - ")
            fields, info = left.split(), right.split()
            if len(fields) < 5 or len(info) < 2:
                continue
            kind, source = info[:2]
            if fields[4] != "/" and (
                not source.startswith("/dev/")
                or kind in ("squashfs", "iso9660", "tmpfs", "devtmpfs")
            ):
                continue
            path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
            key = source if kind == "btrfs" else fields[2]
            mounts.append((path, key, fields[3]))
        for path, key, _ in sorted(
            mounts, key=lambda m: (m[0] != "/", m[2] != "/", len(m[0]))
        ):
            if key in seen or not path.isprintable() or len(path) > 128:
                continue
            seen.add(key)
            if path != "/":
                paths.append(path)
    result = []
    for path in paths[:32]:
        try:
            fs = os.statvfs(path)
        except OSError:
            continue
        used = fs.f_blocks - fs.f_bfree
        usable = used + max(0, fs.f_bavail)
        if usable:
            result.append([path, math.ceil(100 * used / usable)])
    return result


def sample(gpu=True, disk="root"):
    cards = (
        {
            p: read(p / "device/vendor")
            for p in sorted(Path("/sys/class/drm").glob("card[0-9]*"))
            if p.name[4:].isdigit()
        }
        if gpu
        else {}
    )
    initial = {p: residency(p) for p, v in cards.items() if v == "0x8086"}
    start = time.monotonic()
    total, idle, rx, tx = counters()
    time.sleep(0.6)
    end, free, down, up = counters()
    elapsed = time.monotonic() - start
    gpus = graphics(cards, initial, elapsed) if gpu else []
    mem = {
        k: int(v.split()[0])
        for k, v in (
            line.split(":") for line in Path("/proc/meminfo").read_text().splitlines()
        )
    }
    return [
        round(100 * (1 - (free - idle) / max(1, end - total))),
        round(100 * (1 - mem["MemAvailable"] / mem["MemTotal"])),
        disks(disk),
        round(max(0, down - rx) / elapsed),
        round(max(0, up - tx) / elapsed),
        cpu_temp(),
        gpus,
    ]


if __name__ == "__main__":
    connection = os.environ.get("SSH_CONNECTION", "").split()
    endpoints = connection[::2] if len(connection) == 4 else []
    gpu, disk = sys.argv[1:] or ("on", "root")
    print(json.dumps({"values": sample(gpu == "on", disk), "endpoints": endpoints}))
