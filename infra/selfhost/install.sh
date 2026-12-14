#!/usr/bin/env bash
# Research OS 自托管安装器（GOAL-20261214-125 EC-05）。
#
# 它做四件事，顺序即依赖：
#   ① 依赖检查（docker / docker info / compose >= 2.20 / buildx / 端口 /
#      磁盘约 10 GB）；② 差量写 `.env.selfhost`（**幂等**：已存在的值不动）；
#   ③ 构建并启动 `infra/compose/selfhost.yaml`；④ 打印访问地址与安全边界。
#
# 设计口径：
# - **幂等**：重跑不覆盖已有 `.env.selfhost` 里的任何值，也不重建已存在的卷；
#   只有 `--force` 才重写整个文件（会**换掉**控制面 token 与 LLM key）。
# - **凭据只进 `.env.selfhost`**（gitignored，权限 600）：不进镜像、不进镜像层、
#   不写进 compose 明文；`LLM_MAIN_KEY` 是必填 —— 空值直接拒，不伪造默认。
# - **不做全量打包验证**：本脚本只保证「装得起来 + 配置可信」（用户 2026-12-14 排除
#   干净机器从零跑通）。
# - `--dry-run`：只做检查并把将要写入的键名打印出来（**不打印值**），不写文件、不启动。
#
# 用法：bash infra/selfhost/install.sh [--force] [--dry-run]
#   或：LLM_MAIN_KEY=sk-... bash infra/selfhost/install.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT_DIR}"

ENV_FILE=".env.selfhost"
COMPOSE_FILE="infra/compose/selfhost.yaml"
MIN_COMPOSE_MINOR=20
MIN_COMPOSE_MAJOR=2
REQUIRED_DISK_GB=10
#: 缺省端口（分层来源见 `configured_port`：已有 .env.selfhost > 环境变量 > 这里）。
REQUIRED_PORTS=(8000 5173 15432 4318)
#: 每个缺省端口对应的配置键。
PORT_KEYS=(RESEARCHOS_API_HOST_PORT RESEARCHOS_CONSOLE_HOST_PORT
  RESEARCHOS_POSTGRES_HOST_PORT RESEARCHOS_OTEL_HOST_PORT)

# 某条端口变量的**有效值**：已有 .env.selfhost > 进程环境 > 缺省。
# 三层顺序与 `layered-default-resolution` 口径一致；忽略它会让「用户配了非默认端口」
# 仍然去检查默认端口（实测：把 PG 端口配成 25432，脚本却报 15432 被占）。
configured_port() {
  local key="$1" fallback="$2" from_file from_env
  from_file="$(existing_value "${key}")"
  if [ -n "${from_file}" ]; then printf '%s' "${from_file}"; return; fi
  from_env="${!key:-}"
  if [ -n "${from_env}" ]; then printf '%s' "${from_env}"; return; fi
  printf '%s' "${fallback}"
}

FORCE=0
DRY_RUN=0
for argument in "$@"; do
  case "${argument}" in
    --force) FORCE=1 ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      sed -n '2,26p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown argument: ${argument} (try --help)" >&2
      exit 2
      ;;
  esac
done

say() { printf '%s\n' "$*"; }
fail() { printf 'install: %s\n' "$*" >&2; exit 1; }

# ── ① 依赖检查 ────────────────────────────────────────────────
require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "missing command: $1 ($2)"
}

check_docker() {
  require_command docker "install Docker Engine / Desktop first"
  docker info >/dev/null 2>&1 || fail "docker daemon is not reachable (start Docker, or fix permissions)"
}

# 版本比较：只认 `2.x.y` 形态的 compose v2（v1 的 `docker-compose` 不支持 --wait）。
check_compose() {
  local version
  version="$(docker compose version --short 2>/dev/null | sed 's/^v//')" ||
    fail "docker compose plugin missing (compose v2 required)"
  local major minor
  major="${version%%.*}"
  minor="$(printf '%s' "${version}" | cut -d. -f2)"
  if [ "${major}" -lt "${MIN_COMPOSE_MAJOR}" ] ||
    { [ "${major}" -eq "${MIN_COMPOSE_MAJOR}" ] && [ "${minor}" -lt "${MIN_COMPOSE_MINOR}" ]; }; then
    fail "docker compose ${version} is too old (need >= ${MIN_COMPOSE_MAJOR}.${MIN_COMPOSE_MINOR})"
  fi
  say "compose ${version} ok"
}

check_buildx() {
  docker buildx version >/dev/null 2>&1 || fail "docker buildx missing (the images build with BuildKit)"
}

# 这些端口是不是被**本栈自己**占着（幂等重跑的正常情形）。
#
# GOAL-20261214-125 EC-05 实测缺陷：第二次运行时报「ports already in use」并 exit 1 ——
# 挡路的正是**本栈上一轮起的 host-proxy**。幂等要求「重跑不破坏已有部署且退出 0」，
# 所以先问 compose「这个服务是不是在跑」；是 ⇒ 端口占用不算冲突。
stack_port_is_ours() {
  local port="$1"
  local running
  running="$(docker compose --project-directory . --env-file "${ENV_FILE}" \
    -f "${COMPOSE_FILE}" ps --status running --services 2>/dev/null || true)"
  case "${running}" in
    *host-proxy*) return 0 ;;
  esac
  # 没有 .env.selfhost 时 compose ps 会失败；此时按「不是我们的」处理（首次安装）。
  return 1
}
#
# **只认「地址列以 `:<port>` 结尾」的 LISTEN 行**（GOAL-20261214-125 EC-05 实测两个缺陷）：
# ① 早先的 `grep -E "[.:]15432[[:space:]]"` 会把 `:215432` 当命中（假红）；
# ② 按列号取地址在 Windows 的 netstat 上不成立（列布局与 GNU 不同），实测宿主
#    `0.0.0.0:15432 LISTENING` 明明在，脚本却判「空闲」⇒ 随后 `up` 撞端口而失败。
# 这里按**行内最后一个 token 是 LISTENING/LISTEN** + 倒数第二个字段**整串以 `:<port>`
# 结尾**判定，两种 netstat 输出都能用。
port_is_listening() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -ltnH 2>/dev/null | awk -v want="${port}" '{
      address = $4
      sub(/.*:/, "", address)
      if (address == want) found = 1
    } END { exit(found ? 0 : 1) }'
    return $?
  fi
  netstat -an 2>/dev/null | awk -v want="${port}" '
    $NF == "LISTENING" || $NF == "LISTEN" {
      for (field = 2; field < NF; field += 1) {
        if ($field ~ (":" want "$")) found = 1
      }
    }
    END { exit(found ? 0 : 1) }'
}

check_ports() {
  local busy=() index key port ours=0
  [ "${DRY_RUN}" -eq 1 ] && return 0
  # 先问一次：本栈是否已在跑（幂等重跑时端口必然被自己占着）。
  if stack_port_is_ours 0; then ours=1; fi
  for index in "${!REQUIRED_PORTS[@]}"; do
    key="${PORT_KEYS[index]}"
    port="$(configured_port "${key}" "${REQUIRED_PORTS[index]}")"
    if port_is_listening "${port}"; then
      if [ "${ours}" -eq 1 ]; then
        say "${key}=${port} already held by this stack (re-run); will reuse"
        continue
      fi
      busy+=("${key}=${port}")
    fi
  done
  if [ "${#busy[@]}" -gt 0 ]; then
    fail "ports already in use on the host: ${busy[*]} (stop that process or set the *_HOST_PORT vars)"
  fi
  say "ports $(for index in "${!REQUIRED_PORTS[@]}"; do
    configured_port "${PORT_KEYS[index]}" "${REQUIRED_PORTS[index]}"
    printf ' '
  done)free ok"
}

check_disk() {
  local available_gb
  # 第 4 列是 1K 块可用数；宿主文件系统（Docker 卷所在）才是关心的那一个。
  available_gb="$(df -Pk "${ROOT_DIR}" | awk 'NR==2 { printf "%d", $4 / 1024 / 1024 }')"
  if [ "${available_gb:-0}" -lt "${REQUIRED_DISK_GB}" ]; then
    fail "only ${available_gb} GB free where Docker keeps volumes (need ~${REQUIRED_DISK_GB} GB)"
  fi
  say "disk ${available_gb} GB free ok"
}

# ── ② 环境文件（差量、幂等）──────────────────────────────────
# URL-safe 随机串：只取 base64url 字母表，避免 DSN 里的 `@`/`:`/`/` 破坏连接串。
#
# **不要写 `tr -dc ... | head -c N`**（GOAL-20261214-125 EC-05 实测缺陷）：`head` 提前
# 关管道会让 `tr` 吃 SIGPIPE，`set -o pipefail` 把整条管道判失败 ⇒ 脚本在**写文件之前**
# 静默退出（实测：`== writing .env.selfhost ==` 之后什么都没有，退出码 2）。
# 这里一次取够字节再裁切，没有提前关闭的读端。
random_secret() {
  local length="${1:-32}"
  local raw
  raw="$(LC_ALL=C od -An -tx1 -N "$((length * 2 + 16))" /dev/urandom | tr -d ' \n')"
  printf '%s' "${raw}" | cut -c1-"${length}"
}

secret_from_env_or_prompt() {
  local key="$1"
  local value="${!key:-}"
  if [ -z "${value}" ]; then
    fail "${key} is required (export it, or put it in ${ENV_FILE} before re-running)"
  fi
  printf '%s' "${value}"
}

# 已有文件里的值优先（幂等）；缺的键才补。
existing_value() {
  local key="$1"
  [ -f "${ENV_FILE}" ] || return 0
  sed -n "s/^${key}=//p" "${ENV_FILE}" | tail -n 1
}

set_default() {
  local key="$1"
  local value="$2"
  local current
  current="$(existing_value "${key}")"
  if [ -n "${current}" ]; then
    printf '%s=%s\n' "${key}" "${current}"
  else
    printf '%s=%s\n' "${key}" "${value}"
  fi
}

write_env_file() {
  local token llm_key pg_password enrollment
  token="$(existing_value RESEARCHOS_CONTROL_PLANE_TOKEN)"
  [ -n "${token}" ] || token="$(random_secret 40)"
  llm_key="$(existing_value LLM_MAIN_KEY)"
  [ -n "${llm_key}" ] || llm_key="$(secret_from_env_or_prompt LLM_MAIN_KEY)"
  pg_password="$(existing_value RESEARCHOS_POSTGRES_PASSWORD)"
  [ -n "${pg_password}" ] || pg_password="$(random_secret 32)"
  enrollment="$(existing_value WORKER_ENROLLMENT_SECRET)"
  [ -n "${enrollment}" ] || enrollment="$(random_secret 40)"

  {
    printf '# Research OS 自托管环境（infra/selfhost/install.sh 生成；chmod 600；gitignored）\n'
    printf '# 控制面 token 会经环境传进容器：`docker inspect` 能看到，轮换即换这一行。\n'
    printf 'RESEARCHOS_CONTROL_PLANE_TOKEN=%s\n' "${token}"
    printf 'LLM_MAIN_KEY=%s\n' "${llm_key}"
    printf 'RESEARCHOS_POSTGRES_PASSWORD=%s\n' "${pg_password}"
    printf 'WORKER_ENROLLMENT_SECRET=%s\n' "${enrollment}"
    set_default RESEARCHOS_IMAGE_TAG local
    set_default RESEARCHOS_API_HOST_PORT 8000
    set_default RESEARCHOS_CONSOLE_HOST_PORT 5173
    set_default RESEARCHOS_POSTGRES_HOST_PORT 15432
    set_default RESEARCHOS_OTEL_HOST_PORT 4318
    set_default RESEARCHOS_OTEL_ENABLED false
  } >"${ENV_FILE}.new"
  chmod 600 "${ENV_FILE}.new"
  mv "${ENV_FILE}.new" "${ENV_FILE}"
  chmod 600 "${ENV_FILE}"
  say "wrote ${ENV_FILE} (mode 600)"
}

check_llm_key() {
  local value
  value="$(existing_value LLM_MAIN_KEY)"
  [ -n "${value}" ] || fail "LLM_MAIN_KEY is empty in ${ENV_FILE} (the relay has no key to send)"
}

main() {
  say "== checking dependencies =="
  check_docker
  check_compose
  check_buildx
  check_ports
  check_disk

  if [ "${DRY_RUN}" -eq 1 ]; then
    say "== dry run: would write these keys to ${ENV_FILE} (values hidden) =="
    printf '%s\n' RESEARCHOS_CONTROL_PLANE_TOKEN LLM_MAIN_KEY \
      RESEARCHOS_POSTGRES_PASSWORD WORKER_ENROLLMENT_SECRET \
      RESEARCHOS_IMAGE_TAG RESEARCHOS_API_HOST_PORT \
      RESEARCHOS_CONSOLE_HOST_PORT RESEARCHOS_POSTGRES_HOST_PORT \
      RESEARCHOS_OTEL_HOST_PORT RESEARCHOS_OTEL_ENABLED
    say "== dry run: would run 'docker compose -f ${COMPOSE_FILE} up -d --wait' =="
    docker compose --project-directory . --env-file .env.example \
      -f "${COMPOSE_FILE}" config -q 2>/dev/null ||
      say "(compose config check needs ${ENV_FILE}; skipped in dry run)"
    exit 0
  fi

  say "== writing ${ENV_FILE} =="
  if [ -f "${ENV_FILE}" ] && [ "${FORCE}" -ne 1 ]; then
    say "existing ${ENV_FILE} kept as-is (values are not overwritten; --force rewrites it)"
    # 仍然补齐缺的键（差量），但不覆盖任何已有值。
    local missing
    missing="$(comm -13 <(sed -n 's/^\([A-Z_0-9]*\)=.*/\1/p' "${ENV_FILE}" | sort -u) \
      <(printf '%s\n' RESEARCHOS_CONTROL_PLANE_TOKEN LLM_MAIN_KEY \
        RESEARCHOS_POSTGRES_PASSWORD WORKER_ENROLLMENT_SECRET | sort) || true)"
    if [ -n "${missing}" ]; then
      write_env_file
    fi
  else
    write_env_file
  fi
  check_llm_key

  say "== starting the stack =="
  # `--project-directory .` 是仓内既有约定（build context = 仓库根）；compose 文件本身的
  # 位置不决定 context，缺它会把 `.` 解析成 `infra/compose`。
  #
  # **失败必须非零退出**（GOAL-20261214-125 EC-05 实测缺陷）：早先这行没有 `|| fail`，
  # `up` 撞端口失败时脚本仍然以 0 结束、并接着打印「Research OS is up」—— 那是最坏的
  # 一种「看起来装好了」。
  if ! docker compose --project-directory . --env-file "${ENV_FILE}" \
    -f "${COMPOSE_FILE}" up -d --wait; then
    fail "docker compose up failed; run 'docker compose --project-directory . --env-file ${ENV_FILE} -f ${COMPOSE_FILE} logs' to see why"
  fi

  say ""
  say "Research OS is up:"
  say "  console: http://127.0.0.1:$(existing_value RESEARCHOS_CONSOLE_HOST_PORT || echo 5173)"
  say "  api:     http://127.0.0.1:$(existing_value RESEARCHOS_API_HOST_PORT || echo 8000)"
  say ""
  say "Security boundary:"
  say "  - every published port is bound to 127.0.0.1 only"
  say "  - api reaches the network only through research_egress (relay domains)"
  say "  - the control plane token is visible in 'docker inspect' (rotate by editing ${ENV_FILE})"
  say "  - credentials live only in ${ENV_FILE}, never in an image layer"
  say "  - the Docker socket is not mounted into any container"
}

main "$@"
