#!/usr/bin/env python3
"""Build 3X-UI inbound/client records and import them into SQLite.

Clean-room implementation: all JSON structures are constructed here in Python
from documented Xray-core schemas and observed 3X-UI v3.12+/v3.13+ behaviour.
"""
import argparse
import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid

DB_PATH = os.environ.get("XUI_DB_PATH", "/etc/x-ui/x-ui.db")
XRAY_BIN = os.environ.get("XUI_XRAY_BIN", "/usr/local/x-ui/bin/xray-linux-amd64")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def b64_key() -> str:
    return base64.b64encode(os.urandom(32)).decode()


def token(length: int) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    return "".join(alphabet[c % len(alphabet)] for c in os.urandom(length))


def run_xray_key(kind: str):
    """Return (private, public) from xray x25519 / xray wg, or deterministic placeholder."""
    if not os.path.exists(XRAY_BIN):
        placeholder = b64_key()
        return placeholder, placeholder
    out = subprocess.check_output([XRAY_BIN, kind], text=True)
    priv = pub = ""
    for line in out.splitlines():
        if line.startswith("PrivateKey:"):
            priv = line.split()[1]
        elif line.startswith("Password"):
            pub = line.split()[2]
    return priv, pub


def reality_keys():
    return run_xray_key("x25519")


def wg_keys():
    return run_xray_key("wg")


def client_record(email: str, sub_id: str, **extra) -> dict:
    base = {
        "email": email,
        "subId": sub_id,
        "limitIp": 0,
        "totalGB": 0,
        "expiryTime": 0,
        "enable": True,
        "tgId": 0,
        "comment": "",
        "reset": 0,
    }
    base.update(extra)
    return base


def build_specs():
    primary = env("PRIMARY_DOMAIN")
    second = env("SECONDARY_DOMAIN")
    target_host = env("REALITY_TARGET_HOST", "www.heise.de")
    target = f"{target_host}:443"
    email = env("CLIENT_EMAIL")
    sub_id = env("CLIENT_SUB_ID")
    reality_sid = token(16)
    short_ids = [reality_sid] + [token(16) for _ in range(3)]

    r1_priv, r1_pub = reality_keys()
    r2_priv, r2_pub = reality_keys()
    wg_srv_priv, wg_srv_pub = wg_keys()
    awg_srv_priv, awg_srv_pub = wg_keys()
    wg_cli_priv, wg_cli_pub = wg_keys()
    awg_cli_priv, awg_cli_pub = wg_keys()

    u_vless = str(uuid.uuid4())
    u_vmess = str(uuid.uuid4())
    u_tuic = str(uuid.uuid4())
    ss_server_key = b64_key()
    ss_user_key = b64_key()
    trojan_pw = token(20)
    hysteria_auth = token(24)
    tuic_pw = token(20)
    masque_pw = token(20)
    mt_domain_hex = target_host.encode().hex()
    mt_secret = "ee" + token(32) + mt_domain_hex

    h1, h2, h3, h4 = (100000000 + int.from_bytes(os.urandom(4), "big") % 800000000 for _ in range(4))
    while len({h1, h2, h3, h4}) < 4:
        h4 = 100000000 + int.from_bytes(os.urandom(4), "big") % 800000000
    awg_hpk = b64_key()

    universal = client_record(
        email, sub_id,
        id=u_vless, uuid=u_vmess, password=ss_user_key,
        auth=hysteria_auth, flow="xtls-rprx-vision", secret=mt_secret,
        wg_private_key=wg_cli_priv, wg_public_key=wg_cli_pub,
        wg_allowed_ips="10.0.0.2/32",
    )
    awg_client = client_record(
        f"awg@{primary}", sub_id,
        wg_private_key=awg_cli_priv, wg_public_key=awg_cli_pub,
        wg_allowed_ips="10.8.1.2/32",
    )

    tls_h2 = {
        "serverName": primary, "minVersion": "1.2", "maxVersion": "1.3",
        "certificates": [{
            "certificateFile": f"/etc/letsencrypt/live/{primary}/fullchain.pem",
            "keyFile": f"/etc/letsencrypt/live/{primary}/privkey.pem",
            "ocspStapling": 0, "oneTimeLoading": False,
            "usage": "encipherment", "buildChain": False,
        }],
        "alpn": ["h2", "http/1.1"],
        "settings": {"fingerprint": "", "echConfigList": [], "verifyPeerCertByName": ""},
    }
    tls_h3 = dict(tls_h2, alpn=["h3"])
    sniff_off = {"enabled": False, "destOverride": ["http", "tls", "quic", "fakedns"],
                 "metadataOnly": False, "routeOnly": False}
    sniff_none = {}

    def vless_client(flow=""):
        return client_record(email, sub_id, id=u_vless, flow=flow, encryption="none")

    def reality_stream(priv, pub, sids, accept_proxy=False):
        return {
            "network": "tcp", "security": "reality",
            "realitySettings": {
                "show": False, "xver": 0,
                "target": target, "serverNames": [target_host],
                "privateKey": priv, "minClient": "", "maxClient": "", "maxTimediff": 0,
                "shortIds": sids,
                "settings": {"publicKey": pub, "fingerprint": "chrome",
                             "serverName": target_host, "spiderX": "/"},
                "limitFallbackUpload": {"afterBytes": 1048576, "bytesPerSec": 1048576,
                                        "burstBytesPerSec": 2097152},
                "limitFallbackDownload": {"afterBytes": 1048576, "bytesPerSec": 1048576,
                                          "burstBytesPerSec": 2097152},
            },
            "tcpSettings": {"acceptProxyProtocol": accept_proxy, "header": {"type": "none"}},
        }

    specs = []

    def add(remark, port, protocol, settings, stream, sniff=sniff_off,
            listen="", host_remark="", host_port=None, host_security="none",
            host_fp="", host_alpn="[]"):
        tag = f"node-{port}" if port else f"node-{os.path.basename(listen)}"
        specs.append({
            "remark": remark, "port": port, "protocol": protocol, "listen": listen,
            "settings": settings, "stream": stream, "sniffing": sniff, "tag": tag,
            "host": {"remark": host_remark or remark, "address": primary,
                     "port": host_port if host_port is not None else port,
                     "security": host_security, "fingerprint": host_fp, "alpn": host_alpn},
        })

    # 1. VLESS REALITY (443 via nginx PROXY protocol; xver=0, flow via flow_override)
    add("VLESS REALITY TCP", 8443, "vless",
        {"clients": [vless_client("xtls-rprx-vision")], "decryption": "none", "encryption": "none", "fallbacks": []},
        reality_stream(r1_priv, r1_pub, short_ids, accept_proxy=True),
        host_port=443, host_security="same")

    # 2. VLESS TLS TCP
    add("VLESS TLS TCP", int(env("PORT_VLESS_TLS")), "vless",
        {"clients": [vless_client("xtls-rprx-vision")], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "tcp", "security": "tls", "tlsSettings": tls_h2, "tcpSettings": {"acceptProxyProtocol": False, "header": {"type": "none"}}},
        host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 3. VLESS WebSocket (nginx :443)
    ws_port = int(env("PORT_VLESS_WS"))
    ws_path = f"/{ws_port}/{env('WS_SEGMENT', token(10))}"
    add("VLESS WS", ws_port, "vless",
        {"clients": [vless_client()], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "ws", "security": "none",
         "wsSettings": {"acceptProxyProtocol": False, "path": ws_path, "host": primary, "headers": {}}},
        host_port=443, host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 4. VLESS gRPC (nginx :443)
    gr_port = int(env("PORT_VLESS_GRPC"))
    add("VLESS gRPC", gr_port, "vless",
        {"clients": [vless_client()], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "grpc", "security": "none",
         "grpcSettings": {"serviceName": f"/{gr_port}/{token(10)}", "authority": primary, "multiMode": False}},
        host_port=443, host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 5. VLESS HTTPUpgrade (nginx :443)
    hu_port = int(env("PORT_VLESS_HU"))
    add("VLESS HTTPUpgrade", hu_port, "vless",
        {"clients": [vless_client()], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "httpupgrade", "security": "none",
         "httpupgradeSettings": {"acceptProxyProtocol": False, "path": f"/{hu_port}/{token(10)}", "host": primary, "headers": {}}},
        host_port=443, host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 6. VLESS XHTTP over Unix domain socket (nginx :443)
    add("VLESS XHTTP", 0, "vless",
        {"clients": [vless_client()], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "xhttp", "security": "none",
         "xhttpSettings": {"path": "/" + env("XHTTP_SEGMENT", "xstream"), "host": primary, "headers": {},
                           "scMaxBufferedPosts": 30, "scMaxEachPostBytes": "1000000",
                           "noSSEHeader": False, "xPaddingBytes": "100-1000", "mode": "packet-up"}},
        listen=f"{env('XHTTP_SOCK')},0666", host_port=443,
        host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 7. VLESS mKCP (UDP)
    add("VLESS mKCP", int(env("PORT_VLESS_KCP")), "vless",
        {"clients": [vless_client()], "decryption": "none", "encryption": "none", "fallbacks": []},
        {"network": "kcp", "security": "none",
         "kcpSettings": {"mtu": 1350, "tti": 20, "uplinkCapacity": 5, "downlinkCapacity": 20,
                         "congestion": False, "readBufferSize": 1, "writeBufferSize": 1}})

    # 8. VMess TLS TCP
    add("VMess TLS TCP", int(env("PORT_VMESS_TLS")), "vmess",
        {"clients": [client_record(email, sub_id, id=u_vmess, security="auto", alterId=0)]},
        {"network": "tcp", "security": "tls", "tlsSettings": tls_h2, "tcpSettings": {"acceptProxyProtocol": False, "header": {"type": "none"}}},
        host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 9. VMess REALITY TCP
    add("VMess REALITY", int(env("PORT_VMESS_REALITY")), "vmess",
        {"clients": [client_record(email, sub_id, id=u_vmess, security="auto", alterId=0)]},
        reality_stream(r2_priv, r2_pub, short_ids), host_security="same")

    # 10. Trojan gRPC (nginx :443)
    tgr = int(env("PORT_TROJAN_GRPC"))
    add("Trojan gRPC", tgr, "trojan",
        {"clients": [client_record(email, sub_id, password=trojan_pw)], "fallbacks": []},
        {"network": "grpc", "security": "none",
         "grpcSettings": {"serviceName": f"/{tgr}/{token(10)}", "authority": primary, "multiMode": False}},
        host_port=443, host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 11. Trojan TLS TCP
    add("Trojan TLS TCP", int(env("PORT_TROJAN_TLS")), "trojan",
        {"clients": [client_record(email, sub_id, password=trojan_pw)], "fallbacks": []},
        {"network": "tcp", "security": "tls", "tlsSettings": tls_h2, "tcpSettings": {"acceptProxyProtocol": False, "header": {"type": "none"}}},
        host_security="tls", host_fp="chrome", host_alpn='["h2","http/1.1"]')

    # 12. Classic Shadowsocks multi-user — per-client method is mandatory
    add("Shadowsocks Classic", int(env("PORT_CLASSIC_SS")), "shadowsocks",
        {"method": "chacha20-poly1305", "password": ss_server_key, "network": "tcp,udp",
         "clients": [client_record(email, sub_id, method="chacha20-poly1305", password=ss_user_key)],
         "ivCheck": False},
        {"network": "tcp", "security": "none"})

    # 13. Shadowsocks 2022 multi-user — empty per-client method, ServerKey:UserKey client password
    add("Shadowsocks 2022", int(env("PORT_SS2022")), "shadowsocks",
        {"method": "2022-blake3-aes-256-gcm", "password": ss_server_key, "network": "tcp,udp",
         "clients": [client_record(email, sub_id, password=ss_user_key)], "ivCheck": False},
        {"network": "tcp", "security": "none"})

    # 14. WireGuard (Xray-native)
    add("WireGuard", int(env("PORT_WIREGUARD")), "wireguard",
        {"mtu": 1420, "secretKey": wg_srv_priv, "peers": [], "clients": [],
         "noKernelTun": False, "subnetIp": "10.0.0.0", "subnetCidr": 24},
        {"network": "tcp", "security": "none"}, sniff_none)

    # 15. AmneziaWG 3.1 embedded (s3/s4 >= 12 with header protection, own peer)
    awg_settings = {
        "server": {
            "privateKey": awg_srv_priv, "publicKey": awg_srv_pub,
            "subnetIp": "10.8.1.0", "subnetCidr": 24,
            "primaryDns": "8.8.8.8", "secondaryDns": "8.8.4.4",
            "externalInterface": "", "kernelMode": False,
            "ipv6Enabled": False, "ipv6Subnet": "", "ipv6ExternalInterface": "",
            "jc": 5, "jmin": 10, "jmax": 50, "s1": 30, "s2": 45, "s3": 20, "s4": 15,
            "h1": str(h1), "h2": str(h2), "h3": str(h3), "h4": str(h4),
            "i1": "", "i2": "", "i3": "", "i4": "", "i5": "",
            "headerProtectionKey": awg_hpk, "contentPaddingAddition": "",
            "rekeyAfterTime": "",
            "rekeyTimeout": "",
            "rejectAfterTime": "",
            "keepaliveTimeout": "",
            "maxHandshakeAttempts": "",
            "randomTrailers": True, "disableCookies": True,
        },
        "clients": [dict(awg_client, privateKey=awg_cli_priv, publicKey=awg_cli_pub,
                         allowedIPs=["10.8.1.2/32"], keepAlive=25)],
    }
    add("AmneziaWG 3.1", int(env("PORT_AMNEZIAWG")), "amneziawg",
        awg_settings, {"network": "tcp", "security": "none"}, sniff_none)

    # 16. Hysteria2 (UDP 443)
    add("Hysteria2", 443, "hysteria",
        {"version": 2, "clients": [client_record(email, sub_id, auth=hysteria_auth)]},
        {"network": "hysteria", "security": "tls", "tlsSettings": tls_h3,
         "hysteriaSettings": {"version": 2, "auth": "", "udpIdleTimeout": 60,
                              "masquerade": {"type": "string", "dir": "", "url": "",
                                             "rewriteHost": False, "insecure": False,
                                             "content": "<!doctype html><title>MediaBox</title>",
                                             "headers": {"Content-Type": "text/html; charset=utf-8"},
                                             "statusCode": 200}}})

    # 17. TUIC v5 (native sidecar)
    add("TUIC v5", int(env("PORT_TUIC")), "tuic",
        {"server": {"certificate": f"/etc/letsencrypt/live/{primary}/fullchain.pem",
                    "private_key": f"/etc/letsencrypt/live/{primary}/privkey.pem",
                    "congestion_control": "bbr", "alpn": ["h3"], "udp_relay_mode": "native",
                    "zero_rtt_handshake": True, "log_level": "info", "max_idle_time": 15,
                    "authentication_timeout": 3, "max_udp_relay_packet_size": 1500, "sni": primary},
         "clients": [client_record(email, sub_id, uuid=u_tuic, id=u_tuic, password=tuic_pw)]},
        {"network": "tcp", "security": "none"}, sniff_none)

    # 18. MTProto Telegram
    add("MTProto Telegram", int(env("PORT_MTPROTO")), "mtproto",
        {"fakeTlsDomain": target_host,
         "clients": [client_record(email, sub_id, secret=mt_secret, adTag="")]},
        {}, sniff_none)

    # 19. HTTP proxy
    add("HTTP Proxy", int(env("PORT_HTTP")), "http",
        {"accounts": [{"user": token(10), "pass": token(14)}], "allowTransparent": False},
        {"network": "tcp", "security": "none"})

    # 20. Mixed SOCKS/HTTP
    add("Mixed SOCKS HTTP", int(env("PORT_MIXED")), "mixed",
        {"auth": "password", "accounts": [{"user": token(10), "pass": token(14)}],
         "udp": False, "ip": "127.0.0.1"},
        {"network": "tcp", "security": "none"})

    # 21. Dokodemo-door / Tunnel
    add("Dokodemo Tunnel", int(env("PORT_TUNNEL")), "tunnel",
        {"rewriteAddress": "1.1.1.1", "rewritePort": 53, "portMap": {},
         "allowedNetwork": "tcp,udp", "followRedirect": False},
        {"network": "tcp", "security": "none"})

    # 22. MASQUE CONNECT-IP (HTTP/3)
    add("MASQUE", int(env("PORT_MASQUE")), "masque",
        {"clients": [client_record(email, sub_id, password=masque_pw)],
         "address": ["10.14.0.1/24", "fd14::1/64"], "mtu": 1350},
        {"network": "masque", "security": "tls", "tlsSettings": tls_h3,
         "masqueSettings": {"path": "/.well-known/masque/ip/*/*/"}})

    return specs, universal, awg_client, ss_user_key, trojan_pw, tuic_pw, masque_pw, hysteria_auth, u_vless


def sql_literal(obj) -> str:
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return "'" + text.replace("'", "''") + "'"


def build_sql(specs, universal, awg_client):
    primary = env("PRIMARY_DOMAIN")
    now = int(time.time())
    lines = []

    settings_pairs = {
        "subPort": env("PORT_SUB"),
        "subPath": env("SUB_PATH"),
        "subURI": f"https://{primary}{env('SUB_PATH')}",
        "subJsonPath": env("JSON_SUB_PATH") + "/",
        "subJsonURI": f"https://{primary}{env('JSON_SUB_PATH')}?name=",
        "subEnable": "true",
        "subEncrypt": "true",
        "subShowInfo": "true",
        "subUpdates": "12",
        "sessionMaxAge": "60",
        "pageSize": "100",
        "timeLocation": "Europe/Moscow",
        "webListen": "",
        "webDomain": "",
        "webCertFile": "",
        "webKeyFile": "",
        "secretEnable": "false",
        "tgBotEnable": "false",
    }
    for key, val in settings_pairs.items():
        lines.append(f"INSERT OR REPLACE INTO settings(key,value) VALUES ({sql_literal(key)},{sql_literal(val)});")

    for spec in specs:
        listen = "'" + spec["listen"].replace("'", "''") + "'"
        lines.append(
            "INSERT OR IGNORE INTO inbounds(user_id,up,down,total,remark,enable,expiry_time,listen,port,protocol,"
            "settings,stream_settings,tag,sniffing) VALUES "
            f"(1,0,0,0,{sql_literal(spec['remark'])},1,0,{listen},{spec['port']},"
            f"{sql_literal(spec['protocol'])},{sql_literal(spec['settings'])},"
            f"{sql_literal(spec['stream'])},{sql_literal(spec['tag'])},{sql_literal(spec['sniffing'])});"
        )

    con = sqlite3.connect(":memory:")
    has_group = "group_id" in [r[1] for r in con.execute("PRAGMA table_info(hosts)")]
    gid_col = '"group_id",' if has_group else ""
    for spec in specs:
        gid = "'" + token(16) + "'," if has_group else ""
        h = spec["host"]
        lines.append(
            f"INSERT OR IGNORE INTO hosts(inbound_id,{gid_col}sort_order,remark,address,port,security,fingerprint,alpn) "
            "VALUES ((SELECT id FROM inbounds WHERE tag=" + sql_literal(spec["tag"]) + "),"
            f"{gid}0,{sql_literal(h['remark'])},{sql_literal(h['address'])},{h['port']},"
            f"{sql_literal(h['security'])},{sql_literal(h['fingerprint'])},{sql_literal(h['alpn'])});"
        )

    for client in (universal, awg_client):
        cols = ["email", "sub_id", "password", "auth", "flow", "secret",
                "wg_private_key", "wg_public_key", "wg_allowed_ips",
                "limit_ip", "total_gb", "expiry_time", "enable", "tg_id", "comment", "reset",
                "created_at", "updated_at"]
        vals = [client.get("email", ""), client.get("subId", ""), client.get("password", ""),
                client.get("auth", ""), client.get("flow", ""), client.get("secret", ""),
                client.get("wg_private_key", ""), client.get("wg_public_key", ""),
                client.get("wg_allowed_ips", ""), 0, 0, 0, 1, 0, "", 0, now, now]
        lines.append(
            "INSERT OR IGNORE INTO clients(" + ",".join(cols) + ") VALUES (" +
            ",".join(sql_literal(v) if isinstance(v, str) else str(v) for v in vals) + ");"
        )

    con.close()
    lines.append(
        "INSERT OR IGNORE INTO client_inbounds(client_id,inbound_id,created_at) "
        "SELECT (SELECT id FROM clients WHERE email=" + sql_literal(universal["email"]) + "),id," + str(now) +
        " FROM inbounds WHERE protocol!='amneziawg';"
    )
    lines.append(
        "INSERT OR IGNORE INTO client_inbounds(client_id,inbound_id,created_at) "
        "SELECT (SELECT id FROM clients WHERE email=" + sql_literal(awg_client["email"]) + "),id," + str(now) +
        " FROM inbounds WHERE protocol='amneziawg';"
    )
    lines.append("--FLOW_OVERRIDE--")
    return "\n".join(lines) + "\n"


def _db_counts(con):
    counts = {}
    for table in ("inbounds", "clients", "hosts", "client_inbounds"):
        try:
            counts[table] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.OperationalError:
            counts[table] = None
    return counts


def _expected_inbound_remarks(specs):
    return {s["remark"] for s in specs}


def _existing_inbound_remarks(con):
    try:
        rows = con.execute("SELECT remark FROM inbounds").fetchall()
        return {r[0] for r in rows}
    except sqlite3.OperationalError:
        return set()


def _existing_client_emails(con):
    try:
        rows = con.execute("SELECT email FROM clients").fetchall()
        return {r[0] for r in rows}
    except sqlite3.OperationalError:
        return set()


def _split_sql_statements(script: str) -> list[str]:
    """Split a SQL script into individual statements, ignoring comments."""
    statements = []
    buf = []
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or stripped == "":
            continue
        buf.append(line)
        if stripped.rstrip().endswith(";"):
            statements.append("\n".join(buf))
            buf = []
    if buf:
        remaining = "\n".join(buf).strip()
        if remaining:
            statements.append(remaining)
    return statements


def apply_sql(specs, universal, awg_client):
    script = build_sql(specs, universal, awg_client)
    flow_stmts = []

    con = sqlite3.connect(DB_PATH)
    try:
        con.execute("BEGIN IMMEDIATE")
        counts = _db_counts(con)
        inbounds_n = counts["inbounds"] or 0
        clients_n = counts["clients"] or 0
        hosts_n = counts["hosts"] or 0
        links_n = counts["client_inbounds"] or 0

        expected_inbounds = len(specs)
        expected_clients = 2
        expected_hosts = len(specs)
        expected_links = len(specs)  # one client_inbound per inbound

        empty = (inbounds_n == 0 and clients_n == 0 and hosts_n == 0 and links_n == 0)
        full = (inbounds_n == expected_inbounds and clients_n == expected_clients
                and hosts_n == expected_hosts and links_n == expected_links)

        if not empty and not full:
            con.execute("ROLLBACK")
            raise RuntimeError(
                f"Database is partially populated: inbounds={inbounds_n}/{expected_inbounds}, "
                f"clients={clients_n}/{expected_clients}, hosts={hosts_n}/{expected_hosts}, "
                f"client_inbounds={links_n}/{expected_links}. "
                "Refusing to import over a partially filled or contradictory database."
            )

        if full:
            # Idempotent: database already complete, skip import.
            con.execute("ROLLBACK")
            print(f"panel_db: database already complete ({inbounds_n} inbounds, {clients_n} clients), skipping import")
            return

        # Empty database: full transactional import.
        if has_flow_col := "flow_override" in [r[1] for r in con.execute("PRAGMA table_info(client_inbounds)")]:
            for remark in ("VLESS REALITY TCP", "VLESS TLS TCP"):
                flow_stmts.append(
                    "UPDATE client_inbounds SET flow_override='xtls-rprx-vision' "
                    "WHERE client_id=(SELECT id FROM clients WHERE email=" + sql_literal(universal["email"]) + ") "
                    "AND inbound_id=(SELECT id FROM inbounds WHERE remark=" + sql_literal(remark) + ");"
                )
        script = script.replace("--FLOW_OVERRIDE--", "\n".join(flow_stmts))

        statements = _split_sql_statements(script)
        for stmt in statements:
            con.execute(stmt)

        con.execute("COMMIT")
        print(f"panel_db: imported {len(specs)} inbounds and 2 clients")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        con.close()


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--apply", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    ap.parse_args()

    specs, universal, awg_client, *_ = build_specs()
    assert len(specs) == 22, f"expected 22 inbounds, got {len(specs)}"
    ports = [s["port"] for s in specs if s["port"] > 0]
    assert len(ports) == len(set(ports)), "duplicate inbound port"
    for s in specs:
        json.dumps(s["settings"])
        json.dumps(s["stream"])
    if "--dry-run" in sys.argv:
        print(f"panel_db: {len(specs)} inbounds, {len(ports)} unique TCP/UDP ports, "
              f"2 clients (universal + AWG), SQL {len(build_sql(specs, universal, awg_client))} bytes, OK")
    else:
        apply_sql(specs, universal, awg_client)
        print(f"panel_db: imported {len(specs)} inbounds and 2 clients")


if __name__ == "__main__":
    main()
