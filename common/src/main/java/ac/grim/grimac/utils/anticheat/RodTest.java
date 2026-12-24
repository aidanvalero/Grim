package ac.grim.grimac.utils.anticheat;

import ac.grim.grimac.player.GrimPlayer;
import com.github.retrooper.packetevents.protocol.entity.data.EntityData;
import com.github.retrooper.packetevents.protocol.entity.data.EntityDataTypes;
import com.github.retrooper.packetevents.protocol.entity.type.EntityTypes;
import com.github.retrooper.packetevents.protocol.player.GameMode;
import com.github.retrooper.packetevents.protocol.player.UserProfile;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerDestroyEntities;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerEntityMetadata;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerEntityStatus;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerPlayerInfoUpdate;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerSpawnEntity;

import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class RodTest {
    // stage, ticks in it, how many pulls so far
    private static final Map<UUID, int[]> STATE = new ConcurrentHashMap<>();

    public static void tick(GrimPlayer player) {
        if (player.inVehicle()) return;
        int[] s = STATE.computeIfAbsent(player.uuid, u -> new int[3]);
        var u = player.uncertaintyHandler;
        boolean held = player.isSneaking && u.stuckOnEdge.hasOccurredSince(0);
        int owner = 1900000 + player.entityID * 2, hook = owner + 1;
        s[1]++;
        if (s[0] == 0 && held) {
            int dx = (u.lastStuckWest.hasOccurredSince(0) ? 1 : 0) - (u.lastStuckEast.hasOccurredSince(0) ? 1 : 0);
            int dz = (u.lastStuckNorth.hasOccurredSince(0) ? 1 : 0) - (u.lastStuckSouth.hasOccurredSince(0) ? 1 : 0);
            if (dx == 0 && dz == 0) return;
            double d = 3 + s[2] % 4;
            UUID id = UUID.nameUUIDFromBytes(("rodder" + player.entityID).getBytes());
            player.user.sendPacket(new WrapperPlayServerPlayerInfoUpdate(WrapperPlayServerPlayerInfoUpdate.Action.ADD_PLAYER,
                    new WrapperPlayServerPlayerInfoUpdate.PlayerInfo(new UserProfile(id, "Rodder" + player.entityID % 1000), false, 0, GameMode.SURVIVAL, null, null)));
            player.user.sendPacket(new WrapperPlayServerSpawnEntity(owner, Optional.of(id), EntityTypes.PLAYER,
                    new Vector3d(player.x + dx * d, player.y, player.z + dz * d), 0, 0, 0, 0, Optional.empty()));
            player.user.sendPacket(new WrapperPlayServerSpawnEntity(hook, Optional.of(UUID.randomUUID()), EntityTypes.FISHING_BOBBER,
                    new Vector3d(player.x, player.y + 1.2, player.z), 0, 0, 0, owner, Optional.empty()));
            player.user.sendPacket(new WrapperPlayServerEntityMetadata(hook, List.<EntityData<?>>of(new EntityData<>(8, EntityDataTypes.INT, player.entityID + 1))));
            s[0] = 1;
            s[1] = 0;
        } else if (s[0] == 1 && s[1] >= 6 && held) {
            player.user.sendPacket(new WrapperPlayServerEntityStatus(hook, 31));
            LogUtil.info("ROD " + player.user.getName() + " pull " + s[2] + " from " + (3 + s[2] % 4) + " blocks");
            s[0] = 2;
            s[1] = 0;
        } else if (s[0] == 2 && s[1] >= 12 || s[0] == 1 && s[1] > 60) {
            player.user.sendPacket(new WrapperPlayServerDestroyEntities(owner, hook));
            s[0] = 0;
            s[1] = 0;
            s[2]++;
        }
    }
}
