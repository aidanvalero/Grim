package ac.grim.grimac.checks.impl.combat;

import ac.grim.grimac.api.storage.verbose.Verbose;
import ac.grim.grimac.checks.Check;
import ac.grim.grimac.checks.CheckData;
import ac.grim.grimac.checks.type.PacketReceiveListener;
import ac.grim.grimac.checks.type.PacketSendListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.attribute.ValuedAttribute;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
import com.github.retrooper.packetevents.protocol.component.ComponentTypes;
import com.github.retrooper.packetevents.protocol.component.builtin.item.ItemMinimumAttackCharge;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.DiggingAction;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientInteractEntity;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerDigging;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerUpdateAttributes;

/**
 * A spear only stabs once its attack is fully charged: Minecraft#startAttack checks Player#cannotAttackWithItem(stack, 0)
 * and sends nothing if the charge is short. The server lets a stab through up to 5 ticks early, so a client that skips
 * its own check gets every lunge sooner. The charge is counted per client tick from 1.21.11's tick end packets.
 */
@CheckData(name = "FastStab", stableKey = "grim.combat.stab_before_charged", description = "Stabbed before the weapon was charged")   // TEST ONLY: not experimental, so the rig counts it
public class FastStab extends Check implements PacketReceiveListener, PacketSendListener {
    private static final Verbose V = Verbose.of("ticks={sint}, speed={f64:%.3f}, charge={f32:%.3f}/{f32:%.2f}");
    private static final boolean SERVER_HAS_SPEARS = PacketEvents.getAPI().getServerManager().getVersion().isNewerThanOrEquals(ServerVersion.V_1_21_11);
    private static final ItemMinimumAttackCharge NO_MINIMUM = new ItemMinimumAttackCharge(0.0F);

    private final StabCharge charge = new StabCharge();
    // Works out the attack speed in an attribute packet the same way our copy of the player's attributes does
    private final ValuedAttribute sentSpeed = ValuedAttribute.ranged(Attributes.ATTACK_SPEED, 4, 0, 1024);

    public FastStab(GrimPlayer player) {
        super(player);
    }

    private boolean applies() {
        return SERVER_HAS_SPEARS && player.getClientVersion().isNewerThanOrEquals(ClientVersion.V_1_21_11);
    }

    @Override
    public void onPacketSend(PacketSendEvent event) {
        if (event.getPacketType() != PacketType.Play.Server.UPDATE_ATTRIBUTES || !applies()) return;

        WrapperPlayServerUpdateAttributes packet = new WrapperPlayServerUpdateAttributes(event);
        if (packet.getEntityId() != player.entityID) return;
        for (WrapperPlayServerUpdateAttributes.Property property : packet.getProperties()) {
            if (Attributes.ATTACK_SPEED.equals(property.getAttribute())) {
                // A transaction goes out right before this packet, so the second one from now is sent after it
                charge.onSpeedSent(sentSpeed.with(property), player.lastTransactionSent.get() + 2,
                        player.compensatedEntities.self.getAttributeValue(Attributes.ATTACK_SPEED));
            }
        }
    }

    @Override
    public void onPacketReceive(PacketReceiveEvent event) {
        if (!applies()) return;

        PacketTypeCommon type = event.getPacketType();
        if (type == PacketType.Play.Client.CLIENT_TICK_END) {
            charge.onTickEnd(player.inventory.getHeldItem().getType());
            charge.prune(player.lastTransactionReceived.get());
        } else if (type == PacketType.Play.Client.HELD_ITEM_CHANGE) {
            charge.onHandPacket();
        } else if (type == PacketType.Play.Client.ATTACK) {
            charge.onAttack();
        } else if (type == PacketType.Play.Client.INTERACT_ENTITY) {
            if (new WrapperPlayClientInteractEntity(event).getAction() == WrapperPlayClientInteractEntity.InteractAction.ATTACK) {
                charge.onAttack();
            }
        } else if (type == PacketType.Play.Client.PLAYER_DIGGING) {
            DiggingAction action = new WrapperPlayClientPlayerDigging(event).getAction();
            if (action == DiggingAction.SWAP_ITEM_WITH_OFFHAND) {
                charge.onHandPacket();
            } else if (action == DiggingAction.STAB) {
                onStab(event);
            }
        }
    }

    private void onStab(PacketReceiveEvent event) {
        float minimum = player.inventory.getHeldItem().getComponentOr(ComponentTypes.MINIMUM_ATTACK_CHARGE, NO_MINIMUM).getValue();
        int ticks = charge.ticks();
        double current = player.compensatedEntities.self.getAttributeValue(Attributes.ATTACK_SPEED);
        double speed = charge.attackSpeed(current, player.lastTransactionReceived.get());
        // TEST ONLY: every stab with the charge we counted for it
        ac.grim.grimac.utils.anticheat.LogUtil.info("STABCHARGE " + player.getName() + " ticks=" + ticks + " speed=" + speed + " current=" + current
                + " min=" + minimum + " charge=" + StabCharge.charge(ticks, speed) + " early=" + StabCharge.tooEarly(minimum, ticks, speed)
                + " held=" + player.inventory.getHeldItem().getType().getName());
        if (StabCharge.tooEarly(minimum, ticks, speed)
                && flag(V.write(verbose()).sint(ticks).f64(speed).f32(StabCharge.charge(ticks, speed)).f32(minimum))
                && shouldModifyPackets()) {
            event.setCancelled(true);
            player.onPacketCancel();
        }
        charge.onStab();
    }
}
