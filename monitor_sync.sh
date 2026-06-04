#!/bin/bash
# Autonomous sync monitor — runs until killed
# 13:35 TST (UTC 05:35): prices / PE / sector (available right after close)
# 15:35 TST (UTC 07:35): chips / margin (TWSE T86 publishes ~15:30 TST)
# Monitors fundamentals-all and restarts if stalled (no progress for 30 min)

API="http://localhost:8000"
LOG="/tmp/sync_monitor.log"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

# Check if backend is alive; restart container if not
ensure_backend() {
  if ! curl -sf "$API/health" >/dev/null 2>&1; then
    log "Backend not responding — restarting..."
    docker compose -f /Users/lyon/Documents/vscode/stock-screener/docker-compose.yml restart backend
    sleep 10
  fi
}

# Get latest finished_at for a sync_type (returns empty string if never run)
last_sync_time() {
  local type=$1
  curl -s "$API/sync/status" 2>/dev/null | python3 -c "
import json, sys
logs = json.load(sys.stdin)
hits = [l for l in logs if l['sync_type'] == '$type']
print(hits[0]['finished_at'] if hits else '')
" 2>/dev/null
}

# Get latest records count for a sync_type
last_sync_records() {
  local type=$1
  curl -s "$API/sync/status" 2>/dev/null | python3 -c "
import json, sys
logs = json.load(sys.stdin)
hits = [l for l in logs if l['sync_type'] == '$type']
print(hits[0]['records'] if hits else 0)
" 2>/dev/null
}

# Check if a sync_type ran today (UTC)
ran_today() {
  local type=$1
  local today
  today=$(date -u '+%Y-%m-%d')
  curl -s "$API/sync/status" 2>/dev/null | python3 -c "
import json, sys
logs = json.load(sys.stdin)
today = '$today'
hits = [l for l in logs if l['sync_type'] == '$type' and (l.get('finished_at') or '').startswith(today)]
exit(0 if hits else 1)
" 2>/dev/null
}

# 13:35 TST = UTC 05:35 — prices available right after close
is_after_close() {
  local utc_total
  utc_total=$(( $(date -u '+%H') * 60 + $(date -u '+%M') ))
  [ $utc_total -ge 335 ] && [ $utc_total -le 1440 ]
}

# 15:35 TST = UTC 07:35 — TWSE T86 chips data published ~15:30
is_after_chips_time() {
  local utc_total
  utc_total=$(( $(date -u '+%H') * 60 + $(date -u '+%M') ))
  [ $utc_total -ge 455 ] && [ $utc_total -le 1440 ]
}

log "Sync monitor started"
FUNDAMENTALS_LAST_RECORDS=0
FUNDAMENTALS_LAST_CHECK=$(date -u '+%s')
CLOSE_SYNC_DONE=false
CHIPS_SYNC_DONE=false

while true; do
  ensure_backend

  utc_hour=$(date -u '+%H')
  utc_min=$(date -u '+%M')

  # --- Fundamentals-all stall detection ---
  current_records=$(last_sync_records "fundamentals_all")
  now=$(date -u '+%s')
  elapsed=$((now - FUNDAMENTALS_LAST_CHECK))

  if [ "$current_records" != "$FUNDAMENTALS_LAST_RECORDS" ]; then
    FUNDAMENTALS_LAST_RECORDS=$current_records
    FUNDAMENTALS_LAST_CHECK=$now
  elif [ $elapsed -gt 1800 ]; then
    log "Fundamentals-all stalled at $current_records records — restarting..."
    curl -sf -X POST "$API/sync/fundamentals-all" >/dev/null
    FUNDAMENTALS_LAST_CHECK=$now
  fi

  # --- 13:35 TST (UTC 05:35): prices / PE / sector / financials ---
  if is_after_close && [ "$CLOSE_SYNC_DONE" = "false" ]; then
    log "Market closed — triggering prices, PE, sector, financials..."
    curl -sf -X POST "$API/sync/prices" >/dev/null
    sleep 30
    curl -sf -X POST "$API/sync/financials-all" >/dev/null
    CLOSE_SYNC_DONE=true
    log "Post-close price sync triggered"
  fi

  # --- 15:35 TST (UTC 07:35): chips / margin (T86 published ~15:30) ---
  if is_after_chips_time && [ "$CHIPS_SYNC_DONE" = "false" ]; then
    log "Chips data available — triggering chips + margin sync..."
    curl -sf -X POST "$API/sync/chips" >/dev/null
    CHIPS_SYNC_DONE=true
    log "Chips sync triggered"
  fi

  # Reset flags at UTC midnight
  if [ "$utc_hour" = "00" ] && [ "$utc_min" -lt "05" ]; then
    CLOSE_SYNC_DONE=false
    CHIPS_SYNC_DONE=false
  fi

  # Status report every 15 min
  if [ $(($(date -u '+%M') % 15)) -eq 0 ] && [ "$(date -u '+%S')" -lt "30" ]; then
    log "Status — fundamentals_all: $current_records records"
    curl -s "$API/sync/status" 2>/dev/null | python3 -c "
import json, sys
logs = json.load(sys.stdin)[:5]
for l in logs:
    print(f\"  {l['sync_type']}: {l['status']} ({l['records']}) @ {l['finished_at']}\")
" 2>/dev/null | while read line; do log "$line"; done
  fi

  sleep 60
done
