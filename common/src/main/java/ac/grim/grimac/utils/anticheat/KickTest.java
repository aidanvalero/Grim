package ac.grim.grimac.utils.anticheat;

import ac.grim.grimac.player.GrimPlayer;
import com.github.retrooper.packetevents.protocol.item.type.ItemTypes;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerEntityVelocity;

import java.util.Map;
import java.util.Random;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

public final class KickTest {
    private static final Map<UUID, int[]> STATE = new ConcurrentHashMap<>();
    private static final double[] UP = {0, 0, 0, -0.0784, 0.1, 0.36};

    public static void tick(GrimPlayer player) {
        if (player.inVehicle() || player.inventory.getOffHand().getType() != ItemTypes.FEATHER) return;
        if (!player.isSneaking || !player.uncertaintyHandler.stuckOnEdge.hasOccurredSince(0)) return;
        int[] s = STATE.computeIfAbsent(player.uuid, u -> new int[2]);
        if (++s[0] % 17 != 0) return;
        Random r = new Random(s[1]++ * 7919L + 13);
        double a = r.nextDouble() * Math.PI * 2, h = 0.03 + r.nextDouble() * 0.5, y = UP[r.nextInt(UP.length)];
        player.user.sendPacket(new WrapperPlayServerEntityVelocity(player.entityID, new Vector3d(Math.cos(a) * h, y, Math.sin(a) * h)));
        LogUtil.info(String.format("KICK %s %d vel=%.4f,%.4f,%.4f", player.user.getName(), s[1], Math.cos(a) * h, y, Math.sin(a) * h));
    }
}
