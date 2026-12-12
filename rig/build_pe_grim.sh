#!/bin/bash
# rig-join (12-12): Grim built twice from the same commit, once on the packetevents it pins (stock) and once on a
# packetevents branch published to maven local under that same version (fixed), so the two jars differ by the branch only.
# Only api, netty-common and spigot get published; the fabric modules still come from maven.grim.ac at the pinned hash
#   build_pe_grim.sh <grim dir> <packetevents dir> <out dir>
set -eu
GRIM=$1; PE=$2; OUT=$3
export JAVA_HOME=/opt/jdk GRADLE_USER_HOME=${GRADLE_USER_HOME:-/root/.gradle}
git config --global --add safe.directory '*'
GRADLE=(./gradlew :bukkit:shadowJar --console=plain --no-daemon
        -Porg.gradle.java.installations.paths=/opt/jdk21 -Porg.gradle.java.installations.auto-download=false)
jar() { ls -t bukkit/build/libs/grimac-bukkit-*.jar | grep -v -E 'sources|javadoc' | head -1; }
CLASS='ac/grim/grimac/shaded/packetevents-impl/injector/connection/PacketHandlerRelocation.class'
marks() { python3 -c 'import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]).count(b"via-compression-options"))' "$1" "$CLASS"; }
mkdir -p "$OUT"

cd "$GRIM"
PEV=$(sed -n 's/^packetevents = "\(.*\)"$/\1/p' libs.versions.toml)
HASH=$(printf %s "$PEV" | sed -n 's/^[^+]*+\([0-9a-f]*\)-SNAPSHOT$/\1/p')
[ -n "$HASH" ] || { echo "can't read the packetevents hash from '$PEV'"; exit 1; }
echo "grim $(git rev-parse --short HEAD), packetevents $PEV"
"${GRADLE[@]}" > "$OUT/build-stock.log" 2>&1 || { tail -40 "$OUT/build-stock.log"; exit 1; }
cp "$(jar)" "$OUT/stock.jar"

# packetevents stamps git's short hash into its version: answer that one call with the hash Grim pins
mkdir -p /tmp/fakegit
printf '#!/bin/bash\nif [ "$*" = "rev-parse --short HEAD" ]; then echo %s; exit 0; fi\nexec /usr/bin/git "$@"\n' "$HASH" > /tmp/fakegit/git
chmod +x /tmp/fakegit/git
cd "$PE"
echo "packetevents branch: $(git log -1 --format='%h %s')"
PATH=/tmp/fakegit:$PATH ./gradlew :api:publishToMavenLocal :netty-common:publishToMavenLocal :spigot:publishToMavenLocal \
  --console=plain --no-daemon > "$OUT/build-pe.log" 2>&1 || { tail -40 "$OUT/build-pe.log"; exit 1; }
echo "maven local: $(ls "$HOME/.m2/repository/com/github/retrooper/packetevents-spigot/" | tr '\n' ' ')"

cd "$GRIM"
rm -rf bukkit/build/libs
MAVEN_LOCAL_OVERRIDE=true "${GRADLE[@]}" -PmavenLocalOverride=true > "$OUT/build-fixed.log" 2>&1 \
  || { tail -40 "$OUT/build-fixed.log"; exit 1; }
cp "$(jar)" "$OUT/fixed.jar"

S=$(marks "$OUT/stock.jar"); F=$(marks "$OUT/fixed.jar")
echo "via-compression-options in PacketHandlerRelocation: stock $S, fixed $F"
[ "$S" = 0 ] && [ "$F" != 0 ] || { echo "the fixed jar doesn't carry the branch, or stock already does"; exit 1; }
