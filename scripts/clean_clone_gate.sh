#!/usr/bin/env bash
# Clean-clone gate (P00 T10, PLT-G14, PROTOCOL section 1): prove the committed HEAD builds and
# passes the whole gate from nothing but a `git clone`, in a private Docker Compose project.
# Ported from DATS_Samay_Scheduler/scripts/clean_clone_gate.sh (RULES R1.6), renamed for srs.
#
# Usage: scripts/clean_clone_gate.sh [--keep]
#   --keep  keep the temporary clone for inspection (containers and volumes are removed anyway)
#
# What it does:
#   1. clones this repository (HEAD, committed state only: uncommitted work is NOT tested)
#      into a temporary directory and copies loop_dev_plan/ in, because that folder is
#      gitignored and check_golden_index.py / check_state.py fail without it;
#   2. writes a throwaway .env in the clone: compose project srs_gate_<sha> and the system-test
#      ports 58306 / 58307 / 58379 / 29080 (never the dev stack's 57306 / 57307 / 57379 / 28080);
#      `make bootstrap` then creates throwaway random secrets in the clone's secrets/;
#   3. runs `make bootstrap && make gate` there and prints the timings;
#   4. on exit, whatever happened, runs `docker compose down --volumes` for THAT project only,
#      removes the image tag it created and the temporary directory.
# The dev project `srs` and the system-test project `srs_sys` are never touched: the project
# name is checked against the srs_gate_ prefix before any `down`.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
readonly ROOT
# The system-test ports of RULES R6 / DEC-010. No service of P00 needs another mapping: hwsim and
# the console are placeholder stubs without published ports.
readonly DB_PORT=58306 DB_TEST_PORT=58307 REDIS_PORT=58379 API_PORT=29080
readonly PROJECT_PREFIX=srs_gate_
readonly PROTECTED_PROJECTS=(srs srs_sys)

keep=0
work=""
project=""
image=""
image_preexisted=1
clone=""

log() { echo "clean_clone_gate: $*"; }
die() {
  echo "clean_clone_gate: $*" >&2
  exit 1
}

compose_in_clone() {
  docker compose --project-directory "$clone" --env-file "$clone/.env" -p "$project" "$@"
}

leftovers() { # count of containers, volumes and networks still labelled with this project
  local label="label=com.docker.compose.project=$project"
  { docker ps -aq --filter "$label" && docker volume ls -q --filter "$label" &&
    docker network ls -q --filter "$label"; } | wc -l
}

is_own_project() { # only srs_gate_<sha> may ever be torn down
  local protected
  [[ $1 == "$PROJECT_PREFIX"* ]] || return 1
  for protected in "${PROTECTED_PROJECTS[@]}"; do
    if [ "$1" = "$protected" ]; then return 1; fi
  done
}

cleanup() {
  local status=$?
  trap - EXIT
  set +e # cleanup must run to the end whatever fails
  if [ -n "$project" ] && is_own_project "$project"; then
    if [ -f "$clone/.env" ]; then
      compose_in_clone --profile '*' down --volumes --remove-orphans >/dev/null 2>&1
    fi
    if [ "$image_preexisted" -eq 0 ]; then
      docker image rm "$image" >/dev/null 2>&1
    fi
    local left
    left=$(leftovers)
    if [ "$left" -ne 0 ]; then
      log "WARNING: $left container(s)/volume(s)/network(s) of project $project are still present"
      if [ "$status" -eq 0 ]; then status=3; fi
    else
      log "cleanup verified: no container, volume or network left in project $project"
    fi
  fi
  if [ -n "$work" ] && [[ $work == */srs_gate_* ]]; then
    if [ "$keep" -eq 1 ]; then log "kept $work"; else rm -rf "$work"; fi
  fi
  exit "$status"
}

parse_args() {
  local arg
  for arg in "$@"; do
    case $arg in
      --keep) keep=1 ;;
      -h | --help) sed -n '2,19p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' && exit 0 ;;
      *) die "unknown argument: $arg (try --help)" ;;
    esac
  done
}

preflight() {
  local tool
  for tool in git docker make uv ss python3; do
    command -v "$tool" >/dev/null || die "$tool is required but not on PATH"
  done
  [ -d "$ROOT/loop_dev_plan/golden_tests" ] || die "$ROOT/loop_dev_plan is missing: nothing to copy into the clone"
  "$ROOT/scripts/check_ports.sh" --free "$DB_PORT" "$DB_TEST_PORT" "$REDIS_PORT" "$API_PORT" ||
    die "the gate ports are taken: another gate run or the srs_sys stack is active?"
  if [ -n "$(git -C "$ROOT" status --porcelain)" ]; then
    log "WARNING: the working tree has uncommitted changes: only the committed HEAD is tested"
  fi
}

make_clone() {
  local full_sha sha
  full_sha=$(git -C "$ROOT" rev-parse HEAD)
  work=$(mktemp -d "${TMPDIR:-/tmp}/srs_gate_XXXXXX")
  clone="$work/clone"
  git clone --quiet --no-hardlinks "$ROOT" "$clone"
  git -C "$clone" checkout --quiet --detach "$full_sha"
  cp -a "$ROOT/loop_dev_plan" "$clone/loop_dev_plan"
  sha=$(git -C "$clone" rev-parse --short HEAD)
  project="$PROJECT_PREFIX$sha"
  is_own_project "$project" || die "refusing to use compose project $project"
  image="srs-api:$sha"
  if docker image inspect "$image" >/dev/null 2>&1; then image_preexisted=1; else image_preexisted=0; fi
  log "clone of $sha in $clone, compose project $project, ports $DB_PORT/$DB_TEST_PORT/$REDIS_PORT/$API_PORT"
}

write_env() { # throwaway .env: the repo's .env.example with this project and the system ports
  (
    umask 077
    {
      grep -vE '^(COMPOSE_PROJECT_NAME|DB_HOST_PORT|DB_TEST_HOST_PORT|REDIS_HOST_PORT|API_HOST_PORT)=' \
        "$clone/.env.example"
      printf '%s\n' "COMPOSE_PROJECT_NAME=$project" "DB_HOST_PORT=$DB_PORT" \
        "DB_TEST_HOST_PORT=$DB_TEST_PORT" "REDIS_HOST_PORT=$REDIS_PORT" "API_HOST_PORT=$API_PORT"
    } >"$clone/.env"
  )
  # the process environment would win over .env: drop whatever the caller (make, uv) had set
  unset MAKELEVEL MAKEFLAGS MFLAGS MAKEOVERRIDES # `make clean-clone-gate` is not a parent make
  unset VIRTUAL_ENV COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PROJECT_NAME GIT_SHA BUILD_TIME_UTC
  unset DB_HOST_PORT DB_TEST_HOST_PORT REDIS_HOST_PORT API_HOST_PORT
  unset DB_ROOT_PASSWORD_FILE DB_API_PASSWORD_FILE DB_PLANNER_PASSWORD_FILE \
    DB_RTCORE_PASSWORD_FILE DB_MIGRATE_PASSWORD_FILE REDIS_PASSWORD_FILE
  export COMPOSE_PROJECT_NAME="$project"
  export GIT_SHA="${project#"$PROJECT_PREFIX"}"
}

timed() { # timed NAME COMMAND...: run in the clone, remember the seconds in timing_NAME
  local name=$1 started=$SECONDS status=0
  shift
  log "--- $name"
  (cd "$clone" && "$@") || status=$?
  printf -v "timing_$name" '%s' $((SECONDS - started))
  return "$status"
}

main() {
  parse_args "$@"
  preflight
  trap cleanup EXIT
  make_clone
  write_env
  local timing_bootstrap=- timing_gate=- status=0 verdict=PASS
  timed bootstrap make bootstrap || status=$?
  if [ "$status" -eq 0 ]; then timed gate make gate || status=$?; fi
  [ "$status" -eq 0 ] || verdict=FAIL
  log "timings (s): bootstrap=$timing_bootstrap gate=$timing_gate"
  log "$verdict for $project"
  return "$status"
}

main "$@"
