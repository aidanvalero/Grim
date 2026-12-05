#!/bin/bash
# 12-04: one vanilla 1.8.9 client under Xvfb that joins a server that isn't the rig's, to look at a spot somebody
# reported there. Same client, same Java and same key driver as run_old.sh, no server and no rcon of ours. The window
# is the whole 854x480 screen so a turn's screenshot is the game. turn.py runs each turn, poll.sh hands it the turn
set -u
NAME=${VISIT_NAME:-rigvisit189}
HOST=${VISIT_HOST:-anticheat-test.com}
PORT=${VISIT_PORT:-25565}
rm -rf /rig && mkdir -p /rig && cp -r /stage/rig/cobweb /stage/rig/options.txt /rig/
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null
mkdir -p /tmp/fb
Xvfb :99 -screen 0 854x480x24 -nolisten tcp -fbdir /tmp/fb > /out/xvfb.log 2>&1 &
# keys the driver has no name for (F3, chat) go through xdotool
(apt-get update -qq > /out/apt.log 2>&1; apt-get install -y -qq --no-install-recommends xdotool >> /out/apt.log 2>&1; echo "xdotool exit $?" >> /out/apt.log) &
/opt/pmc/bin/portablemc --main-dir /cache/mc start 1.8.9 --dry >> /out/pmc-install.log 2>&1
echo "client installed (exit $?)" >> /out/visit.log
mkdir -p /rig/mc-visit/logs && cp /rig/options.txt /rig/mc-visit/options.txt
sed -i 's/^renderDistance:.*/renderDistance:8/' /rig/mc-visit/options.txt
JAVA_TOOL_OPTIONS="-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:5006" \
  /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir /rig/mc-visit 1.8.9 -u "$NAME" --join-server "$HOST" \
  --join-server-port "$PORT" --jvm /opt/jre8/bin/java --resolution 854x480 > /out/client.log 2>&1 &
echo "client started as $NAME for $HOST:$PORT" >> /out/visit.log
sleep infinity
