# Changelog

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
