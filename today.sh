#!/bin/bash
#
# Generate "On This Day" static page
#
set +x # disable command tracing
set -u # error on unset vars
set -o pipefail

LOGDIR="/home/abby/logs"
LOGFILE="$LOGDIR/today.log"

SCRIPT="/var/www/abbynet/today/today.py"
ENVFILE="/home/abby/.env/login.env"

mkdir -p "$LOGDIR"

{
  echo "----------------------------------------"
  echo "Run started: $(date '+%Y-%m-%d %H:%M:%S')"

  if [[ ! -f "$ENVFILE" ]]; then
    echo "ERROR: Missing env file $ENVFILE"
    exit 1
  fi

  # Load env vars
  set -a
  source "$ENVFILE"
  set +a

  # Sanity checks
  [[ -x "$SCRIPT" ]] || { echo "ERROR: $SCRIPT not executable"; exit 1; }

  # Run generator
  "$SCRIPT"

  STATUS=$?
  echo "Run finished: $(date '+%Y-%m-%d %H:%M:%S') (exit=$STATUS)"

} >>"$LOGFILE" 2>&1
