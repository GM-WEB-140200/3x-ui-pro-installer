#!/usr/bin/env bash
# DNS guard and SAN certificate issuance.

local_ipv6_addresses() {
    local addr
    ip -6 -o addr show scope global 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | while read -r addr; do
        [[ -n "$addr" ]] && echo "$addr"
    done
}

validate_dns_pair() {
    local primary="$1" secondary="$2" ipv4 d payload v6_args=() addr
    ipv4="$(public_ipv4)"
    [[ -n "$ipv4" ]] || die "Cannot determine public IPv4"

    while read -r addr; do
        [[ -n "$addr" ]] && v6_args+=(--local-ipv6 "$addr")
    done < <(local_ipv6_addresses)

    for d in "$primary" "$secondary"; do
        log "Checking DNS for ${d}"
        if payload="$(python3 "${INSTALL_ROOT}/lib/dns_check.py" \
                --domain "$d" --expected-ipv4 "$ipv4" "${v6_args[@]}")"; then
            :
        else
            local reason
            reason="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["reason"])' "$payload" 2>/dev/null)"
            die "${reason:-DNS validation failed for ${d}}"
        fi
    done
    ok "Both domains resolve to ${ipv4} with no conflicting AAAA records"
}

issue_san_certificate() {
    local primary="$1" secondary="$2"
    log "Issuing SAN certificate for ${primary} + ${secondary}"
    systemctl stop nginx 2>/dev/null || true
    fuser -k 80/tcp 443/tcp 2>/dev/null || true
    certbot certonly \
        --cert-name "$primary" \
        -d "$primary" -d "$secondary" \
        --standalone --expand --agree-tos --non-interactive \
        --register-unsafely-without-email || die "Certbot failed"
    [[ -f "/etc/letsencrypt/live/${primary}/fullchain.pem" ]] || die "Certificate not found"

    mkdir -p "/root/cert/${primary}"
    chmod 700 /root/cert
    ln -sfn "/etc/letsencrypt/live/${primary}/fullchain.pem" "/root/cert/${primary}/fullchain.pem"
    ln -sfn "/etc/letsencrypt/live/${primary}/privkey.pem" "/root/cert/${primary}/privkey.pem"
    ok "SAN certificate ready"
}
