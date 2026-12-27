#!/bin/bash
# Old clients through ViaBackwards (11-07): a fresh 26.3 server with the given Grim jar plus ViaVersion and ViaBackwards
# 5.12.2-SNAPSHOT (the PC rig's), one vanilla client per old version under Xvfb + Mesa, each on the Java the PC runs it
# on (fuzz/launch.ps1: 1.14.4 on 8, 1.21.8 on 25), then suite.py on the cases fuzz/cases.py marks for those versions.
# Plots go up at y 99, 1.14.4 only has y 0-255. 1.18.1 (on 17, it crashes on 25) was a third client until 11-07: it
# dropped right after joining in one of its two sessions with no error on either side, and 1.21.8 guards the same fix
#   run_old.sh <grim jar> <label> "<suite args>" ["<extra command run from /rig>"]
#   suite args "-" skips the suite, for a job that only runs the extra command (the rocket flights, fuzz/rocket.py)
set -u
JAR=$1; LABEL=$2; SUITE=$3; EXTRA=${4:-}
# OLD_VERSIONS picks other clients, the actor first. 1.8.9 (11-30) is LWJGL 2 on Java 8 and needs ViaRewind on the server
VERSIONS=(${OLD_VERSIONS:-1.14.4 1.21.8})
N=${#VERSIONS[@]}
declare -A JVM=([1.8.9]=/opt/jre8/bin/java [1.14.4]=/opt/jre8/bin/java [1.18.1]=/opt/jre17/bin/java [1.21.1]=/opt/jdk/bin/java [1.21.4]=/opt/jdk/bin/java [1.21.8]=/opt/jdk/bin/java [1.21.11]=/opt/jdk/bin/java)
T0=$(date +%s)
stamp() { echo "$(( $(date +%s) - T0 ))s $*" | tee -a /out/timing.txt; }
rm -rf /rig && cp -r /stage/rig /rig
# drive.py hard-codes the rig's Windows java path
mkdir -p /rig/jdk25/jdk-25.0.4.1+1/bin && ln -sf /opt/jdk/bin/java /rig/jdk25/jdk-25.0.4.1+1/bin/java.exe
cp /rig/grim-jars/$JAR /rig/via/*.jar /rig/repro263/plugins/
case " ${VERSIONS[*]} " in *" 1.8"*) cp /rig/via-rewind/*.jar /rig/repro263/plugins/; export NO_OFFHAND=1;; esac
# LEGACY_SUPPORT=1 (12-01) adds ViaRewind Legacy Support 1.5.5-SNAPSHOT (its CI build of 5e1cf69e, the first with 26.1+):
# it makes the server's lily pad, ladder and carpet boxes the ones a 1.8 client has. Off unless asked for
if [ "${LEGACY_SUPPORT:-0}" = 1 ]; then cp /rig/via-legacy/*.jar /rig/repro263/plugins/; fi
sed -i 's/^use-native-transport=.*/use-native-transport=false/' /rig/repro263/server.properties
sed -i 's/^useNativeTransport:.*/useNativeTransport:false/' /rig/options.txt
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null
mkdir -p /tmp/fb
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp -fbdir /tmp/fb > /out/xvfb.log 2>&1 &
stamp "start: $(nproc) cpus"
cd /rig/repro263 && ${SERVER_JAVA:-/opt/jdk/bin/java} -Xms1G -Xmx3G -jar paper.jar --nogui > console.log 2>&1 &     # an older Paper (rig-case server=) runs on 21
for v in "${VERSIONS[@]}"; do
  /opt/pmc/bin/portablemc --main-dir /cache/mc start $v --dry >> /out/pmc-install.log 2>&1
  stamp "client $v installed (exit $?), java: $(${JVM[$v]} -version 2>&1 | sed -n 2p)"
done
for i in $(seq 1 180); do grep -q 'Done (' /rig/repro263/console.log && break; sleep 1; done
stamp "server: $(grep -o 'Done ([0-9.]*s)' /rig/repro263/console.log), plugins: $(ls /rig/repro263/plugins/*.jar | xargs -n1 basename | tr '\n' ' ')"
PAIRS=""
start_client() {
  local i=$1 v=${VERSIONS[$(($1 - 1))]} PORT=25600
  mkdir -p /rig/mc-fuzz/$i/logs && cp /rig/options.txt /rig/mc-fuzz/$i/options.txt
  # before 1.20 the client joins while it's still loading, and on software GL the join wins and the first block level
  # event kills it; fuzz/hold_join.py keeps it in the login phase until its log says it's done loading
  # 1.8 only connects once it has loaded, so it needs no hold; it joins straight, with no relay and so no ping
  # 1.21 needs no hold either, it only goes through the relay (with 0 s) when there should be some ping
  # 12-27: with a ping 1.8 goes through the relay too, for 0 s like 1.21
  if [[ ( "$v" != 1.8* && "$v" != 1.21* ) || -n "${HOLD_LAG_FILE:-}" ]]; then
    PORT=$((25610 + i))
    python3 -I /rig/fuzz/hold_join.py $PORT 25600 /rig/mc-fuzz/$i/logs/latest.log $([[ "$v" == 1.21* || "$v" == 1.8* ]] && echo 0 || echo 240) > /out/hold$i.log 2>&1 &
    sleep 1
  fi
  # 12-04, the cause: portablemc unpacks natives into <main-dir>/bin/<hash of the version's libraries>, shared by
  # every client of one version, and a second 1.8.9 launch rewrote the LWJGL libraries the first had loaded (SIGSEGV /
  # SIGBUS in the first client a second after the second started, 3 tries of 3). Each client gets its own --bin-dir now
  # 12-04: two 1.8.9 clients started two seconds apart never both got in (one joined, 3 tries of 3, and the job log
  # doesn't say why), so a 1.8 client after the first starts once the clients before it are in
  if [ "$i" -gt 1 ] && [[ "$v" == 1.8* ]]; then
    for w in $(seq 1 240); do [ "$(grep -c 'joined the game' /rig/repro263/console.log)" -ge $((i - 1)) ] && break; sleep 1; done
    stamp "client $i ($v) starts after $((i - 1)) joined, waited ${w}s"
  fi
  JAVA_TOOL_OPTIONS="-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:$((5005 + i))" \
    /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir /rig/mc-fuzz/$i --bin-dir /rig/mc-fuzz/$i/bin $v -u AidanFuzz$i --join-server localhost \
    --join-server-port $PORT --jvm ${JVM[$v]} --resolution 320x240 > /out/client$i.log 2>&1 &
}
for i in $(seq 1 $N); do
  v=${VERSIONS[$((i - 1))]}
  start_client $i
  export "NAMES_$i=names-$v.properties"
  PAIRS="$PAIRS${PAIRS:+,}$i=$v"
  sleep 2
done
# a hold that died (the client reset its connection while held, 11-29) never lets its client in: no point waiting it out
for i in $(seq 1 420); do
  [ "$(grep -c 'joined the game' /rig/repro263/console.log)" -ge $N ] && break
  grep -q -s -E "Traceback|client left" /out/hold*.log && break
  sleep 1
done
stamp "clients joined: $(grep -c 'joined the game' /rig/repro263/console.log) ($PAIRS); held: $(cat /out/hold*.log 2>/dev/null | grep -o 'released after.*' | tr '\n' ' ')"
# 12-23: 5 of 12 jobs lost their first client soon after joining (a late keepalive answer, or no reason and exactly 30 s after it
# connected, so up to 18 s after the join) and flew
# nothing with it. Look again after 25 s and start a client that left once more, up to three times
online() { grep -E "AidanFuzz$1 (joined the game|lost connection)" /rig/repro263/console.log | tail -1 | grep -q 'joined the game'; }
for try in 1 2 3; do
  sleep 25; AGAIN=""
  for i in $(seq 1 $N); do online $i || AGAIN="$AGAIN $i"; done
  [ -z "$AGAIN" ] && break
  for i in $AGAIN; do
    stamp "client $i left ($(grep "AidanFuzz$i lost connection" /rig/repro263/console.log | tail -1 | sed 's/.*lost connection: //')), starting it again"
    pkill -f "/rig/mc-fuzz/$i"; pkill -f "hold_join.py $((25610 + i)) "; sleep 3     # its hold goes too, it has the port
    rm -f /rig/mc-fuzz/$i/logs/latest.log; start_client $i
  done
  for s in $(seq 1 180); do ALL=1; for i in $AGAIN; do online $i || ALL=0; done; [ $ALL = 1 ] && break; sleep 1; done
done
stamp "online: $(for i in $(seq 1 $N); do online $i && printf '%s ' $i; done)of $N"
[[ "${VERSIONS[0]}" == 1.8* ]] && unset HOLD_LAG_FILE
export FUZZ_FLOOR_Y=99
cd /rig && python3 -I fuzz/fuzz.py setup $N > /out/setup.log 2>&1
if [ "$SUITE" != "-" ]; then
  stamp "suite: $SUITE"
  python3 -I fuzz/suite.py $LABEL $SUITE --clients $(seq -s, 1 $N) --client-versions $PAIRS 2>&1 | tail -3 | tee -a /out/timing.txt
fi
if [ -n "$EXTRA" ]; then
  stamp "extra: $EXTRA"
  PAIRS=$PAIRS bash -c "$EXTRA" 2>&1 | tail -5 | tee -a /out/timing.txt
fi
stamp "done"
# 12-04: a client that dropped says why on its screen and nowhere else, keep the screen of a run with driver errors
if ! grep -q "driver errors 0" /out/timing.txt; then cp /tmp/fb/Xvfb_screen0 /out/screen.xwd 2>/dev/null; fi
cp /rig/fuzz/out/suite-*.json /rig/fuzz/out/voided.jsonl /rig/fuzz/out/build-failed.txt /out/ 2>/dev/null
cp /rig/repro263/console.log /out/console.log
for i in $(seq 1 $N); do
  cp /rig/mc-fuzz/$i/logs/latest.log /out/client$i-latest.log 2>/dev/null
  cp /rig/mc-fuzz/$i/crash-reports/*.txt /out/ 2>/dev/null || true    # no crash reports is the normal case
done
exit 0
