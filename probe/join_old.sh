#!/bin/bash
# One old Paper server ($PAPER) with ViaVersion ($VIA) and a Grim build from Modrinth ($GRIM, none = no Grim, or a jar in
# /probe2), then each client in $CLIENTS joins once under Xvfb + Mesa. "in" = still connected 15 s after the server let it in
# with no packetevents error
set -u
declare -A JVM=([1.21.11]=/opt/jdk21/bin/java [26.3]=/opt/jdk/bin/java [26.4]=/opt/jdk/bin/java [26.4.1]=/opt/jdk/bin/java)
ERR='PacketProcessException|Failed to map the Packet ID|An error occurred while processing a packet|InformativeException'
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null SDL_VIDEO_FORCE_EGL=1
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp > /out/xvfb.log 2>&1 &
mkdir -p /srv/plugins && cd /srv && : > /out/result.md && : > /out/errors.txt
modrinth() {
  curl -fsSL -G "https://api.modrinth.com/v2/project/$1/version" --data-urlencode 'loaders=["paper"]' \
    | python3 -c 'import json, sys; print(next(v for v in json.load(sys.stdin) if v["version_number"] == sys.argv[1])["files"][0]["url"])' "$2"
}
if [[ $PAPER == spigot-* ]]; then cp "/probe2/$PAPER.jar" paper.jar; else curl -fsSL -o paper.jar "$(curl -fsSL "https://fill.papermc.io/v3/projects/paper/versions/$PAPER/builds" \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["downloads"]["server:default"]["url"])')"; fi
curl -fsSL -o plugins/ViaVersion.jar "$(modrinth viaversion "$VIA")"
if [ -f "/probe2/$GRIM" ]; then cp "/probe2/$GRIM" plugins/grim.jar
elif [ "$GRIM" != none ]; then curl -fsSL -o plugins/grim.jar "$(modrinth grimac "$GRIM")"; fi
[ -n "${VIA_BACKWARDS:-}" ] && curl -fsSL -o plugins/ViaBackwards.jar "$(modrinth viabackwards "$VIA_BACKWARDS")"
sha256sum paper.jar plugins/*.jar > /out/jars.txt
echo eula=true > eula.txt
FLAT=FLAT; GUI=nogui; SJAVA=/opt/jre17/bin/java
[[ $PAPER == 1.16.5 ]] && FLAT=flat
[[ $PAPER == 1.21.11 ]] && FLAT='minecraft\:flat' GUI=--nogui SJAVA=/opt/jdk21/bin/java
[[ $PAPER == spigot-1.20.4 ]] && FLAT='minecraft\:flat' SJAVA=/opt/jdk21/bin/java
[[ $PAPER == 26.* ]] && FLAT='minecraft\:flat' GUI=--nogui SJAVA=/opt/jdk/bin/java
printf 'online-mode=false\nwhite-list=false\nserver-port=25600\nnetwork-compression-threshold=%s\nlevel-type=%s\nspawn-protection=0\nview-distance=4\nuse-native-transport=false\n' "${THRESHOLD:-256}" "$FLAT" > server.properties
$SJAVA -DPaper.IgnoreJavaVersion=true -Xms1G -Xmx2G -jar paper.jar $GUI > console.log 2>&1 < /dev/null &
for v in $(printf '%s\n' $CLIENTS | sort -u); do /opt/pmc/bin/portablemc --main-dir /cache/mc start "$v" --dry >> /out/pmc-install.log 2>&1; done
for i in $(seq 1 300); do grep -q 'Done (' console.log && break; sleep 1; done
grep -E 'Done \(|This server is running|Loading ViaVersion|Enabling (GrimAC|ViaVersion)' console.log | tee /out/start.txt
K=0
for v in $CLIENTS; do
  K=$((K + 1)); NAME="J${K}v${v//./}"
  E0=$(grep -c -E "$ERR" console.log); L0=$(wc -l < console.log)
  mkdir -p "/mc/$K" && cp /stage/options.txt "/mc/$K/options.txt"
  /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir "/mc/$K" "$v" -u "$NAME" --join-server localhost \
    --join-server-port 25600 --jvm "${JVM[$v]}" --resolution 320x240 > "/out/client-$K-$v.log" 2>&1 &
  CPID=$!; START=$(date +%s); RESULT=timeout
  while [ $(( $(date +%s) - START )) -lt 240 ]; do
    grep -q -E "$NAME ?\[.*logged in with entity id|$NAME joined the game" console.log && { RESULT=in; break; }
    [ "$(grep -c -E "$ERR" console.log)" -gt "$E0" ] && { RESULT=kicked; break; }
    grep -q -E "$NAME.*lost connection" console.log && { RESULT=dropped; break; }
    kill -0 $CPID 2>/dev/null || { RESULT=client-exited; break; }
    sleep 1
  done
  T=$(( $(date +%s) - START )); sleep 15
  E=$(( $(grep -c -E "$ERR" console.log) - E0 ))
  if grep -q -E "$NAME.*(lost connection|left the game)" console.log; then [ "$E" -gt 0 ] && RESULT=kicked || RESULT=dropped; fi
  WHY=$(tail -n +$((L0 + 1)) console.log | grep -m1 -E "Failed to map the Packet ID|InformativeException|lost connection" | sed 's/^.*\]: //' | cut -c1-190)
  echo "| $PAPER (${THRESHOLD:-256}) | $GRIM | $v #$K | $RESULT | $E | ${T}s | ${WHY:--} |" | tee -a /out/result.md
  pkill -f 'net.minecraft.client.main.Main'; pkill -f portablemc; sleep 6
done
grep -n -E "$ERR|Disconnected J|lost connection" console.log | cut -c1-260 | head -30 > /out/errors.txt
cp console.log /out/console.log
