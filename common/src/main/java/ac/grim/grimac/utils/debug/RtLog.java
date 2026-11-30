package ac.grim.grimac.utils.debug;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;

import java.io.BufferedWriter;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/**
 * Debug branch only (reach timing on the rig): one line per event that decides where an attacked entity can be on the
 * attacker's client, written to rt.log in the server's working directory. Only the rig's players (AidanFuzz*) are logged.
 * Times are System.nanoTime(), which every process on one Linux machine shares, so they line up with the client driver's.
 */
public final class RtLog {
    private static PrintWriter out;

    private RtLog() {
    }

    public static boolean on(GrimPlayer player) {
        if (player == null) return false;
        String name = player.getName();
        return name != null && name.startsWith("AidanFuzz");
    }

    public static synchronized void log(String line) {
        try {
            if (out == null) {
                out = new PrintWriter(new BufferedWriter(new OutputStreamWriter(new FileOutputStream("rt.log", true), StandardCharsets.UTF_8)), true);
            }
            out.println(line);
        } catch (IOException ignored) {
        }
    }

    /** A check at its "ticking reliably" gate holding flags it collected this tick: G ns player check count reliable */
    public static void gate(GrimPlayer player, String check, int count) {
        if (count > 0 && on(player))
            log("G " + System.nanoTime() + " " + player.getName() + " " + check + " " + count + " " + player.isTickingReliablyFor(3) + " " + waits(player));
    }

    /** What the test would say with a wait of 0, 1, 2 and 3 ticks (3 is what the checks use): w=1100 is yes, yes, no, no */
    public static String waits(GrimPlayer player) {
        StringBuilder sb = new StringBuilder("w=");
        for (int ticks = 0; ticks <= 3; ticks++) sb.append(player.isTickingReliablyFor(ticks) ? '1' : '0');
        return sb.toString();
    }

    /** Why the "a tick could have been hidden" timer was just reset: R ns player reason */
    public static void reset(GrimPlayer player, String reason) {
        if (on(player)) log("R " + System.nanoTime() + " " + player.getName() + " " + reason);
    }

    public static String box(SimpleCollisionBox b) {
        if (b == null) return "null";
        return String.format(Locale.ROOT, "%.6f,%.6f,%.6f,%.6f,%.6f,%.6f", b.minX, b.minY, b.minZ, b.maxX, b.maxY, b.maxZ);
    }
}
