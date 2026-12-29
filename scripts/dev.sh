#!/usr/bin/env bash
# ============================================================
# E-Commerce Agents — Development Environment Setup (6-Container Topology)
# Usage:
#   ./scripts/dev.sh              Full rebuild and start all 6 containers
#   ./scripts/dev.sh --clean      Nuke volumes, rebuild from scratch
#   ./scripts/dev.sh --seed-only  Re-run seeder against existing DB
#   ./scripts/dev.sh --infra-only Start db + redis + aspire only
#   ./scripts/dev.sh --no-key     Replay recorded model responses: no API key needed
#                                 (layers docker-compose.nokey.yml on docker-compose.yml)
#   ./scripts/dev.sh --profile NAME
#                                 Apply a run profile (agents/python/config/profiles/NAME.env): chat,
#                                 embeddings and model for one provider, no secrets. See docs/run-profiles.md.
#                                 Precedence: your shell > the profile > .env.
# ============================================================

set -euo pipefail

# ── Colors ───────────────────────────────────────────────────

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ── Helpers ──────────────────────────────────────────────────

info()    { echo -e "${BLUE}[INFO]${NC}  $*"; }
success() { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; }
step()    { echo -e "\n${BOLD}${CYAN}── $* ──${NC}\n"; }

wait_for_health() {
    local name="$1"
    local check_cmd="$2"
    local max_retries="${3:-30}"
    local retry=0

    info "Waiting for ${name}..."
    while [ $retry -lt $max_retries ]; do
        if eval "$check_cmd" > /dev/null 2>&1; then
            success "${name} is ready"
            return 0
        fi
        retry=$((retry + 1))
        sleep 1
    done
    error "${name} failed to become ready after ${max_retries}s"
    return 1
}

wait_for_http() {
    local name="$1"
    local url="$2"
    local max_retries="${3:-60}"
    local retry=0

    info "Waiting for ${name} at ${url}..."
    while [ $retry -lt $max_retries ]; do
        if curl -sf "$url" > /dev/null 2>&1; then
            success "${name} is ready"
            return 0
        fi
        retry=$((retry + 1))
        sleep 1
    done
    error "${name} failed to respond at ${url} after ${max_retries}s"
    return 1
}

print_summary() {
    echo ""
    echo -e "${BOLD}${CYAN}============================================================${NC}"
    echo -e "${BOLD}${CYAN}  E-Commerce Agents — 6-Container Stack Running${NC}"
    echo -e "${BOLD}${CYAN}============================================================${NC}"
    echo ""
    echo -e "  ${BOLD}Infrastructure (3 containers)${NC}"
    echo -e "    db (PostgreSQL)   http://localhost:5432"
    echo -e "    redis             http://localhost:6379"
    echo -e "    ${GREEN}aspire (OTel UI)  http://localhost:18888${NC}"
    echo ""

    if [ "${INFRA_ONLY:-false}" = "false" ] && [ "${SEED_ONLY:-false}" = "false" ]; then
        echo -e "  ${BOLD}Application (3 containers: orchestrator, agent-services, frontend)${NC}"
        echo -e "    Orchestrator      http://localhost:8080"
        echo -e "    Product Discovery http://localhost:8081  (agent-services)"
        echo -e "    Order Management  http://localhost:8082  (agent-services)"
        echo -e "    Pricing & Promos  http://localhost:8083  (agent-services)"
        echo -e "    Review & Sentim.  http://localhost:8084  (agent-services)"
        echo -e "    Inventory & Ful.  http://localhost:8085  (agent-services)"
        echo -e "    Merchant Ops      http://localhost:8086  (agent-services)"
        echo -e "    Auth Server       http://localhost:8090  (agent-services)"
        echo -e "    MCP Product       http://localhost:9000  (agent-services)"
        echo -e "    MCP Inventory     http://localhost:9001  (agent-services)"
        echo -e "    Outbox Worker     background process     (agent-services)"
        echo ""
        echo -e "  ${BOLD}Frontend${NC}"
        echo -e "    Next.js           http://localhost:3000"
        echo ""
    fi

    echo -e "${BOLD}${CYAN}============================================================${NC}"
    echo ""
}

# ── Parse Flags ──────────────────────────────────────────────

CLEAN=false
SEED_ONLY=false
INFRA_ONLY=false
NO_KEY=false

PROFILE=""
_PROFILE_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib/profile.sh"
# shellcheck source=lib/profile.sh
source "$_PROFILE_LIB"

while [ $# -gt 0 ]; do
    arg="$1"
    shift
    case $arg in
        --clean)      CLEAN=true ;;
        --seed-only)  SEED_ONLY=true ;;
        --infra-only) INFRA_ONLY=true ;;
        --no-key)     NO_KEY=true ;;
        --profile)
            if [ $# -eq 0 ]; then
                error "--profile needs a name. Valid profiles: $(list_profiles | tr '\n' ' ')"
                exit 1
            fi
            PROFILE="$1"
            shift
            ;;
        --profile=*)  PROFILE="${arg#--profile=}" ;;
        --help|-h)
            echo "Usage: ./scripts/dev.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --clean       Remove volumes and rebuild from scratch"
            echo "  --seed-only   Re-run seeder against existing DB"
            echo "  --infra-only  Start db + redis + aspire only"
            echo "  --no-key      Play back recorded model responses; needs no API key"
            echo "  --profile N   Apply run profile N (chat + embeddings + model for one provider)"
            echo "  --help        Show this help"
            echo ""
            echo "  Profiles: $(list_profiles | tr '\n' ' ')"
            echo "  A profile holds no secrets (keys stay in .env). Your exported variables beat the profile,"
            echo "  and the profile beats .env. Table and commands: docs/run-profiles.md"
            echo ""
            echo "  --no-key layers docker-compose.nokey.yml, which hardcodes LLM_PROVIDER=replay and the"
            echo "  tour settings. Only the recorded demo prompts get a model answer:"
            echo "    ./scripts/dev.sh --no-key"
            exit 0
            ;;
        *)
            error "Unknown option: $arg"
            exit 1
            ;;
    esac
done

# Validate profile before touching Docker or .env
if [ -n "$PROFILE" ]; then
    if ! profile_valid "$PROFILE"; then
        error "$(profile_refuse "$PROFILE" 2>&1)"
        exit 1
    fi
    if [ "$PROFILE" = "keyless" ]; then
        NO_KEY=true
    elif [ "$NO_KEY" = true ]; then
        error "--no-key replays recorded responses and cannot be combined with --profile $PROFILE (use --profile keyless)"
        exit 1
    fi
fi

# ── Compose command ──────────────────────────────────────────
# Core 6 containers have no profile; only the one-shot `seeder` is under `--profile seed`.
COMPOSE=(docker compose -f docker-compose.yml)
[ "$NO_KEY" = true ] && COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.nokey.yml)
PGDATA_VOLUME_PATTERN='_pgdata$'

# ── Navigate to project root ─────────────────────────────────

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

# ── Check prerequisites ──────────────────────────────────────

if ! command -v docker &> /dev/null; then
    error "Docker is not installed or not in PATH"
    exit 1
fi

if ! docker compose version &> /dev/null; then
    error "Docker Compose v2 is required"
    exit 1
fi

# ── Check for .env file ──────────────────────────────────────

if [ ! -f .env ]; then
    warn ".env file not found. Copying from .env.example..."
    if [ -f .env.example ]; then
        cp .env.example .env
        warn "Created .env from .env.example — edit it with your API keys"
    else
        error "No .env.example found either. Create a .env file first."
        exit 1
    fi
fi

# Replace public placeholder secrets in .env with random local values
# shellcheck source=lib/env-secrets.sh
source "$SCRIPT_DIR/lib/env-secrets.sh"
GENERATED_SECRETS="$(ensure_local_secrets .env)"
if [ -n "$GENERATED_SECRETS" ]; then
    info "Generated local secrets in .env: $(echo "$GENERATED_SECRETS" | tr '\n' ' ')"
    info "Tokens issued before this run are no longer valid; sign in again."
fi

# ── Run profile ──────────────────────────────────────────────

if [ -n "$PROFILE" ]; then
    if ! apply_profile "$PROFILE" containers; then
        error "Profile $PROFILE could not be applied."
        exit 1
    fi
    info "Profile ${PROFILE}: $(profile_meta "$PROFILE" summary)"
    if [ "${#PROFILE_KEPT[@]}" -gt 0 ]; then
        info "Kept from your shell (not overridden): ${PROFILE_KEPT[*]}"
    fi
    if [ "${#PROFILE_OVERRIDES[@]}" -gt 0 ]; then
        warn "The profile overrides .env for: $(printf '%s; ' "${PROFILE_OVERRIDES[@]}")"
        warn "Export the variable in your shell to keep your own value."
    fi
    info "Verified how: $(profile_meta "$PROFILE" verified)"
    info "Key needed: $(profile_meta "$PROFILE" key)"
fi

# ── LLM key preflight ────────────────────────────────────────

env_value() {
    local name="$1" value
    value="${!name:-}"
    if [ -z "$value" ]; then
        value="$(grep -E "^${name}=" .env | tail -n 1 | cut -d= -f2- || true)"
    fi
    value="${value%$'\r'}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%"${value##*[![:space:]]}"}"
    value="${value#\"}"; value="${value%\"}"
    value="${value#\'}"; value="${value%\'}"
    printf '%s' "$value"
}

has_llm_key() {
    local value="$1"
    [ -n "$value" ] && [ "$value" != "sk-your-openai-api-key-here" ]
}

if [ "$NO_KEY" = true ]; then
    info "No-key mode: recorded model responses, LLM_PROVIDER=replay (key preflight skipped)"
elif [ "$INFRA_ONLY" != true ] && [ "$SEED_ONLY" != true ]; then
    LLM_PROVIDER_VALUE="$(env_value LLM_PROVIDER | tr '[:upper:]' '[:lower:]')"
    LLM_PROVIDER_VALUE="${LLM_PROVIDER_VALUE:-openai}"
    LLM_KEY_MISSING=false
    case "$LLM_PROVIDER_VALUE" in
        openai)
            has_llm_key "$(env_value OPENAI_API_KEY)" || LLM_KEY_MISSING=true
            ;;
        azure)
            if [ "$(env_value AZURE_OPENAI_AUTH | tr '[:upper:]' '[:lower:]')" != "identity" ]; then
                if ! has_llm_key "$(env_value AZURE_OPENAI_KEY)" && ! has_llm_key "$(env_value AZURE_OPENAI_API_KEY)"; then
                    LLM_KEY_MISSING=true
                fi
            fi
            ;;
        anthropic)
            has_llm_key "$(env_value ANTHROPIC_API_KEY)" || LLM_KEY_MISSING=true
            ;;
    esac
    if [ "$LLM_KEY_MISSING" = true ]; then
        error "LLM_PROVIDER=${LLM_PROVIDER_VALUE} but no API key is set, so every answer would fail."
        echo ""
        echo "  Two ways forward:"
        echo "    1. Add your key to .env (OPENAI_API_KEY, AZURE_OPENAI_KEY for LLM_PROVIDER=azure, or"
        echo "       ANTHROPIC_API_KEY for LLM_PROVIDER=anthropic), then run this again."
        echo "    2. Run with --no-key to play back recorded model responses."
        echo ""
        exit 1
    fi
fi

# ── Embedding dimension ──────────────────────────────────────

reconcile_embedding_dim() {
    [ -n "$PROFILE" ] || return 0
    local dim="${EMBEDDING_DIM:-}"
    [ -n "$dim" ] || return 0
    info "Checking the embedding column width against EMBEDDING_DIM=${dim}"
    if ! "${COMPOSE[@]}" --profile seed run --rm seeder uv run --no-project python -m scripts.reset_embeddings --if-needed --dim "$dim"; then
        error "Could not set the embedding dimension to ${dim} (see scripts/reset_embeddings.py)."
        exit 1
    fi
}

# ── Clean (if requested) ─────────────────────────────────────

if [ "$CLEAN" = true ]; then
    step "Cleaning up (removing containers, volumes, orphans)"
    "${COMPOSE[@]}" --profile seed down -v --remove-orphans
    "${COMPOSE[@]}" rm -f aspire 2>/dev/null || true
    success "Clean complete — containers, volumes, and Aspire telemetry data cleared"
fi

# ── Seed Only ─────────────────────────────────────────────────

if [ "$SEED_ONLY" = true ]; then
    step "Running seeder"

    "${COMPOSE[@]}" up -d db redis aspire
    wait_for_health "PostgreSQL" "${COMPOSE[*]} exec db pg_isready -h 127.0.0.1 -U ecommerce -d ecommerce_agents" 60
    wait_for_health "Redis" "${COMPOSE[*]} exec redis redis-cli ping"

    if ! "${COMPOSE[@]}" exec -T db sh -c 'PGPASSWORD=ecommerce_secret psql -h 127.0.0.1 -U ecommerce -d ecommerce_agents -c "SELECT 1"' > /dev/null 2>&1; then
        warn "Database auth failed — stale Docker volume. Reinitializing..."
        "${COMPOSE[@]}" stop db
        "${COMPOSE[@]}" rm -f db
        docker volume ls -q | grep "$PGDATA_VOLUME_PATTERN" | xargs docker volume rm 2>/dev/null || true
        "${COMPOSE[@]}" up -d db
        wait_for_health "PostgreSQL" "${COMPOSE[*]} exec db pg_isready -h 127.0.0.1 -U ecommerce -d ecommerce_agents" 60
        success "Database reinitialized with correct credentials"
    fi

    reconcile_embedding_dim
    "${COMPOSE[@]}" --profile seed run --rm seeder
    success "Seeder complete"
    exit 0
fi

# ── Stop existing ─────────────────────────────────────────────

step "Stopping existing containers"
"${COMPOSE[@]}" --profile seed down --remove-orphans 2>/dev/null || true

# ── Build ─────────────────────────────────────────────────────

step "Building images (shared Python image + Next.js frontend)"
if [ "$CLEAN" = true ]; then
    "${COMPOSE[@]}" build --no-cache
else
    "${COMPOSE[@]}" build
fi

# ── Start Infrastructure ──────────────────────────────────────

step "Starting infrastructure (db, redis, aspire)"
"${COMPOSE[@]}" up -d db redis aspire

wait_for_health "PostgreSQL" "${COMPOSE[*]} exec db pg_isready -h 127.0.0.1 -U ecommerce -d ecommerce_agents" 60
wait_for_health "Redis" "${COMPOSE[*]} exec redis redis-cli ping"

if ! "${COMPOSE[@]}" exec -T db sh -c 'PGPASSWORD=ecommerce_secret psql -h 127.0.0.1 -U ecommerce -d ecommerce_agents -c "SELECT 1"' > /dev/null 2>&1; then
    warn "Database auth failed — stale Docker volume detected. Reinitializing..."
    "${COMPOSE[@]}" stop db
    "${COMPOSE[@]}" rm -f db
    docker volume ls -q | grep "$PGDATA_VOLUME_PATTERN" | xargs docker volume rm 2>/dev/null || true
    "${COMPOSE[@]}" up -d db
    wait_for_health "PostgreSQL" "${COMPOSE[*]} exec db pg_isready -h 127.0.0.1 -U ecommerce -d ecommerce_agents" 60
    success "Database reinitialized with correct credentials"
fi

step "Applying database migrations"
if ! "${COMPOSE[@]}" --profile seed run --rm seeder uv run --no-project python -m scripts.migrate; then
    echo ""
    warn "Schema migration failed — see the output above."
    echo ""
    echo "  If the volume is disposable, recreate it (loses local data, reseeds):"
    echo "      ./scripts/dev.sh --clean"
    echo ""
    exit 1
fi

success "Infrastructure is ready"

# ── Run Seeder ────────────────────────────────────────────────

step "Running database seeder"
reconcile_embedding_dim
"${COMPOSE[@]}" --profile seed run --rm seeder
success "Database seeded"

# ── Infra Only ────────────────────────────────────────────────

if [ "$INFRA_ONLY" = true ]; then
    INFRA_ONLY=true print_summary
    success "Infrastructure-only mode — agents not started"
    exit 0
fi

# ── Start Application Containers ──────────────────────────────

step "Starting agent-services, orchestrator, and frontend"
"${COMPOSE[@]}" up -d agent-services orchestrator frontend

wait_for_http "Auth Server"       "http://localhost:8090/health"
wait_for_http "Product Discovery" "http://localhost:8081/ready"
wait_for_http "Order Management"  "http://localhost:8082/ready"
wait_for_http "Pricing & Promos"  "http://localhost:8083/ready"
wait_for_http "Review & Sentim."  "http://localhost:8084/ready"
wait_for_http "Inventory & Ful."  "http://localhost:8085/ready"
wait_for_http "Merchant Ops"      "http://localhost:8086/ready"
wait_for_http "Orchestrator"      "http://localhost:8080/ready"

success "All backend services are running"

wait_for_http "Frontend" "http://localhost:3000" 90

success "Frontend is running"

# ── Summary ───────────────────────────────────────────────────

print_summary
if [ "$NO_KEY" = true ]; then
    echo -e "  No-key mode active: use suggested prompts in chat."
    echo -e "  Tour account: ${BOLD}tour@example.com${NC} / ${BOLD}tour123${NC}  |  Customer: ${BOLD}alice.johnson@gmail.com${NC} / ${BOLD}customer123${NC}"
    echo ""
fi
success "E-Commerce Agents (6-container stack) is ready!"
