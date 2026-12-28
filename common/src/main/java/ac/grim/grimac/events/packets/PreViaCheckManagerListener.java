package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.player.GrimPlayer;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.event.PacketListenerAbstract;
import com.github.retrooper.packetevents.event.PacketListenerPriority;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.ConnectionState;
import com.github.retrooper.packetevents.protocol.attribute.Attribute;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerBlockPlacement;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerDigging;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientUseItem;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAcknowledgeBlockChanges;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerUpdateAttributes;
import org.jetbrains.annotations.NotNull;

import java.util.Set;

public class PreViaCheckManagerListener extends PacketListenerAbstract {

    // Efficiency, Aqua Affinity, Depth Strider and Swift Sneak
    private static final Set<Attribute> ENCHANTMENT_ATTRIBUTES = Set.of(Attributes.MINING_EFFICIENCY, Attributes.SUBMERGED_MINING_SPEED,
            Attributes.WATER_MOVEMENT_EFFICIENCY, Attributes.SNEAKING_SPEED);

    public PreViaCheckManagerListener() {
        super(PacketListenerPriority.LOW);
    }

    static boolean isFromVia(WrapperPlayServerUpdateAttributes.Property property) {
        // Soul Speed is the movement speed, that's the only one the server has too. But its base is 0.1F there
        return ENCHANTMENT_ATTRIBUTES.contains(property.getAttribute()) || property.getAttribute() == Attributes.MOVEMENT_SPEED && property.getValue() == 0.1;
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

        // 1.21+ clients go by attributes for these. Servers before that don't have them, ViaVersion makes them up from the
        // items when it notices a change. That can be late, and it doesn't when they join
        if (packetType == PacketType.Play.Server.UPDATE_ATTRIBUTES && player.getClientVersion().isNewerThanOrEquals(ClientVersion.V_1_21)
                && PacketEvents.getAPI().getServerManager().getVersion().isOlderThan(ServerVersion.V_1_21)) {
            final WrapperPlayServerUpdateAttributes attributes = new WrapperPlayServerUpdateAttributes(event);
            if (attributes.getEntityId() == player.entityID && attributes.getProperties().stream().anyMatch(PreViaCheckManagerListener::isFromVia)) {
                player.sendTransaction();
                // All of them, after a respawn it sends the movement speed too, without sprinting and effects
                player.latencyUtils.addRealTimeTask(player.lastTransactionSent.get(), () -> player.compensatedEntities.updateAttributes(player.entityID, attributes.getProperties()));
            }
        }

        // From the server since 1.19, from ViaVersion before that
        if (packetType == PacketType.Play.Server.ACKNOWLEDGE_BLOCK_CHANGES) {
            player.compensatedWorld.handlePredictionConfirmation(new WrapperPlayServerAcknowledgeBlockChanges(event).getSequence());
        }

        if (packetType == PacketType.Play.Server.BUNDLE) {
            player.packetStateData.sendingBundlePacket = !player.packetStateData.sendingBundlePacket;
        }

        player.checkManager.onPreViaPacketSend(event);
    }
}
