#!/usr/bin/env bash
# DNS guard and SAN certificate issuance.

validate_dns_pair() {
    local primary="$1" secondary="$2" ipv4
    ipv4="$(public_ipv4)"
    [[ -n "$ipv4" ]] || die "Cannot determine public IPv4"

    local d resolved
    for d in "$primary" "$secondary"; do
        resolved="$(getent ahostsv4 "$d" | awk 'NR==1{print $1}')"
        [[ "$resolved" == "$ipv4" ]] || die "A record for ${d} is '${resolved:-none}', expected ${ipv4}"
        # Reject genuine AAAA records (getent may synthesize ::ffff:IPv4 from A)
        if python3 -c "
import socket,sys
try:
    addr=socket.getaddrinfo(sys.argv[1],None,socket.AF_INET6)[0][4][0]
    sys.exit(1 if not addr.startswith('::ffff:') else 0)
except OSError:
    sys.exit(0)
" "$d"; then
            die "Conflicting AAAA record for ${d}; remove it or point it to ${ipv4}"
        fi
    done
    ok "Both domains resolve to ${ipv4} with no conflicting AAAA"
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
