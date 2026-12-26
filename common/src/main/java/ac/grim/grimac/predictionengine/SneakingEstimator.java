package ac.grim.grimac.predictionengine;

import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.checks.type.PostPredictionListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.update.PredictionComplete;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.data.VectorData;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.BlockProperties;
import ac.grim.grimac.utils.nmsutil.Collisions;
import com.github.retrooper.packetevents.util.Vector3d;
import lombok.Getter;

import java.util.ArrayList;
import java.util.List;

/**
 * ┌──────────────► 1.14 players leave sneaking two ticks
 * │                after they jump off the ground
 * │
 * │
 * ├──────────────► 1.8 players leave sneaking the tick after
 * │                when they jump off of the ground
 * │
 * <p>
 * Additionally, sneaking does NOT reset the amount of velocity a player gets from moving
 * This means that they accumulate velocity when sneaking against the edge
 * <p>
 * 1.14 players have sneaking slowdown delayed by 2 (!)(?) ticks fucking up any uncertainty quite badly
 * 1.8 players have sneaking slowdown applied immediately
 * <p>
 * Now 1.14 players having this delay isn't a big deal, although it makes god bridging painfully annoying
 * But without the idle packet, this kills predictions.  Thanks for this stupidity, Mojang.
 * <p>
 * So, this is a value patch like 0.03 because it can be "close enough" that it's better just to not skip ticks
 **/
public class SneakingEstimator extends GrimProcessor implements PostPredictionListener {
    @Getter
    private SimpleCollisionBox sneakingPotentialHiddenVelocity = new SimpleCollisionBox();
    private float speed;
    private List<VectorData> possible = new ArrayList<>();
    // The part of clientVelocity that a simulated edge held back
    @Getter
    private Vector3dm heldBackVelocity = new Vector3dm();
    private Vector3dm heldBackShare = new Vector3dm();

    public SneakingEstimator(GrimPlayer player) {
        super(player);
    }

    public void storePossibleVelocities(List<VectorData> possible, float speed) {
        this.possible = possible;
        this.speed = speed;
    }

    // The client keeps the speed an edge holds back. If something else moved them too, like a fishing rod, we can't tell how much
    public void keepHeldBackVelocity(VectorData start) {
        heldBackShare = new Vector3dm();
        if (start.vectorType != VectorData.VectorType.EdgeBackOff) return;

        Vector3dm speed = start.lastVector.vector;
        if (speed.getX() != 0 && Math.abs(player.clientVelocity.getX() - start.vector.getX()) < 1e-5) {
            player.clientVelocity.setX(player.clientVelocity.getX() + speed.getX() - start.vector.getX());
            heldBackShare.setX(1 - start.vector.getX() / speed.getX());
        }
        if (speed.getZ() != 0 && Math.abs(player.clientVelocity.getZ() - start.vector.getZ()) < 1e-5) {
            player.clientVelocity.setZ(player.clientVelocity.getZ() + speed.getZ() - start.vector.getZ());
            heldBackShare.setZ(1 - start.vector.getZ() / speed.getZ());
        }
    }

    public void forgetHeldBackVelocity() {
        player.clientVelocity.subtract(heldBackVelocity);
        heldBackVelocity = new Vector3dm();
    }

    @Override
    public void onPredictionComplete(final PredictionComplete predictionComplete) {
        heldBackVelocity = new Vector3dm();
        if (!predictionComplete.isChecked()) return;

        heldBackVelocity = player.clientVelocity.clone().multiply(heldBackShare);

        // player.friction already includes air drag
        double trueFriction = player.friction;
        if (player.wasTouchingLava) trueFriction = 0.5;
        if (player.wasTouchingWater) trueFriction = 0.96;
        // Gliding takes its drag before the move, so the speed the edge held back carries over as it is
        if (player.isGliding) trueFriction = 1;
        trueFriction *= getBlockSpeedFactor();

        // START HACKERY

        // Avoid calling the method if the player isn't sneaking
        if (!player.uncertaintyHandler.stuckOnEdge.hasOccurredSince(0)) {
            sneakingPotentialHiddenVelocity = new SimpleCollisionBox();
            return;
        }

        // What the edge already held back comes on top of this tick's speed, only what they moved towards it is gone
        final SimpleCollisionBox held = sneakingPotentialHiddenVelocity.copy();
        final double movedX = player.actualMovement.getX(), movedZ = player.actualMovement.getZ();
        for (VectorData data : possible) {
            // Don't let the player always get jumping bonus, for example
            if (data.isJump() == player.predictedVelocity.isJump() && data.isKnockback() == player.predictedVelocity.isKnockback() && data.isExplosion() == player.predictedVelocity.isExplosion()) {
                // Fuck, we are compounding this which is very dangerous. After light testing seems fine... can we do better?
                if (player.uncertaintyHandler.lastStuckWest.hasOccurredSince(0) || player.uncertaintyHandler.lastStuckNorth.hasOccurredSince(0)) {
                    sneakingPotentialHiddenVelocity.minX = Math.min(sneakingPotentialHiddenVelocity.minX, held.minX + data.vector.getX() - Math.min(0, movedX));
                    sneakingPotentialHiddenVelocity.minZ = Math.min(sneakingPotentialHiddenVelocity.minZ, held.minZ + data.vector.getZ() - Math.min(0, movedZ));
                }

                if (player.uncertaintyHandler.lastStuckEast.hasOccurredSince(0) || player.uncertaintyHandler.lastStuckSouth.hasOccurredSince(0)) {
                    sneakingPotentialHiddenVelocity.maxX = Math.max(sneakingPotentialHiddenVelocity.maxX, held.maxX + data.vector.getX() - Math.max(0, movedX));
                    sneakingPotentialHiddenVelocity.maxZ = Math.max(sneakingPotentialHiddenVelocity.maxZ, held.maxZ + data.vector.getZ() - Math.max(0, movedZ));
                }
            }
        }
        // END HACKERY


        sneakingPotentialHiddenVelocity.minX *= trueFriction;
        sneakingPotentialHiddenVelocity.minZ *= trueFriction;
        sneakingPotentialHiddenVelocity.maxX *= trueFriction;
        sneakingPotentialHiddenVelocity.maxZ *= trueFriction;

        double heldSpeed = Math.max(0.15, getMaxHeldSpeed());
        sneakingPotentialHiddenVelocity.minX = Math.min(-heldSpeed, sneakingPotentialHiddenVelocity.minX);
        sneakingPotentialHiddenVelocity.minZ = Math.min(-heldSpeed, sneakingPotentialHiddenVelocity.minZ);
        sneakingPotentialHiddenVelocity.maxX = Math.max(heldSpeed, sneakingPotentialHiddenVelocity.maxX);
        sneakingPotentialHiddenVelocity.maxZ = Math.max(heldSpeed, sneakingPotentialHiddenVelocity.maxZ);

        // Now we just have to handle reducing this velocity over ticks so we know when it's being abused
        if (!player.uncertaintyHandler.lastStuckEast.hasOccurredSince(0)) {
            sneakingPotentialHiddenVelocity.maxX = 0;
        }
        if (!player.uncertaintyHandler.lastStuckWest.hasOccurredSince(0)) {
            sneakingPotentialHiddenVelocity.minX = 0;
        }
        if (!player.uncertaintyHandler.lastStuckNorth.hasOccurredSince(0)) {
            sneakingPotentialHiddenVelocity.minZ = 0;
        }
        if (!player.uncertaintyHandler.lastStuckSouth.hasOccurredSince(0)) {
            sneakingPotentialHiddenVelocity.maxZ = 0;
        }
    }

    /**
     * An edge can hold them completely still as soon as they sneak, land or get teleported next to it.
     * They don't send a position then, and there could already be a block by the next one
     */
    public void lookForEdge() {
        // The gap between a fence and a wall is only 0.025 wide
        final double[] distances = {-0.05, -0.025, 0.025, 0.05};
        boolean isEast = false, isWest = false, isSouth = false, isNorth = false;
        for (double x : distances) {
            for (double z : distances) {
                final Vector3dm movement = Collisions.maybeBackOffFromEdge(new Vector3dm(x, 0, z), player, true);
                isEast |= x > 0 && movement.getX() != x;
                isWest |= x < 0 && movement.getX() != x;
                isSouth |= z > 0 && movement.getZ() != z;
                isNorth |= z < 0 && movement.getZ() != z;
            }
        }
        if (!isEast && !isWest && !isSouth && !isNorth) return;

        final double heldSpeed = Math.max(0.15, getMaxHeldSpeed());
        if (isEast) sneakingPotentialHiddenVelocity.maxX = Math.max(heldSpeed, sneakingPotentialHiddenVelocity.maxX);
        if (isWest) sneakingPotentialHiddenVelocity.minX = Math.min(-heldSpeed, sneakingPotentialHiddenVelocity.minX);
        if (isSouth) sneakingPotentialHiddenVelocity.maxZ = Math.max(heldSpeed, sneakingPotentialHiddenVelocity.maxZ);
        if (isNorth) sneakingPotentialHiddenVelocity.minZ = Math.min(-heldSpeed, sneakingPotentialHiddenVelocity.minZ);

        // Only for the next position
        player.uncertaintyHandler.stuckOnEdge.reset();
        player.uncertaintyHandler.stuckOnEdge.tick();
    }

    // Pressing into an edge builds up speed until friction takes as much as the keys add.
    // It takes swift sneak, speed or ice to get that above 0.15
    private double getMaxHeldSpeed() {
        if (!player.lastOnGround || player.wasTouchingWater || player.wasTouchingLava || player.isGliding) return 0;

        // Both keys of a diagonal count in full, up to a length of 1
        double input = Math.min(1, 0.98 * Math.sqrt(2) * player.sneakingSpeedMultiplier);
        // Blue ice is at 0.9, attributes could take friction away completely
        double friction = Math.min(0.91, player.friction) * getBlockSpeedFactor();
        return speed * input * friction / (1 - friction);
    }

    // Soul sand and honey slow down the speed an edge holds back too
    private float getBlockSpeedFactor() {
        return BlockProperties.getBlockSpeedFactor(player, player.mainSupportingBlockData, new Vector3d(player.x, player.y, player.z));
    }
}
