#!/usr/bin/env bash
# Logging, entropy, OS checks and installation-state guards.
# State paths can be overridden via XUI_STATE_* env vars for offline tests.

RED=$'\033[1;41m'
BLUE=$'\033[1;34m'
GREEN=$'\033[1;42m'
RESET=$'\033[0m'

log()  { echo "${BLUE}[*]${RESET} $*"; }
info() { log "$@"; }
ok()   { echo "${GREEN}[+]${RESET} $*"; }
fail() { echo "${RED}[!]${RESET} $*" >&2; }
die()  { fail "$*"; exit 1; }

banner() {
    echo
    log "3X-UI PRO clean-room installer (GPL-3.0)"
    echo
}

require_root() {
    (( EUID == 0 )) || die "Run as root: sudo bash $0"
}

require_python() {
    command -v python3 >/dev/null 2>&1 || die "python3 is required"
}

rand_token() {
    local len="$1"
    head -c 4096 /dev/urandom | tr -dc 'a-zA-Z0-9' | head -c "$len"
}

rand_b64_key() {
    openssl rand -base64 32 | tr -d '\n'
}

public_ipv4() {
    ip -4 route get 8.8.8.8 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1
}

check_host_os() {
    local id version
    id="$(grep -oP '(?<=^ID=).+' /etc/os-release | tr -d '"')"
    version="$(grep -oP '(?<=^VERSION_ID=")[^"]+' /etc/os-release)"
    [[ "$id" == "ubuntu" && "$version" == "24.04" ]] || die "This release targets Ubuntu 24.04 (found ${id} ${version})"
    local cpu
    cpu="$(grep -m1 'model name' /proc/cpuinfo || true)"
    [[ "$cpu" != *QEMU* ]] || die "QEMU CPU detected; expose the host CPU model first"
}

STATE_DB_DIR="${XUI_STATE_DB_DIR:-/etc/x-ui}"
STATE_DB="${XUI_STATE_DB:-${STATE_DB_DIR}/x-ui.db}"
STATE_UNIT="${XUI_STATE_UNIT:-/etc/systemd/system/x-ui.service}"
STATE_CORE="${XUI_STATE_CORE:-/usr/local/x-ui}"
STATE_CLI="${XUI_STATE_CLI:-/usr/bin/x-ui}"
STATE_CERT_ROOT="${XUI_STATE_CERT_ROOT:-/etc/letsencrypt/live}"
STATE_NGINX_CONF="${XUI_STATE_NGINX_CONF:-/etc/nginx/stream-enabled/sni_router.conf}"
STATE_SITE_DIR="${XUI_STATE_SITE_DIR:-/var/www/mediabox}"
STATE_DIAG_DIR="${XUI_STATE_DIAG_DIR:-/var/www/netdiag}"
STATE_DIAG_UNIT="${XUI_STATE_DIAG_UNIT:-/etc/systemd/system/xui-diag.service}"
STATE_SUBPAGE="${XUI_STATE_SUBPAGE:-/var/www/subpage}"
STATE_INFO="${XUI_STATE_INFO:-/root/.xui_install_info}"
STATE_CHECKPOINT="${XUI_STATE_CHECKPOINT:-/root/.xui_install_state.json}"
STATE_NGINX_MAIN="${XUI_STATE_NGINX_MAIN:-/etc/nginx/nginx.conf}"

# Allowed top-level entries of a partial 3X-UI core extraction.
ALLOWED_CORE_ENTRIES="x-ui x-ui.sh bin x-ui.service.debian x-ui.service.arch x-ui.service.rhel LICENSE README.md"

panel_is_active() {
    [[ "${XUI_PANEL_ACTIVE:-}" == "1" ]] && return 0
    systemctl is-active --quiet x-ui 2>/dev/null && return 0
    pgrep -f '/usr/local/x-ui/x-ui' >/dev/null 2>&1 && return 0
    return 1
}

nginx_is_active() {
    systemctl is-active --quiet nginx 2>/dev/null && return 0
    pgrep -x nginx >/dev/null 2>&1 && return 0
    return 1
}

check_core_version() {
    local cli="${STATE_CLI}"
    [[ -x "$cli" ]] || return 1
    local ver
    ver="$("$cli" -V 2>/dev/null || "$cli" version 2>/dev/null || true)"
    echo "$ver" | grep -q 'v3\.13\.0'
}

check_xray_version() {
    local core="${STATE_CORE}/bin/xray-linux-$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')"
    [[ -x "$core" ]] || return 1
    local ver
    ver="$("$core" version 2>/dev/null | grep -oP 'Xray \K[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
    [[ "$ver" == "26.12.22" ]]
}

check_certificate_valid() {
    local primary="$1" secondary="$2"
    local cert_dir="${STATE_CERT_ROOT}/${primary}"
    [[ -f "${cert_dir}/fullchain.pem" ]] || return 1
    [[ -f "${cert_dir}/privkey.pem" ]] || return 1

    local expiry_not_after
    expiry_not_after="$(openssl x509 -in "${cert_dir}/fullchain.pem" -noout -enddate 2>/dev/null \
        | sed 's/notAfter=//' || true)"
    [[ -n "$expiry_not_after" ]] || return 1

    local expiry_epoch
    expiry_epoch="$(date -d "$expiry_not_after" +%s 2>/dev/null || true)"
    local now_epoch
    now_epoch="$(date +%s)"
    [[ -n "$expiry_epoch" && "$expiry_epoch" -gt "$now_epoch" ]] || return 1

    local san
    san="$(openssl x509 -in "${cert_dir}/fullchain.pem" -noout -ext subjectAltName 2>/dev/null || true)"
    echo "$san" | grep -q "$primary" || return 1
    echo "$san" | grep -q "$secondary" || return 1
    return 0
}

check_sqlite_empty() {
    [[ -f "$STATE_DB" ]] || return 1
    for table in inbounds clients hosts client_inbounds; do
        local cnt
        cnt="$(sqlite3 "$STATE_DB" "SELECT COUNT(*) FROM ${table};" 2>/dev/null || echo "-1")"
        [[ "$cnt" == "0" ]] || return 1
    done
    return 0
}

check_known_nginx_files() {
    local expected=(
        "$STATE_NGINX_CONF"
        "/etc/nginx/sites-available/00-global.conf"
        "/etc/nginx/sites-available/10-redirect.conf"
        "/etc/nginx/sites-available/20-web.conf"
        "/etc/nginx/sites-available/30-secondary.conf"
    )
    local f
    for f in "${expected[@]}"; do
        [[ -f "$f" ]] || die "Expected Nginx config missing: ${f}"
    done
}

verify_migrate_rc2_state() {
    local primary="$1" secondary="$2"
    local ckpt="${STATE_CHECKPOINT:-/root/.xui_install_state.json}"
    local problems=()

    [[ -f "$STATE_DB" ]] || problems+=("panel database missing: ${STATE_DB}")
    [[ -f "$ckpt" ]] && \
        problems+=("checkpoint already exists; migrate-rc2 is for servers without checkpoint")

    nginx_is_active && problems+=("nginx is active; refusing migration")
    panel_is_active && problems+=("x-ui is active; refusing migration")

    check_core_version || problems+=("3X-UI version is not v3.13.0")
    check_xray_version || problems+=("Xray version is not 26.12.22")
    check_certificate_valid "$primary" "$secondary" || problems+=("certificate invalid or missing")
    check_sqlite_empty || problems+=("sqlite not empty")
    check_known_nginx_files || problems+=("missing nginx config files")

    if (( ${#problems[@]} )); then
        fail "Unsafe migrate-rc2 state:"
        local p
        for p in "${problems[@]}"; do echo "  - $p" >&2; done
        return 1
    fi
    log "Verified migrate-rc2 preconditions: DB empty, cert valid, services inactive, configs present"
    return 0
}

# Print a human-readable list of detected installation artifacts.
detect_artifacts() {
    local item
    for item in \
        "db:${STATE_DB}" \
        "unit:${STATE_UNIT}" \
        "core:${STATE_CORE}" \
        "cli:${STATE_CLI}" \
        "nginx:${STATE_NGINX_CONF}" \
        "site:${STATE_SITE_DIR}" \
        "diag:${STATE_DIAG_DIR}" \
        "diag_unit:${STATE_DIAG_UNIT}" \
        "subpage:${STATE_SUBPAGE}" \
        "info:${STATE_INFO}"; do
        [[ -e "${item#*:}" ]] && echo "${item}"
    done
    if [[ -d "$STATE_CERT_ROOT" ]]; then
        local found
        found="$(find "$STATE_CERT_ROOT" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | head -1)"
        [[ -n "$found" ]] && echo "certs:${STATE_CERT_ROOT}"
    fi
    if [[ -d "$STATE_DB_DIR" ]]; then
        local extra
        extra="$(find "$STATE_DB_DIR" -mindepth 1 -maxdepth 1 2>/dev/null | head -1)"
        [[ -n "$extra" ]] && echo "dbdir:${STATE_DB_DIR}"
    fi
}

# Strict validation of an interrupted RC1 installation:
# only core files, systemd unit and CLI may exist; no DB, no active process,
# no certificates, no generated configs/sites, no unknown core files.
verify_partial_state() {
    local problems=() entry allowed found

    [[ -e "$STATE_DB" ]] && problems+=("panel database exists: ${STATE_DB}")
    [[ -d "$STATE_DB_DIR" ]] && problems+=("panel state directory exists: ${STATE_DB_DIR}")
    panel_is_active && problems+=("x-ui process or service is active")
    [[ -d "$STATE_CERT_ROOT" ]] && [[ -n "$(find "$STATE_CERT_ROOT" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | head -1)" ]] \
        && problems+=("TLS certificates exist: ${STATE_CERT_ROOT}")
    for item in "$STATE_NGINX_CONF" "$STATE_SITE_DIR" "$STATE_DIAG_DIR" "$STATE_DIAG_UNIT" "$STATE_SUBPAGE" "$STATE_INFO"; do
        [[ -e "$item" ]] && problems+=("post-install artifact exists: ${item}")
    done
    if [[ -f "$STATE_UNIT" ]]; then
        grep -q 'x-ui' "$STATE_UNIT" || problems+=("unrecognised systemd unit: ${STATE_UNIT}")
    fi
    if [[ -d "$STATE_CORE" ]]; then
        find "$STATE_CORE" -mindepth 1 -maxdepth 1 -printf '%f\n' 2>/dev/null | while read -r entry; do
            found=0
            for allowed in $ALLOWED_CORE_ENTRIES; do
                [[ "$entry" == "$allowed" ]] && found=1 && break
            done
            (( found )) || { echo "unknown core artifact: ${STATE_CORE}/${entry}" >&2; return 1; }
        done || problems+=("unknown files in ${STATE_CORE}")
        [[ -x "${STATE_CORE}/x-ui" ]] || problems+=("partial core missing executable: ${STATE_CORE}/x-ui")
    fi
    if (( ${#problems[@]} )); then
        fail "Unsafe recovery state:"
        local p
        for p in "${problems[@]}"; do echo "  - $p" >&2; done
        return 1
    fi
    return 0
}

preflight_guard() {
    local mode="$1" artifacts
    panel_is_active && die "x-ui process or service is active; refusing to continue"
    nginx_is_active && die "nginx is active; refusing to continue"
    artifacts="$(detect_artifacts)"
    case "$mode" in
        normal)
            if [[ -n "$artifacts" ]]; then
                die "Existing installation or partial artifacts detected:"$'\n'"${artifacts}"$'\n'"Use --resume-partial, --resume-config, or --migrate-rc2 to continue an interrupted install."
            fi
            return 0 ;;
        resume)
            [[ -e "$STATE_DB" ]] && die "Panel database exists (${STATE_DB}); refusing recovery"
            verify_partial_state || die "State does not match an interrupted RC1 installation; refusing recovery"
            log "Verified interrupted-install artifacts: ${artifacts:-none}"
            return 0 ;;
        resume-config)
            # Recovery after a failure at Nginx configuration (RC2 state with checkpoint).
            # Expects: core installed, panel settings applied, cert issued,
            # DB exists with zero inbound/client rows, nginx configs present, checkpoint valid.
            [[ -e "$STATE_DB" ]] || die "Panel database missing (${STATE_DB}); nothing to resume"
            [[ -f /root/.xui_install_state.json ]] || die "Checkpoint missing; --resume-config requires a saved installation state"
            python3 "${INSTALL_ROOT}/lib/checkpoint.py" verify >/dev/null 2>&1 || \
                die "Checkpoint verification failed; refusing resume-config"
            check_core_version || die "3X-UI version is not v3.13.0"
            check_xray_version || die "Xray version is not 26.12.22"
            log "Verified resume-config preconditions: DB exists, checkpoint valid, versions OK"
            return 0 ;;
        migrate-rc2)
            # Migration for RC2 servers without checkpoint.
            verify_migrate_rc2_state "$PRIMARY_DOMAIN" "$SECONDARY_DOMAIN" || \
                die "migrate-rc2 preflight failed"
            return 0 ;;
        force)
            return 0 ;;
        *) die "Unknown preflight mode: $mode" ;;
    esac
}
