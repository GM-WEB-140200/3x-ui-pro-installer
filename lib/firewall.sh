#!/usr/bin/env bash
# UFW rules derived exclusively from the allocator's recorded port lists.

apply_firewall_rules() {
    log "Applying UFW rules"
    ufw disable >/dev/null
    ufw allow 22/tcp >/dev/null
    ufw allow 80/tcp >/dev/null
    ufw allow 443/tcp >/dev/null
    ufw allow 443/udp >/dev/null

    local p
    for p in "${ALLOCATED_TCP[@]}"; do
        ufw allow "${p}/tcp" >/dev/null
    done
    for p in "${ALLOCATED_UDP[@]}"; do
        ufw allow "${p}/udp" >/dev/null
    done

    ufw --force enable >/dev/null
    ok "UFW active: SSH 22/tcp, 80/tcp, 443/tcp+udp, ${#ALLOCATED_TCP[@]} extra TCP, ${#ALLOCATED_UDP[@]} extra UDP"
}
