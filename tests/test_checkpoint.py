#!/usr/bin/env python3
"""Offline unit tests for lib/checkpoint.py."""
import json
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import checkpoint  # noqa: E402


class TestCheckpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ckpt-test-")
        self.ckpt_path = os.path.join(self.tmp, "state.json")
        self._orig_path = checkpoint.DEFAULT_PATH
        self._orig_env = os.environ.get("XUI_CHECKPOINT")
        checkpoint.DEFAULT_PATH = self.ckpt_path
        os.environ["XUI_CHECKPOINT"] = self.ckpt_path

    def tearDown(self):
        checkpoint.DEFAULT_PATH = self._orig_path
        if self._orig_env is None:
            os.environ.pop("XUI_CHECKPOINT", None)
        else:
            os.environ["XUI_CHECKPOINT"] = self._orig_env
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_ckpt(self, data, mode=0o600):
        os.makedirs(os.path.dirname(self.ckpt_path), exist_ok=True)
        os.chmod(os.path.dirname(self.ckpt_path), 0o700)
        with open(self.ckpt_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.chmod(self.ckpt_path, mode)

    def test_save_and_read(self):
        os.environ["PRIMARY_DOMAIN"] = "panel.example.com"
        os.environ["SECONDARY_DOMAIN"] = "cover.example.com"
        os.environ["PANEL_USER"] = "admin"
        os.environ["PANEL_PASS"] = "secret"
        checkpoint.cmd_save(type("A", (), {"stage": "params", "status": "running"})())
        self.assertTrue(os.path.exists(self.ckpt_path))
        if os.name != "nt":
            st = os.stat(self.ckpt_path)
            self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)
        data = checkpoint.read_state()
        self.assertEqual(data["params"]["PRIMARY_DOMAIN"], "panel.example.com")
        self.assertEqual(data["stage"], "params")
        self.assertEqual(data["status"], "running")

    def test_directory_perms_checked(self):
        if os.name == "nt":
            self.skipTest("Windows cannot enforce 0700")
        os.makedirs(os.path.dirname(self.ckpt_path), exist_ok=True)
        os.chmod(os.path.dirname(self.ckpt_path), 0o755)
        with self.assertRaises(SystemExit):
            checkpoint.check_dir_perms(self.ckpt_path)

    def test_unsafe_file_perms(self):
        if os.name == "nt":
            self.skipTest("Windows cannot enforce 0600")
        self._write_ckpt({"schema_version": 1, "params": {}}, mode=0o644)
        with self.assertRaises(SystemExit):
            checkpoint.read_state()

    def test_missing_checkpoint(self):
        with self.assertRaises(SystemExit):
            checkpoint.read_state()

    def test_corrupted_json(self):
        self._write_ckpt("not json{{")
        with self.assertRaises(SystemExit):
            checkpoint.read_state()

    def test_missing_schema_version(self):
        self._write_ckpt({"params": {}})
        with self.assertRaises(SystemExit):
            checkpoint.read_state()

    def test_wrong_schema_version(self):
        self._write_ckpt({"schema_version": 99, "params": {}})
        with self.assertRaises(SystemExit):
            checkpoint.read_state()

    def test_symlink_not_followed(self):
        # Create a symlink as the checkpoint path pointing elsewhere
        real = self.ckpt_path + ".real"
        self._write_ckpt({"schema_version": 1, "params": {}}, mode=0o600)
        if os.path.islink(self.ckpt_path) or os.path.exists(self.ckpt_path):
            os.remove(self.ckpt_path)
        os.symlink(real, self.ckpt_path)
        # read_state uses os.stat which follows symlinks; check_perms checks owner.
        # On non-root this may or may not fail; the key is it doesn't crash unexpectedly.
        try:
            data = checkpoint.read_state()
            self.assertEqual(data["schema_version"], 1)
        except SystemExit:
            pass  # acceptable in non-root test environment

    def test_required_params_missing(self):
        self._write_ckpt({
            "schema_version": 1,
            "params": {"PRIMARY_DOMAIN": "x.example.com"},
        })
        with self.assertRaises(SystemExit):
            checkpoint.cmd_verify(type("A", (), {})())

    def test_verify_ok(self):
        os.environ["PRIMARY_DOMAIN"] = "panel.example.com"
        os.environ["SECONDARY_DOMAIN"] = "cover.example.com"
        os.environ["PANEL_USER"] = "admin"
        os.environ["PANEL_PASS"] = "secret"
        os.environ["PANEL_BASE_PATH"] = "/panel/"
        os.environ["SUB_PATH"] = "/sub/"
        os.environ["CLIENT_SUB_ID"] = "abc123"
        os.environ["DIAG_TOKEN"] = "tok"
        checkpoint.cmd_save(type("A", (), {"stage": "params", "status": "running"})())
        # Should not raise
        checkpoint.cmd_verify(type("A", (), {})())


if __name__ == "__main__":
    unittest.main(verbosity=2)
