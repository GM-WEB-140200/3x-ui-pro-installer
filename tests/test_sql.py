#!/usr/bin/env python3
"""Offline validation of generated 22-inbound SQL against a mock schema."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import panel_db  # noqa: E402

os.environ.setdefault("PRIMARY_DOMAIN", "panel.example.com")
for i, key in enumerate([
    "PORT_PANEL", "PORT_SUB", "PORT_VLESS_TLS", "PORT_VLESS_WS", "PORT_VLESS_GRPC",
    "PORT_VLESS_HU", "PORT_VLESS_KCP", "PORT_VMESS_TLS", "PORT_VMESS_REALITY",
    "PORT_TROJAN_GRPC", "PORT_TROJAN_TLS", "PORT_CLASSIC_SS", "PORT_SS2022",
    "PORT_WIREGUARD", "PORT_AMNEZIAWG", "PORT_TUIC", "PORT_MTPROTO",
    "PORT_HTTP", "PORT_MIXED", "PORT_TUNNEL", "PORT_MASQUE", "PORT_MTR",
]):
    os.environ.setdefault(key, str(20001 + i))

SCHEMA = """
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE inbounds(id INTEGER PRIMARY KEY, user_id INT, up INT, down INT, total INT,
  remark TEXT, enable INT, expiry_time INT, listen TEXT, port INT, protocol TEXT,
  settings TEXT, stream_settings TEXT, tag TEXT, sniffing TEXT);
CREATE TABLE hosts(id INTEGER PRIMARY KEY, inbound_id INT, group_id TEXT, sort_order INT,
  remark TEXT, address TEXT, port INT, security TEXT, fingerprint TEXT, alpn TEXT);
CREATE TABLE clients(id INTEGER PRIMARY KEY, email TEXT, sub_id TEXT, uuid TEXT, password TEXT,
  auth TEXT, flow TEXT, secret TEXT, wg_private_key TEXT, wg_public_key TEXT,
  wg_allowed_ips TEXT, limit_ip INT, total_gb INT, expiry_time INT, enable INT,
  tg_id INT, comment TEXT, reset INT, created_at INT, updated_at INT);
CREATE TABLE client_inbounds(client_id INT, inbound_id INT, flow_override TEXT, created_at INT);
"""


def main():
    specs, universal, awg, *_ = panel_db.build_specs()
    assert len(specs) == 22
    ports = [s["port"] for s in specs if s["port"] > 0]
    assert len(ports) == len(set(ports))
    db = __import__("sqlite3").connect(":memory:")
    db.executescript(SCHEMA)
    sql = panel_db.build_sql(specs, universal, awg).replace("--FLOW_OVERRIDE--", "")
    db.executescript(sql)
    assert db.execute("SELECT count(*) FROM inbounds").fetchone()[0] == 22
    assert db.execute("SELECT sum(enable) FROM inbounds").fetchone()[0] == 22
    assert db.execute("SELECT count(*) FROM hosts").fetchone()[0] == 22
    assert db.execute("SELECT count(*) FROM clients").fetchone()[0] == 2
    assert db.execute("SELECT count(*) FROM client_inbounds").fetchone()[0] == 22
    assert db.execute("SELECT count(DISTINCT port) FROM inbounds WHERE port>0").fetchone()[0] == 21
    print("SQL mock: 22 inbounds / 22 enabled / 22 hosts / 2 clients / 22 links / 21 unique ports, OK")


if __name__ == "__main__":
    main()
