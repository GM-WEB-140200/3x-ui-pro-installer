# Changelog

## v1.0.0-rc.3 — 2026-12-23

Fixes found during the second real installation attempt (RC2) on a clean Ubuntu 24.04 host.

### Fixed
- **Nginx stream module double-load:** `lib/nginx.py` `ensure_nginx_globals()` previously only checked `/etc/nginx/nginx.conf` for `load_module`, missing `/etc/nginx/modules-enabled/*.conf`. On Ubuntu 24.04 with `nginx-full`, `50-mod-stream.conf` already loads `ngx_stream_module.so`, causing `[emerg] module "ngx_stream_module" is already loaded`. The fix inspects all included config files, skips adding `load_module` if already present (via `modules-enabled` or `nginx.conf`), adds `worker_rlimit_nofile` and a single `stream {}` block only if missing, and creates a backup of `nginx.conf` before any change. Fully idempotent.
- **Nginx `-t` error handling:** Python traceback replaced with short diagnostic error + full stderr saved to `/var/log/xui-installer.log`. Installation does not claim success on Nginx failure.

### Added
- **`--resume-config` mode:** Continues an installation that failed at Nginx configuration (RC2 state). Requires a valid checkpoint (`/root/.xui_install_state.json`, mode `0600`). Verifies DB exists with zero rows, certificate valid with correct SAN, `x-ui`/`nginx` inactive, no unknown artifacts. Reuses existing certificate, re-applies panel settings from checkpoint, applies fixed Nginx config, imports 22 inbounds idempotently.
- **Checkpoint mechanism (`lib/checkpoint.py`):** Root-only state file (0600, directory 0700, atomic write via `os.replace`), schema versioning, per-stage save/load/verify, no secrets in logs.
- **Idempotent SQLite import (`lib/panel_db.py`):** `INSERT OR IGNORE` for inbounds/clients/hosts, full/empty/partial database detection, refuses partially filled databases, transactional with rollback.
- **Offline tests:** Nginx stream module deduplication (7 tests), checkpoint save/read/permissions (10 tests), SQL idempotency (3 tests).

### Changed
- `install.sh` restructured into 14 numbered stages with checkpoint saved after each stage.
- `--resume-partial` and `--resume-config` are mutually exclusive; neither can combine with `--force-reinstall y`.

## v1.0.0-rc.2 — 2026-12-23

Fixes found during the first real installation attempt on a clean Ubuntu 24.04 host.

### Fixed
- **DNS AAAA false positive:** `lib/certificates.sh` inverted the Python exit code in `socket.getaddrinfo()` and inspected only the first address, so IPv4-mapped `::ffff:x.x.x.x` from the system resolver was reported as a conflicting AAAA record. Replaced with `lib/dns_check.py`, which inspects all returned addresses with `ipaddress`, ignores IPv4-mapped entries, checks every A record against the server IPv4, lists genuine AAAA addresses in the error, and never suggests pointing AAAA to IPv4. No `dnsutils` dependency added.
- **Installation order:** DNS validation and installation-state guards now run before any apt package installation or 3X-UI core extraction, so a DNS error leaves the host unchanged.
- **Safe partial recovery:** added `--resume-partial`, which strictly verifies an interrupted RC1 state (no panel DB, no active `x-ui`, no certificates/generated configs/sites/credentials, only allowed core files) instead of bypassing `preflight_guard`. Core reinstallation is idempotent and logged.

### Added
- Offline automated tests for all DNS/AAAA scenarios, preflight/recovery state classification, 22-inbound SQL generation, checksums and secret scanning.
- Pinned-version enforcement (3X-UI v3.13.0 / Xray 26.12.22, no `latest`).

### Status
- Release candidate: full clean-OS integration and live protocol testing remain pending.

## v1.0.0-rc.1 — 2026-12-23

Initial clean-room release candidate.

First clean-room release, independently implemented under GPL-3.0.

### Architecture
- Modular Bash orchestrator (`install.sh`) with `lib/*.sh` system helpers and `lib/*.py` config generators.
- Deterministic 22-inbound construction with one universal client and a dedicated AmneziaWG peer.
- Single TCP/UDP-aware port allocator feeding both inbounds and UFW rules.

### Implemented
- 3X-UI + Xray-core clean installation, Nginx SNI router, Certbot SAN certificate for two domains.
- MediaBox original media catalogue and network diagnostics behind panel SSO.
- Classic Shadowsocks multi-user (`chacha20-poly1305`) and SS-2022 multi-user (`2022-blake3-aes-256-gcm`) as separate inbounds.
- REALITY PROXY protocol fix (`xver=0`), `flow_override`, AmneziaWG 3.1 obfuscation and peer setup.
- Clean-install guard against reinstalling over an existing panel; `--dry-run` config validation.

### Version policy
- Pinned to 3X-UI v3.13.0 with bundled Xray-core 26.12.22; refuses unvalidated versions instead of tracking `latest`.

### Verification
- Dry-run generation and syntax checks for all shell/Python modules.
- Behavioral compatibility with previously validated protocols, SIP022 links, TCP/UDP port allocation and Shadowsocks regression cases.
