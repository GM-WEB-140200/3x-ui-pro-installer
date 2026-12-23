#!/usr/bin/env bash
# System packages and official 3X-UI release installation.

install_dependencies() {
    log "Installing system packages"
    for svc in unattended-upgrades.service apt-daily.service apt-daily-upgrade.service; do
        systemctl stop "$svc" 2>/dev/null || true
    done
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        curl wget jq nginx-full certbot python3 sqlite3 ufw mtr openssl iproute2 psmisc
    systemctl enable --now nginx
}

# Only the combination validated end-to-end is supported. Do not silently
# track "latest": a newer panel or Xray can change the SQLite schema, API or
# JSON config format.
SUPPORTED_PANEL_TAG="v3.13.0"
SUPPORTED_XRAY_VERSION="26.12.22"

resolve_panel_tag() {
    local requested="${1:-}"
    local tag="${requested:+v${requested#v}}"
    [[ -n "$tag" ]] || tag="$SUPPORTED_PANEL_TAG"
    [[ "$tag" == "$SUPPORTED_PANEL_TAG" ]] || \
        die "Unsupported 3X-UI release ${tag}; this installer is validated only with ${SUPPORTED_PANEL_TAG}"
    printf '%s' "$tag"
}

verify_xray_version() {
    local core="/usr/local/x-ui/bin/xray-linux-$1"
    local found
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

    systemctl stop x-ui 2>/dev/null || true
    rm -rf /usr/local/x-ui
    mkdir -p /usr/local/x-ui
    tar -xzf "$archive" -C /usr/local/x-ui --strip-components=1
    rm -f "$archive"

    chmod +x /usr/local/x-ui/x-ui /usr/local/x-ui/bin/xray-linux-${arch}
    verify_xray_version "$arch"
    cp -f /usr/local/x-ui/x-ui.sh /usr/bin/x-ui
    chmod +x /usr/bin/x-ui
    cp -f /usr/local/x-ui/x-ui.service.debian /etc/systemd/system/x-ui.service
    systemctl daemon-reload
    systemctl enable x-ui
    ok "3X-UI ${tag} unpacked"
}

apply_panel_settings() {
    log "Configuring panel credentials and TLS files"
    /usr/local/x-ui/x-ui setting \
        -username "$PANEL_USER" \
        -password "$PANEL_PASS" \
        -port "$PORT_PANEL" \
        -webBasePath "$PANEL_BASE_PATH"
    /usr/local/x-ui/x-ui cert \
        -webCert "/root/cert/${PRIMARY_DOMAIN}/fullchain.pem" \
        -webCertKey "/root/cert/${PRIMARY_DOMAIN}/privkey.pem"
}
