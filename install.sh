#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# 3X-UI PRO clean-room installer (GPL-3.0)
# Independent implementation for a clean Ubuntu 24.04 host.
# ---------------------------------------------------------------------------
set -euo pipefail

INSTALL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB_DIR="${INSTALL_ROOT}/lib"

# shellcheck source=lib/core.sh
source "${LIB_DIR}/core.sh"
# shellcheck source=lib/ports.sh
source "${LIB_DIR}/ports.sh"
# shellcheck source=lib/packages.sh
source "${LIB_DIR}/packages.sh"
# shellcheck source=lib/certificates.sh
source "${LIB_DIR}/certificates.sh"
# shellcheck source=lib/diagnostics.sh
source "${LIB_DIR}/diagnostics.sh"
# shellcheck source=lib/firewall.sh
source "${LIB_DIR}/firewall.sh"
# shellcheck source=lib/system.sh
source "${LIB_DIR}/system.sh"

PRIMARY_DOMAIN=""
SECONDARY_DOMAIN=""
REALITY_TARGET_HOST="www.heise.de"
TESTFILE_GB="1"
FORCE_REINSTALL="n"
DRY_RUN="n"
PANEL_VERSION=""

while (($#)); do
    case "$1" in
        --primary-domain)    PRIMARY_DOMAIN="$2"; shift 2 ;;
        --secondary-domain)  SECONDARY_DOMAIN="$2"; shift 2 ;;
        --reality-target)    REALITY_TARGET_HOST="$2"; shift 2 ;;
        --testfile-gb)       TESTFILE_GB="$2"; shift 2 ;;
        --version)           PANEL_VERSION="$2"; shift 2 ;;
        --force-reinstall)   FORCE_REINSTALL="$2"; shift 2 ;;
        --dry-run)           DRY_RUN="y"; shift ;;
        --help|-h)
            cat <<'USAGE'
3X-UI PRO clean-installer (Ubuntu 24.04)

Usage:
  sudo bash install.sh --primary-domain panel.example.com --secondary-domain cover.example.com [options]

Options:
  --reality-target HOST   REALITY target hostname (default: www.heise.de)
  --testfile-gb N         Diagnostics download file size in GiB (0 = skip, default: 1)
  --version TAG           Pin 3X-UI release tag
  --force-reinstall y|n   Override clean-install guard (destructive)
  --dry-run               Generate and validate configs without touching the system
USAGE
            exit 0 ;;
        *) die "Unknown argument: $1" ;;
    esac
done

banner
require_python
[[ "$DRY_RUN" == "y" ]] || require_root

if [[ "$DRY_RUN" == "n" ]]; then
    preflight_guard "$FORCE_REINSTALL"
fi

info "Validating domain inputs"
[[ -n "$PRIMARY_DOMAIN" && -n "$SECONDARY_DOMAIN" ]] || die "Two domains are required"
[[ "$PRIMARY_DOMAIN" != "$SECONDARY_DOMAIN" ]] || die "The two domains must differ"

# Generate identifiers and secrets
PANEL_USER="$(rand_token 12)"
PANEL_PASS="$(rand_token 14)"
PANEL_BASE_PATH="/$(rand_token 12)/"
SUB_PATH="/$(rand_token 12)/"
JSON_SUB_PATH="/$(rand_token 12)"
DIAG_PATH="/net-$(rand_token 14)/"
DIAG_TOKEN="$(rand_token 20)"
XHTTP_SOCK="/dev/shm/xui_stream_$(rand_token 8).sock"
CLIENT_EMAIL="media@${PRIMARY_DOMAIN}"
CLIENT_SUB_ID="$(rand_token 16)"

# Allocate every port through a single TCP/UDP-aware allocator
info "Allocating unique TCP/UDP ports"
allocate_port PORT_PANEL
allocate_port PORT_SUB
allocate_port PORT_VLESS_TLS
allocate_port PORT_VLESS_WS
allocate_port PORT_VLESS_GRPC
allocate_port PORT_VLESS_HU
allocate_port PORT_VLESS_KCP udp
allocate_port PORT_VMESS_TLS
allocate_port PORT_VMESS_REALITY
allocate_port PORT_TROJAN_GRPC
allocate_port PORT_TROJAN_TLS
allocate_port PORT_CLASSIC_SS
allocate_port PORT_SS2022
allocate_port PORT_WIREGUARD udp
allocate_port PORT_AMNEZIAWG udp
allocate_port PORT_TUIC udp
allocate_port PORT_MTPROTO
allocate_port PORT_HTTP
allocate_port PORT_MIXED
allocate_port PORT_TUNNEL
allocate_port PORT_MASQUE udp
allocate_port PORT_MTR
PORT_REALITY=8443
PORT_HYSTERIA=443

export INSTALL_ROOT PRIMARY_DOMAIN SECONDARY_DOMAIN REALITY_TARGET_HOST
export PANEL_USER PANEL_PASS PANEL_BASE_PATH SUB_PATH JSON_SUB_PATH
export DIAG_PATH DIAG_TOKEN XHTTP_SOCK CLIENT_EMAIL CLIENT_SUB_ID TESTFILE_GB
export PORT_PANEL PORT_SUB PORT_VLESS_TLS PORT_VLESS_WS PORT_VLESS_GRPC
export PORT_VLESS_HU PORT_VLESS_KCP PORT_VMESS_TLS PORT_VMESS_REALITY
export PORT_TROJAN_GRPC PORT_TROJAN_TLS PORT_CLASSIC_SS PORT_SS2022
export PORT_WIREGUARD PORT_AMNEZIAWG PORT_TUIC PORT_MTPROTO PORT_HTTP
export PORT_MIXED PORT_TUNNEL PORT_MASQUE PORT_MTR PORT_REALITY PORT_HYSTERIA

if [[ "$DRY_RUN" == "y" ]]; then
    info "DRY RUN: validating generated configs only"
    python3 "${LIB_DIR}/panel_db.py" --dry-run
    python3 "${LIB_DIR}/nginx.py" --dry-run
    python3 "${LIB_DIR}/assets.py" --dry-run
    ok "Dry run complete: all configs generated and validated"
    exit 0
fi

check_host_os
install_dependencies
install_xui_core "$PANEL_VERSION"
validate_dns_pair "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN"
issue_san_certificate "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN"
apply_panel_settings
python3 "${LIB_DIR}/nginx.py" --apply
python3 "${LIB_DIR}/panel_db.py" --apply
python3 "${LIB_DIR}/assets.py" --apply
install_diagnostics_service
apply_sysctl_tuning
install_maintenance_cron
apply_firewall_rules
restart_panel
save_access_summary

ok "Installation complete. Credentials: /root/.xui_install_info"
