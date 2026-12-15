#!/bin/bash
# 12-15: the sink cases on a real 1.8.8 server (Paper 1.8.8-445 on Java 17, which Grim needs), old clients native or
# through ViaVersion. Same clients and join relay as run_old.sh
#   run_18.sh <grim jar> <runs>
set -u
JAR=$1; RUNS=$2; VERSIONS=(1.8.9 1.12.2 1.14.4); N=3; S=/rig/repro263
T0=$(date +%s); stamp() { echo "$(( $(date +%s) - T0 ))s $*" | tee -a /out/timing.txt; }
rm -rf /rig && cp -r /stage/rig /rig
mkdir -p /rig/jdk25/jdk-25.0.4.1+1/bin && ln -sf /opt/jdk/bin/java /rig/jdk25/jdk-25.0.4.1+1/bin/java.exe
cp -r $S/plugins/GrimAC /tmp/grimconf; rm -rf $S; mkdir -p $S/plugins; cp -r /tmp/grimconf $S/plugins/GrimAC
cp /rig/grim-jars/$JAR /rig/via/ViaVersion*.jar $S/plugins/
H=7ff6d2cec671ef0d95b3723b5c92890118fb882d73b7f8fa0a2cd31d97c55f86
curl -fsSL -o $S/paper.jar "https://fill-data.papermc.io/v1/objects/$H/paper-1.8.8-445.jar" && echo "$H  $S/paper.jar" | sha256sum -c || exit 1
echo "eula=true" > $S/eula.txt
cat > $S/server.properties <<'P'
online-mode=false
server-ip=127.0.0.1
server-port=25600
enable-rcon=true
rcon.port=25598
rcon.password=repro
level-type=FLAT
generate-structures=false
spawn-monsters=false
spawn-animals=false
spawn-npcs=false
spawn-protection=0
difficulty=0
gamemode=0
allow-flight=true
view-distance=4
use-native-transport=false
player-idle-timeout=0
P
sed -i 's/^useNativeTransport:.*/useNativeTransport:false/' /rig/options.txt
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null; mkdir -p /tmp/fb
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp -fbdir /tmp/fb > /out/xvfb.log 2>&1 &
OPENS=""; for p in java.lang java.lang.reflect java.lang.invoke java.io java.net java.nio java.util java.util.concurrent sun.nio.ch sun.net.www.protocol.jar; do OPENS="$OPENS --add-opens java.base/$p=ALL-UNNAMED"; done
cd $S && /opt/jre17/bin/java -Xms1G -Xmx2G $OPENS -jar paper.jar nogui > console.log 2>&1 &
for v in "${VERSIONS[@]}"; do /opt/pmc/bin/portablemc --main-dir /cache/mc start $v --dry >> /out/pmc-install.log 2>&1; done
for i in $(seq 1 180); do grep -q 'Done (' $S/console.log && break; sleep 1; done
stamp "server: $(grep -o 'Done ([0-9.,]*s)' $S/console.log) $(grep -o 'This server is running.*' $S/console.log | head -1)"
for i in 1 2 3; do
  v=${VERSIONS[$((i - 1))]}; mkdir -p /rig/mc-fuzz/$i/logs && cp /rig/options.txt /rig/mc-fuzz/$i/options.txt; PORT=25600
  if [ "$v" = 1.14.4 ]; then PORT=25613; python3 -I /rig/fuzz/hold_join.py $PORT 25600 /rig/mc-fuzz/$i/logs/latest.log 240 > /out/hold$i.log 2>&1 & sleep 1; fi
  JAVA_TOOL_OPTIONS="-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:$((5005 + i))" \
    /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir /rig/mc-fuzz/$i $v -u AidanFuzz$i --join-server localhost \
    --join-server-port $PORT --jvm /opt/jre8/bin/java --resolution 320x240 > /out/client$i.log 2>&1 &
  export "NAMES_$i=names-$v.properties"; sleep 2
done
for i in $(seq 1 300); do [ "$(grep -c 'logged in with entity' $S/console.log)" -ge $N ] && break; sleep 1; done
stamp "clients in: $(grep -c 'logged in with entity' $S/console.log)"; sleep 8
export FUZZ_FLOOR_Y=99 NO_OFFHAND=1; cd /rig && python3 fuzz/sink18.py $RUNS > /out/sink18.txt 2>&1; tail -3 /out/sink18.txt
stamp "done"; cp $S/console.log /out/console.log; cp /tmp/fb/Xvfb_screen0 /out/screen.xwd 2>/dev/null
for i in 1 2 3; do cp /rig/mc-fuzz/$i/logs/latest.log /out/client$i-latest.log 2>/dev/null; done
exit 0
