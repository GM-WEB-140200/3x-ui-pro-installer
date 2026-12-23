#!/usr/bin/env bash
# System packages and pinned official 3X-UI release installation.

# Only the combination validated end-to-end is supported. Do not silently
# track "latest": a newer panel or Xray can change the SQLite schema, API or
# JSON config format.
SUPPORTED_PANEL_TAG="v3.13.0"
SUPPORTED_XRAY_VERSION="26.12.22"

install_dependencies() {
    local required=(curl wget jq nginx certbot python3 sqlite3 ufw mtr openssl fuser ss)
    local missing=() cmd
    for cmd in "${required[@]}"; do
        command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
    done
    if (( ${#missing[@]} == 0 )); then
        log "System dependencies already present (${#required[@]} tools checked); skipping apt"
        systemctl enable --now nginx 2>/dev/null || true
        return 0
    fi
    log "Installing missing system packages: ${missing[*]}"
    for svc in unattended-upgrades.service apt-daily.service apt-daily-upgrade.service; do
        systemctl stop "$svc" 2>/dev/null || true
    done
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        curl wget jq nginx-full certbot python3 sqlite3 ufw mtr openssl iproute2 psmisc
    systemctl enable --now nginx
    ok "System packages installed"
}

resolve_panel_tag() {
    local requested="${1:-}"
    local tag="${requested:+v${requested#v}}"
    [[ -n "$tag" ]] || tag="$SUPPORTED_PANEL_TAG"
    [[ "$tag" == "$SUPPORTED_PANEL_TAG" ]] || \
        die "Unsupported 3X-UI release ${tag}; this installer is validated only with ${SUPPORTED_PANEL_TAG}"
    printf '%s' "$tag"
}

verify_xray_version() {
    local core="${STATE_CORE}/bin/xray-linux-$1"
    local found
    [[ -x "$core" ]] || die "Bundled Xray core not found: ${core}"
    found="$("$core" version 2>/dev/null | grep -oP 'Xray \K[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
    [[ "$found" == "$SUPPORTED_XRAY_VERSION" ]] || \
        die "Unsupported bundled Xray ${found:-unknown}; expected ${SUPPORTED_XRAY_VERSION}"
}

install_xui_core() {
    local tag arch archive
    tag="$(resolve_panel_tag "${1:-}")"
    case "$(uname -m)" in
        x86_64|amd64) arch="amd64" ;;
        aarch64|arm64) arch="arm64" ;;
        *) die "Unsupported architecture: $(uname -m)" ;;
    esac
    archive="/usr/local/xui-core-${tag}-${arch}.tar.gz"
    log "Fetching 3X-UI ${tag} (${arch})"
    curl -fL --retry 4 --retry-delay 2 --retry-all-errors -m 300 \
        -o "$archive" \
        "https://github.com/MHSanaei/3x-ui/releases/download/${tag}/x-ui-linux-${arch}.tar.gz" \
        || die "Failed to download 3X-UI release"

    log "Stopping any inactive panel unit: systemctl stop x-ui"
    systemctl stop x-ui 2>/dev/null || true
    log "Replacing core directory ${STATE_CORE} (idempotent)"
    rm -rf "$STATE_CORE"
    mkdir -p "$STATE_CORE"
    log "Unpacking release archive"
    tar -xzf "$archive" -C "$STATE_CORE" --strip-components=1
    rm -f "$archive"

    chmod +x "${STATE_CORE}/x-ui" "${STATE_CORE}/bin/xray-linux-${arch}"
    verify_xray_version "$arch"
    log "Installing CLI ${STATE_CLI}"
    cp -f "${STATE_CORE}/x-ui.sh" "$STATE_CLI"
    chmod +x "$STATE_CLI"
    log "Installing systemd unit ${STATE_UNIT}"
    cp -f "${STATE_CORE}/x-ui.service.debian" "$STATE_UNIT"
    systemctl daemon-reload
    systemctl enable x-ui
    ok "3X-UI ${tag} core ready (Xray ${SUPPORTED_XRAY_VERSION})"
}

apply_panel_settings() {
    log "Configuring panel credentials and TLS files"
    "${STATE_CORE}/x-ui" setting \
        -username "$PANEL_USER" \
        -password "$PANEL_PASS" \
        -port "$PORT_PANEL" \
        -webBasePath "$PANEL_BASE_PATH"
    "${STATE_CORE}/x-ui" cert \
        -webCert "/root/cert/${PRIMARY_DOMAIN}/fullchain.pem" \
        -webCertKey "/root/cert/${PRIMARY_DOMAIN}/privkey.pem"
}
