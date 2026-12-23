#!/usr/bin/env python3
"""Offline idempotency tests for lib/panel_db.py SQL import."""
import os
import sys
import sqlite3
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import panel_db  # noqa: E402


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


class FakeEnv:
    """Context manager to temporarily set environment variables."""
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.orig = {}
    def __enter__(self):
        for k, v in self.kwargs.items():
            self.orig[k] = os.environ.get(k)
            os.environ[k] = v
        return self
    def __exit__(self, *a):
        for k, v in self.orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def make_specs():
    """Minimal 22-spec list with unique ports and remarks."""
    specs = []
    remarks = [
        "VLESS REALITY TCP", "VLESS TLS TCP", "VLESS WebSocket", "VLESS gRPC",
        "VLESS HTTPUpgrade", "VLESS XHTTP", "VLESS mKCP", "VMess TLS TCP",
        "VMess REALITY TCP", "Trojan gRPC", "Trojan TLS TCP", "Classic Shadowsocks",
        "Shadowsocks 2022", "WireGuard", "AmneziaWG 3.1", "Hysteria2", "TUIC v5",
        "MTProto", "HTTP Proxy", "Mixed SOCKS/HTTP", "Dokodemo Tunnel", "MASQUE",
    ]
    for i, remark in enumerate(remarks):
        specs.append({
            "remark": remark,
            "port": 20001 + i,
            "protocol": "vless" if "VLESS" in remark else "vmess" if "VMess" in remark else "trojan",
            "listen": "0.0.0.0",
            "settings": "{}",
            "stream": "{}",
            "tag": f"in-{i+1}",
            "sniffing": "{}",
            "host": {
                "remark": f"host-{i+1}",
                "address": "example.com",
                "port": 443,
                "security": "same",
                "fingerprint": "chrome",
                "alpn": "h2",
            },
        })
    return specs


class TestSqlIdempotent(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sqltest-")
        self.db_path = os.path.join(self.tmp, "x-ui.db")

    def _init_empty_db(self):
        con = sqlite3.connect(self.db_path)
        con.executescript(SCHEMA)
        con.commit()
        con.close()

    def _counts(self, con):
        return {
            "inbounds": con.execute("SELECT COUNT(*) FROM inbounds").fetchone()[0],
            "clients": con.execute("SELECT COUNT(*) FROM clients").fetchone()[0],
            "hosts": con.execute("SELECT COUNT(*) FROM hosts").fetchone()[0],
            "client_inbounds": con.execute("SELECT COUNT(*) FROM client_inbounds").fetchone()[0],
        }

    def test_empty_db_full_import(self):
        self._init_empty_db()
        specs = make_specs()
        universal = {"email": "media@panel.example.com", "subId": "sub1", "password": "pw1",
                     "auth": "", "flow": "", "secret": "", "wg_private_key": "",
                     "wg_public_key": "", "wg_allowed_ips": ""}
        awg = {"email": "awg@panel.example.com", "subId": "sub2", "password": "pw2",
               "auth": "", "flow": "", "secret": "", "wg_private_key": "",
               "wg_public_key": "", "wg_allowed_ips": ""}
        with FakeEnv(PRIMARY_DOMAIN="panel.example.com",
                     SUB_PATH="/sub/", JSON_SUB_PATH="/json",
                     XHTTP_SOCK="/dev/shm/test.sock",
                     DIAG_PATH="/net/", DIAG_TOKEN="tok",
                     CLIENT_EMAIL=universal["email"], CLIENT_SUB_ID="sub1",
                     **{f"PORT_{k}": str(20001 + i) for i, k in enumerate([
                         "PANEL", "SUB", "VLESS_TLS", "VLESS_WS", "VLESS_GRPC",
                         "VLESS_HU", "VLESS_KCP", "VMESS_TLS", "VMESS_REALITY",
                         "TROJAN_GRPC", "TROJAN_TLS", "CLASSIC_SS", "SS2022",
                         "WIREGUARD", "AMNEZIAWG", "TUIC", "MTPROTO",
                         "HTTP", "MIXED", "TUNNEL", "MASQUE", "MTR"])}):
            panel_db.DB_PATH = self.db_path
            panel_db.apply_sql(specs, universal, awg)
        con = sqlite3.connect(self.db_path)
        c = self._counts(con)
        con.close()
        self.assertEqual(c["inbounds"], 22)
        self.assertEqual(c["clients"], 2)
        self.assertEqual(c["hosts"], 22)
        self.assertEqual(c["client_inbounds"], 22)

    def test_reimport_is_idempotent(self):
        self._init_empty_db()
        specs = make_specs()
        universal = {"email": "media@panel.example.com", "subId": "sub1", "password": "pw1",
                     "auth": "", "flow": "", "secret": "", "wg_private_key": "",
                     "wg_public_key": "", "wg_allowed_ips": ""}
        awg = {"email": "awg@panel.example.com", "subId": "sub2", "password": "pw2",
               "auth": "", "flow": "", "secret": "", "wg_private_key": "",
               "wg_public_key": "", "wg_allowed_ips": ""}
        env = FakeEnv(PRIMARY_DOMAIN="panel.example.com",
                      SUB_PATH="/sub/", JSON_SUB_PATH="/json",
                      XHTTP_SOCK="/dev/shm/test.sock",
                      DIAG_PATH="/net/", DIAG_TOKEN="tok",
                      CLIENT_EMAIL=universal["email"], CLIENT_SUB_ID="sub1",
                      **{f"PORT_{k}": str(20001 + i) for i, k in enumerate([
                          "PANEL", "SUB", "VLESS_TLS", "VLESS_WS", "VLESS_GRPC",
                          "VLESS_HU", "VLESS_KCP", "VMESS_TLS", "VMESS_REALITY",
                          "TROJAN_GRPC", "TROJAN_TLS", "CLASSIC_SS", "SS2022",
                          "WIREGUARD", "AMNEZIAWG", "TUIC", "MTPROTO",
                          "HTTP", "MIXED", "TUNNEL", "MASQUE", "MTR"])})

        with env:
            panel_db.DB_PATH = self.db_path
            panel_db.apply_sql(specs, universal, awg)
        con = sqlite3.connect(self.db_path)
        c1 = self._counts(con)
        con.close()

        # Re-import: should detect full DB and skip
        with env:
            panel_db.DB_PATH = self.db_path
            panel_db.apply_sql(specs, universal, awg)
        con = sqlite3.connect(self.db_path)
        c2 = self._counts(con)
        con.close()
        self.assertEqual(c1, c2, "Re-import changed database row counts")

        # Verify no duplicate tags
        con = sqlite3.connect(self.db_path)
        tags = con.execute("SELECT tag, COUNT(*) as c FROM inbounds GROUP BY tag HAVING c > 1").fetchall()
        con.close()
        self.assertEqual(len(tags), 0, f"Duplicate inbound tags found: {tags}")

    def test_partial_db_refused(self):
        """Partially filled DB should be refused."""
        self._init_empty_db()
        con = sqlite3.connect(self.db_path)
        con.execute("INSERT INTO inbounds(remark, port, protocol, settings, stream_settings, tag, sniffing) VALUES ('test', 1000, 'vless', '{}', '{}', 'in-test', '{}')")
        con.commit()
        con.close()

        specs = make_specs()
        universal = {"email": "media@panel.example.com", "subId": "sub1", "password": "pw1",
                     "auth": "", "flow": "", "secret": "", "wg_private_key": "",
                     "wg_public_key": "", "wg_allowed_ips": ""}
        awg = {"email": "awg@panel.example.com", "subId": "sub2", "password": "pw2",
               "auth": "", "flow": "", "secret": "", "wg_private_key": "",
               "wg_public_key": "", "wg_allowed_ips": ""}
        env = FakeEnv(PRIMARY_DOMAIN="panel.example.com",
                      SUB_PATH="/sub/", JSON_SUB_PATH="/json",
                      XHTTP_SOCK="/dev/shm/test.sock",
                      DIAG_PATH="/net/", DIAG_TOKEN="tok",
                      CLIENT_EMAIL=universal["email"], CLIENT_SUB_ID="sub1",
                      **{f"PORT_{k}": str(20001 + i) for i, k in enumerate([
                          "PANEL", "SUB", "VLESS_TLS", "VLESS_WS", "VLESS_GRPC",
                          "VLESS_HU", "VLESS_KCP", "VMESS_TLS", "VMESS_REALITY",
                          "TROJAN_GRPC", "TROJAN_TLS", "CLASSIC_SS", "SS2022",
                          "WIREGUARD", "AMNEZIAWG", "TUIC", "MTPROTO",
                          "HTTP", "MIXED", "TUNNEL", "MASQUE", "MTR"])})

        with env:
            panel_db.DB_PATH = self.db_path
            with self.assertRaises(RuntimeError):
                panel_db.apply_sql(specs, universal, awg)

    def test_rollback_on_sql_error(self):
        """SQL error mid-import must roll back all changes.
        
        Uses SQLite authorizer to deny the 5th SQL statement, simulating a
        constraint failure. Verifies that no partial data remains after the
        rollback. Uses a separate temp DB to avoid cross-test contamination.
        """
        rollback_db = os.path.join(self.tmp, "rollback.db")
        con = sqlite3.connect(rollback_db)
        con.executescript(SCHEMA)
        con.commit()
        con.close()
        panel_db.DB_PATH = rollback_db
        specs = make_specs()
        universal = {"email": "media@panel.example.com", "subId": "sub1", "password": "pw1",
                     "auth": "", "flow": "", "secret": "", "wg_private_key": "",
                     "wg_public_key": "", "wg_allowed_ips": ""}
        awg = {"email": "awg@panel.example.com", "subId": "sub2", "password": "pw2",
               "auth": "", "flow": "", "secret": "", "wg_private_key": "",
               "wg_public_key": "", "wg_allowed_ips": ""}
        env = FakeEnv(PRIMARY_DOMAIN="panel.example.com",
                      SUB_PATH="/sub/", JSON_SUB_PATH="/json",
                      XHTTP_SOCK="/dev/shm/test.sock",
                      DIAG_PATH="/net/", DIAG_TOKEN="tok",
                      CLIENT_EMAIL=universal["email"], CLIENT_SUB_ID="sub1",
                      **{f"PORT_{k}": str(20001 + i) for i, k in enumerate([
                          "PANEL", "SUB", "VLESS_TLS", "VLESS_WS", "VLESS_GRPC",
                          "VLESS_HU", "VLESS_KCP", "VMESS_TLS", "VMESS_REALITY",
                          "TROJAN_GRPC", "TROJAN_TLS", "CLASSIC_SS", "SS2022",
                          "WIREGUARD", "AMNEZIAWG", "TUIC", "MTPROTO",
                          "HTTP", "MIXED", "TUNNEL", "MASQUE", "MTR"])})

        call_count = {"n": 0}

        def authorizer(action, arg1, arg2, dbname, source):
            call_count["n"] += 1
            # Deny the 5th SQL statement execution (simulated constraint failure)
            if call_count["n"] == 5 and action == sqlite3.SQLITE_INSERT:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        with env:
            panel_db.DB_PATH = self.db_path
            orig_connect = sqlite3.connect

            def connecting(*args, **kwargs):
                con = orig_connect(*args, **kwargs)
                con.set_authorizer(authorizer)
                return con

            sqlite3.connect = connecting
            try:
                panel_db.apply_sql(specs, universal, awg)
                self.fail("Expected sqlite3.OperationalError due to authorizer denial")
            except sqlite3.OperationalError:
                pass  # Expected
            finally:
                sqlite3.connect = orig_connect

        # Verify full rollback: database should still be completely empty
        con = sqlite3.connect(rollback_db)
        c = self._counts(con)
        con.close()
        self.assertEqual(c["inbounds"], 0, "Rollback failed: inbounds table not empty")
        self.assertEqual(c["clients"], 0, "Rollback failed: clients table not empty")
        self.assertEqual(c["hosts"], 0, "Rollback failed: hosts table not empty")
        self.assertEqual(c["client_inbounds"], 0, "Rollback failed: client_inbounds table not empty")


if __name__ == "__main__":
    unittest.main(verbosity=2)
