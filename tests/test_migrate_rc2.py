#!/usr/bin/env python3
"""Offline unit tests for --migrate-rc2 preflight (lib/core.sh)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))

# Check if sqlite3 is available for SQLite-dependent tests
_HAS_SQLITE3 = False
try:
    subprocess.run(["sqlite3", "--version"], capture_output=True, check=True)
    _HAS_SQLITE3 = True
except (FileNotFoundError, subprocess.CalledProcessError):
    pass


# We test the bash functions by sourcing core.sh in a subprocess.
# Each test sets up a fixture directory with mocked state and checks
# that verify_migrate_rc2_state behaves correctly.


@unittest.skipUnless(_HAS_SQLITE3, "sqlite3 not available in test environment")
class TestMigrateRC2(unittest.TestCase):
    """Fixture-based tests for migrate-rc2 preflight validation."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="migrate-rc2-")
        self.etc_xui = os.path.join(self.tmp, "etc/x-ui")
        self.etc_letsencrypt = os.path.join(self.tmp, "etc/letsencrypt/live/panel.example.com")
        self.etc_nginx = os.path.join(self.tmp, "etc/nginx")
        self.usr_local_xui = os.path.join(self.tmp, "usr/local/x-ui")
        self.usr_bin = os.path.join(self.tmp, "usr/bin")
        os.makedirs(self.etc_xui, exist_ok=True)
        os.makedirs(self.etc_letsencrypt, exist_ok=True)
        os.makedirs(os.path.join(self.etc_nginx, "stream-enabled"), exist_ok=True)
        os.makedirs(os.path.join(self.etc_nginx, "sites-available"), exist_ok=True)
        os.makedirs(self.usr_local_xui, exist_ok=True)
        os.makedirs(self.usr_bin, exist_ok=True)

        # Create empty panel database with required tables
        import sqlite3
        db_path = os.path.join(self.etc_xui, "x-ui.db")
        con = sqlite3.connect(db_path)
        con.executescript("""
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
        """)
        con.commit()
        con.close()

        # Create a real self-signed certificate for openssl validation
        import subprocess as _sp
        cert_dir = self.etc_letsencrypt
        _sp.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout",
                 os.path.join(cert_dir, "privkey.pem"),
                 "-out", os.path.join(cert_dir, "fullchain.pem"),
                 "-days", "365", "-nodes", "-subj",
                 "/CN=panel.example.com"],
                capture_output=True, check=True)

        # Create nginx config files
        for f in ["sni_router.conf", "00-global.conf", "10-redirect.conf",
                  "20-web.conf", "30-secondary.conf"]:
            with open(os.path.join(self.etc_nginx, "stream-enabled", f), "w") as fh:
                fh.write("# mock nginx config\n")
        with open(os.path.join(self.etc_nginx, "sites-available", "00-global.conf"), "w") as fh:
            fh.write("# mock\n")
        with open(os.path.join(self.etc_nginx, "sites-available", "10-redirect.conf"), "w") as fh:
            fh.write("# mock\n")
        with open(os.path.join(self.etc_nginx, "sites-available", "20-web.conf"), "w") as fh:
            fh.write("# mock\n")
        with open(os.path.join(self.etc_nginx, "sites-available", "30-secondary.conf"), "w") as fh:
            fh.write("# mock\n")

        # Create core CLI and Xray binaries (mock scripts)
        xray_bin_dir = os.path.join(self.usr_local_xui, "bin")
        os.makedirs(xray_bin_dir, exist_ok=True)
        with open(os.path.join(self.usr_bin, "x-ui"), "w") as fh:
            fh.write("#!/bin/sh\necho 'v3.13.0'\n")
        os.chmod(os.path.join(self.usr_bin, "x-ui"), 0o755)
        with open(os.path.join(xray_bin_dir, "xray-linux-amd64"), "w") as fh:
            fh.write("#!/bin/sh\necho 'Xray 26.12.22'\n")
        os.chmod(os.path.join(xray_bin_dir, "xray-linux-amd64"), 0o755)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_guard(self, extra_env=None):
        """Run preflight_guard migrate-rc2 in a subprocess with fixture state."""
        env = os.environ.copy()
        env.update({
            "XUI_STATE_DB_DIR": self.etc_xui,
            "XUI_STATE_DB": os.path.join(self.etc_xui, "x-ui.db"),
            "XUI_STATE_UNIT": os.path.join(self.tmp, "etc/systemd/system/x-ui.service"),
            "XUI_STATE_CORE": self.usr_local_xui,
            "XUI_STATE_CLI": os.path.join(self.usr_bin, "x-ui"),
            "XUI_STATE_CERT_ROOT": os.path.join(self.tmp, "etc/letsencrypt/live"),
            "XUI_STATE_NGINX_CONF": os.path.join(self.etc_nginx, "stream-enabled", "sni_router.conf"),
            "XUI_STATE_NGINX_MAIN": os.path.join(self.etc_nginx, "nginx.conf"),
            "PRIMARY_DOMAIN": "panel.example.com",
            "SECONDARY_DOMAIN": "cover.example.com",
            "INSTALL_ROOT": os.path.join(os.path.dirname(__file__), ".."),
        })
        if extra_env:
            env.update(extra_env)
        import subprocess
        # Convert Windows paths to Unix-style for Git Bash
        def to_unix(p):
            if os.name == "nt":
                p = p.replace("\\", "/")
                import re
                m = re.match(r'^([a-zA-Z]):/(.*)$', p)
                if m:
                    p = f"/{m.group(1).lower()}/{m.group(2)}"
            return p

        install_root = to_unix(os.path.join(os.path.dirname(__file__), ".."))
        core_sh = f"{install_root}/lib/core.sh"
        script = (
            f"source {core_sh}\n"
            "preflight_guard migrate-rc2\n"
            "echo GUARD_OK\n"
        )
        # Convert all path env vars to Unix format
        for k in ("XUI_STATE_DB_DIR", "XUI_STATE_DB", "XUI_STATE_UNIT",
                  "XUI_STATE_CORE", "XUI_STATE_CLI", "XUI_STATE_CERT_ROOT",
                  "XUI_STATE_NGINX_CONF", "XUI_STATE_NGINX_MAIN"):
            if k in env:
                env[k] = to_unix(env[k])
        result = subprocess.run(
            ["bash", "-c", script],
            capture_output=True, text=True, env=env
        )
        # Always print output for debugging
        print(f"DEBUG rc={result.returncode} stdout={result.stdout!r} stderr={result.stderr!r}")
        return result

    def test_valid_rc2_state_passes(self):
        """Valid RC2 state (empty DB, cert, services inactive) passes preflight."""
        result = self._run_guard()
        self.assertEqual(result.returncode, 0, f"guard failed: {result.stderr}")
        self.assertIn("GUARD_OK", result.stdout)

    def test_checkpoint_exists_blocks(self):
        """Existing checkpoint blocks migrate-rc2."""
        ckpt_path = os.path.join(self.tmp, "checkpoint.json")
        with open(ckpt_path, "w") as fh:
            fh.write('{"schema_version": 1, "params": {}}')
        result = self._run_guard(extra_env={"XUI_STATE_CHECKPOINT": ckpt_path})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checkpoint already exists", result.stderr.lower())

    def test_missing_db_blocks(self):
        """Missing panel database blocks migrate-rc2."""
        os.remove(os.path.join(self.etc_xui, "x-ui.db"))
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing", result.stderr.lower())

    def test_nonempty_db_blocks(self):
        """Non-empty panel database blocks migrate-rc2."""
        import sqlite3
        db_path = os.path.join(self.etc_xui, "x-ui.db")
        con = sqlite3.connect(db_path)
        con.execute("INSERT INTO inbounds(remark, port, protocol, settings, stream_settings, tag, sniffing) VALUES ('test', 1000, 'vless', '{}', '{}', 'in-test', '{}')")
        con.commit()
        con.close()
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not empty", result.stderr.lower())

    def test_missing_cert_blocks(self):
        """Missing certificate blocks migrate-rc2."""
        os.remove(os.path.join(self.etc_letsencrypt, "fullchain.pem"))
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("certificate", result.stderr.lower())

    def test_missing_nginx_config_blocks(self):
        """Missing nginx config blocks migrate-rc2."""
        os.remove(os.path.join(self.etc_nginx, "stream-enabled", "sni_router.conf"))
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing", result.stderr.lower())

    def test_wrong_core_version_blocks(self):
        """Wrong 3X-UI version blocks migrate-rc2."""
        with open(os.path.join(self.usr_bin, "x-ui"), "w") as fh:
            fh.write("#!/bin/sh\necho 'v3.12.0'\n")
        os.chmod(os.path.join(self.usr_bin, "x-ui"), 0o755)
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version", result.stderr.lower())

    def test_wrong_xray_version_blocks(self):
        """Wrong Xray version blocks migrate-rc2."""
        xray_dir = os.path.join(self.usr_local_xui, "bin")
        os.makedirs(xray_dir, exist_ok=True)
        with open(os.path.join(xray_dir, "xray-linux-amd64"), "w") as fh:
            fh.write("#!/bin/sh\necho 'Xray 26.11.9'\n")
        os.chmod(os.path.join(xray_dir, "xray-linux-amd64"), 0o755)
        result = self._run_guard()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("version", result.stderr.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
