#!/usr/bin/env python3
"""Offline unit tests for Nginx stream module deduplication (lib/nginx.py)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import nginx  # noqa: E402


class TestNginxStreamModule(unittest.TestCase):
    """Fixture-based tests: no real Nginx installation required."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nginx-test-")
        self.main_conf = os.path.join(self.tmp, "nginx.conf")
        self.modules_dir = os.path.join(self.tmp, "modules-enabled")
        self.stream_dir = os.path.join(self.tmp, "stream-enabled")
        os.makedirs(self.modules_dir, exist_ok=True)
        os.makedirs(self.stream_dir, exist_ok=True)

        # Baseline nginx.conf without stream module
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""http {
    include /etc/nginx/modules-enabled/*.conf;
}
""")

        # Patch paths for fixture testing
        self._orig_main = nginx.MAIN_CONF
        self._orig_mods = nginx.MODULES_DIR
        self._orig_mod_so = nginx.MODULE_SO
        self._orig_stream = nginx.STREAM_DIR
        nginx.MAIN_CONF = self.main_conf
        nginx.MODULES_DIR = self.modules_dir
        nginx.MODULE_SO = os.path.join(self.modules_dir, "ngx_stream_module.so")
        nginx.STREAM_DIR = self.stream_dir

    def tearDown(self):
        nginx.MAIN_CONF = self._orig_main
        nginx.MODULES_DIR = self._orig_mods
        nginx.MODULE_SO = self._orig_mod_so
        nginx.STREAM_DIR = self._orig_stream
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_module_not_loaded_module_available(self):
        """Stream module available but not loaded: should add one load_module."""
        # Create the module .so file so stream_module_available() returns True
        open(nginx.MODULE_SO, "w").close()
        info = nginx.ensure_nginx_globals()
        self.assertTrue(info["changed"])
        self.assertEqual(info["loads"], 1)
        with open(self.main_conf) as fh:
            text = fh.read()
        self.assertEqual(text.count("ngx_stream_module.so"), 1)

    def test_module_already_loaded_once(self):
        """Stream module already loaded via modules-enabled: no duplicate load_module."""
        # Simulate Ubuntu 24.04: modules-enabled/50-mod-stream.conf loads it
        with open(os.path.join(self.modules_dir, "50-mod-stream.conf"), "w") as fh:
            fh.write('load_module modules/ngx_stream_module.so;\n')
        open(nginx.MODULE_SO, "w").close()
        # Pre-existing worker_rlimit_nofile and stream block so nothing else changes
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""http {
    include /etc/nginx/modules-enabled/*.conf;
}
worker_rlimit_nofile 16384;
stream { include /etc/nginx/stream-enabled/*.conf; }
""")
        info = nginx.ensure_nginx_globals()
        self.assertFalse(info["changed"])
        self.assertEqual(info["loads"], 1)

    def test_module_already_loaded_in_main_conf(self):
        """Stream module already loaded in main nginx.conf: no duplicate."""
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""load_module /usr/lib/nginx/modules/ngx_stream_module.so;
http {
    include /etc/nginx/modules-enabled/*.conf;
}
worker_rlimit_nofile 16384;
stream { include /etc/nginx/stream-enabled/*.conf; }
""")
        open(nginx.MODULE_SO, "w").close()
        info = nginx.ensure_nginx_globals()
        self.assertFalse(info["changed"])
        self.assertEqual(info["loads"], 1)

    def test_module_missing(self):
        """Stream module not available: should raise NginxSetupError."""
        # Ensure no module .so file exists
        if os.path.exists(nginx.MODULE_SO):
            os.remove(nginx.MODULE_SO)
        with self.assertRaises(nginx.NginxSetupError):
            nginx.ensure_nginx_globals()

    def test_idempotent_reapply(self):
        """Re-applying ensure_nginx_globals produces no changes on second call."""
        open(nginx.MODULE_SO, "w").close()
        info1 = nginx.ensure_nginx_globals()
        info2 = nginx.ensure_nginx_globals()
        self.assertTrue(info1["changed"])
        self.assertFalse(info2["changed"])
        self.assertEqual(info1["loads"], info2["loads"])

    def test_stream_block_not_duplicated(self):
        """stream {} block is added only once."""
        open(nginx.MODULE_SO, "w").close()
        # Pre-existing load_module, worker_rlimit_nofile and stream block
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""load_module /usr/lib/nginx/modules/ngx_stream_module.so;
http {
    include /etc/nginx/modules-enabled/*.conf;
}
worker_rlimit_nofile 16384;
stream { include /etc/nginx/stream-enabled/*.conf; }
""")
        info = nginx.ensure_nginx_globals()
        self.assertFalse(info["changed"])
        with open(self.main_conf) as fh:
            text = fh.read()
        self.assertEqual(text.count("stream {"), 1)

    def test_backup_created(self):
        """Backup is created before modifying nginx.conf."""
        open(nginx.MODULE_SO, "w").close()
        backup_path = self.main_conf + ".bak.xui-rc4"
        self.assertFalse(os.path.exists(backup_path))
        nginx.ensure_nginx_globals()
        self.assertTrue(os.path.exists(backup_path))

    def test_duplicate_removed_from_main_conf(self):
        """Reproduce server state: load_module in both nginx.conf and modules-enabled.
        The installer's duplicate in nginx.conf should be removed, keeping the system's."""
        # System load in modules-enabled (nginx-full default)
        with open(os.path.join(self.modules_dir, "50-mod-stream.conf"), "w") as fh:
            fh.write('load_module modules/ngx_stream_module.so;\n')
        # Installer's duplicate in nginx.conf (RC2 added this)
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""load_module /usr/lib/nginx/modules/ngx_stream_module.so;
http {
    include /etc/nginx/modules-enabled/*.conf;
}
worker_rlimit_nofile 16384;
stream { include /etc/nginx/stream-enabled/*.conf; }
""")
        open(nginx.MODULE_SO, "w").close()
        info = nginx.ensure_nginx_globals()
        self.assertTrue(info["changed"])
        self.assertEqual(info["loads"], 1)
        with open(self.main_conf) as fh:
            text = fh.read()
        # Only one load_module should remain, and it should NOT be in nginx.conf
        self.assertEqual(text.count("ngx_stream_module.so"), 0,
                         "nginx.conf should not contain load_module after dedup")
        # The modules-enabled file should be untouched
        with open(os.path.join(self.modules_dir, "50-mod-stream.conf")) as fh:
            mod_text = fh.read()
        self.assertIn("ngx_stream_module.so", mod_text)

    def test_duplicate_in_main_conf_only(self):
        """Two load_module directives both in nginx.conf: refuse to edit."""
        with open(self.main_conf, "w", encoding="utf-8") as fh:
            fh.write("""load_module /usr/lib/nginx/modules/ngx_stream_module.so;
load_module /usr/lib/nginx/modules/ngx_stream_module.so;
http {
    include /etc/nginx/modules-enabled/*.conf;
}
worker_rlimit_nofile 16384;
stream { include /etc/nginx/stream-enabled/*.conf; }
""")
        open(nginx.MODULE_SO, "w").close()
        with self.assertRaises(nginx.NginxSetupError):
            nginx.ensure_nginx_globals()

    def test_backup_rc4_naming(self):
        """Backup file uses .bak.xui-rc4 suffix."""
        open(nginx.MODULE_SO, "w").close()
        backup_path = self.main_conf + ".bak.xui-rc4"
        self.assertFalse(os.path.exists(backup_path))
        nginx.ensure_nginx_globals()
        self.assertTrue(os.path.exists(backup_path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
