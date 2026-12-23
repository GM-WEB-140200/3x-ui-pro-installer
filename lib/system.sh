#!/usr/bin/env bash
# Kernel tuning, cron maintenance, panel restart and credential summary.

apply_sysctl_tuning() {
    log "Applying sysctl tuning"
    local line
    for line in \
        "net.core.default_qdisc=fq" \
        "net.ipv4.tcp_congestion_control=bbr" \
        "fs.file-max=2097152" \
        "net.core.rmem_max=16777216" \
        "net.core.wmem_max=16777216" \
        "net.ipv4.tcp_rmem=4096 87380 16777216" \
        "net.ipv4.tcp_wmem=4096 65536 16777216"; do
        grep -qxF "$line" /etc/sysctl.conf || echo "$line" >> /etc/sysctl.conf
    done
    sysctl -p >/dev/null
}

install_maintenance_cron() {
    crontab -l 2>/dev/null | grep -v 'xui-panel\|certbot renew' | crontab -
    (crontab -l 2>/dev/null; echo '@daily x-ui restart >/dev/null 2>&1 && nginx -s reload') | crontab -
    (crontab -l 2>/dev/null; echo '@monthly certbot renew --non-interactive --pre-hook "systemctl stop nginx" --post-hook "systemctl start nginx" >/dev/null 2>&1') | crontab -
}

restart_panel() {
    systemctl restart x-ui
    sleep 4
    systemctl is-active --quiet x-ui || die "x-ui failed to start; inspect journalctl -u x-ui"
    nginx -t >/dev/null 2>&1 || die "nginx config invalid"
}

save_access_summary() {
    umask 077
    cat > /root/.xui_install_info <<EOF
PANEL_URL=https://${PRIMARY_DOMAIN}${PANEL_BASE_PATH}
PANEL_USER=${PANEL_USER}
PANEL_PASS=${PANEL_PASS}
SUB_URL=https://${PRIMARY_DOMAIN}${SUB_PATH}
SUB_CLIENT_URL=https://${PRIMARY_DOMAIN}${SUB_PATH}${CLIENT_SUB_ID}
JSON_SUB_URL=https://${PRIMARY_DOMAIN}${JSON_SUB_PATH}?name=
DIAG_URL=https://${PRIMARY_DOMAIN}${PANEL_BASE_PATH}diag
EOF
    chmod 600 /root/.xui_install_info
    ok "Access summary saved to /root/.xui_install_info"
}
