# Fleet

Click the server stack in the Omarchy bar to compare Linux machines on your LAN or tailnet. Each row shows CPU, GPU, temperatures, memory, root filesystem usage and incoming/outgoing traffic. Expand **Other devices** to see Tailscale peers and IPv4 neighbors known to the local kernel.

## Install

Run `./install.sh --section right` on an Omarchy desktop with Python 3, OpenSSH, coreutils and iproute2. Install the Tailscale CLI for tailnet discovery. Run the same command after pulling updates. The installer copies the widget into your Omarchy plugins directory and adds it to the bar.

When an upgrade changes BarWidget.qml, the installer restarts the Omarchy shell to clear cached QML. This briefly reloads the desktop bar and panels.

## Settings

Use Fleet’s widget settings in Omarchy or run these commands to enable GPU readings and show all mounted local disks.

```sh
omarchy bar set io.github.gabrielforster.fleet gpu on
omarchy bar set io.github.gabrielforster.fleet disk all
omarchy bar set io.github.gabrielforster.fleet intervalSeconds 8 --json
omarchy bar set io.github.gabrielforster.fleet closedIntervalSeconds 60 --json
```

- Fleet polls every eight seconds while open (`intervalSeconds`) and every 60 seconds while closed (`closedIntervalSeconds`). Each setting accepts 5 to 3600 seconds. Set both to the same value for a fixed schedule.
- GPU accepts `on` (default) or `off`. Turning it off skips GPU queries on every host, including nvidia-smi. CPU temperatures remain independent.
- Disk accepts `none` (skip disk queries), `root` (default, only /), or `all` (root and mounted local block-backed filesystems). The same settings apply across all monitored hosts. Changes apply on the next scheduled sample.
- In all mode, Fleet shows up to 32 accessible filesystems with printable mount paths up to 128 characters long. It groups bind mounts and RAID aliases by device and Btrfs subvolumes by backing source. It prefers / and then shorter full mount paths. Unmounted drives, network shares, memory-backed mounts and container overlays are excluded from additional gauges.

## Remote hosts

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

Fleet starts polling when the widget loads and continues with the popup closed. All monitors share one collector and the latest snapshot in memory. Opening Fleet on any monitor displays cached data immediately. Switching intervals starts a new countdown without requesting data. Closing the last popup switches back to the closed interval. The timestamp shows when the last snapshot finished. Slow requests skip overlapping ticks.

Pause stops polling across monitors until you resume or the widget reloads. An in-flight request can finish. Resume starts a fresh sample immediately. Background SSH sessions and GPU queries can affect power use, especially on laptops. Increase the interval or turn off GPU monitoring to reduce the impact.

Each snapshot runs the bundled sample.py locally and streams it over SSH to each configured host in parallel. Remote machines need Python 3 and readable Linux procfs. No root, remote installation or new listening port is required. SSH runs in batch mode with strict host key checking. Discovered devices never become SSH targets automatically.

- CPU and network rates use a 600 ms sample. Network rates count host traffic across interfaces, skipping loopback and common container and tunnel prefixes. Unusual virtual interfaces can double-count traffic. These are host totals, including traffic unrelated to Tailscale.
- Memory uses MemAvailable. Each disk gauge uses statvfs and rounds up like df. Used blocks are total minus free blocks. The percentage is used divided by the sum of used blocks and blocks available to ordinary users. A rounded 100% can still have a small amount of available space.
- Tailscale online status comes from the local daemon. LAN discovery reads the IPv4 neighbor cache on physical interfaces. Reachable means recently confirmed by the kernel. Cached entries can be offline. Devices missing from the cache may be absent entirely.
- Phones and other devices without SSH and Linux procfs show presence only. Per-device internet usage for the entire LAN would require telemetry from the router.

Run `python3 -I fleet.py --gpu on --disk all` to inspect one snapshot, including device addresses. For an unavailable row, verify the SSH alias, host key and remote Python interpreter. Run `python3 -m unittest discover -s tests` and `omarchy plugin validate "$PWD"` to check the project. In an Omarchy session, run `tests/polling.sh` to verify that repeated opens reuse a background snapshot with a mock collector.

## Sensors

Fleet shows the hottest available CPU package or control sensor from coretemp, k10temp or zenpower. Temperatures are in °C. Missing readings appear as a dash. Each detected supported graphics card gets its own line, up to eight cards.

- AMD uses the driver’s GPU busy percentage and primary temperature sensor.
- NVIDIA uses nvidia-smi when installed. Querying it may wake a sleeping discrete GPU.
- Intel shows the estimated percentage of the sample spent outside the RC6 low-power state when the kernel exposes an enabled residency counter. Awake time includes idle time and can overestimate GPU work. Fleet leaves Intel GPU temperature out because a CPU package sensor cannot distinguish it.

The addresses above are reserved documentation examples. Replace them with your own addresses and keep hosts.json outside the repository.
