package ac.grim.grimac.events.packets;

import ac.grim.grimac.utils.anticheat.LogUtil;
import com.github.retrooper.packetevents.event.PacketListenerAbstract;
import com.github.retrooper.packetevents.event.PacketListenerPriority;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;

// Test only: the order positions and tick ends go on to the server in (behind Via, after every other listener)
public class OrderLog extends PacketListenerAbstract {
    public OrderLog() {
        super(PacketListenerPriority.MONITOR);
    }

    @Override
    public void onPacketReceive(PacketReceiveEvent event) {
        if (event.isCancelled()) return;
        var type = event.getPacketType();
        if (type == PacketType.Play.Client.PLAYER_POSITION || type == PacketType.Play.Client.PLAYER_POSITION_AND_ROTATION) {
            LogUtil.info("ORD " + System.nanoTime() / 1000000L + " pos");
        } else if (type == PacketType.Play.Client.CLIENT_TICK_END) {
            LogUtil.info("ORD " + System.nanoTime() / 1000000L + " tickend via");
        }
    }
}
