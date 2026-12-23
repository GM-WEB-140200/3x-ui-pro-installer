# Changelog

## v1.0.0 — 2026-12-23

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
