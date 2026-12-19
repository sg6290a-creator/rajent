#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$#" -eq 0 ]; then set -- lab; fi
case "$1" in
  lab|prompt|commander|direct) exec ./run.sh "$@" --terminal ;;
  *) echo "Usage: ./ui.sh [lab|prompt|commander|direct IP ...] [options]" >&2; exit 2 ;;
esac
