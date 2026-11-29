package ac.grim.grimac.utils.latency;

import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.checks.type.PostPredictionListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.update.PredictionComplete;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.ReachUtils;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Map;

public class CompensatedFireworks extends GrimProcessor implements PostPredictionListener {

    // As this is sync to one player, this does not have to be concurrent
    private final Map<Integer, Firework> fireworks = new HashMap<>();
    // Where the next tick may start from instead of clientVelocity, while it isn't certain how many fireworks ticked
    private final List<Vector3dm> uncertainStarts = new ArrayList<>();
    private Vector3dm startOfUncertainStarts;

    public CompensatedFireworks(GrimPlayer player) {
        super(player);
    }

    /**
     * Whether the boost is simulated for this client instead of covered by UncertaintyHandler#fireworksBox.
     * <p>
     * A firework's tick sets the velocity of the gliding player it is attached to (FireworkRocketEntity#tick).
     * 1.17+ clients tick their entities in the order they were added, so a firework always ticks after the player it
     * was fired by has moved, once a tick. 1.14 - 1.16.5 clients tick them out of a plain hash map: there a firework
     * can tick on either side of the player and change sides when the map resizes, which is the "can tick both at the
     * beginning or the end of the tick" of https://github.com/GrimAnticheat/Grim/issues/107, so they keep the box.
     * Clients before 1.18.2 keep it too: they don't send movements under 0.03, and a tick we never see is a boost we
     * can't place.
     */
    public boolean isBoostSimulated() {
        return !player.isPointThree();
    }

    @Override
    public void onPredictionComplete(final PredictionComplete predictionComplete) {
        // FWLOG, debug branch only, never for a PR: how far the prediction was off on every tick with a firework around.
        // "uncertain" is how many extra starts that tick was offered
        if (!fireworks.isEmpty()) {
            ac.grim.grimac.utils.anticheat.LogUtil.info("FW " + player.getName() + " off=" + predictionComplete.getOffset()
                    + " n=" + fireworks.size() + " glide=" + player.isGliding + " sim=" + isBoostSimulated()
                    + " uncertain=" + uncertainStarts.size() + " checked=" + predictionComplete.isChecked()
                    + " type=" + player.predictedVelocity.vectorType + " skip=" + player.couldSkipTick
                    + " yaw=" + player.yaw + " pitch=" + player.pitch
                    + " am=" + fmt(player.actualMovement) + " pv=" + fmt(player.predictedVelocity.vector) + " cv=" + fmt(player.clientVelocity));
        }
        uncertainStarts.clear();

        // The player has moved, now the fireworks tick. One counts for certain if the client has answered a
        // transaction sent after its metadata and none sent before its removal
        int answered = player.lastTransactionReceived.get();
        int certain = 0, possible = 0;
        for (Iterator<Firework> iterator = fireworks.values().iterator(); iterator.hasNext(); ) {
            Firework firework = iterator.next();
            // Remove all the fireworks that were removed in the last tick
            if (firework.removed) {
                iterator.remove();
                continue;
            }

            possible++;
            if (answered > firework.attachedAt && !firework.possiblyRemoved) certain++;
        }

        if (possible == 0 || !player.isGliding || !isBoostSimulated()) return;

        // Vanilla: velocity += look * 0.1 + (look * 1.5 - velocity) * 0.5, with the rotation of the tick that just ended
        Vector3dm look = ReachUtils.getLook(player, player.yaw, player.pitch);
        Vector3dm velocity = player.clientVelocity.clone();
        for (int ticked = 1; ticked <= possible; ticked++) {
            velocity = new Vector3dm(
                    velocity.getX() + look.getX() * 0.1 + (look.getX() * 1.5 - velocity.getX()) * 0.5,
                    velocity.getY() + look.getY() * 0.1 + (look.getY() * 1.5 - velocity.getY()) * 0.5,
                    velocity.getZ() + look.getZ() * 0.1 + (look.getZ() * 1.5 - velocity.getZ()) * 0.5);
            if (ticked == certain) {
                player.clientVelocity = velocity.clone();
            } else if (ticked > certain) {
                uncertainStarts.add(velocity.clone());
            }
        }
        startOfUncertainStarts = player.clientVelocity.clone();
        ac.grim.grimac.utils.anticheat.LogUtil.info("FWB " + player.getName() + " certain=" + certain + " possible=" + possible
                + " look=" + fmt(look) + " to=" + fmt(player.clientVelocity));
    }

    private static String fmt(Vector3dm v) {
        return v == null ? "null" : v.getX() + "," + v.getY() + "," + v.getZ();
    }

    /**
     * Velocities the tick may also start from: a firework's metadata or removal was sent, and the client hasn't yet
     * answered the transaction after it, so it may or may not have ticked. Empty outside of those one or two ticks.
     */
    public List<Vector3dm> getUncertainStarts() {
        // A teleport or a vehicle has replaced the velocity these were worked out from
        if (uncertainStarts.isEmpty() || !sameVector(startOfUncertainStarts, player.clientVelocity)) return List.of();
        return uncertainStarts;
    }

    private static boolean sameVector(Vector3dm a, Vector3dm b) {
        return a.getX() == b.getX() && a.getY() == b.getY() && a.getZ() == b.getZ();
    }

    public boolean hasFirework(int entityId) {
        return fireworks.containsKey(entityId);
    }

    public void addNewFirework(int entityID) {
        fireworks.putIfAbsent(entityID, new Firework(player.lastTransactionReceived.get()));
    }

    // The client has answered the transaction before the removal packet, so it may have it
    public void possiblyRemoveFirework(int entityID) {
        Firework firework = fireworks.get(entityID);
        if (firework != null) firework.possiblyRemoved = true;
    }

    public void removeFirework(int entityID) {
        Firework firework = fireworks.get(entityID);
        if (firework != null) firework.removed = true;
    }

    // Nothing removes the entities of the world the player left, and a firework left there would boost forever
    public void clear() {
        fireworks.clear();
        uncertainStarts.clear();
    }

    public int getMaxFireworksAppliedPossible() {
        return fireworks.size();
    }

    private static final class Firework {
        // What the client had answered when its metadata was applied: it has it for certain one transaction later
        private final int attachedAt;
        private boolean possiblyRemoved;
        private boolean removed;

        private Firework(int attachedAt) {
            this.attachedAt = attachedAt;
        }
    }
}
