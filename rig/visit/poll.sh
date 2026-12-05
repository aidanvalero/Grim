#!/bin/bash
# 12-04: one turn of a visit, from the runner: wait for this turn's command file to show up on the rig-visit-ctl branch
# (rig/visit/cmd/<run id>/<turn>.txt), hand it to turn.py in the client's container. No file in 10 minutes ends the visit
k=$1
[ -f out/quit ] && { echo "the visit is over"; exit 0; }
if [ "$k" = 0 ]; then docker exec visit python3 -I /visit/turn.py 0; cat out/turn-0.log; exit 0; fi
URL="https://api.github.com/repos/$GITHUB_REPOSITORY/contents/rig/visit/cmd/$GITHUB_RUN_ID/$k.txt?ref=rig-visit-ctl"
for i in $(seq 1 200); do
  code=$(curl -s -o out/cmd-$k.txt -w '%{http_code}' -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github.raw" "$URL")
  [ "$code" = 200 ] && break
  rm -f out/cmd-$k.txt
  sleep 3
done
if [ ! -f out/cmd-$k.txt ]; then echo "no command for turn $k in 10 minutes"; touch out/quit; exit 0; fi
cat out/cmd-$k.txt
grep -q '^quit' out/cmd-$k.txt && touch out/quit
docker exec visit python3 -I /visit/turn.py $k || true
cat out/turn-$k.log 2>/dev/null | tail -20
