#!/bin/bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=entrynav2-emulator
PAGE=http://localhost:8770

usage() {
  cat <<END
iDrive on a Mac or Linux PC, in Docker.

  ./emulator.sh setup          install the tools (once, a few minutes)
  ./emulator.sh copy           copy iDrive from your car (once, over the cable)
  ./emulator.sh start          start iDrive and open it in the browser
  ./emulator.sh start phone    the same, with a pretend phone for calls
  ./emulator.sh stop           close it properly

While it runs:
  ./emulator.sh press WORDS    use the car: press button 1, press turn 2 push, press gear R
  ./emulator.sh phone WORD     pair, ring, answer, dial, hangup, leave or connect
  ./emulator.sh picture FILE   save the screen as a PNG
  ./emulator.sh logs [FOLDER]  save all logs and pictures (also after it has stopped)
  ./emulator.sh shell          open a shell inside, for the scripts in tools/
END
}

fail() { echo "$*" >&2; exit 1; }
running() { [ "$(docker inspect -f '{{.State.Running}}' $NAME 2>/dev/null)" = true ]; }
need_running() { running || fail "The emulator is not running. Start it with: ./emulator.sh start"; }
need_docker() {
  command -v docker > /dev/null || fail "Docker is missing. Install Docker Desktop: https://docs.docker.com/get-started/get-docker/"
  docker info > /dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and try again."
}
inside() { docker exec -w "$HERE" $NAME "$@"; }

setup() {
  [ -e "$HERE/vita3k/vita3k" ] || git -C "$HERE" submodule update --init
  docker build -t $NAME "$HERE"
}

start() {
  local bluetooth=0 share=$HERE variables=()
  [ "${1:-}" != phone ] || bluetooth=fake
  running && fail "The emulator is already running: $PAGE"
  if [ -z "$(docker images -q $NAME)" ] || [ ! -e "$HERE/vita3k/vita3k" ]; then setup; fi
  if grep -qs '^[^#[:space:]]' "$HERE/addons.txt"; then share=$(dirname "$HERE"); fi
  while IFS= read -r name; do variables+=(-e "$name"); done < <(env | sed -n 's/^\(EVO_[A-Z_]*\)=.*/\1/p')
  docker rm -f $NAME > /dev/null 2>&1 || true
  docker run -d --init --privileged --name $NAME -v $NAME:/home/cpbuild -v "$share:$share" -w "$HERE/standins" \
    -p 127.0.0.1:8770:8770 -p 127.0.0.1:6080:6080 -e EVO_X=1 -e EVO_SECONDS=28800 -e EVO_BT=$bluetooth ${variables[@]+"${variables[@]}"} \
    $NAME bash -c 'python3 -B panel.py 8770 0.0.0.0 & websockify --unix-target=/home/cpbuild/evo-shots/vnc --auth-plugin=ExpectOrigin --auth-source="$0" 6080 > /tmp/websockify.log 2>&1 & exec bash run.sh' "$PAGE" > /dev/null
  echo "Starting. The first start takes about a minute, later ones about half of that."
  until docker logs $NAME 2>&1 | grep -q '^drawing with'; do
    running || { docker logs $NAME 2>&1 | tail -20; fail "iDrive did not start, see above."; }
    sleep 1
  done
  echo "iDrive is coming up: $PAGE"
  if command -v open > /dev/null; then open "$PAGE"; elif command -v xdg-open > /dev/null; then xdg-open "$PAGE" > /dev/null 2>&1 || true; fi
}

stop() {
  running || { echo "The emulator is not running."; return; }
  inside bash tools/close.sh > /dev/null 2>&1 || true
  docker stop -t 5 $NAME > /dev/null
  echo "Closed."
}

picture() {
  local file
  file=$(inside sh -c 'ls -t /home/cpbuild/evo-shots/*.png 2>/dev/null | sed -n 2p')
  [ -n "$file" ] || fail "There is no picture yet. Try again in a few seconds."
  docker cp -q "$NAME:$file" "$1"
  echo "Saved $1"
}

logs() {
  local folder=${1:-evo-logs}
  docker inspect $NAME > /dev/null 2>&1 || fail "Nothing has run yet."
  mkdir -p "$folder"
  docker logs $NAME > "$folder/start.log" 2>&1
  docker run --rm -v $NAME:/data:ro --entrypoint tar $NAME -C /data --exclude=evo-shots/vnc --exclude='evo-shots/*keys' -cf - evo-shots evo-root/evo-out.log evo-root/evo-vd.log | tar -xf - -C "$folder"
  echo "Saved in $folder. They can hold private data from your car: look before you share them."
}

command=${1:-help}
[ $# = 0 ] || shift
case $command in
  copy) exec python3 -B "$HERE/copy_from_car.py" copy "$@" ;;
  setup) need_docker; setup ;;
  start) need_docker; start "$@" ;;
  stop) need_docker; stop ;;
  press) need_docker; need_running; [ $# != 0 ] || fail "Press what? For example: ./emulator.sh press button 1"; inside python3 -B standins/press.py "$@" ;;
  phone) need_docker; need_running; [ $# = 1 ] || fail "One of: pair, ring, answer, dial, hangup, leave, connect"; inside python3 -B standins/bluetooth/fake-phone.py "$1" ;;
  picture) need_docker; need_running; picture "${1:-idrive.png}" ;;
  logs) need_docker; logs "$@" ;;
  shell) need_docker; need_running; docker exec -it -w "$HERE/tools" $NAME bash ;;
  help|-h|--help) usage ;;
  *) usage; exit 1 ;;
esac
