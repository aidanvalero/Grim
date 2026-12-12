#!/bin/bash
# rig-join (12-12): one Paper server ($PAPER, default 1.21.11) with ViaVersion ($VIA) and one Grim jar, then each client in
# $CLIENTS joins once, in order, under Xvfb + Mesa. A client passes when the server logs "<name> joined the game" and no
# packetevents error shows up while it logs in or in the 10 seconds after. Offline mode has no skin on the profile, so
# Login Success is ~43 bytes and under the default threshold of 256 Via frames it uncompressed (a 0 length in front);
# that already trips stock Grim. THRESHOLD=16 gets it compressed, the way a skin (~1,350 bytes) gets it at 256
#   join.sh <grim jar> <label>
set -u
JAR=$1; LABEL=$2
PAPER=${PAPER:-1.21.11}; VIA=${VIA:-5.13.0}; CLIENTS=(${CLIENTS:-26.4 26.3 1.21.11}); THRESHOLD=${THRESHOLD:-256}
# VIA_BACKWARDS (a Modrinth version, blank = none) lets clients older than the server in, e.g. 1.21.1 for the pre 1.21.2 flying packet
VIA_BACKWARDS=${VIA_BACKWARDS:-}
declare -A JVM=([1.20.4]=/opt/jdk21/bin/java [1.21.1]=/opt/jdk21/bin/java [1.21.11]=/opt/jdk21/bin/java
                [26.1.2]=/opt/jdk/bin/java [26.2]=/opt/jdk/bin/java [26.3]=/opt/jdk/bin/java [26.4]=/opt/jdk/bin/java)
ERR='PacketProcessException|Failed to map the Packet ID|An error occurred while processing a packet'
T0=$(date +%s)
stamp() { echo "$(( $(date +%s) - T0 ))s $*" | tee -a /out/timing.txt; }
# 26.x asks SDL for an sRGB GL framebuffer that Xvfb's GLX doesn't have; through EGL it comes up on llvmpipe (run.sh)
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null SDL_VIDEO_FORCE_EGL=1
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp > /out/xvfb.log 2>&1 &

mkdir -p /srv/plugins && cd /srv
URL=$(curl -fsSL "https://fill.papermc.io/v3/projects/paper/versions/$PAPER/builds" \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["downloads"]["server:default"]["url"])')
curl -fsSL -o paper.jar "$URL"
VURL=$(curl -fsSL -G "https://api.modrinth.com/v2/project/viaversion/version" --data-urlencode 'loaders=["paper"]' \
  | python3 -c 'import json, sys; print(next(v for v in json.load(sys.stdin) if v["version_number"] == sys.argv[1])["files"][0]["url"])' "$VIA")
curl -fsSL -o plugins/ViaVersion.jar "$VURL"
if [ -n "$VIA_BACKWARDS" ]; then
  BURL=$(curl -fsSL -G "https://api.modrinth.com/v2/project/viabackwards/version" --data-urlencode 'loaders=["paper"]' \
    | python3 -c 'import json, sys; print(next(v for v in json.load(sys.stdin) if v["version_number"] == sys.argv[1])["files"][0]["url"])' "$VIA_BACKWARDS")
  curl -fsSL -o plugins/ViaBackwards.jar "$BURL"
fi
cp "$JAR" plugins/grim.jar
echo eula=true > eula.txt
printf 'online-mode=false\nwhite-list=false\nenforce-whitelist=false\nserver-port=25600\nnetwork-compression-threshold=%s\nlevel-type=minecraft\\:flat\nspawn-protection=0\nview-distance=4\nsimulation-distance=4\nuse-native-transport=false\n' \
  "$THRESHOLD" > server.properties
SJAVA=/opt/jdk21/bin/java; [[ $PAPER == 26.* ]] && SJAVA=/opt/jdk/bin/java
$SJAVA -Xms1G -Xmx2G -jar paper.jar --nogui > console.log 2>&1 &
for v in "${CLIENTS[@]}"; do
  /opt/pmc/bin/portablemc --main-dir /cache/mc start "$v" --dry >> /out/pmc-install.log 2>&1
  stamp "client $v installed (exit $?)"
done
for i in $(seq 1 300); do grep -q 'Done (' console.log && break; sleep 1; done
stamp "server $PAPER $(grep -o 'Done ([0-9.]*s)' console.log), threshold $THRESHOLD, plugins: $(ls plugins | tr '\n' ' ')"

for v in "${CLIENTS[@]}"; do
  NAME=Join${v//./}
  E0=$(grep -c -E "$ERR" console.log)
  mkdir -p "/mc/$v" && cp /stage/options.txt "/mc/$v/options.txt"
  /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir "/mc/$v" "$v" -u "$NAME" --join-server localhost \
    --join-server-port 25600 --jvm "${JVM[$v]}" --resolution 320x240 > "/out/client-$v.log" 2>&1 &
  CPID=$!; START=$(date +%s); RESULT=timeout
  while [ $(( $(date +%s) - START )) -lt 300 ]; do
    if grep -q "$NAME joined the game" console.log; then RESULT=joined; break; fi
    if [ "$(grep -c -E "$ERR" console.log)" -gt "$E0" ]; then RESULT=error; break; fi
    if grep -q -E "$NAME (lost connection|was kicked)|Disconnecting $NAME " console.log; then RESULT=dropped; break; fi
    kill -0 $CPID 2>/dev/null || { RESULT=client-exited; break; }
    sleep 1
  done
  T=$(( $(date +%s) - START ))
  sleep 10   # an error right after joining still counts, and a dropped login gets its reason logged
  E=$(( $(grep -c -E "$ERR" console.log) - E0 ))
  # Grim's alerts on this player (alerts.print-to-console is on by default), standing still after the join
  FL=$(grep -c "$NAME failed" console.log)
  WHY=$(grep -E "$NAME (lost connection|was kicked)|Disconnecting $NAME" console.log | head -1 | sed 's/^.*INFO\]: //' | cut -c1-120)
  echo "| $LABEL | $THRESHOLD | $v | $RESULT | $E | $FL | ${T}s | ${WHY:--} |" >> /out/result.md
  stamp "$v: $RESULT after ${T}s, packetevents errors $E, grim alerts $FL${WHY:+, $WHY}"
  pkill -f 'net.minecraft.client.main.Main'; pkill -f portablemc; sleep 5
done
grep -n -E -A3 "$ERR" console.log | head -12 > /out/errors.txt
cp console.log /out/console.log
