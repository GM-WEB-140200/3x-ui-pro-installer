#!/usr/bin/env python3
"""DNS preflight evaluation for the installer (A + genuine AAAA checks).

Pure functions are separated from resolver calls so every scenario can be
unit-tested offline without network access.
"""
import argparse
import ipaddress
import json
import socket
import sys


def genuine_ipv6(addresses):
    """Return canonical genuine IPv6 addresses, dropping IPv4-mapped ones."""
    out = []
    for raw in addresses or []:
        text = str(raw).strip()
        if ":" not in text:
            continue
        try:
            addr = ipaddress.IPv6Address(text)
        except ValueError:
            continue
        if addr.ipv4_mapped is not None:
            continue
        out.append(str(addr))
    return out


def clean_ipv4(addresses):
    out = []
    for raw in addresses or []:
        text = str(raw).strip()
        try:
            out.append(str(ipaddress.IPv4Address(text)))
        except ValueError:
            continue
    return out


def evaluate(domain, ipv4s, ipv6s, expected_ipv4=None, local_ipv6s=None):
    """Evaluate A and AAAA results for one domain.

    Returns {"ok": bool, "reason": str, "ipv4": [...], "genuine_ipv6": [...]}.
    A missing DNS answer is reported as an A-record failure, never as an AAAA
    conflict. IPv4-mapped addresses (::ffff:x.x.x.x) are never treated as AAAA.
    """
    v4 = clean_ipv4(ipv4s)
    v6 = genuine_ipv6(ipv6s)
    allowed_v6 = set(genuine_ipv6(local_ipv6s or []))

    if expected_ipv4:
        expected = str(ipaddress.IPv4Address(expected_ipv4))
        if not v4:
            return {"ok": False, "reason": f"No A record for {domain} (expected {expected})",
                    "ipv4": v4, "genuine_ipv6": v6}
        mismatch = [a for a in v4 if a != expected]
        if mismatch:
            return {"ok": False,
                    "reason": f"A record mismatch for {domain}: {', '.join(mismatch)} (expected {expected})",
                    "ipv4": v4, "genuine_ipv6": v6}

    unexpected = [a for a in v6 if a not in allowed_v6]
    if unexpected:
        return {"ok": False,
                "reason": (f"Genuine AAAA record(s) for {domain}: {', '.join(unexpected)}. "
                           "Remove those AAAA records, or use a host with matching IPv6 "
                           "connectivity; an IPv4 target is not valid for AAAA."),
                "ipv4": v4, "genuine_ipv6": v6}

    return {"ok": True, "reason": "ok", "ipv4": v4, "genuine_ipv6": v6}


def resolve(host, family):
    """Resolve all addresses of a family; empty list on DNS error."""
    try:
        return [item[4][0] for item in socket.getaddrinfo(host, None, family)]
    except (socket.gaierror, OSError):
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True)
    ap.add_argument("--expected-ipv4", default="")
    ap.add_argument("--local-ipv6", action="append", default=[])
    args = ap.parse_args()

    ipv4s = resolve(args.domain, socket.AF_INET)
    ipv6s = resolve(args.domain, socket.AF_INET6)
    result = evaluate(args.domain, ipv4s, ipv6s, args.expected_ipv4 or None, args.local_ipv6)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
