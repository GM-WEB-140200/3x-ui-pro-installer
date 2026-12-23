#!/usr/bin/env bash
# Shared logging, entropy and preflight helpers.

RED=$'\033[1;41m'
BLUE=$'\033[1;34m'
GREEN=$'\033[1;42m'
RESET=$'\033[0m'

log()  { echo "${BLUE}[*]${RESET} $*"; }
info() { log "$@"; }
ok()   { echo "${GREEN}[+]${RESET} $*"; }
fail() { echo "${RED}[!]${RESET} $*" >&2; }
die()  { fail "$*"; exit 1; }

banner() {
    echo
    log "3X-UI PRO clean-room installer (GPL-3.0)"
    echo
}

require_root() {
    (( EUID == 0 )) || die "Run as root: sudo bash $0"
}

require_python() {
    command -v python3 >/dev/null 2>&1 || die "python3 is required"
}

# Alphanumeric token from urandom (no external dependencies)
rand_token() {
    local len="$1"
    head -c 4096 /dev/urandom | tr -dc 'a-zA-Z0-9' | head -c "$len"
}

rand_b64_key() {
    openssl rand -base64 32 | tr -d '\n'
}

public_ipv4() {
    ip -4 route get 8.8.8.8 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1
}

check_host_os() {
    local id version
    id="$(grep -oP '(?<=^ID=).+' /etc/os-release | tr -d '"')"
    version="$(grep -oP '(?<=^VERSION_ID=")[^"]+' /etc/os-release)"
    [[ "$id" == "ubuntu" && "$version" == "24.04" ]] || die "This release targets Ubuntu 24.04 (found ${id} ${version})"
    local cpu
    cpu="$(grep -m1 'model name' /proc/cpuinfo || true)"
    [[ "$cpu" != *QEMU* ]] || die "QEMU CPU detected; expose the host CPU model first"
}

# Refuse to destroy an existing installation unless the operator explicitly opts in.
preflight_guard() {
    local force="$1"
    [[ "$force" == "y" ]] && return 0
    local found=()
    [[ -f /etc/x-ui/x-ui.db ]] && found+=("/etc/x-ui/x-ui.db")
    if [[ -f /etc/systemd/system/x-ui.service ]]; then found+=("x-ui.service"); fi
    [[ -d /usr/local/x-ui ]] && found+=("/usr/local/x-ui")
    [[ -f /usr/bin/x-ui ]] && found+=("/usr/bin/x-ui")
    if (( ${#found[@]} )); then
        die "Existing 3X-UI installation detected (${found[*]}). Clean OS required; --force-reinstall y overrides."
    fi
}
