package ac.grim.grimac.utils.debug;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.LogUtil;
import ac.grim.grimac.utils.data.VectorData;
import ac.grim.grimac.utils.math.Vector3dm;

import java.util.Locale;

/**
 * Debug branch only (the Simulation flag on the first glide tick of a 1.14.4 client, rig rocket flights): what Grim
 * believed on every airborne tick, next to what the client did. Console lines, the rig's players (AidanFuzz*) only.
 * GL = one movement tick, GE = something that changes the gliding belief. tr = transactions answered / sent.
 */
public final class GlideLog {
    private GlideLog() {
    }

    public static boolean on(GrimPlayer player) {
        if (player == null) return false;
        String name = player.getName();
        return name != null && name.startsWith("AidanFuzz");
    }

    private static String v(Vector3dm v) {
        return v == null ? "null" : String.format(Locale.ROOT, "%.6f,%.6f,%.6f", v.getX(), v.getY(), v.getZ());
    }

    private static String tr(GrimPlayer player) {
        return " tr=" + player.lastTransactionReceived.get() + "/" + player.lastTransactionSent.get();
    }

    public static void tick(GrimPlayer player, Vector3dm start, boolean glide, boolean was, double offset, boolean checked) {
        VectorData p = player.predictedVelocity;
        StringBuilder types = new StringBuilder();
        int depth = 0;
        for (VectorData d = p; d != null && depth < 12; d = d.lastVector, depth++) {
            if (depth > 0) types.append('<');
            types.append(d.vectorType);
        }
        LogUtil.info("GL " + player.getName() + tr(player)
                + " glide=" + glide + " was=" + was + " now=" + player.isGliding
                + " start=" + v(start) + " pred=" + v(p.vector)
                + " raw=" + (p.preUncertainty == null ? "none" : v(p.preUncertainty.vector))
                + " act=" + v(player.actualMovement)
                + " off=" + String.format(Locale.ROOT, "%.6f", offset)
                + " type=" + types
                + " skip=" + (player.couldSkipTick ? 1 : 0) + "/" + (player.skippedTickInActualMovement ? 1 : 0)
                + " pos=" + String.format(Locale.ROOT, "%.6f,%.6f,%.6f", player.x, player.y, player.z)
                + " rot=" + player.yaw + "," + player.pitch + " lastrot=" + player.lastYaw + "," + player.lastPitch
                + " pose=" + player.pose + " ctrlY=" + (player.pointThreeEstimator.controlsVerticalMovement() ? 1 : 0)
                + " ground=" + (player.onGround ? 1 : 0) + " lastground=" + (player.lastOnGround ? 1 : 0)
                + " from=" + String.format(Locale.ROOT, "%.6f,%.6f,%.6f", player.lastX, player.lastY, player.lastZ)
                + " ver=" + player.getClientVersion() + " checked=" + (checked ? 1 : 0));
    }

    private static final java.util.Map<String, String> LAST = new java.util.concurrent.ConcurrentHashMap<>();

    // the same line at most once per answered / sent ping pair (collide runs once per candidate move)
    public static void once(GrimPlayer player, String what) {
        if (!on(player)) return;
        String key = tr(player) + what;
        if (!key.equals(LAST.put(player.getName(), key))) LogUtil.info("GE " + player.getName() + tr(player) + " " + what);
    }

    public static void event(GrimPlayer player, String what) {
        if (on(player)) LogUtil.info("GE " + player.getName() + tr(player) + " " + what);
    }
}
