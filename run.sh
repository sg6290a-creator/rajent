#!/bin/sh
set -eu
cd "$(dirname "$0")"
python=.venv/bin/python
mode=${1:-lab}
if [ "$#" -gt 0 ]; then shift; fi
for arg in "$@"; do
  if [ "$arg" = --ros2 ] && [ -z "${ROS_DISTRO:-}" ]; then
    distro=jazzy
    if [ ! -r /opt/ros/jazzy/setup.sh ]; then distro=humble; fi
    if [ ! -r "/opt/ros/$distro/setup.sh" ]; then
      echo "Source your ROS 2 setup.bash before using --ros2" >&2
      exit 1
    fi
    set +u
    . "/opt/ros/$distro/setup.sh"
    set -u
  fi
done
case "$mode" in
  install)
    [ -x "$python" ] || uv venv --python 3.12 .venv
    exec uv pip install --python "$python" --no-deps -r requirements-bridge.txt ;;
  lab|prompt)
    if [ "$mode" = lab ]; then set -- --password-file .local/view.txt "$@"; fi
    exec "$python" -m bridge direct "$(cat .local/host)" --pin "$(cat .local/pin)" "$@" ;;
  fields) exec "$python" -m tools.bcapi_live_fields "$@" ;;
  schema) exec "$python" -m tools.bcapi_schema_export "$@" ;;
  test) exec "$python" -m unittest -v "$@" ;;
  *) exec "$python" -m bridge "$mode" "$@" ;;
esac
