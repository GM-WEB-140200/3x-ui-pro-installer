#!/usr/bin/env python3
"""Generate Nginx SNI stream router and HTTP vhosts for 3X-UI PRO."""
import argparse
import os
import re
import subprocess
import sys

STREAM_DIR = "/etc/nginx/stream-enabled"
SITES_DIR = "/etc/nginx/sites-available"
ENABLED_DIR = "/etc/nginx/sites-enabled"
SNIPPET_DIR = "/etc/nginx/snippets"
MAIN_CONF = "/etc/nginx/nginx.conf"


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def nginx_http2_directive() -> tuple[str, str]:
    try:
        out = subprocess.check_output(["nginx", "-v"], stderr=subprocess.STDOUT, text=True)
        m = re.search(r"(\d+)\.(\d+)\.(\d+)", out)
        ver = tuple(int(x) for x in m.groups()) if m else (1, 24, 0)
    except Exception:
        ver = (1, 24, 0)
    if ver >= (1, 25, 1):
        return "", "http2 on;"
    return " http2", ""


def stream_template(primary: str, secondary: str) -> str:
    return f"""# SNI demultiplexer: proxy domains -> local web vhost, anything else -> Xray
map $ssl_preread_server_name $target_pool {{
    hostnames;
    {primary}   web_pool;
    {secondary} web_pool;
    default     core_pool;
}}

upstream core_pool {{ server 127.0.0.1:8443; }}
upstream web_pool  {{ server 127.0.0.1:7443; }}

server {{
    listen 443;
    listen [::]:443;
    ssl_preread on;
    proxy_protocol on;
    proxy_pass $target_pool;
}}
"""


def proxy_fragments() -> str:
    sub = env("SUB_PATH")
    js = env("JSON_SUB_PATH")
    sock = env("XHTTP_SOCK")
    diag = env("DIAG_PATH")
    mtr = env("PORT_MTR")
    sub_port = env("PORT_SUB")
    return f"""# Shared reverse-proxy locations (included by every HTTP vhost)

location /{sub}/ {{
    if ($hack = 1) {{ return 404; }}
    proxy_redirect off;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_pass https://127.0.0.1:{sub_port};
}}
location = /{sub} {{
    if ($hack = 1) {{ return 404; }}
    proxy_redirect off;
    proxy_set_header Host $host;
    proxy_pass https://127.0.0.1:{sub_port};
}}
location ~ ^/{sub}/(?<sub_key>[^/]+)$ {{
    if ($hack = 1) {{ return 404; }}
    if ($clash_render = 1) {{ rewrite ^ /__clash_render?sub_id=$sub_key last; }}
    proxy_redirect off;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_pass https://127.0.0.1:{sub_port};
}}
location /assets/ {{ proxy_pass https://127.0.0.1:{sub_port}; }}

location /{js} {{
    if ($hack = 1) {{ return 404; }}
    proxy_set_header Host $host;
    proxy_pass https://127.0.0.1:{sub_port};
}}

location /{env('XHTTP_SEGMENT', 'xstream')} {{
    grpc_pass grpc://unix:{sock};
    grpc_buffer_size 16k;
    grpc_socket_keepalive on;
    grpc_read_timeout 1h;
    grpc_send_timeout 1h;
    grpc_set_header Connection "";
    grpc_set_header Host $host;
}}

# Dynamic transport relay: clients address /<local-port>/<stream-path>
location ~ ^/(?<relay_port>\\d+)/(?<relay_path>.*)$ {{
    if ($hack = 1) {{ return 404; }}
    client_max_body_size 0;
    client_body_timeout 1d;
    proxy_http_version 1.1;
    proxy_buffering off;
    proxy_request_buffering off;
    proxy_socket_keepalive on;
    grpc_read_timeout 1d;
    grpc_socket_keepalive on;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    if ($content_type ~* "GRPC") {{
        grpc_pass grpc://127.0.0.1:$relay_port$is_args$args;
        break;
    }}
    if ($http_upgrade ~* "(WEBSOCKET|WS)") {{
        proxy_pass http://127.0.0.1:$relay_port$is_args$args;
        break;
    }}
    if ($request_method ~* ^(PUT|POST|GET)$) {{
        proxy_pass http://127.0.0.1:$relay_port$is_args$args;
        break;
    }}
}}

location = /__clash_render {{
    internal;
    proxy_pass http://127.0.0.1:{mtr}/api/clash$is_args$args;
    proxy_http_version 1.1;
    proxy_set_header X-Real-IP $remote_addr;
}}

location / {{ try_files $uri $uri/ =404; }}
"""


def vhost_template(primary: str, secondary: str, listen_extra: str, http2_on: str,
                   proxy_protocol: bool, cert_domain: str) -> str:
    panel = env("PANEL_BASE_PATH")
    panel_port = env("PORT_PANEL")
    diag = env("DIAG_PATH")
    diag_token = env("DIAG_TOKEN")
    pp = " proxy_protocol" if proxy_protocol else ""
    real_ip_lines = "real_ip_header proxy_protocol;\n    set_real_ip_from 127.0.0.1;" if proxy_protocol else ""
    return f"""server_tokens off;
server_name {primary} {secondary};
listen 7443 ssl{listen_extra}{pp};
listen [::]:7443 ssl{listen_extra}{pp};
{http2_on}
root /var/www/mediabox;
index index.html;
absolute_redirect off;
{real_ip_lines}
ssl_protocols TLSv1.2 TLSv1.3;
ssl_ciphers 'HIGH:!aNULL:!eNULL:!MD5:!DES:!3DES:!RC4:!ADH:!SSLv3:!EXP:!PSK:!DSS';
ssl_certificate /etc/letsencrypt/live/{cert_domain}/fullchain.pem;
ssl_certificate_key /etc/letsencrypt/live/{cert_domain}/privkey.pem;

if ($host !~* ^(.+\\.)?({primary}|{secondary})$) {{ return 444; }}
if ($request_uri ~ "(\\"|'|`|~|,|:|;|%|\\$|&&|\\?\\?|0x00|\\||\\\\|\\{{|\\}}|\\[|\\]|<|>|\\.\\.\\.|\\.\\./|//)") {{ set $hack 1; }}
error_page 400 401 402 403 500 501 502 503 504 =404 /404;
proxy_intercept_errors on;

location /{panel}/ {{
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
    proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
    proxy_pass https://127.0.0.1:{panel_port};
}}
location = /{panel}/diag {{
    auth_request /__panel_probe;
    error_page 401 403 = @diag_redirect;
    try_files /__no_such_file @diag_grant;
}}
location @diag_redirect {{ return 302 /{panel}/; }}
location @diag_grant {{
    add_header Set-Cookie "diag_key={diag_token}; Path={diag}; Secure; HttpOnly; SameSite=Lax; Max-Age=604800";
    return 302 {diag};
}}
location = /__panel_probe {{
    internal;
    proxy_pass https://127.0.0.1:{panel_port}/{panel}/panel/;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Requested-With XMLHttpRequest;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_intercept_errors on;
    error_page 300 301 302 303 304 305 307 308 400 401 402 403 404 405 500 501 502 503 504 =401 @probe_deny;
}}
location @probe_deny {{ return 401; }}

location ^~ {diag} {{
    if ($diag_token_ok = 0) {{ return 302 /{panel}/diag; }}
    alias /var/www/netdiag/;
    index index.html;
    try_files $uri $uri/ /index.html;
    add_header Set-Cookie "diag_key={diag_token}; Path={diag}; Secure; HttpOnly; SameSite=Lax; Max-Age=604800" always;
    add_header Cache-Control "no-store" always;
    add_header X-Robots-Tag "noindex, nofollow" always;
}}
location ^~ {diag}api/ {{
    if ($diag_token_ok = 0) {{ return 404; }}
    proxy_pass http://127.0.0.1:{env('PORT_MTR')}/;
    proxy_http_version 1.1;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 120s;
    proxy_intercept_errors off;
}}
location ^~ {diag}downloads/ {{
    if ($diag_token_ok = 0) {{ return 404; }}
    alias /var/www/netdiag/downloads/;
    access_log off;
    add_header Cache-Control "no-store" always;
}}

include /etc/nginx/snippets/proxy_fragments.conf;
}}
"""


def global_maps() -> str:
    js = env("JSON_SUB_PATH")
    diag_token = env("DIAG_TOKEN")
    return f"""limit_req_zone $binary_remote_addr zone=diag_api:10m rate=6r/m;
limit_conn_zone $binary_remote_addr zone=diag_conn:10m;
map $http_user_agent $clash_format {{
    ~*(clash|clashx|clashn|mihomo|stash|surfboard) 1;
    default 0;
}}
map "$clash_format:$arg_provider" $clash_render {{
    "1:" 1;
    default 0;
}}
map $cookie_diag_key $diag_token_ok {{
    "{diag_token}" 1;
    default 0;
}}
"""


def http_redirect(primary: str, secondary: str) -> str:
    return f"""server {{
    listen 80;
    listen [::]:80;
    server_name {primary} {secondary};
    return 301 https://$host$request_uri;
}}
"""


def ensure_nginx_globals() -> None:
    with open(MAIN_CONF, "r", encoding="utf-8") as fh:
        text = fh.read()
    additions = [
        "load_module /usr/lib/nginx/modules/ngx_stream_module.so;",
        "worker_rlimit_nofile 16384;",
        "stream { include /etc/nginx/stream-enabled/*.conf; }",
    ]
    if "load_module" not in text:
        text = additions[0] + "\n" + text
    for line in additions[1:]:
        if line not in text:
            text += "\n" + line + "\n"
    with open(MAIN_CONF, "w", encoding="utf-8") as fh:
        fh.write(text)


def apply() -> None:
    primary, secondary = env("PRIMARY_DOMAIN"), env("SECONDARY_DOMAIN")
    cert_domain = primary
    listen_extra, http2_on = nginx_http2_directive()

    for path in (STREAM_DIR, SITES_DIR, ENABLED_DIR, SNIPPET_DIR, "/var/www/mediabox"):
        os.makedirs(path, exist_ok=True)

    files = {
        f"{STREAM_DIR}/sni_router.conf": stream_template(primary, secondary),
        f"{SNIPPET_DIR}/proxy_fragments.conf": proxy_fragments(),
        f"{SITES_DIR}/00-global.conf": global_maps(),
        f"{SITES_DIR}/10-redirect.conf": http_redirect(primary, secondary),
        f"{SITES_DIR}/20-web.conf": vhost_template(primary, secondary, listen_extra, http2_on, True, cert_domain),
        f"{SITES_DIR}/30-secondary.conf": vhost_template(primary, secondary, listen_extra, http2_on, False, cert_domain),
    }
    for path, body in files.items():
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)

    ensure_nginx_globals()
    for link in ("00-global.conf", "10-redirect.conf", "20-web.conf", "30-secondary.conf"):
        target = f"{SITES_DIR}/{link}"
        dst = f"{ENABLED_DIR}/{link}"
        if os.path.lexists(dst):
            os.remove(dst)
        os.symlink(target, dst)
    default_site = f"{ENABLED_DIR}/default"
    if os.path.lexists(default_site):
        os.remove(default_site)

    subprocess.check_call(["nginx", "-t"])
    subprocess.check_call(["systemctl", "start", "nginx"])


def dry_run() -> None:
    primary, secondary = env("PRIMARY_DOMAIN"), env("SECONDARY_DOMAIN")
    listen_extra, http2_on = nginx_http2_directive()
    docs = [
        stream_template(primary, secondary),
        proxy_fragments(),
        global_maps(),
        http_redirect(primary, secondary),
        vhost_template(primary, secondary, listen_extra, http2_on, True, primary),
    ]
    for doc in docs:
        assert "$" in doc or "server" in doc
    print(f"nginx: {len(docs)} configs generated (SNI + HTTP + snippets), OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--apply", action="store_true")
    group.add_argument("--dry-run", action="store_true")
    ap.parse_args()
    (apply if "--apply" in sys.argv else dry_run)()
