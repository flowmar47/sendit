#!/usr/bin/env bash
set -euo pipefail

SKILL_NAME="sendit"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

HOSTS=(
  "claude"
  "codex"
  "cursor"
  "gemini"
  "antigravity"
  "copilot"
  "pi"
  "opencode"
  "agents"
)

target_path_for() {
  local host="$1"
  case "$host" in
    claude)      printf '%s\n' "${HOME}/.claude/skills/${SKILL_NAME}" ;;
    codex)       printf '%s\n' "${CODEX_HOME:-${HOME}/.codex}/skills/${SKILL_NAME}" ;;
    cursor)      printf '%s\n' "${HOME}/.cursor/skills/${SKILL_NAME}" ;;
    gemini)      printf '%s\n' "${HOME}/.gemini/skills/${SKILL_NAME}" ;;
    antigravity) printf '%s\n' "${HOME}/.gemini/antigravity/skills/${SKILL_NAME}" ;;
    copilot)     printf '%s\n' "${HOME}/.copilot/skills/${SKILL_NAME}" ;;
    pi)          printf '%s\n' "${HOME}/.pi/agent/skills/${SKILL_NAME}" ;;
    opencode)    printf '%s\n' "${XDG_CONFIG_HOME:-${HOME}/.config}/opencode/skills/${SKILL_NAME}" ;;
    agents)      printf '%s\n' "${HOME}/.agents/skills/${SKILL_NAME}" ;;
    *)           return 1 ;;
  esac
}

host_root_exists() {
  local host="$1"
  case "$host" in
    claude)      [[ -d "${HOME}/.claude" ]] ;;
    codex)       [[ -d "${CODEX_HOME:-${HOME}/.codex}" ]] ;;
    cursor)      [[ -d "${HOME}/.cursor" ]] ;;
    gemini)      [[ -d "${HOME}/.gemini" ]] ;;
    antigravity) [[ -d "${HOME}/.gemini/antigravity" ]] ;;
    copilot)     [[ -d "${HOME}/.copilot" ]] ;;
    pi)          [[ -d "${HOME}/.pi" ]] ;;
    opencode)    [[ -d "${XDG_CONFIG_HOME:-${HOME}/.config}/opencode" ]] ;;
    agents)      [[ -d "${HOME}/.agents" ]] ;;
    *)           return 1 ;;
  esac
}

usage() {
  cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Install, inspect, or uninstall the ${SKILL_NAME} Agent Skill across supported hosts.

Options:
  --list            List supported host skill paths and installation status
  --copy            Copy files instead of creating symlinks (excludes .git and __pycache__)
  --uninstall       Remove ${SKILL_NAME} from target skill directories
  --target HOST     Target a specific host (repeatable; e.g. --target cursor --target claude)
  --all             Target all supported hosts regardless of whether their root directory exists
  -h, --help        Show this help message

Supported hosts:
  ${HOSTS[*]}
EOF
}

is_valid_host() {
  local needle="$1"
  local h
  for h in "${HOSTS[@]}"; do
    if [[ "$h" == "$needle" ]]; then
      return 0
    fi
  done
  return 1
}

list_targets() {
  local host dest status
  printf '%-13s %-55s %s\n' "HOST" "TARGET" "STATUS"
  printf '%-13s %-55s %s\n' "----" "------" "------"
  for host in "${HOSTS[@]}"; do
    dest="$(target_path_for "$host")"
    if [[ -L "$dest" ]]; then
      status="symlink -> $(readlink "$dest")"
    elif [[ -d "$dest" ]]; then
      status="installed (copy)"
    elif [[ -e "$dest" ]]; then
      status="exists (non-directory)"
    else
      status="not installed"
    fi
    printf '%-13s %-55s %s\n' "$host" "$dest" "$status"
  done
}

install_to_target() {
  local host="$1"
  local copy_mode="$2"
  local dest parent
  dest="$(target_path_for "$host")"
  parent="$(dirname "$dest")"

  mkdir -p "$parent"

  if [[ -L "$dest" ]]; then
    rm -f "$dest"
  elif [[ -d "$dest" ]]; then
    rm -rf "$dest"
  elif [[ -e "$dest" ]]; then
    printf 'Error: %s exists and is not a directory or symlink\n' "$dest" >&2
    return 1
  fi

  if [[ "$copy_mode" == "true" ]]; then
    mkdir -p "$dest"
    tar \
      --exclude=".git" \
      --exclude="__pycache__" \
      --exclude=".pytest_cache" \
      --exclude="*.pyc" \
      -cf - -C "$SCRIPT_DIR" . | tar -xf - -C "$dest"
    printf 'Copied %s -> %s\n' "$host" "$dest"
  else
    ln -s "$SCRIPT_DIR" "$dest"
    printf 'Linked %s -> %s -> %s\n' "$host" "$dest" "$SCRIPT_DIR"
  fi
}

uninstall_from_target() {
  local host="$1"
  local dest
  dest="$(target_path_for "$host")"

  if [[ -L "$dest" ]]; then
    rm -f "$dest"
    printf 'Removed symlink %s (%s)\n' "$host" "$dest"
  elif [[ -d "$dest" ]]; then
    rm -rf "$dest"
    printf 'Removed directory %s (%s)\n' "$host" "$dest"
  else
    printf 'Skipped %s (not installed at %s)\n' "$host" "$dest"
  fi
}

main() {
  local action="install"
  local copy_mode="false"
  local all_hosts="false"
  local selected_hosts=()

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --list)
        action="list"
        shift
        ;;
      --copy)
        copy_mode="true"
        shift
        ;;
      --uninstall)
        action="uninstall"
        shift
        ;;
      --all)
        all_hosts="true"
        shift
        ;;
      --target)
        if [[ $# -lt 2 ]]; then
          printf 'Error: --target requires a host argument\n' >&2
          exit 2
        fi
        if ! is_valid_host "$2"; then
          printf 'Error: unknown host "%s". Supported: %s\n' "$2" "${HOSTS[*]}" >&2
          exit 2
        fi
        selected_hosts+=("$2")
        shift 2
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        printf 'Error: unknown option "%s"\n' "$1" >&2
        usage >&2
        exit 2
        ;;
    esac
  done

  if [[ "$action" == "list" ]]; then
    list_targets
    exit 0
  fi

  if [[ ${#selected_hosts[@]} -eq 0 ]]; then
    local h
    if [[ "$all_hosts" == "true" ]]; then
      selected_hosts=("${HOSTS[@]}")
    else
      for h in "${HOSTS[@]}"; do
        if host_root_exists "$h"; then
          selected_hosts+=("$h")
        fi
      done
      if [[ ${#selected_hosts[@]} -eq 0 ]]; then
        selected_hosts=("agents")
      fi
    fi
  fi

  local host
  for host in "${selected_hosts[@]}"; do
    if [[ "$action" == "uninstall" ]]; then
      uninstall_from_target "$host"
    else
      install_to_target "$host" "$copy_mode"
    fi
  done
}

main "$@"
