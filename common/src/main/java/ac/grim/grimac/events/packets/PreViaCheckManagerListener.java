package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.player.GrimPlayer;
import com.github.retrooper.packetevents.event.PacketListenerAbstract;
import com.github.retrooper.packetevents.event.PacketListenerPriority;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.protocol.ConnectionState;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerBlockPlacement;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerDigging;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientUseItem;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAcknowledgeBlockChanges;
import org.jetbrains.annotations.NotNull;

public class PreViaCheckManagerListener extends PacketListenerAbstract {

    public PreViaCheckManagerListener() {
        super(PacketListenerPriority.LOW);
    }

    @Override
    public boolean isPreVia() {
        return true;
    }

    @Override
    public void onPacketReceive(final @NotNull PacketReceiveEvent event) {
        // Allow checks to listen to configuration packets
        if (event.getConnectionState() == ConnectionState.CONFIGURATION) {
            final GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
            if (player == null) return;

            if (CheckManagerListener.isNonVanillaPluginMessage(event)) return; // we don't care about this packet

            player.checkManager.onPreViaPacketReceive(event);
        }

        if (event.getConnectionState() != ConnectionState.PLAY) return;
        final GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
        if (player == null) return;

        if (CheckManagerListener.isNonVanillaPluginMessage(event)) return; // we don't care about this packet

        if (player.getClientVersion().isNewerThanOrEquals(ClientVersion.V_1_19)) {
            final PacketTypeCommon packetType = event.getPacketType();
            if (packetType == PacketType.Play.Client.PLAYER_DIGGING) {
                player.packetStateData.lastSequence = new WrapperPlayClientPlayerDigging(event).getSequence();
            } else if (packetType == PacketType.Play.Client.PLAYER_BLOCK_PLACEMENT) {
                player.packetStateData.lastSequence = new WrapperPlayClientPlayerBlockPlacement(event).getSequence();
            } else if (packetType == PacketType.Play.Client.USE_ITEM) {
                player.packetStateData.lastSequence = new WrapperPlayClientUseItem(event).getSequence();
            }
        }

        player.checkManager.onPreViaPacketReceive(event);
    }

    @Override
    public void onPacketSend(final @NotNull PacketSendEvent event) {
        // Allow checks to listen to configuration packets
        if (event.getConnectionState() == ConnectionState.CONFIGURATION) {
            final GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
            if (player == null) return;
            player.checkManager.onPreViaPacketSend(event);
        }

        if (event.getConnectionState() != ConnectionState.PLAY) return;
        final GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
        if (player == null) return;

        final PacketTypeCommon packetType = event.getPacketType();
        if (packetType == PacketType.Play.Server.OPEN_WINDOW || packetType == PacketType.Play.Server.OPEN_HORSE_WINDOW) {
            player.sendTransaction();
            player.latencyUtils.addRealTimeTask(player.lastTransactionSent.get(), () -> player.serverOpenedInventoryThisTick = true);
        }

        // From the server since 1.19, from ViaVersion before that
        if (packetType == PacketType.Play.Server.ACKNOWLEDGE_BLOCK_CHANGES) {
            ac.grim.grimac.utils.anticheat.LogUtil.info("DBG " + System.currentTimeMillis() % 1000000 + " " + "Via confirms " + new WrapperPlayServerAcknowledgeBlockChanges(event).getSequence());
            player.compensatedWorld.handlePredictionConfirmation(new WrapperPlayServerAcknowledgeBlockChanges(event).getSequence());
        }

        if (packetType == PacketType.Play.Server.BUNDLE) {
            player.packetStateData.sendingBundlePacket = !player.packetStateData.sendingBundlePacket;
        }

        player.checkManager.onPreViaPacketSend(event);
    }
}
