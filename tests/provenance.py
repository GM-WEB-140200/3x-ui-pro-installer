#!/usr/bin/env python3
"""Check clean-room provenance against the unlicensed upstream installer.

Compares distinctive identifiers, function names and verbatim blocks from the
old mozaroc-based script. Functional constants (JSON field names, UFW syntax)
are excluded because they are protocol specifications, not copyrightable code.
"""
import glob
import os
import sys

OLD = os.environ.get("LEGACY_INSTALLER", "")
DISTINCTIVE = [
    "x-ui-pro-refactor", "msg_ok", "msg_err", "msg_inf", "check_free", "make_port",
    "gen_random_string", "gen_group_id", "USED_PORTS", "UDP_PORTS", "FAKE_SITE_COUNT",
    "add_inbound", "add_host", "install_clash_sub", "install_fake_site",
    "clean_previous_install", "uninstall_xui", "show_results", "save_install_info",
    "limitFallbackUpload", "acceptProxyProtocol",
    "This vhost listens on 7443 behind the SNI stream",
    "SIP002 userinfo is base64", "HealShadowsocksClientMethods",
]


def main():
    files = sorted(glob.glob("install.sh") + glob.glob("lib/*.sh") + glob.glob("lib/*.py"))
    assert OLD and os.path.exists(OLD), "Set LEGACY_INSTALLER to the archived file for comparison"
    legacy = open(OLD, encoding="utf-8").read()
    legacy_lines = {ln.strip() for ln in legacy.splitlines() if len(ln.strip()) > 60}
    hits = []
    for path in files:
        text = open(path, encoding="utf-8").read()
        for marker in DISTINCTIVE:
            if marker in text and marker in legacy:
                # Accept only generic technical field names shared by protocol specs
                if marker in ("limitFallbackUpload", "acceptProxyProtocol"):
                    continue
                hits.append((path, marker))
        for ln in text.splitlines():
            s = ln.strip()
            if len(s) > 60 and s in legacy_lines:
                hits.append((path, "verbatim-line:" + s[:50]))
    if hits:
        for path, marker in hits[:25]:
            print(f"  OVERLAP {path}: {marker}")
        sys.exit(1)
    print(f"provenance: {len(files)} files checked, no copied identifiers or verbatim lines from legacy installer")


if __name__ == "__main__":
    main()
