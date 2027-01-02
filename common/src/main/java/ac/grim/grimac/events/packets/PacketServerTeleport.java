package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.IntToObjectPair;
import ac.grim.grimac.utils.math.Location;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.event.PacketListenerAbstract;
import com.github.retrooper.packetevents.event.PacketListenerPriority;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.teleport.RelativeFlag;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAttachEntity;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerPlayerPositionAndLook;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerSetPassengers;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerVehicleMove;

public class PacketServerTeleport extends PacketListenerAbstract {

    private static final boolean STUPID_TELEPORT_SYSTEM = PacketEvents.getAPI().getServerManager().getVersion().isNewerThanOrEquals(ServerVersion.V_1_21_2);

    public PacketServerTeleport() {
        super(PacketListenerPriority.LOW);
    }

    // 1.21.2+ clients ignore teleports while they ride, and older servers teleport them before they take them off. So take them off first, like newer servers do
    static void dismountBeforeTeleport(PacketSendEvent event, GrimPlayer player) {
        final Integer vehicle = player.compensatedEntities.serverPlayerVehicle;
        if (vehicle == null || player.getClientVersion().isOlderThan(ClientVersion.V_1_21_2)
                || event.getServerVersion().isNewerThanOrEquals(ServerVersion.V_1_21_2)) return;

        // 1.8 takes them off in time, but seats them before it teleports them onto the seat
        if (event.getServerVersion().isOlderThan(ServerVersion.V_1_9)) {
            player.user.writePacket(new WrapperPlayServerAttachEntity(player.entityID, -1, false));
            event.getTasksAfterSend().add(() -> player.user.writePacket(new WrapperPlayServerAttachEntity(player.entityID, vehicle, false)));
            return;
        }

        final int[] passengers = player.vehicleData.serverPassengers;
        player.user.writePacket(new WrapperPlayServerSetPassengers(vehicle, new int[0]));
        if (player.platformPlayer == null) return;
        // Plugins can teleport somebody who stays seated, then the server doesn't tell them about the seat again
        GrimAPI.INSTANCE.getScheduler().getEntityScheduler().execute(player.platformPlayer, GrimAPI.INSTANCE.getGrimPlugin(), () -> {
            if (player.platformPlayer.getVehicle() == null) return;
            // Behind everything the server already sent, it could have told them about another seat
            player.runSafely(() -> {
                if (player.compensatedEntities.serverPlayerVehicle == null) player.user.sendPacket(new WrapperPlayServerSetPassengers(vehicle, passengers));
            });
        }, null, 1);
    }

    @Override
    public void onPacketSend(PacketSendEvent event) {
        if (event.getPacketType() == PacketType.Play.Server.PLAYER_POSITION_AND_LOOK) {
            GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
            if (player == null) return;

            dismountBeforeTeleport(event, player);

            WrapperPlayServerPlayerPositionAndLook teleport = new WrapperPlayServerPlayerPositionAndLook(event);

            double posX = teleport.getX();
            double posY = teleport.getY();
            double posZ = teleport.getZ();

            // This is the first packet sent to the client which we need to track
            if (player.getSetbackTeleportUtil().getRequiredSetBack() == null) {
                // Player teleport event gets called AFTER player join event
                player.x = player.lastX = teleport.getX();
                player.y = player.lastY = teleport.getY();
                player.z = player.lastZ = teleport.getZ();
                player.yaw = player.lastYaw = player.lastTickYaw = teleport.getYaw();
                player.pitch = player.lastPitch = player.lastTickPitch = teleport.getPitch();

                player.pollData();
            }

            // Convert relative teleports to normal teleports
            // We have to do this because 1.8 players on 1.9+ get teleports changed by ViaVersion
            // Additionally, velocity is kept after relative teleports making predictions difficult
            // The added complexity isn't worth a feature that I have never seen used
            //
            // If you do actually need this make an issue on GitHub with an explanation for why
            if (player.getClientVersion().isOlderThanOrEquals(ClientVersion.V_1_8) || player.inVehicle()) {
                boolean relativeX = teleport.isRelativeFlag(RelativeFlag.X),
                        relativeY = teleport.isRelativeFlag(RelativeFlag.Y),
                        relativeZ = teleport.isRelativeFlag(RelativeFlag.Z);

                if (relativeX) {
                    posX += player.x;
                    teleport.setRelative(RelativeFlag.X, false);
                }

                if (relativeY) {
                    posY += player.y;
                    teleport.setRelative(RelativeFlag.Y, false);
                }

                if (relativeZ) {
                    posZ += player.z;
                    teleport.setRelative(RelativeFlag.Z, false);
                }

                if (relativeX || relativeY || relativeZ) {
                    teleport.setX(posX);
                    teleport.setY(posY);
                    teleport.setZ(posZ);

                    event.markForReEncode(true);
                }
            }

            if (STUPID_TELEPORT_SYSTEM && player.inVehicle()) {
                boolean relativeDeltaX = teleport.isRelativeFlag(RelativeFlag.DELTA_X),
                        relativeDeltaY = teleport.isRelativeFlag(RelativeFlag.DELTA_Y),
                        relativeDeltaZ = teleport.isRelativeFlag(RelativeFlag.DELTA_Z);

                if (relativeDeltaX) {
                    teleport.setRelative(RelativeFlag.DELTA_X, false);
                }

                if (relativeDeltaY) {
                    teleport.setRelative(RelativeFlag.DELTA_Y, false);
                }

                if (relativeDeltaZ) {
                    teleport.setRelative(RelativeFlag.DELTA_Z, false);
                }

                if (relativeDeltaX || relativeDeltaY || relativeDeltaZ) {
                    teleport.setDeltaMovement(Vector3d.zero());
                    event.markForReEncode(true);
                }
            }

            // 1.21.2+ client ignore teleports if player is inside vehicle, ABSOLUTE CINEMA MOJANG
            if (player.getClientVersion().isNewerThanOrEquals(ClientVersion.V_1_21_2) && player.compensatedEntities.serverPlayerVehicle != null) {
                Vector3d pos = player.getSetbackTeleportUtil().lastKnownGoodPosition.getPos();
                posX = pos.getX();
                posY = pos.getY();
                posZ = pos.getZ();
            }

            player.packetStateData.testMoves = 14; // TEST ONLY
            ac.grim.grimac.utils.anticheat.LogUtil.info("SENT " + player.user.getName() + " " + teleport.getX() + " " + teleport.getY() + " " + teleport.getZ() + " flags " + teleport.getRelativeFlags().getFullMask() + " expects " + posX + " " + posY + " " + posZ
                    + " riding " + player.inVehicle() + " seated " + (player.compensatedEntities.serverPlayerVehicle != null)); // TEST ONLY
            player.sendTransaction();
            final int lastTransactionSent = player.lastTransactionSent.get();
            event.getTasksAfterSend().add(player::sendTransaction);

            if (teleport.isDismountVehicle()) {
                // Remove player from vehicle
                event.getTasksAfterSend().add(() -> player.compensatedEntities.self.eject());
            }

            // For some reason, teleports on 1.7 are offset by 1.62?
            if (event.getServerVersion().isOlderThan(ServerVersion.V_1_8))
                posY -= 1.62;

            Location target = new Location(null, posX, posY, posZ, teleport.getYaw(), teleport.getPitch());
            player.getSetbackTeleportUtil().addSentTeleport(target, teleport.getDeltaMovement(), lastTransactionSent, teleport.getRelativeFlags(), true, teleport.getTeleportId());
        } else if (event.getPacketType() == PacketType.Play.Server.VEHICLE_MOVE) {
            GrimPlayer player = GrimAPI.INSTANCE.getPlayerDataManager().getPlayer(event.getUser());
            if (player == null) return;

            player.sendTransaction();
            event.getTasksAfterSend().add(player::sendTransaction);
            player.vehicleData.vehicleTeleports.add(new IntToObjectPair<>(
                    player.lastTransactionSent.get(),
                    new WrapperPlayServerVehicleMove(event).getPosition()
            ));
        }
    }
}
