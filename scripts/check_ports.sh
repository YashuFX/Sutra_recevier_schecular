#!/usr/bin/env bash
# Port checks of RULES R6.6 (PLT-G09). Ported in spirit from DATS_Samay_Scheduler/scripts/
# check_ports.sh (RULES R1.6): its "is the port free" check is kept as `--free`; the static check
# of the compose files is new for srs.
#
# Usage:
#   scripts/check_ports.sh [--dir DIR]       static: every published host port of every service in
#                                            the compose files of DIR (default: the repo root)
#   scripts/check_ports.sh --free PORT ...   dynamic: none of these ports is listening or reserved
#
# Static mode resolves `docker compose config` for the base file alone and for the base file with
# each override (dev, prod), with every profile on, using DIR/.env when it exists. A published
# port fails when it:
#   - does not bind 127.0.0.1 (no host_ip means every interface);
#   - is not one of RULES R6 (ours, or the system-test stack's);
#   - is one of 5432 6379 3000 3306 8000-8004 55432 18080 18090 18091 (taken on this machine).
# Exit 0 all good, 1 at least one problem, 2 bad usage.
set -euo pipefail

# RULES R6.6 / ADR 0001: db, db-test, redis, api, rtcore metrics, hwsim udp + http, console,
# then the system-test stack: db, db-test, redis, api.
readonly ALLOWED_PORTS=(57306 57307 57379 28080 28081 28090 28091 23100 58306 58307 58379 29080)
readonly FORBIDDEN_PORTS=(5432 6379 3000 3306 8000 8001 8002 8003 8004 55432 18080 18090 18091)
readonly LOOPBACK=127.0.0.1
readonly MAX_PORT=65535

contains() { # contains NEEDLE ITEM...
  local needle=$1 item
  shift
  for item in "$@"; do
    if [ "$item" = "$needle" ]; then return 0; fi
  done
  return 1
}

published() { # published DIR FILE...: "service host_ip port protocol" per published port
  local dir=$1
  shift
  local args=() file
  for file in "$@"; do args+=(-f "$file"); done
  GIT_SHA="${GIT_SHA:-ports-check}" docker compose --project-directory "$dir" "${args[@]}" \
    --profile '*' config --format json |
    jq -r '.services | to_entries[] | .key as $s | (.value.ports // [])[]
           | "\($s) \(.host_ip // "-") \(.published) \(.protocol // "tcp")"'
}

judge() { # judge LABEL < lines of "service host_ip port protocol"; prints problems, returns 1
  local label=$1 service host_ip port protocol bad=0
  while read -r service host_ip port protocol; do
    if [ "$host_ip" != "$LOOPBACK" ]; then
      echo "check_ports: $label: $service publishes $port/$protocol on '${host_ip/#-/every interface}', not $LOOPBACK (R6.5)" >&2
      bad=1
    fi
    if contains "$port" "${FORBIDDEN_PORTS[@]}"; then
      echo "check_ports: $label: $service uses port $port, which is taken on this machine (R6.6)" >&2
      bad=1
    elif ! contains "$port" "${ALLOWED_PORTS[@]}"; then
      echo "check_ports: $label: $service uses port $port, which is not in the RULES R6 list" >&2
      bad=1
    fi
  done
  return "$bad"
}

static_check() { # static_check DIR
  local dir=$1 base="$1/docker-compose.yml" override label problems=0 count=0 lines
  [ -f "$base" ] || {
    echo "check_ports: $base not found" >&2
    return 2
  }
  for label in base dev prod; do
    if [ "$label" = base ]; then
      lines=$(published "$dir" "$base")
    elif [ -f "$dir/docker-compose.$label.yml" ]; then
      override="$dir/docker-compose.$label.yml"
      lines=$(published "$dir" "$base" "$override")
    else
      continue
    fi
    count=$((count + $(grep -c . <<<"$lines" || true)))
    judge "$label" <<<"$lines" || problems=1
  done
  [ "$problems" -eq 0 ] && echo "check_ports: ok: $count published host port(s), all on $LOOPBACK and in RULES R6"
  return "$problems"
}

listening_ports() { # one port number per line
  ss -H -ltn | awk '{n = split($4, parts, ":"); print parts[n]}'
}

free_check() { # free_check PORT...
  local listening problems=0 port
  listening=$(listening_ports)
  for port in "$@"; do
    if ! [[ $port =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt "$MAX_PORT" ]; then
      echo "check_ports: '$port' is not a port number" >&2
      return 2
    fi
    if contains "$port" "${FORBIDDEN_PORTS[@]}"; then
      echo "check_ports: port $port is taken on this machine by other services and must not be used (RULES R6.6)" >&2
      problems=1
    fi
    if grep -qx "$port" <<<"$listening"; then
      echo "check_ports: port $port is already in use (see: ss -ltnp | grep :$port)" >&2
      problems=1
    fi
  done
  [ "$problems" -eq 0 ] && echo "check_ports: free: $*"
  return "$problems"
}

main() {
  local root
  root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
  case "${1:-}" in
    --free)
      shift
      [ "$#" -gt 0 ] || {
        echo "usage: check_ports.sh --free PORT ..." >&2
        return 2
      }
      free_check "$@"
      ;;
    --dir)
      [ "$#" -eq 2 ] || {
        echo "usage: check_ports.sh --dir DIR" >&2
        return 2
      }
      static_check "$(cd "$2" && pwd)"
      ;;
    "") static_check "$root" ;;
    *)
      echo "usage: check_ports.sh [--dir DIR | --free PORT ...]" >&2
      return 2
      ;;
  esac
}

main "$@"
