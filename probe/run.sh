#!/usr/bin/env bash
# run.sh <setup>: paper, grim, dsrv, grim-dsrv, grim-lp, grim-dsrv-via, grim-dsrv-70
set -u
SETUP=$1
mkdir -p srv/plugins out
cd srv
URL=$PAPER71; [[ $SETUP == *-70 ]] && URL=$PAPER70
curl -fsSL -o paper.jar "$URL"
[[ $SETUP == *grim* ]] && curl -fsSL -o plugins/grim.jar "$GRIM_URL"
[[ $SETUP == *dsrv* ]] && curl -fsSL -o plugins/DiscordSRV.jar "$DSRV_URL"
[[ $SETUP == *lp* ]] && curl -fsSL -o plugins/LuckPerms.jar "$LP_URL"
[[ $SETUP == *via* ]] && curl -fsSL -o plugins/ViaVersion.jar "$VIA_URL"
sha256sum paper.jar plugins/*.jar > ../out/jars.txt 2>/dev/null
echo "eula=true" > eula.txt
printf 'online-mode=false\nserver-port=25565\nlevel-type=minecraft\\:flat\nview-distance=4\nsimulation-distance=4\nspawn-protection=0\nwhite-list=false\nenforce-whitelist=false\n' > server.properties
java -Xms1G -Xmx2G -jar paper.jar --nogui < /dev/null > ../out/server.log 2>&1 &
PID=$!
for i in $(seq 1 300); do grep -q 'Done (' ../out/server.log && break; kill -0 $PID 2>/dev/null || break; sleep 1; done
grep -m1 'Done (' ../out/server.log || { echo "server did not start"; tail -40 ../out/server.log; }
sleep 3
timeout 150 python3 ../probe/login_probe.py 127.0.0.1 25565 2 | tee ../out/probe.txt
kill $PID; for i in $(seq 1 30); do kill -0 $PID 2>/dev/null || break; sleep 1; done
cp logs/latest.log ../out/latest.log 2>/dev/null
ls plugins > ../out/plugins.txt
