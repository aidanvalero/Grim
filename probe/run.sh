#!/usr/bin/env bash
# run.sh <setup>: b13 (grim + viaversion 5.13.1 + viabackwards 5.13.0, like the report), b13-nogrim, b13-nocomp
# (b13 with network compression off), b132 (grim + via 5.13.2). Paper 26.4 build 70. Logs in as 1.21.11 and 26.3
set -u
SETUP=$1
mkdir -p srv/plugins out
cd srv
curl -fsSL -o paper.jar "$PAPER70"
G=$GRIM_URL; [[ $SETUP == pre-* ]] && G=$GRIM_PRE; [[ $SETUP == fix-* ]] && G=$GRIM_FIX
if [[ $SETUP == vbfix-* ]]; then cp ../probe/grim-vbfix.jar plugins/grim.jar; elif [[ $SETUP != *nogrim* ]]; then curl -fsSL -o plugins/grim.jar "$G"; fi
if [[ $SETUP == *b132* ]]; then
  curl -fsSL -o plugins/ViaVersion.jar "$VV132"; curl -fsSL -o plugins/ViaBackwards.jar "$VB132"
else
  curl -fsSL -o plugins/ViaVersion.jar "$VV131"; curl -fsSL -o plugins/ViaBackwards.jar "$VB130"
fi
sha256sum paper.jar plugins/*.jar > ../out/jars.txt 2>/dev/null
echo "eula=true" > eula.txt
COMP=256; [[ $SETUP == *nocomp* ]] && COMP=-1; [[ $SETUP == *comp0* ]] && COMP=0
printf 'online-mode=false\nserver-port=25565\nlevel-type=minecraft\\:flat\nview-distance=4\nsimulation-distance=4\nspawn-protection=0\nwhite-list=false\nenforce-whitelist=false\nnetwork-compression-threshold=%s\n' "$COMP" > server.properties
java -Xms1G -Xmx2G -jar paper.jar --nogui < /dev/null > ../out/server.log 2>&1 &
PID=$!
for i in $(seq 1 300); do grep -q 'Done (' ../out/server.log && break; kill -0 $PID 2>/dev/null || break; sleep 1; done
grep -m1 'Done (' ../out/server.log || { echo "server did not start"; tail -40 ../out/server.log; }
sleep 5
timeout 400 python3 ../probe/login_probe.py 127.0.0.1 25565 2 774 777 2>&1 | tee ../out/probe.txt
sleep 2
kill $PID; for i in $(seq 1 30); do kill -0 $PID 2>/dev/null || break; sleep 1; done
cp logs/latest.log ../out/latest.log 2>/dev/null
ls plugins > ../out/plugins.txt
