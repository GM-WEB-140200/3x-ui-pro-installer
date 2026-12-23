#!/usr/bin/env bash
# Offline validation: syntax, DNS/recovery/SQL tests, dry-run, provenance, secrets, checksums.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== [1] Syntax ==="
for f in install.sh lib/*.sh tests/*.sh; do
    bash -n "$f"
done
echo "  shell syntax: OK ($(ls install.sh lib/*.sh tests/*.sh | wc -l) files)"
for f in lib/*.py tests/*.py; do
    python3 -m py_compile "$f"
done
echo "  python compile: OK"

echo "=== [2] DNS A/AAAA scenarios ==="
python3 tests/test_dns_check.py

echo "=== [3] Preflight / partial-recovery scenarios ==="
bash tests/test_preflight.sh

echo "=== [4] SQL generation (mock schema) ==="
python3 tests/test_sql.py

echo "=== [4b] SQL idempotency ==="
python3 tests/test_sql_idempotent.py

echo "=== [5] Nginx stream module deduplication ==="
python3 tests/test_nginx_stream.py

echo "=== [6] Checkpoint save/read/permissions ==="
python3 tests/test_checkpoint.py

echo "=== [6b] RC2 migration fixture ==="
python3 tests/test_migrate_rc2.py

echo "=== [7] Dry-run config generation ==="
export PRIMARY_DOMAIN="panel.example.com"
export SECONDARY_DOMAIN="cover.example.com"
export REALITY_TARGET_HOST="www.heise.de"
export PANEL_USER="example_user" PANEL_PASS="example_pass"
export PANEL_BASE_PATH="/panelbase/" SUB_PATH="/subbase/"
export JSON_SUB_PATH="/jsonbase" DIAG_PATH="/net-example/"
export DIAG_TOKEN="exampletoken" XHTTP_SOCK="/dev/shm/xui_example.sock"
export CLIENT_EMAIL="media@panel.example.com" CLIENT_SUB_ID="examplesubid"
export TESTFILE_GB="1"
export PORT_PANEL=20001 PORT_SUB=20002 PORT_VLESS_TLS=20003 PORT_VLESS_WS=20004
export PORT_VLESS_GRPC=20005 PORT_VLESS_HU=20006 PORT_VLESS_KCP=20007
export PORT_VMESS_TLS=20008 PORT_VMESS_REALITY=20009 PORT_TROJAN_GRPC=20010
export PORT_TROJAN_TLS=20011 PORT_CLASSIC_SS=20012 PORT_SS2022=20013
export PORT_WIREGUARD=20014 PORT_AMNEZIAWG=20015 PORT_TUIC=20016 PORT_MTPROTO=20017
export PORT_HTTP=20018 PORT_MIXED=20019 PORT_TUNNEL=20020 PORT_MASQUE=20021 PORT_MTR=20022

bash install.sh --dry-run \
    --primary-domain "$PRIMARY_DOMAIN" --secondary-domain "$SECONDARY_DOMAIN"

echo "=== [8] Provenance ==="
if [[ -n "${LEGACY_INSTALLER:-}" && -f "${LEGACY_INSTALLER}" ]]; then
    python3 tests/provenance.py
else
    echo "  skipped (set LEGACY_INSTALLER to the archived file to run)"
fi

echo "=== [9] Secret scan ==="
if grep -rniE '64\.188\.67\.211|89\.125\.28\.113|mediaboxv1|cloudfileboxv1|cloudfilebox\.duckdns|cloudfilemediabox\.duckdns|vm299056|NcxeiRvUWG|wVVfOwYubh|MBkqTArzkM|Ldab4Pduv8|tpjZEEi6em|@xgR' \
    install.sh lib/*.sh lib/*.py tests/provenance.py tests/test_dns_check.py \
    tests/test_preflight.sh tests/test_sql.py tests/test_sql_idempotent.py \
    tests/test_nginx_stream.py tests/test_checkpoint.py tests/test_migrate_rc2.py \
    tests/ss_behavior.sh \
    README.md CHANGELOG.md SHA256SUMS .gitignore THIRD_PARTY_NOTICES.md LICENSE; then
    echo "  SECRET FOUND" >&2; exit 1
fi
echo "  no production IPs, domains, credentials or tokens found"

echo "=== [10] SHA256SUMS ==="
sha256sum -c SHA256SUMS
echo "ALL OFFLINE TESTS PASSED"
