# Fleet

Click the server stack in the Omarchy bar to compare Linux machines on your LAN or tailnet. Each row shows CPU, GPU, temperatures, memory, root filesystem usage and incoming/outgoing traffic. Expand **Other devices** to see Tailscale peers and IPv4 neighbors known to the local kernel.

## Install

Run `./install.sh --section right` on an Omarchy desktop with Python 3, OpenSSH, coreutils and iproute2. Install the Tailscale CLI for tailnet discovery. Run the same command after pulling updates. The installer copies the widget into your Omarchy plugins directory and adds it to the bar.

The local machine works immediately. To collect from another Linux machine, set up an SSH alias with key authentication, verify its host key, and check that `ssh -o BatchMode=yes lab python3 --version` works. Create `~/.config/omarchy-fleet/hosts.json` (or use your XDG config directory).

```json
{
  "Home server": {
    "ssh": "lab",
    "addresses": ["192.0.2.10", "198.51.100.20"]
  }
}
```

The SSH alias determines the connection route and user. Use a Tailscale destination for access away from home. Addresses only suppress duplicate discovery rows. Keep them current when DHCP leases change. Up to 16 remote hosts, eight addresses each, and 256 total rows are supported.

## Connection labels

Each successful sample shows how Fleet reached that machine. **Local** identifies this computer. **Tailscale** means Linux routes the SSH connection through tailscale0, even when Tailscale uses a direct Wi-Fi or Ethernet link underneath. **LAN** means a directly connected physical interface without a gateway.

Fleet checks the SSH session’s client and server addresses against the local kernel route on each refresh. It discards those addresses after classification. A missing route, jump host, gateway or unrecognized interface can yield **Unknown**. Failed samples have no badge. Under **Other devices**, labels describe discovery sources only.

## Collection and privacy

Opening Fleet starts a snapshot and repeats it every eight seconds. Pause or close the popup to stop new requests. An in-flight request can finish. No history is stored. Each snapshot runs the bundled sample.py locally and streams it over SSH to each configured host in parallel. Remote machines need Python 3 and readable Linux procfs. No root, remote installation or new listening port is required. SSH runs in batch mode with strict host key checking. Discovered devices never become SSH targets automatically.

- CPU and network rates use a 600 ms sample. Network rates count host traffic across interfaces, skipping loopback and common container and tunnel prefixes. Unusual virtual interfaces can double-count traffic. These are host totals, including traffic unrelated to Tailscale.
- Memory uses MemAvailable. Disk / measures the filesystem mounted at `/` using `os.statvfs("/")`. Fleet rounds `100 × (1 − f_bfree / f_blocks)`. Shared space in the same filesystem counts once. Separate mounts, including other storage volumes, are excluded. Reserved space and rounding can make this differ from `df`.
- Tailscale online status comes from the local daemon. LAN discovery reads the IPv4 neighbor cache on physical interfaces. Reachable means recently confirmed by the kernel. Cached entries can be offline. Devices missing from the cache may be absent entirely.
- Phones and other devices without SSH and Linux procfs show presence only. Per-device internet usage for the entire LAN would require telemetry from the router.

Run `python3 -I fleet.py` to inspect one snapshot, including device addresses. For an unavailable row, verify the SSH alias, host key and remote Python interpreter. Run `python3 -m unittest discover -s tests` and `omarchy plugin validate "$PWD"` to check the project.

## Sensors

Fleet shows the hottest available CPU package or control sensor from coretemp, k10temp or zenpower. Temperatures are in °C. Missing readings appear as a dash. Each detected supported graphics card gets its own line, up to eight cards.

- AMD uses the driver’s GPU busy percentage and primary temperature sensor.
- NVIDIA uses nvidia-smi when installed. Querying it may wake a sleeping discrete GPU.
- Intel shows the estimated percentage of the sample spent outside the RC6 low-power state when the kernel exposes an enabled residency counter. Awake time includes idle time and can overestimate GPU work. Fleet leaves Intel GPU temperature out because a CPU package sensor cannot distinguish it.

The addresses above are reserved documentation examples. Replace them with your own addresses and keep hosts.json outside the repository.
