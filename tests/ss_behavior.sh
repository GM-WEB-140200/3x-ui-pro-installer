#!/usr/bin/env bash
# Behavioral Shadowsocks tests (run on a clean Ubuntu host with Xray installed).
# Validates Classic SS single/multi-user, SS-2022 single/multi-user with two
# independent users, SIP022 round-trip and negative authentication cases.
set -euo pipefail
XR="${XRAY_BIN:-/usr/local/x-ui/bin/xray-linux-amd64}"
[[ -x "$XR" ]] || { echo "Xray binary not found: $XR" >&2; exit 1; }
D="$(mktemp -d)"; trap 'rm -rf "$D"' EXIT
PASS=0; FAIL=0
key(){ openssl rand -base64 "${1:-32}"; }
ok(){ echo "  PASS: $1"; PASS=$((PASS+1)); }
no(){ echo "  FAIL: $1"; FAIL=$((FAIL+1)); }

case_test(){
  local name="$1" sjson="$2" method="$3" password="$4" expect="$5"
  echo "== $name =="
  printf '%s' "$sjson" > "$D/s.json"
  cat > "$D/c.json" <<JSON
{"log":{"loglevel":"warning"},"inbounds":[{"listen":"127.0.0.1","port":35901,"protocol":"socks","settings":{"udp":true}}],
 "outbounds":[{"protocol":"shadowsocks","settings":{"address":"127.0.0.1","port":35900,"method":"${method}","password":"${password}"}}]}
JSON
  if ! "$XR" run -c "$D/s.json" -test >/dev/null 2>&1; then
    if [[ "$expect" == "CFG_FAIL" ]]; then ok "config rejected as expected"; else no "config rejected"; fi
    return
  fi
  "$XR" run -c "$D/s.json" > "$D/s.log" 2>&1 & local sp=$!; sleep 2
  "$XR" run -c "$D/c.json" > "$D/c.log" 2>&1 & local cp=$!; sleep 2
  local out; out="$(curl -sS -m 10 -x socks5h://127.0.0.1:35901 https://api.ipify.org 2>&1 || true)"
  kill "$cp" "$sp" 2>/dev/null || true; wait "$cp" "$sp" 2>/dev/null || true
  if echo "$out" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'; then
    [[ "$expect" == "PASS" ]] && ok "proxy traffic" || no "unexpected success"
  else
    [[ "$expect" == "FAIL" ]] && ok "connection rejected as expected" || no "proxy failed: $out"
  fi
}

SK=$(key); U1=$(key); U2=$(key); BAD=$(key); CL=$(key); CU=$(key)
case_test "Classic SS single-user" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"chacha20-poly1305\",\"password\":\"$CL\",\"network\":\"tcp\"}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "chacha20-poly1305" "$CL" PASS
case_test "Classic SS multi-user" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"chacha20-poly1305\",\"network\":\"tcp\",\"clients\":[{\"method\":\"chacha20-poly1305\",\"email\":\"u1\",\"password\":\"$CU\"}]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "chacha20-poly1305" "$CU" PASS
case_test "Classic SS empty clients (must fail)" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"chacha20-poly1305\",\"password\":\"$CL\",\"network\":\"tcp\",\"clients\":[]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "chacha20-poly1305" "$CL" FAIL
case_test "SS-2022 user1" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"2022-blake3-aes-256-gcm\",\"password\":\"$SK\",\"network\":\"tcp\",\"clients\":[{\"email\":\"u1\",\"password\":\"$U1\"},{\"email\":\"u2\",\"password\":\"$U2\"}]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "2022-blake3-aes-256-gcm" "$SK:$U1" PASS
case_test "SS-2022 user2 (independent)" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"2022-blake3-aes-256-gcm\",\"password\":\"$SK\",\"network\":\"tcp\",\"clients\":[{\"email\":\"u1\",\"password\":\"$U1\"},{\"email\":\"u2\",\"password\":\"$U2\"}]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "2022-blake3-aes-256-gcm" "$SK:$U2" PASS
case_test "SS-2022 wrong user key (must fail)" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"2022-blake3-aes-256-gcm\",\"password\":\"$SK\",\"network\":\"tcp\",\"clients\":[{\"email\":\"u1\",\"password\":\"$U1\"}]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "2022-blake3-aes-256-gcm" "$SK:$BAD" FAIL
case_test "SS-2022 per-client method (must reject config)" \
 "{\"log\":{\"loglevel\":\"warning\"},\"inbounds\":[{\"listen\":\"127.0.0.1\",\"port\":35900,\"protocol\":\"shadowsocks\",\"settings\":{\"method\":\"2022-blake3-aes-256-gcm\",\"password\":\"$SK\",\"network\":\"tcp\",\"clients\":[{\"method\":\"2022-blake3-aes-256-gcm\",\"email\":\"u1\",\"password\":\"$U1\"}]}}],\"outbounds\":[{\"protocol\":\"freedom\"}]}" \
 "2022-blake3-aes-256-gcm" "$SK:$U1" CFG_FAIL

echo "== SIP022 percent-encoding =="
K1=$(key); K2=$(key)
python3 - "$SK" "$U1" <<'PY'
import sys,urllib.parse,base64
sk,u1=sys.argv[1],sys.argv[2]
m="2022-blake3-aes-256-gcm"
ui=":".join(urllib.parse.quote(x,safe='') for x in (m,sk,u1))
assert not any(c in ui for c in '+/=')
assert [urllib.parse.unquote(x) for x in ui.split(':')]==[m,sk,u1]
print("  PASS: percent-encoded round-trip")
PY
echo "RESULTS: PASS=$PASS FAIL=$FAIL"
