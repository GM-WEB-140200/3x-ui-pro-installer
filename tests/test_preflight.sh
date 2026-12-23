#!/usr/bin/env bash
# Offline preflight / partial-recovery state tests using temporary directories.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT

export XUI_STATE_DB_DIR="$T/etc/x-ui"
export XUI_STATE_DB="$T/etc/x-ui/x-ui.db"
export XUI_STATE_UNIT="$T/etc/systemd/system/x-ui.service"
export XUI_STATE_CORE="$T/usr/local/x-ui"
export XUI_STATE_CLI="$T/usr/bin/x-ui"
export XUI_STATE_CERT_ROOT="$T/etc/letsencrypt/live"
export XUI_STATE_NGINX_CONF="$T/etc/nginx/stream-enabled/sni_router.conf"
export XUI_STATE_SITE_DIR="$T/var/www/mediabox"
export XUI_STATE_DIAG_DIR="$T/var/www/netdiag"
export XUI_STATE_DIAG_UNIT="$T/etc/systemd/system/xui-diag.service"
export XUI_STATE_SUBPAGE="$T/var/www/subpage"
export XUI_STATE_INFO="$T/root/.xui_install_info"
unset XUI_PANEL_ACTIVE

# shellcheck source=../lib/core.sh
source "$ROOT/lib/core.sh"
ok(){ echo "  PASS: $1"; }
no(){ echo "  FAIL: $1"; FAILED=1; }
FAILED=0

check(){ local label="$1" mode="$2" expect="$3"
    if ( preflight_guard "$mode" ) >/dev/null 2>&1; then got=PASS; else got=FAIL; fi
    if [[ "$got" == "$expect" ]]; then ok "$label ($mode -> $got)"; else no "$label ($mode -> $got, expected $expect)"; fi
}

reset(){
    rm -rf "$XUI_STATE_DB_DIR" "$XUI_STATE_UNIT" "$XUI_STATE_CORE" "$XUI_STATE_CLI" \
           "$XUI_STATE_CERT_ROOT" "$(dirname "$XUI_STATE_NGINX_CONF")" \
           "$XUI_STATE_SITE_DIR" "$XUI_STATE_DIAG_DIR" "$XUI_STATE_DIAG_UNIT" \
           "$XUI_STATE_SUBPAGE" "$XUI_STATE_INFO"
}
rc1_partial(){
    mkdir -p "$XUI_STATE_CORE/bin" "$(dirname "$XUI_STATE_UNIT")" "$(dirname "$XUI_STATE_CLI")"
    printf '#!/bin/sh\nexit 0\n' > "${XUI_STATE_CORE}/x-ui"
    chmod +x "${XUI_STATE_CORE}/x-ui"
    printf '# x-ui panel\nExecStart=/usr/local/x-ui/x-ui\n' > "$XUI_STATE_UNIT"
    printf '#!/bin/sh\nexit 0\n' > "$XUI_STATE_CLI"
}

echo "=== preflight / partial recovery ==="
reset; check "clean state" normal PASS; check "clean state" resume PASS

reset; mkdir -p "$(dirname "$XUI_STATE_DB")"; touch "$XUI_STATE_DB"
check "existing panel DB" normal FAIL; check "existing panel DB" resume FAIL

reset; XUI_PANEL_ACTIVE=1
check "active panel" normal FAIL; check "active panel" resume FAIL
unset XUI_PANEL_ACTIVE

reset; rc1_partial
check "RC1 partial artifacts" normal FAIL; check "RC1 partial artifacts" resume PASS

reset; rc1_partial; touch "$XUI_STATE_CORE/unexpected-user-file"
check "unknown core artifact" resume FAIL

reset; rc1_partial; mkdir -p "$XUI_STATE_CERT_ROOT/example.com"
check "existing certificates" resume FAIL

reset; rc1_partial; mkdir -p "$(dirname "$XUI_STATE_NGINX_CONF")"; touch "$XUI_STATE_NGINX_CONF"
check "generated nginx config" resume FAIL

reset; rc1_partial; mkdir -p "$(dirname "$XUI_STATE_INFO")"; touch "$XUI_STATE_INFO"
check "existing install info" resume FAIL

reset; rc1_partial; mkdir -p "$XUI_STATE_DB_DIR"; touch "$XUI_STATE_DB_DIR/other.db"
check "other DB in state dir" resume FAIL

if grep -q 'force)' "$ROOT/install.sh" && ! grep -q 'resume)' "$ROOT/install.sh"; then
    no "recovery must not rely on --force-reinstall"
else
    ok "resume mode is separate from --force-reinstall"
fi

echo "PREFLIGHT_TESTS_FAILED=$FAILED"
exit "$FAILED"
