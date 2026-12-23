# Third-Party Notices

This project is an **independent clean-room implementation**. No code, comments, templates or assets were copied from `mozaroc/3x-ui-pro`. All original attribution below refers to software downloaded or installed at runtime by the installer.

## Panel

- **3X-UI** — https://github.com/MHSanaei/3x-ui — **GPL-3.0**
  - Official release archive (`x-ui-linux-<arch>.tar.gz`, including `x-ui`, `x-ui.sh`, `x-ui.service.debian` and the bundled Xray binary) is downloaded at install time from GitHub releases.

## Components downloaded or installed at runtime

| Component | Upstream | License | Distribution |
|---|---|---|---|
| Xray-core | https://github.com/XTLS/Xray-core | MPL-2.0 | Bundled in 3X-UI release archive |
| Nginx | https://nginx.org / https://github.com/nginx/nginx | BSD-2-Clause | Ubuntu repository (`nginx-full`) |
| Certbot | https://github.com/certbot/certbot | Apache-2.0 (see upstream `LICENSE.txt`; bundled nginx plugin includes additional notices) | Ubuntu repository |
| UFW | https://launchpad.net/ufw | GPL-3.0 (Ubuntu package) | Ubuntu repository |
| MTR | https://github.com/traviscross/mtr | GPL-2.0 | Ubuntu repository |
| OpenSSL, Python 3, sqlite3, curl, iproute2 | various upstreams | Apache-2.0 / PSF / public domain / BSD / GPL family | Ubuntu repository |
| LibreSpeed | https://github.com/librespeed/speedtest | LGPL-3.0 | Not bundled; diagnostics page is independently written and does not embed LibreSpeed |

## Original code in this repository

`install.sh`, `lib/*.sh`, `lib/*.py`, `LICENSE`, `README.md`, `CHANGELOG.md`, `SHA256SUMS` and `.gitignore` are original works released under **GPL-3.0** (see `LICENSE`). They were written from functional requirements, public protocol documentation and independent testing — not derived from any unlicensed installer source.

## Operational note

The installer downloads third-party binaries directly from their official upstreams at install time. No third-party binaries, SQLite databases, private keys, certificates, credentials or live server data are stored in this repository.
