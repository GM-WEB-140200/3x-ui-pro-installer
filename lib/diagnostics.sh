#!/usr/bin/env bash
# Diagnostics backend service and configurable download test files.

install_diagnostics_service() {
    local unit="/etc/systemd/system/xui-diag.service"
    local script="/usr/local/lib/xui-diag/diag_api.py"
    log "Enabling diagnostics service"

    setcap cap_net_raw+ep "$(command -v mtr)" 2>/dev/null || true
    setcap cap_net_raw+ep "$(command -v mtr-packet)" 2>/dev/null || true
    id xui-diag &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin xui-diag

    cat > "$unit" <<EOF
[Unit]
Description=3X-UI PRO diagnostics API
After=network.target

[Service]
Type=simple
User=xui-diag
Group=xui-diag
ExecStart=/usr/bin/python3 ${script}
Restart=on-failure
RestartSec=5s
NoNewPrivileges=yes
AmbientCapabilities=CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_RAW
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF

    local size_mb=$(( ${TESTFILE_GB%.*} * 1024 ))
    if (( size_mb > 0 )); then
        local big="/var/www/netdiag/downloads/test-${TESTFILE_GB}g.bin"
        [[ -f "$big" ]] || dd if=/dev/zero bs=1048576 count="$size_mb" of="$big" status=none
    fi
    [[ -f /var/www/netdiag/downloads/test-100m.bin ]] || \
        dd if=/dev/zero bs=1048576 count=100 of=/var/www/netdiag/downloads/test-100m.bin status=none

    chown -R www-data:www-data /var/www/mediabox /var/www/netdiag /var/www/subpage 2>/dev/null || true
    systemctl daemon-reload
    systemctl enable --now xui-diag
}
