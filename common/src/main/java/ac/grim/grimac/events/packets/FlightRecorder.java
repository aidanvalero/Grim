package ac.grim.grimac.events.packets;

import com.github.retrooper.packetevents.event.PacketListenerAbstract;
import com.github.retrooper.packetevents.event.PacketListenerPriority;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.netty.buffer.ByteBufHelper;
import com.github.retrooper.packetevents.protocol.player.User;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.util.Base64;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Test only: writes every packet of a test player to /out, so the flight can be played back without a server.
 * S from the server (or queued by Grim), G written by Grim while it handles another packet, C from the client, T server tick
 */
public class FlightRecorder extends PacketListenerAbstract {
    private static final File DIR = new File("/out");
    private static final Map<String, PrintWriter> OUT = new ConcurrentHashMap<>();

    public FlightRecorder() {
        super(PacketListenerPriority.LOWEST);
    }

    public static void line(User user, String line, boolean flush) {
        final String name = user == null ? null : user.getName();
        if (name == null || !name.startsWith("AidanFuzz") || !DIR.isDirectory()) return;
        final PrintWriter out = OUT.computeIfAbsent(name, n -> {
            try {
                return new PrintWriter(new BufferedWriter(new FileWriter(new File(DIR, "rec-" + n + ".txt"), true), 1 << 16));
            } catch (IOException e) {
                throw new RuntimeException(e);
            }
        });
        synchronized (out) {
            out.println(System.nanoTime() / 1000 + " " + line);
            if (flush) out.flush();
        }
    }

    private static String body(Object buffer) {
        final byte[] bytes = new byte[ByteBufHelper.readableBytes(buffer)];
        ByteBufHelper.getBytes(buffer, ByteBufHelper.readerIndex(buffer), bytes);
        return Base64.getEncoder().encodeToString(bytes);
    }

    private static boolean isNested() {
        return StackWalker.getInstance().walk(frames -> frames.map(StackWalker.StackFrame::getClassName).anyMatch(name ->
                name.startsWith("ac.grim.grimac.") && !name.startsWith("ac.grim.grimac.shaded.") && !name.contains("FlightRecorder")));
    }

    @Override
    public void onPacketSend(PacketSendEvent event) {
        line(event.getUser(), (isNested() ? "G " : "S ") + event.getPacketType() + " " + body(event.getByteBuf()), false);
    }

    @Override
    public void onPacketReceive(PacketReceiveEvent event) {
        line(event.getUser(), "C " + event.getPacketType() + " " + body(event.getByteBuf()), false);
    }
}
