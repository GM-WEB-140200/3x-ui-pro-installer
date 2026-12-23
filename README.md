# 3X-UI PRO — Clean-Room Installer

Independent, clean-room installation script for **3X-UI** on **Ubuntu 24.04**, creating 22 protocol inbounds, a universal client with subscription, the MediaBox cover site, SNI-based Nginx routing and network diagnostics.

Licensed under **GPL-3.0**. No code or assets were copied from `mozaroc/3x-ui-pro`.

## Requirements

- **OS:** Ubuntu 24.04 x86_64 (clean installation only, root access).
- **RAM:** ≥ 1.5 GiB recommended; 2 GiB total swap on smaller VPS.
- **Disk:** ≥ 10 GB free (diagnostics speed-test file defaults to 1 GiB).
- **Network:** ports 22, 80, 443/TCP, 443/UDP open; outbound HTTPS to GitHub and Let's Encrypt.
- **CPU:** real CPU model exposed (QEMU-emulated CPU is rejected).
- **DNS:** two distinct domain names with A records pointing to the server IPv4 and **no conflicting genuine AAAA records**. IPv4-mapped addresses (`::ffff:x.x.x.x`) returned by the system resolver are ignored, not treated as AAAA. If the host has a real global IPv6 address, an AAAA pointing to it is permitted. If a genuine AAAA record points elsewhere, remove it — never point AAAA to an IPv4 address.

DNS validation runs **before** any package or panel installation: a DNS failure leaves the host unchanged.

The installer refuses to run if an existing 3X-UI installation is detected (`/etc/x-ui/x-ui.db`, `x-ui.service`, `/usr/local/x-ui`, `/usr/bin/x-ui`).

## Usage

### Normal clean installation

```bash
sudo bash install.sh \
  --primary-domain panel.example.com \
  --secondary-domain cover.example.com
```

Replace the domains with your own two A records pointing to the server IPv4.

### Continue an interrupted RC1 installation

If RC1 stopped during DNS validation after installing packages and unpacking the 3X-UI core (no panel database, `x-ui` inactive), use the explicit recovery mode:

```bash
sudo bash install.sh \
  --primary-domain panel.example.com \
  --secondary-domain cover.example.com \
  --resume-partial
```

`--resume-partial` is **not** `--force-reinstall y`. It verifies that `/etc/x-ui/x-ui.db` and the panel state directory do not exist, `x-ui` is not active, no certificates/generated configs/sites/credentials exist, and that only allowed core-extraction artifacts are present. If the panel database, an active panel, certificates or any unknown artifact are found, recovery aborts without deleting anything. Core reinstallation is idempotent and logged. Do not use `--force-reinstall y` as a recovery shortcut — it bypasses the guard and is intended only for deliberate destructive reinstalls.

### Continue after an RC2 failure at Nginx configuration

If RC2 stopped at `nginx -t` (stream module double-load error) after the panel core, certificate, and settings were already applied, use the config recovery mode:

```bash
sudo bash install.sh \
  --primary-domain panel.example.com \
  --secondary-domain cover.example.com \
  --resume-config
```

`--resume-config` requires a valid checkpoint (`/root/.xui_install_state.json`, mode `0600`) saved by RC2. It verifies:
- Ubuntu 24.04 and root;
- A/AAAA DNS for both domains;
- 3X-UI v3.13.0 and Xray 26.12.22;
- existing SAN certificate covering both domains;
- `x-ui` and `nginx` are not active;
- SQLite schema exists with zero inbound/client/host rows;
- existing Nginx configs match installer templates;
- no unknown configuration files or user data.

It then reuses the existing certificate, re-applies panel settings from the checkpoint, applies the fixed Nginx configuration, imports 22 inbounds and clients into SQLite, and completes MediaBox, diagnostics, firewall, and panel restart. It does **not** reissue the certificate and does **not** delete any existing data.

`--resume-config` is **not** `--force-reinstall y`.

### Migrate an RC2-installed server without checkpoint

If RC2 was used to install the server but no checkpoint was saved (RC2 did not create one), use the migration mode:

```bash
sudo bash install.sh \
  --primary-domain panel.example.com \
  --secondary-domain cover.example.com \
  --migrate-rc2
```

`--migrate-rc2` is for servers where RC2 completed core installation, certificate issuance, and panel settings, but failed at Nginx configuration and left no checkpoint. It verifies:
- Ubuntu 24.04 and root;
- A/AAAA DNS for both domains;
- 3X-UI v3.13.0 and Xray 26.12.22;
- existing SAN certificate covering both domains;
- `x-ui` and `nginx` are not active;
- SQLite schema exists with zero inbound/client/host rows;
- existing Nginx configs match installer templates;
- no checkpoint exists (migrate-rc2 is for servers without checkpoint).

It then generates new installation parameters, creates a checkpoint, backs up existing files, re-applies panel settings, fixes the Nginx configuration (removing the duplicate stream module load), imports 22 inbounds and clients into SQLite, and completes MediaBox, diagnostics, firewall, and panel restart. The existing certificate is **reused**, not reissued.

`--migrate-rc2` is **not** `--force-reinstall y`.

| Option | Default | Description |
|---|---|---|
| `--primary-domain` | required | Panel, MediaBox and subscription domain |
| `--secondary-domain` | required | Second domain in the SAN TLS certificate |
| `--reality-target HOST` | `www.heise.de` | REALITY camouflage target (TLS 1.3 + h2, non-CDN) |
| `--testfile-gb N` | `1` | Diagnostics download file size in GiB (`0` skips it) |
| `--version TAG` | `v3.13.0` | 3X-UI release tag (only the validated version is accepted) |
| `--force-reinstall y` | `n` | Override the clean-install guard (destructive) |
| `--resume-config` | off | Continue after RC2 failure at Nginx configuration (requires checkpoint) |
| `--migrate-rc2` | off | Migrate RC2-installed server without checkpoint (generates new checkpoint) |
| `--dry-run` | off | Generate and validate all configs without touching the system |

On completion the panel URL, username, password and subscription URLs are printed and saved to `/root/.xui_install_info` (mode `600`). Never publish that file.

## Supported versions (pinned)

| Component | Validated version |
|---|---|
| Ubuntu | 24.04 LTS |
| 3X-UI | **v3.13.0** |
| Xray-core (bundled) | **26.12.22** |

The installer does **not** follow `latest`. It pins 3X-UI `v3.13.0` and checks the bundled Xray version at install time, aborting with a clear error if a different version is present. Newer panel releases may change the SQLite schema, API or JSON configuration format; upgrade support requires re-validation.

## Architecture

| File | Responsibility |
|---|---|
| `install.sh` | CLI parsing, secret generation, orchestration |
| `lib/core.sh` | logging, entropy, OS and preflight guards |
| `lib/ports.sh` | unique port allocation with simultaneous TCP+UDP checks |
| `lib/packages.sh` | apt dependencies and official 3X-UI release installation |
| `lib/certificates.sh` | DNS A/AAAA validation, SAN certificate via Certbot |
| `lib/nginx.py` | SNI stream router, HTTP vhosts, proxy fragments |
| `lib/panel_db.py` | 22 inbound definitions, client records, SQLite import |
| `lib/assets.py` | original MediaBox site and diagnostics page/API |
| `lib/diagnostics.sh` | diagnostics systemd unit and download test files |
| `lib/firewall.sh` | UFW rules from the allocator's TCP/UDP lists |
| `lib/system.sh` | sysctl/BBR, cron, restart, access summary |
| `lib/checkpoint.py` | root-only checkpoint (0600) for safe stage-by-stage resumption |
| `lib/dns_check.py` | DNS A/AAAA validation: genuine IPv6, IPv4-mapped ignored |

## Installation stages (with checkpoint)

1. Root/OS preflight — Ubuntu 24.04, real CPU model, root
2. Domain/DNS validation — A records match server IPv4, no conflicting AAAA
3. State guard — clean install, `--resume-partial`, `--resume-config`, or `--migrate-rc2`
4. Packages — idempotent apt dependency installation
5. Core — 3X-UI v3.13.0 + Xray 26.12.22 (version-checked)
6. Certificate — SAN Let's Encrypt (skipped in resume modes; existing reused)
7. Panel settings — username, password, base path, certificate files
8. Nginx — SNI stream router + HTTP vhosts (stream module deduped)
9. SQLite — 22 inbounds, 2 clients, host entries (idempotent, transactional)
10. MediaBox — original cover site
11. Diagnostics — MTR + download test API
12. Firewall/sysctl — UFW rules, BBR, sysctl tuning
13. Panel restart — x-ui and nginx started
14. Access summary — `/root/.xui_install_info` (mode 0600)

A checkpoint (`/root/.xui_install_state.json`, mode `0600`) is saved after each completed stage. On failure, the installer exits with a diagnostic message and preserves the checkpoint for safe resumption.

1. Root/OS preflight — Ubuntu 24.04, real CPU model, root
2. Domain/DNS validation — A records match server IPv4, no conflicting AAAA
3. State guard — clean install, `--resume-partial`, or `--resume-config`
4. Packages — idempotent apt dependency installation
5. Core — 3X-UI v3.13.0 + Xray 26.12.22 (version-checked)
6. Certificate — SAN Let's Encrypt (skipped in `--resume-config`; existing reused)
7. Panel settings — username, password, base path, certificate files
8. Nginx — SNI stream router + HTTP vhosts (stream module deduped)
9. SQLite — 22 inbounds, 2 clients, host entries (idempotent)
10. MediaBox — original cover site
11. Diagnostics — MTR + download test API
12. Firewall/sysctl — UFW rules, BBR, sysctl tuning
13. Panel restart — x-ui and nginx started
14. Access summary — `/root/.xui_install_info` (mode 0600)

A checkpoint (`/root/.xui_install_state.json`, mode `0600`) is saved after each completed stage. On failure, the installer exits with a diagnostic message and preserves the checkpoint for safe resumption.

## 22 inbound protocols

1. VLESS REALITY TCP (XTLS-Vision, 443 via Nginx PROXY protocol)
2. VLESS TLS TCP
3. VLESS WebSocket
4. VLESS gRPC
5. VLESS HTTPUpgrade
6. VLESS XHTTP (Unix domain socket)
7. VLESS mKCP (UDP)
8. VMess TLS TCP
9. VMess REALITY TCP
10. Trojan gRPC
11. Trojan TLS TCP
12. Classic Shadowsocks (`chacha20-poly1305`, multi-user)
13. Shadowsocks 2022 (`2022-blake3-aes-256-gcm`, multi-user)
14. WireGuard (Xray-native, UDP)
15. AmneziaWG 3.1 (embedded userspace device, UDP)
16. Hysteria2 (UDP 443, HTTP/3 masquerade)
17. TUIC v5 (in-process sidecar, UDP)
18. MTProto Telegram (`mtg` FakeTLS)
19. HTTP Proxy (accounts)
20. Mixed SOCKS/HTTP (accounts)
21. Dokodemo-door / Tunnel (TCP+UDP)
22. MASQUE CONNECT-IP (HTTP/3)

## Universal subscription

One client identity (`media@<primary-domain>`) is linked to all compatible inbounds with a single `subId`. The raw subscription exposes 17 link-based entries (`vless://`, `vmess://`, `trojan://`, two `ss://`, `hysteria2://`, `tuic://`, `masque://`, `tg://`). A dedicated AmneziaWG peer client uses the `10.8.1.0/24` tunnel subnet.

### Shadowsocks design

- **Classic SS:** Xray 26.x requires a non-empty per-client `method`; an empty `clients: []` array causes `failed to match an user`.
- **SS-2022:** top-level `method` + server key, per-client user key with **empty per-client method** (Xray rejects with `users must have empty method`). The Xray client uses `ServerKey:UserKey`; 3X-UI's SIP022 generator emits `ss://2022-blake3-aes-256-gcm:<ServerKey>:<UserKey>@host:port` with percent-encoded components.

### REALITY and AmneziaWG requirements

- `realitySettings.xver` is `0` when `tcpSettings.acceptProxyProtocol: true` is used behind Nginx PROXY protocol; `xver: 1` breaks REALITY authentication. `flow_override='xtls-rprx-vision'` is set for VLESS REALITY and VLESS TLS.
- AmneziaWG 3.1 with `headerProtectionKey` requires `S3 ≥ 12` and `S4 ≥ 12` (this implementation uses 20 and 15) and a peer entry inside the inbound `settings.clients`.

## MediaBox and diagnostics

MediaBox is an original self-contained HTML/CSS/JS media catalogue (dark theme, filters by movies/series/anime, search, ratings, mobile layout, zero external CDNs or trackers). The diagnostics page (MTR + download check) sits behind the panel session via SSO cookie.

## Known limitations

- `2022-blake3-chacha20-poly1305` multi-user is unsupported by Xray (`only blake3-aes-*-gcm methods are supported`).
- Xray 26.12.x uses flat outbound `settings` (`address`/`port`/`id` at top level); older client apps must be updated.
- VLESS mKCP plaintext to a public IP may be refused by client-side security policy.
- WireGuard, AmneziaWG, TUIC and MTProto require compatible external client applications; their server-side listeners and client records are generated automatically.
- Single-run clean installer: no in-place upgrade/migration path.

## Testing and troubleshooting

**Status: release candidate.** Offline validation covers DNS A/AAAA scenarios, preflight/partial-recovery state classification, 22-inbound SQL generation on a mock schema, shell/Python syntax, `--dry-run` config generation, provenance, secret scanning and `SHA256SUMS`. Full clean-OS integration and live network/protocol testing of this clean-room codebase are **still required** before stable `v1.0.0`; `tests/ss_behavior.sh` is a live Xray test suite intended to run on a separate disposable Ubuntu 24.04 host.

| Symptom | Action |
|---|---|
| `Existing 3X-UI installation detected` | Clean OS required; back up before using `--force-reinstall y` |
| Certbot fails | Verify both A records and absence of AAAA, ensure port 80 is free |
| `failed to match an user` | Classic SS must have non-empty `clients` with per-client `method` |
| `users must have empty method` | Remove per-client `method` on SS-2022 |
| REALITY handshake fails | Check `xver=0`, `acceptProxyProtocol`, `flow_override` |
| AmneziaWG port not bound | Check `s3/s4`, `headerProtectionKey`, `settings.clients` |
| Panel unreachable | `journalctl -u x-ui -n 100`, `nginx -t`, `ufw status` |

See `THIRD_PARTY_NOTICES.md` and `CHANGELOG.md`.
