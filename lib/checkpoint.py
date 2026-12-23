#!/usr/bin/env python3
"""Root-only installation checkpoint (mode 0600) for safe resumption."""
import argparse
import json
import os
import shlex
import stat
import sys
import tempfile
import time

DEFAULT_PATH = "/root/.xui_install_state.json"
SCHEMA_VERSION = 1
PARAM_KEYS = [
    "PRIMARY_DOMAIN", "SECONDARY_DOMAIN", "REALITY_TARGET_HOST", "TESTFILE_GB",
    "PANEL_USER", "PANEL_PASS", "PANEL_BASE_PATH", "SUB_PATH", "JSON_SUB_PATH",
    "DIAG_PATH", "DIAG_TOKEN", "XHTTP_SOCK", "CLIENT_EMAIL", "CLIENT_SUB_ID",
    "PORT_PANEL", "PORT_SUB", "PORT_VLESS_TLS", "PORT_VLESS_WS", "PORT_VLESS_GRPC",
    "PORT_VLESS_HU", "PORT_VLESS_KCP", "PORT_VMESS_TLS", "PORT_VMESS_REALITY",
    "PORT_TROJAN_GRPC", "PORT_TROJAN_TLS", "PORT_CLASSIC_SS", "PORT_SS2022",
    "PORT_WIREGUARD", "PORT_AMNEZIAWG", "PORT_TUIC", "PORT_MTPROTO", "PORT_HTTP",
    "PORT_MIXED", "PORT_TUNNEL", "PORT_MASQUE", "PORT_MTR", "PORT_REALITY",
    "PORT_HYSTERIA",
]


def path() -> str:
    return os.environ.get("XUI_CHECKPOINT", DEFAULT_PATH)


def die(msg: str):
    print(f"checkpoint: {msg}", file=sys.stderr)
    sys.exit(1)


def check_perms(file_path: str):
    if os.name == "nt":
        # Windows cannot enforce 0600; skip permission check here.
        return
    st = os.stat(file_path)
    mode = stat.S_IMODE(st.st_mode)
    if mode != 0o600:
        die(f"unsafe checkpoint permissions {oct(mode)} for {file_path} (expected 0600)")
    if hasattr(os, "geteuid") and os.geteuid() == 0 and st.st_uid != 0:
        die(f"checkpoint {file_path} is not owned by root")


def check_dir_perms(file_path: str):
    """Ensure the containing directory is root-only (0700)."""
    if os.name == "nt":
        # Windows cannot enforce 0700; skip directory permission check here.
        return
    parent = os.path.dirname(os.path.abspath(file_path))
    if not os.path.isdir(parent):
        return
    st = os.stat(parent)
    mode = stat.S_IMODE(st.st_mode)
    if mode != 0o700:
        die(f"unsafe checkpoint directory permissions {oct(mode)} for {parent} (expected 0700)")
    if hasattr(os, "geteuid") and os.geteuid() == 0 and st.st_uid != 0:
        die(f"checkpoint directory {parent} is not owned by root")


def validate_schema(data: dict):
    if not isinstance(data, dict):
        die("checkpoint is not a JSON object")
    schema = data.get("schema_version")
    if schema is None:
        die("checkpoint missing schema_version; refusing to interpret unknown format")
    try:
        schema = int(schema)
    except (TypeError, ValueError):
        die(f"invalid checkpoint schema_version: {schema!r}")
    if schema != SCHEMA_VERSION:
        die(f"unsupported checkpoint schema_version {schema}; expected {SCHEMA_VERSION}")


def read_state(require_safe: bool = True) -> dict:
    file_path = path()
    if not os.path.exists(file_path):
        die(f"checkpoint not found: {file_path}")
    if require_safe:
        # Reject symlinks: use lstat to detect them without following
        try:
            lst = os.lstat(file_path)
        except OSError as exc:
            die(f"cannot stat checkpoint: {exc}")
        import stat as _stat
        if _stat.S_ISLNK(lst.st_mode):
            die(f"checkpoint {file_path} is a symbolic link; refusing to follow")
        check_perms(file_path)
        check_dir_perms(file_path)
    try:
        # Open with O_NOFOLLOW if available to avoid following symlinks at open time
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(file_path, flags)
        try:
            with os.fdopen(fd, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            os.close(fd)
            raise
    except (OSError, ValueError) as exc:
        die(f"cannot read checkpoint: {exc}")
    validate_schema(data)
    return data


def atomic_write(data: dict):
    file_path = path()
    parent = os.path.dirname(file_path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".xui-state-")
    try:
        try:
            os.fchmod(fd, 0o600)
        except (AttributeError, OSError):
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except (AttributeError, OSError):
                pass
        os.replace(tmp, file_path)
        os.chmod(file_path, 0o600)
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def cmd_save(args):
    file_path = path()
    now = int(time.time())
    data = None
    if os.path.exists(file_path):
        data = read_state()
        if (data.get("params", {}).get("PRIMARY_DOMAIN"),
                data.get("params", {}).get("SECONDARY_DOMAIN")) != (
                os.environ.get("PRIMARY_DOMAIN"), os.environ.get("SECONDARY_DOMAIN")):
            die("checkpoint exists for different domains; refusing to overwrite")
    params = {}
    for key in PARAM_KEYS:
        val = os.environ.get(key, "")
        if not val and data:
            val = data.get("params", {}).get(key, "")
        params[key] = val
    if not params["PRIMARY_DOMAIN"] or not params["SECONDARY_DOMAIN"]:
        die("PRIMARY_DOMAIN and SECONDARY_DOMAIN are required")
    if data is None:
        data = {"schema_version": SCHEMA_VERSION, "created_at": now, "params": params}
    else:
        data["schema_version"] = SCHEMA_VERSION
        data["params"] = params
    data.update({"stage": args.stage, "status": args.status,
                 "updated_at": now, "last_error": ""})
    atomic_write(data)
    print(f"checkpoint: saved stage={args.stage} ({file_path})")


def cmd_stage(args):
    data = read_state()
    data.update({"stage": args.stage, "status": "ok", "updated_at": int(time.time()),
                 "last_error": ""})
    atomic_write(data)


def cmd_error(args):
    data = read_state()
    data.update({"stage": args.stage, "status": "failed", "last_error": args.message,
                 "updated_at": int(time.time())})
    atomic_write(data)


def cmd_load(_args):
    data = read_state()
    print(f"export XUI_CKPT_STAGE={shlex.quote(str(data.get('stage', '')))}")
    print(f"export XUI_CKPT_STATUS={shlex.quote(str(data.get('status', '')))}")
    print(f"export XUI_CKPT_LAST_ERROR={shlex.quote(str(data.get('last_error', '')))}")
    for key, val in data.get("params", {}).items():
        print(f"export {key}={shlex.quote(str(val))}")


def cmd_verify(_args):
    data = read_state()
    p = data.get("params", {})
    required = ["PRIMARY_DOMAIN", "SECONDARY_DOMAIN", "PANEL_USER", "PANEL_PASS",
                "PANEL_BASE_PATH", "SUB_PATH", "CLIENT_SUB_ID", "DIAG_TOKEN"]
    missing = [k for k in required if not p.get(k)]
    if missing:
        die(f"checkpoint missing required parameters: {', '.join(missing)}")
    print(f"checkpoint: OK stage={data.get('stage')} status={data.get('status')} "
          f"params={len(p)} perms=0600")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("save")
    p.add_argument("--stage", required=True)
    p.add_argument("--status", default="running")
    p.set_defaults(func=cmd_save)
    p = sub.add_parser("stage")
    p.add_argument("stage")
    p.set_defaults(func=cmd_stage)
    p = sub.add_parser("error")
    p.add_argument("stage")
    p.add_argument("message")
    p.set_defaults(func=cmd_error)
    p = sub.add_parser("load")
    p.set_defaults(func=cmd_load)
    p = sub.add_parser("verify")
    p.set_defaults(func=cmd_verify)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
