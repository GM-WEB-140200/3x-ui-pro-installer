#!/usr/bin/env bash
# Port reservation with simultaneous TCP and UDP occupancy checks.
# Uses bash namerefs so allocations persist in the parent shell (no subshell loss).

RESERVED_LIST="22 80 443 7443 8443 9443"
declare -a ALLOCATED_TCP=()
declare -a ALLOCATED_UDP=()

port_in_use() {
    local candidate="$1"
    ss -Hlntu "sport = :${candidate}" 2>/dev/null | grep -q .
}

# allocate_port VARNAME [udp]
allocate_port() {
    local -n target="$1"
    local mode="${2:-tcp}"
    local candidate reserved
    while :; do
        candidate=$(( ((RANDOM << 15) | RANDOM) % 49152 + 10000 ))
        for reserved in ${RESERVED_LIST} "${ALLOCATED_TCP[@]}" "${ALLOCATED_UDP[@]}"; do
            [[ "$reserved" == "$candidate" ]] && continue 2
        done
        port_in_use "$candidate" && continue
        if [[ "$mode" == "udp" ]]; then
            ALLOCATED_UDP+=("$candidate")
        else
            ALLOCATED_TCP+=("$candidate")
        fi
        target="$candidate"
        return 0
    done
}
