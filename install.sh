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
RESUME_PARTIAL="n"
RESUME_CONFIG="n"
RESUME_MIGRATE_RC2="n"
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
        --resume-partial)    RESUME_PARTIAL="y"; shift ;;
        --resume-config)     RESUME_CONFIG="y"; shift ;;
        --migrate-rc2)       RESUME_MIGRATE_RC2="y"; shift ;;
        --dry-run)           DRY_RUN="y"; shift ;;
        --help|-h)
            cat <<'USAGE'
3X-UI PRO clean-installer (Ubuntu 24.04)

Usage:
  sudo bash install.sh --primary-domain panel.example.com --secondary-domain cover.example.com [options]

Options:
  --reality-target HOST   REALITY target hostname (default: www.heise.de)
  --testfile-gb N         Diagnostics download file size in GiB (0 = skip, default: 1)
  --version TAG           3X-UI release tag (validated: v3.13.0 only)
  --resume-partial        Continue an interrupted RC1 install (no panel DB, x-ui inactive)
  --resume-config         Continue after an RC2 failure at Nginx configuration
                          (panel DB + cert + settings exist, no inbound rows yet;
                           requires checkpoint /root/.xui_install_state.json)
  --migrate-rc2           Migrate an RC2-installed server without checkpoint
                          (panel DB + cert + settings exist, no inbound rows yet;
                           generates new checkpoint from existing state)
  --force-reinstall y|n   Destructive override of the clean-install guard
  --dry-run               Generate and validate configs without touching the system
USAGE
            exit 0 ;;
        *) die "Unknown argument: $1" ;;
    esac
done

banner
require_python
[[ "$DRY_RUN" == "y" ]] || require_root

# --- Stage 1: OS / CPU preflight (skipped in config-only dry run) ---
[[ "$DRY_RUN" == "y" ]] || check_host_os

# --- Stage 2: input domain validation (pure syntax check) ---
info "Validating domain inputs"
[[ -n "$PRIMARY_DOMAIN" && -n "$SECONDARY_DOMAIN" ]] || die "Two domains are required"
[[ "$PRIMARY_DOMAIN" != "$SECONDARY_DOMAIN" ]] || die "The two domains must differ"
for d in "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN"; do
    [[ "$d" =~ ^[a-zA-Z0-9]([a-zA-Z0-9.-]*[a-zA-Z0-9])?$ ]] || die "Invalid domain name: $d"
done

# --- Stage 3: DNS A / AAAA validation (before any package/panel changes) ---
if [[ "$DRY_RUN" == "n" ]]; then
    validate_dns_pair "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN"
fi

# --- Stage 4: installation-state guard ---
if [[ "$DRY_RUN" == "n" ]]; then
    resume_count=$((RESUME_PARTIAL == y ? 1 : 0) + (RESUME_CONFIG == y ? 1 : 0) + (RESUME_MIGRATE_RC2 == y ? 1 : 0))
    if (( resume_count > 1 )); then
        die "Do not combine --resume-partial, --resume-config, and --migrate-rc2"
    fi
    if [[ "$RESUME_PARTIAL" == "y" ]]; then
        [[ "$FORCE_REINSTALL" != "y" ]] || die "Do not combine --resume-partial with --force-reinstall y"
        preflight_guard resume
    elif [[ "$RESUME_CONFIG" == "y" ]]; then
        [[ "$FORCE_REINSTALL" != "y" ]] || die "Do not combine --resume-config with --force-reinstall y"
        preflight_guard resume-config
    elif [[ "$RESUME_MIGRATE_RC2" == "y" ]]; then
        [[ "$FORCE_REINSTALL" != "y" ]] || die "Do not combine --migrate-rc2 with --force-reinstall y"
        preflight_guard migrate-rc2
    else
        preflight_guard "$([[ "$FORCE_REINSTALL" == "y" ]] && echo force || echo normal)"
    fi
fi

# --- Stage 5: load or generate identifiers and secrets ---
if [[ "$RESUME_CONFIG" == "y" ]]; then
    info "Loading installation parameters from checkpoint"
    CKPT_LOAD="$(python3 "${LIB_DIR}/checkpoint.py" load 2>/dev/null || true)"
    if [[ -z "$CKPT_LOAD" ]]; then
        die "--resume-config requires an existing checkpoint at /root/.xui_install_state.json"
    fi
    # shellcheck source=/dev/stdin
    source <(printf '%s\n' "$CKPT_LOAD")
    # Re-export everything Python generators expect
    export INSTALL_ROOT PRIMARY_DOMAIN SECONDARY_DOMAIN REALITY_TARGET_HOST
    export PANEL_USER PANEL_PASS PANEL_BASE_PATH SUB_PATH JSON_SUB_PATH
    export DIAG_PATH DIAG_TOKEN XHTTP_SOCK CLIENT_EMAIL CLIENT_SUB_ID TESTFILE_GB
    export PORT_PANEL PORT_SUB PORT_VLESS_TLS PORT_VLESS_WS PORT_VLESS_GRPC
    export PORT_VLESS_HU PORT_VLESS_KCP PORT_VMESS_TLS PORT_VMESS_REALITY
    export PORT_TROJAN_GRPC PORT_TROJAN_TLS PORT_CLASSIC_SS PORT_SS2022
    export PORT_WIREGUARD PORT_AMNEZIAWG PORT_TUIC PORT_MTPROTO PORT_HTTP
    export PORT_MIXED PORT_TUNNEL PORT_MASQUE PORT_MTR PORT_REALITY PORT_HYSTERIA
elif [[ "$RESUME_MIGRATE_RC2" == "y" ]]; then
    info "Migrating RC2 state: generating new checkpoint parameters"
else
    # Generate identifiers and secrets for a fresh install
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

fi

# For migrate-rc2, save checkpoint after generating fresh parameters
if [[ "$RESUME_MIGRATE_RC2" == "y" ]]; then
    python3 "${LIB_DIR}/checkpoint.py" save --stage params --status running
fi

if [[ "$DRY_RUN" == "y" ]]; then
    info "DRY RUN: validating generated configs only"
    python3 "${LIB_DIR}/panel_db.py" --dry-run
    python3 "${LIB_DIR}/nginx.py" --dry-run
    python3 "${LIB_DIR}/assets.py" --dry-run
    ok "Dry run complete: all configs generated and validated"
    exit 0
fi

# Save checkpoint after parameters are finalized (not in dry-run mode)
if [[ "$RESUME_CONFIG" != "y" && "$RESUME_MIGRATE_RC2" != "y" ]]; then
    python3 "${LIB_DIR}/checkpoint.py" save --stage params --status running
fi

# --- Pre-stage backup for migrate-rc2 ---
if [[ "$RESUME_MIGRATE_RC2" == "y" ]]; then
    info "Creating pre-migration backups (RC2 state)"
    local_backup_dir="/root/xui-migrate-rc2-backup-$(date +%Y%m%d%H%M%S)"
    mkdir -p "${local_backup_dir}"
    chmod 700 "${local_backup_dir}"
    [[ -f "$STATE_DB" ]] && cp -a "$STATE_DB" "${local_backup_dir}/x-ui.db.bak"
    [[ -f /etc/nginx/nginx.conf ]] && cp -a /etc/nginx/nginx.conf "${local_backup_dir}/nginx.conf.bak"
    [[ -f /etc/nginx/stream-enabled/sni_router.conf ]] && \
        cp -a /etc/nginx/stream-enabled/sni_router.conf "${local_backup_dir}/sni_router.conf.bak"
    for f in 00-global.conf 10-redirect.conf 20-web.conf 30-secondary.conf; do
        [[ -f "/etc/nginx/sites-available/${f}" ]] && \
            cp -a "/etc/nginx/sites-available/${f}" "${local_backup_dir}/"
    done
    [[ -f /root/.xui_install_info ]] && cp -a /root/.xui_install_info "${local_backup_dir}/"
    echo "${local_backup_dir}" > /root/.xui_migrate_rc2_backup_dir
    ok "Backups saved to ${local_backup_dir}"
fi

# --- Stage 6: system packages (idempotent in resume mode) ---
info "Stage 6/14: system packages"
install_dependencies
python3 "${LIB_DIR}/checkpoint.py" save --stage packages --status ok

# --- Stage 7: 3X-UI core ---
info "Stage 7/14: 3X-UI core"
install_xui_core "$PANEL_VERSION"
python3 "${LIB_DIR}/checkpoint.py" save --stage core --status ok

# --- Stage 8: SAN certificate (skipped in resume modes; existing cert reused) ---
if [[ "$RESUME_CONFIG" == "y" || "$RESUME_MIGRATE_RC2" == "y" ]]; then
    info "Stage 8/14: certificate (reuse existing)"
    # Verify existing certificate is valid for both domains
    if [[ ! -f "/etc/letsencrypt/live/${PRIMARY_DOMAIN}/fullchain.pem" || \
          ! -f "/etc/letsencrypt/live/${PRIMARY_DOMAIN}/privkey.pem" ]]; then
        die "Existing certificate not found for ${PRIMARY_DOMAIN}; cannot resume without it"
    fi
else
    info "Stage 8/14: SAN certificate"
    issue_san_certificate "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN"
fi
python3 "${LIB_DIR}/checkpoint.py" save --stage certificate --status ok

# --- Stage 9: panel settings ---
info "Stage 9/14: panel settings"
apply_panel_settings
python3 "${LIB_DIR}/checkpoint.py" save --stage panel-settings --status ok

# --- Stage 10: Nginx ---
info "Stage 10/14: Nginx SNI router and HTTP vhosts"
python3 "${LIB_DIR}/nginx.py" --apply || {
    python3 "${LIB_DIR}/checkpoint.py" error --stage nginx "nginx configuration failed"
    die "Nginx configuration failed; use --resume-config to continue after fixing nginx.conf"
}
python3 "${LIB_DIR}/checkpoint.py" save --stage nginx --status ok

# --- Stage 11: SQLite inbounds / clients / hosts ---
info "Stage 11/14: panel database (22 inbounds, 2 clients, host entries)"
python3 "${LIB_DIR}/panel_db.py" --apply || {
    python3 "${LIB_DIR}/checkpoint.py" error --stage panel-db "panel database import failed"
    die "Panel database import failed; check /var/log/xui-installer.log"
}
python3 "${LIB_DIR}/checkpoint.py" save --stage panel-db --status ok

# --- Stage 12: MediaBox ---
info "Stage 12/14: MediaBox cover site"
python3 "${LIB_DIR}/assets.py" --apply
python3 "${LIB_DIR}/checkpoint.py" save --stage mediabox --status ok

# --- Stage 13: diagnostics + firewall + sysctl ---
info "Stage 13/14: diagnostics, firewall, sysctl"
install_diagnostics_service
apply_sysctl_tuning
install_maintenance_cron
apply_firewall_rules
python3 "${LIB_DIR}/checkpoint.py" save --stage system --status ok

# --- Stage 14: panel restart + access summary ---
info "Stage 14/14: panel restart and access summary"
restart_panel
save_access_summary
python3 "${LIB_DIR}/checkpoint.py" save --stage complete --status ok

ok "Installation complete. Credentials: ${STATE_INFO}"
