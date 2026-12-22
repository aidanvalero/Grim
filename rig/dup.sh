#!/bin/bash
# ManInMyVan's PR 2062 again (12-22, the November test is fuzz/dup2062_sweep.py): one 1.18.1 client, vanilla inputs only, on
#   26.3    ViaVersion + ViaBackwards 5.12.2-SNAPSHOT (the rig's server)
#   1.16.5  ViaVersion 5.12.2-SNAPSHOT
#   1.18.1  no Via at all, the client's own version
#   1.8.8   ViaVersion 5.12.2-SNAPSHOT, the server cancel-duplicate-packet is for
#   dup.sh <grim jar> <label> <server> <option none|off|on> <cases all|lag|names> <one way delay in ms, 0 = none> [runs]
set -u
JAR=$1; LABEL=$2; SERVER=$3; OPTION=$4; CASES=$5; LAG=$6; RUNS=${7:-3}
T0=$(date +%s)
stamp() { echo "$(( $(date +%s) - T0 ))s $*" | tee -a /out/timing.txt; }
rm -rf /rig && cp -r /stage/rig /rig
mkdir -p /rig/jdk25/jdk-25.0.4.1+1/bin && ln -sf /opt/jdk/bin/java /rig/jdk25/jdk-25.0.4.1+1/bin/java.exe
export REPRO_SERVER=repro263 FUZZ_FLOOR_Y=-61; SJAVA=/opt/jdk/bin/java
if [ "$SERVER" != 26.3 ]; then
  REPRO_SERVER=repro${SERVER//./}; SJAVA=/opt/jre17/bin/java
  mkdir -p /rig/$REPRO_SERVER/plugins && cp -r /rig/repro263/plugins/GrimAC /rig/$REPRO_SERVER/plugins/
  cp /rig/repro263/server.properties /rig/repro263/eula.txt /rig/$REPRO_SERVER/
  cp /rig/paper-$SERVER.jar /rig/$REPRO_SERVER/paper.jar
  # the names these versions know, same as the PC's 1.16.5 server
  F=flat; [ "$SERVER" = 1.8.8 ] && F=FLAT
  sed -i -e "s/^level-type=.*/level-type=$F/" -e 's/^generator-settings=.*/generator-settings=/' /rig/$REPRO_SERVER/server.properties
fi
[ "$SERVER" = 1.16.5 ] && export FUZZ_FLOOR_Y=3 RIG_OLD_CMDS=1
[ "$SERVER" = 1.8.8 ] && export FUZZ_FLOOR_Y=3 RIG_18_CMDS=1
S=/rig/$REPRO_SERVER; CFG=$S/plugins/GrimAC/config.yml
cp /rig/grim-jars/$JAR $S/plugins/
[ "$SERVER" = 26.3 ] && cp /rig/via/*.jar $S/plugins/
case $SERVER in 1.16.5|1.8.8) cp /rig/via/ViaVersion-*.jar $S/plugins/ ;; esac
sed -i 's/\r$//' $S/server.properties $CFG
if [ "$OPTION" != none ]; then
  sed -i "s/^ignore-duplicate-packet-rotation:.*/&\n\nstrict-duplicate-handling: $([ "$OPTION" = on ] && echo true || echo false)/" $CFG
fi
sed -i 's/^use-native-transport=.*/use-native-transport=false/' $S/server.properties
sed -i 's/^useNativeTransport:.*/useNativeTransport:false/' /rig/options.txt
GUI=--nogui; [ "$SERVER" = 1.8.8 ] && GUI=nogui
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null HOLD_LAG_FILE=/out/lag.txt
echo "0 0" > /out/lag.txt
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp > /out/xvfb.log 2>&1 &
cd $S && $SJAVA -Xms1G -Xmx3G -DPaper.IgnoreJavaVersion=true -jar paper.jar $GUI > console.log 2>&1 &
/opt/pmc/bin/portablemc --main-dir /cache/mc start 1.18.1 --dry >> /out/pmc-install.log 2>&1
stamp "client 1.18.1 installed (exit $?)"
for i in $(seq 1 240); do grep -q -s 'Done (' $S/console.log && break; sleep 1; done
stamp "server $SERVER: $(grep -o 'Done ([0-9.]*s)' $S/console.log), plugins: $(ls $S/plugins/*.jar | xargs -n1 basename | tr '\n' ' '), config: $(grep duplicate $CFG | grep -v '^#' | tr '\n' ' ')"
# (re)starts the client behind fuzz/hold_join.py and waits until it is in
cat > /rig/client.sh <<'EOC'
pkill -f 'net.minecraft.client.main.Main'; pkill -f portablemc; pkill -f hold_join.py; sleep 2
# servers before 1.17 only log the entity id line
IN='AidanFuzz1 ?\[.*logged in with entity id|AidanFuzz1 joined the game'
S=/rig/$REPRO_SERVER; D=/rig/mc-fuzz/1; mkdir -p $D/logs && cp /rig/options.txt $D/options.txt && rm -f $D/logs/latest.log
for try in 1 2 3; do
  N=$(grep -c -E "$IN" $S/console.log)
  python3 -I /rig/fuzz/hold_join.py 25611 25600 $D/logs/latest.log 240 > /out/hold.log 2>&1 &
  sleep 1
  JAVA_TOOL_OPTIONS="-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:5006" \
    /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir $D 1.18.1 -u AidanFuzz1 --join-server localhost \
    --join-server-port 25611 --jvm /opt/jre17/bin/java --resolution 320x240 > /out/client.log 2>&1 &
  for i in $(seq 1 200); do
    [ "$(grep -c -E "$IN" $S/console.log)" -gt "$N" ] && { sleep 5; exit 0; }
    grep -q -s -E "Traceback|client left" /out/hold.log && break
    sleep 1
  done
  pkill -f 'net.minecraft.client.main.Main'; pkill -f portablemc; pkill -f hold_join.py; sleep 2; rm -f $D/logs/latest.log
done
exit 1
EOC
bash /rig/client.sh; stamp "client in (exit $?): $(grep -m1 -o 'logged in with entity id\|joined the game' $S/console.log)"
export NAMES=names-1.18.1.properties NAMES_1=names-1.18.1.properties
cd /rig && python3 -I fuzz/fuzz.py setup 1 > /out/setup.log 2>&1
[ "$LAG" != 0 ] && echo "$LAG $LAG" > /out/lag.txt
stamp "sweep $CASES x $RUNS, delay $(cat /out/lag.txt)"
python3 -I fuzz/dup2062_sweep.py "$LABEL" "$RUNS" "$CASES" > /out/sweep.txt 2>&1
tail -1 /out/sweep.txt | tee -a /out/timing.txt
stamp done
cp /rig/fuzz/out/dup2062-*.json /out/ 2>/dev/null
cp $S/console.log /out/console.log
exit 0
