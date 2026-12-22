#!/bin/bash
# One Fabric 26.4 server with a Grim Fabric build ($GRIM, a Modrinth version, a jar in /probe2 or none) and the mods in $MODS
# on both sides. Two real Fabric clients join one after the other. Once in: items by command, a death with an immediate
# respawn (the server sends the whole inventory again), more items. "in" = still connected at the end
set -u
MC=26.4; LOADER=0.20.1; INSTALLER=2.0.1
ERR='Tried to get slot|IndexOutOfBounds|PacketProcessException|An error has occurred'
export DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null SDL_VIDEO_FORCE_EGL=1
Xvfb :99 -screen 0 1280x720x24 -nolisten tcp > /out/xvfb.log 2>&1 &
mkdir -p /srv/mods /m && cd /srv && : > /out/result.md && : > /out/errors.txt
modrinth() {
  curl -fsSL -G "https://api.modrinth.com/v2/project/$1/version" --data-urlencode 'loaders=["fabric"]' \
    | python3 -c 'import json, sys; print(next(v for v in json.load(sys.stdin) if v["version_number"] == sys.argv[1])["files"][0]["url"])' "$2"
}
curl -fsSL -o server.jar "https://meta.fabricmc.net/v2/versions/loader/$MC/$LOADER/$INSTALLER/server/jar"
curl -fsSL -o /m/fabric-api.jar "$(modrinth fabric-api 0.170.0+26.4.1)"
case " $MODS " in *" trinkets "*) curl -fsSL -o /m/trinkets.jar "$(modrinth trinkets-updated 4.3.1+26.4)";; esac
case " $MODS " in *" elytra "*) curl -fsSL -o /m/elytra.jar "$(modrinth trinkets-elytra-support 1.0.0+mod)";; esac
case " $MODS " in *" many "*) (cd /probe2/manyslots && python3 -m zipfile -c /m/manyslots.jar fabric.mod.json data);; esac
cp /m/*.jar mods/
if [ -f "/probe2/$GRIM" ]; then cp "/probe2/$GRIM" mods/grim.jar
elif [ "$GRIM" != none ]; then curl -fsSL -o mods/grim.jar "$(modrinth grimac "$GRIM")"; fi
sha256sum server.jar mods/*.jar > /out/jars.txt
echo eula=true > eula.txt
printf 'online-mode=false\nwhite-list=false\nserver-port=25600\nlevel-type=minecraft\\:flat\nspawn-protection=0\nview-distance=4\nsimulation-distance=4\nenable-rcon=true\nrcon.port=25598\nrcon.password=probe\nuse-native-transport=false\n' > server.properties
/opt/jdk/bin/java -Xms1G -Xmx3G -jar server.jar nogui > console.log 2>&1 < /dev/null &
/opt/pmc/bin/portablemc --main-dir /cache/mc start "fabric:$MC:$LOADER" --dry > /out/pmc-install.log 2>&1
for i in $(seq 1 400); do grep -q 'Done (' console.log && break; sleep 1; done
grep -E 'Done \(|Loading [0-9]+ mods|- (grimac|trinkets|fabric-api|mr_)' console.log | tee /out/start.txt
rcon() { python3 - "$@" <<'PY'
import socket, struct, sys, time
s = socket.create_connection(('127.0.0.1', 25598), timeout=10)
def p(i, t, b): b = b.encode() + b'\0\0'; return struct.pack('<iii', len(b) + 8, i, t) + b
s.sendall(p(1, 3, 'probe')); s.recv(4096)
for c in sys.argv[1:]:
    s.sendall(p(2, 2, c)); print('>', c, '|', s.recv(65536)[12:-2].decode('utf-8', 'replace')[:300]); time.sleep(.3)
PY
}
for K in 1 2; do
  P="Slot$K"; E0=$(grep -c -E "$ERR" console.log); L0=$(wc -l < console.log)
  mkdir -p "/mc/$K/mods" && cp /stage/options.txt "/mc/$K/options.txt" && cp /m/*.jar "/mc/$K/mods/"
  /opt/pmc/bin/portablemc --main-dir /cache/mc start --mc-dir "/mc/$K" "fabric:$MC:$LOADER" -u "$P" --join-server localhost \
    --join-server-port 25600 --jvm /opt/jdk/bin/java --resolution 320x240 > "/out/client-$K.log" 2>&1 &
  CPID=$!; START=$(date +%s); RESULT=timeout; DEATH=-
  while [ $(( $(date +%s) - START )) -lt 300 ]; do
    grep -q "$P joined the game" console.log && { RESULT=in; break; }
    grep -q -E "$P.*lost connection" console.log && { RESULT=dropped; break; }
    kill -0 $CPID 2>/dev/null || { RESULT=client-exited; break; }
    sleep 1
  done
  sleep 12
  gone() { tail -n +$((L0 + 1)) console.log | grep -q -E "$P (lost connection|left the game)"; }
  if [ "$RESULT" = in ] && ! gone; then
    rcon "gamerule immediate_respawn true" "gamerule doImmediateRespawn true" "give $P minecraft:elytra" "give $P minecraft:diamond_pickaxe" \
      "item replace entity $P armor.head with minecraft:diamond_helmet" "item replace entity $P weapon.offhand with minecraft:shield" >> /out/rcon.txt 2>&1
    sleep 4; rcon "kill $P" >> /out/rcon.txt 2>&1; sleep 8
    rcon "give $P minecraft:stone 32" "item replace entity $P hotbar.4 with minecraft:diamond_sword" "data get entity $P Inventory" "clear $P" >> /out/rcon.txt 2>&1
    sleep 6; gone && DEATH=kicked || DEATH=in
  fi
  gone && RESULT=kicked
  E=$(( $(grep -c -E "$ERR" console.log) - E0 )); FL=$(grep -c "$P failed" console.log)
  WHY=$(tail -n +$((L0 + 1)) console.log | grep -m1 -E "Tried to get slot|IndexOutOfBounds|lost connection" | sed 's/^.*\]: //' | cut -c1-150)
  echo "| $NAME | $GRIM | $P | $RESULT | $E | $FL | $DEATH | ${WHY:--} |" | tee -a /out/result.md
  pkill -f 'net.fabricmc.loader.impl.launch.knot.KnotClient'; pkill -f portablemc; sleep 6
done
grep -n -E "$ERR|Slot[12] (lost connection|left the game)" console.log | cut -c1-240 | head -30 > /out/errors.txt
cp console.log /out/console.log; cp -r /mc/1/logs /out/client1-logs 2>/dev/null; cp -r /mc/1/crash-reports /out/client1-crash 2>/dev/null; true
