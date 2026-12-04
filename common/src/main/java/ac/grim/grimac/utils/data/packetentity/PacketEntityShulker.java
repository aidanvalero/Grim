package ac.grim.grimac.utils.data.packetentity;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
import com.github.retrooper.packetevents.protocol.entity.type.EntityType;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.vector.positionpath.PositionPath;
import com.github.retrooper.packetevents.protocol.world.BlockFace;
import com.github.retrooper.packetevents.util.Vector3d;
import org.jetbrains.annotations.Nullable;

import java.util.UUID;

public class PacketEntityShulker extends PacketEntity {
    // How far the lid eases towards its target each client tick, Shulker#updatePeekAmount
    private static final float LID_STEP = 0.05F;
    // Ticks after a box appears, changes block or moves its lid where Phase lets a player be found inside it
    private static final int BOX_CHANGED_TICKS = 3;

    private final GrimPlayer player;
    public BlockFace facing = BlockFace.DOWN;
    // Mob flag 1. Without AI a shulker only moves, turns or opens when a plugin makes it, and plugins use them as solid
    // boxes: GSit's crawl holds one over the player's head
    public boolean noAI = false;
    // The destroy packet has passed its first transaction, so the client may not have this box anymore
    public boolean removing = false;

    // The lid, 0 closed to 1 open. The client eases it towards the peek the server sent and never jumps it, so the two
    // bounds only differ while it is moving
    private float lidLow, lidHigh;
    private float lastLidLow, lastLidHigh;
    // The peeks the client can be easing towards. They differ from when the client may have a new peek (the transaction
    // before its packet) until it must have it (the one after)
    private float targetLow, targetHigh;
    // The peek it ends up with once every packet on the way has arrived, a range only when we can't know if the
    // client reset it
    private float newestLow, newestHigh;
    private int metadataInFlight;
    private int ticksSinceBoxChanged;
    // A move to another block the client may not have yet, and the box it leaves
    private boolean blockChangeInFlight;
    private SimpleCollisionBox boxBeforeMove;
    // The client's shulker has ticked, which is when a move to another block starts resetting its peek
    private final int createdAtTransaction;
    private boolean hasTicked;

    public PacketEntityShulker(GrimPlayer player, UUID uuid, EntityType type, double x, double y, double z) {
        super(player, uuid, type, x, y, z);
        this.player = player;
        this.createdAtTransaction = player.lastTransactionReceived.get();
    }

    @Override
    public double clampScale(double scale) {
        return Math.min(scale, 3);
    }

    /**
     * Whether the client has this shulker as a box we know exactly. Since 1.17 a shulker that isn't riding anything
     * sits on the block grid (Shulker#setPos) and isn't interpolated, so it is as exact as a block. Before 1.17 it sat
     * on a block position from its metadata, which isn't handled here.
     * Only the ones without AI for now, a shulker with AI opens, teleports and dies on its own.
     */
    public boolean isBox() {
        return noAI && !isDead && riding == null
                && player.getClientVersion().isNewerThanOrEquals(ClientVersion.V_1_17)
                && PacketEvents.getAPI().getServerManager().getVersion().isNewerThanOrEquals(ServerVersion.V_1_17)
                && getAttributeValue(Attributes.SCALE) == 1;
    }

    /** {@link #isBox()} and the client still has it */
    public boolean hasExactBox() {
        return isBox() && !removing;
    }

    public void setPeek(int rawPeek) {
        newestLow = newestHigh = rawPeek * 0.01F;
        targetLow = Math.min(targetLow, newestLow);
        targetHigh = Math.max(targetHigh, newestHigh);
    }

    /** The transaction before a metadata packet of this shulker, the client may have it from here */
    public void onMetadataSent() {
        metadataInFlight++;
    }

    /** The transaction after it, the client has it */
    public void onMetadataArrived() {
        if (metadataInFlight > 0) metadataInFlight--;
        if (metadataInFlight == 0) {
            targetLow = newestLow;
            targetHigh = newestHigh;
        }
    }

    @Override
    public void onFirstTransaction(boolean relative, boolean hasPos, double relX, double relY, double relZ,
                                   @Nullable Float packetXRot, @Nullable Float packetYRot, GrimPlayer player, @Nullable PositionPath path, boolean positionSync, int transaction) {
        Vector3d before = trackedServerPosition.getPos();
        SimpleCollisionBox boxBefore = getLargestBox();
        super.onFirstTransaction(relative, hasPos, relX, relY, relZ, packetXRot, packetYRot, player, path, positionSync, transaction);
        Vector3d after = trackedServerPosition.getPos();
        if (Math.floor(before.x) == Math.floor(after.x) && Math.floor(before.y + 0.5) == Math.floor(after.y + 0.5) && Math.floor(before.z) == Math.floor(after.z)) {
            return;
        }

        ticksSinceBoxChanged = 0;
        blockChangeInFlight = true;
        boxBeforeMove = boxBefore;
        // Shulker#setPos closes the lid when the block changes, unless the shulker hasn't ticked yet
        if (hasTicked) newestHigh = 0;
        newestLow = 0;
        targetLow = 0;
        metadataInFlight++;
    }

    @Override
    public void onSecondTransaction(int transaction) {
        super.onSecondTransaction(transaction);
        if (blockChangeInFlight) {
            blockChangeInFlight = false;
            boxBeforeMove = null;
            onMetadataArrived();
        }
    }

    @Override
    public void onMovement(boolean tickingReliably) {
        super.onMovement(tickingReliably);
        if (ticksSinceBoxChanged < BOX_CHANGED_TICKS) ticksSinceBoxChanged++;
        // The player has ticked with the shulker there for sure, and so has the shulker
        if (!hasTicked && player.lastTransactionReceived.get() > createdAtTransaction) hasTicked = true;

        lastLidLow = lidLow;
        lastLidHigh = lidHigh;
        lidLow = easeLid(lidLow, targetLow);
        lidHigh = easeLid(lidHigh, targetHigh);
        if (!tickingReliably) { // the client may have ticked more than once
            lidLow = Math.min(lidLow, targetLow);
            lidHigh = Math.max(lidHigh, targetHigh);
        }
        if (lidLow != lastLidLow || lidHigh != lastLidHigh || lidLow != lidHigh) ticksSinceBoxChanged = 0;
    }

    // Shulker#updatePeekAmount
    private static float easeLid(float current, float target) {
        if (current == target) return current;
        return current > target ? Math.max(current - LID_STEP, target) : Math.min(current + LID_STEP, target);
    }

    // The shulker ticks after the player on the client, so the lid a movement saw is this tick's or the one before
    private float lowestLid() {
        return Math.min(lidLow, lastLidLow);
    }

    private float highestLid() {
        return Math.max(lidHigh, lastLidHigh);
    }

    // Shulker#getPhysicalPeek, how far the lid reaches out of the block
    private double lidReach(float lid) {
        return 0.5F - player.trigHandler.sin((0.5F + lid) * (float) Math.PI) * 0.5F;
    }

    private SimpleCollisionBox boxWithLid(double reach) {
        Vector3d pos = trackedServerPosition.getPos();
        double x = Math.floor(pos.x), y = Math.floor(pos.y + 0.5), z = Math.floor(pos.z);
        SimpleCollisionBox box = new SimpleCollisionBox(x, y, z, x + 1, y + 1, z + 1);
        BlockFace open = facing.getOppositeFace();
        if (open.getModX() < 0 || open.getModY() < 0 || open.getModZ() < 0) {
            box.expandMin(open.getModX() * reach, open.getModY() * reach, open.getModZ() * reach);
        } else {
            box.expandMax(open.getModX() * reach, open.getModY() * reach, open.getModZ() * reach);
        }
        return box;
    }

    /** The part of the box that is there wherever the lid is */
    public SimpleCollisionBox getSolidBox() {
        return boxWithLid(lidReach(lowestLid()));
    }

    /** The box with the lid as far out as it can be */
    public SimpleCollisionBox getLargestBox() {
        return boxWithLid(lidReach(highestLid()));
    }

    /** How much of the lid's reach we don't know, 0 unless it is moving */
    public double getLidUncertainty() {
        return lidReach(highestLid()) - lidReach(lowestLid());
    }

    /** The way the lid opens, and the only way it can stop or push a player */
    public BlockFace getOpenDirection() {
        return facing.getOppositeFace();
    }

    /**
     * Whether the shulker's box could be in this one. The client's shulker pushes the player when its box is in
     * theirs (LivingEntity#pushEntities), which is all an entity that can't be walked into has left to do
     */
    public boolean couldBeInside(SimpleCollisionBox box) {
        return getLargestBox().isIntersected(box) || (boxBeforeMove != null && boxBeforeMove.isIntersected(box));
    }

    public boolean hasBoxChangedRecently() {
        return ticksSinceBoxChanged < BOX_CHANGED_TICKS;
    }
}
