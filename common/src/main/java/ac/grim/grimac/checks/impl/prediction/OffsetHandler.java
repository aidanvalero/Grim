package ac.grim.grimac.checks.impl.prediction;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.api.config.ConfigManager;
import ac.grim.grimac.api.event.events.CompletePredictionEvent;
import ac.grim.grimac.api.storage.verbose.Verbose;
import ac.grim.grimac.checks.Check;
import ac.grim.grimac.checks.CheckData;
import ac.grim.grimac.checks.type.PostPredictionListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.update.PredictionComplete;
import org.jetbrains.annotations.NotNull;

import java.util.concurrent.atomic.AtomicInteger;

@CheckData(name = "Simulation", stableKey = "grim.prediction.simulation", description = "Moved differently than predicted movement simulation", decay = 0.02f)
public class OffsetHandler extends Check implements PostPredictionListener {
    private static final Verbose V = Verbose.of("{offset}");

    private static final AtomicInteger flags = new AtomicInteger(0);
    // Config
    private double setbackDecayMultiplier;
    private double threshold;
    private double immediateSetbackThreshold;
    private double maxAdvantage;
    private double maxCeiling;
    private double setbackViolationThreshold;
    // Current advantage gained
    private double advantageGained = 0;
    private static final CompletePredictionEvent.Channel COMPLETE_CHANNEL = GrimAPI.INSTANCE.getEventBus().get(CompletePredictionEvent.class);

    public OffsetHandler(GrimPlayer player) {
        super(player);
    }

    public void onPredictionComplete(final PredictionComplete predictionComplete) {
        if (!predictionComplete.isChecked()) return;

        double offset = predictionComplete.getOffset();

        {
            var am = player.actualMovement;
            var pv = player.predictedVelocity.vector;
            ac.grim.grimac.utils.anticheat.LogUtil.info(String.format(
                    "TCK %s pos=%.9f,%.9f,%.9f am=%.9f,%.9f,%.9f pv=%.9f,%.9f,%.9f off=%.6f g=%b cg=%b water=%b swim=%b skip=%b type=%s cand=%s",
                    player.user.getName(), player.x, player.y, player.z, am.getX(), am.getY(), am.getZ(), pv.getX(), pv.getY(), pv.getZ(),
                    offset, player.onGround, player.clientClaimsLastOnGround, player.wasTouchingWater, player.isSwimming, player.couldSkipTick,
                    player.predictedVelocity.vectorType, player.predictedVelocity.lastVector == null ? "none" : player.predictedVelocity.lastVector.vectorType));
            if (player.inVehicle()) {
                var in = player.predictedVelocity.input;
                var k = player.packetStateData.knownInput;
                ac.grim.grimac.utils.anticheat.LogUtil.info(String.format("BOAT %s yaw=%.6f in=%s now=%.3f,%.3f next=%.3f,%.3f keys=%s status=%s old=%s land=%.6f bb=%.6f,%.6f,%.6f tr=%d stuck=%s lerp=%b",
                        player.user.getName(), player.yaw, in == null ? "none" : in.getX() + "/" + in.getZ(),
                        player.vehicleData.vehicleForward, player.vehicleData.vehicleHorizontal, player.vehicleData.nextVehicleForward, player.vehicleData.nextVehicleHorizontal, k,
                        player.vehicleData.status, player.vehicleData.oldStatus, player.vehicleData.landFriction, player.boundingBox.minX, player.boundingBox.minY, player.boundingBox.minZ,
                        player.lastTransactionReceived.get(), player.predictedVelocity.stuckSpeedMultiplier, player.uncertaintyHandler.lastHardCollidingLerpingEntity.hasOccurredSince(3)));
            }
            var h = player.checkManager.get(ac.grim.grimac.predictionengine.SneakingEstimator.class).getSneakingPotentialHiddenVelocity();
            StringBuilder near = new StringBuilder();
            if (offset > 0.001) {
                var from = ac.grim.grimac.utils.nmsutil.GetBoundingBox.getCollisionBoxForPlayer(player, player.lastX, player.lastY, player.lastZ);
                var list = new java.util.ArrayList<ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox>();
                ac.grim.grimac.utils.nmsutil.Collisions.getCollisionBoxes(player, from.expandToCoordinate(am.getX(), am.getY(), am.getZ()).expand(0.01), list, false);
                for (var x : list) near.append(String.format("[%.4f..%.4f %.4f..%.4f %.4f..%.4f]", x.minX, x.maxX, x.minY, x.maxY, x.minZ, x.maxZ));
            }
            ac.grim.grimac.utils.anticheat.LogUtil.info(String.format(
                    "SPD %s next=%.9f,%.9f,%.9f start=%.9f,%.9f,%.9f sprint=%b lastsprint=%b sneak=%b edge=%b hid=%.4f..%.4f,%.4f..%.4f fall=%.4f push=%.6f,%.6f,%.6f near=%s",
                    player.user.getName(), player.clientVelocity.getX(), player.clientVelocity.getY(), player.clientVelocity.getZ(),
                    player.startTickClientVel.getX(), player.startTickClientVel.getY(), player.startTickClientVel.getZ(),
                    player.isSprinting, player.lastSprinting, player.isSneaking, player.uncertaintyHandler.stuckOnEdge.hasOccurredSince(0),
                    h.minX, h.maxX, h.minZ, h.maxZ, player.fallDistance,
                    player.baseTickWaterPushing.getX(), player.baseTickWaterPushing.getY(), player.baseTickWaterPushing.getZ(), near));
        }

        if (COMPLETE_CHANNEL.fire(player, this, offset)) return;

        if ((offset >= threshold || offset >= immediateSetbackThreshold)) {
            advantageGained += offset;
            giveOffsetLenienceNextTick(offset);

            synchronized (flags) {
                int flagId = (flags.get() & 255) + 1; // 1-256 as possible values

                if (flag(V.write(verbose()).f64(offset), () -> humanFormattedOffset(offset) + " /gl " + flagId)) {
                    flags.incrementAndGet();
                    predictionComplete.setIdentifier(flagId);

                    if ((advantageGained >= maxAdvantage || offset >= immediateSetbackThreshold)
                            && !isNoSetbackPermission()
                            && violations >= setbackViolationThreshold) {
                        player.getSetbackTeleportUtil().executeViolationSetback();
                    }
                }
            }

            advantageGained = Math.min(advantageGained, maxCeiling);
        } else {
            advantageGained *= setbackDecayMultiplier;
        }

        removeOffsetLenience();
    }

    public static String humanFormattedOffset(double offset) {
        String humanFormattedOffset;
        if (offset < 0.001) { // 1.129E-3
            humanFormattedOffset = String.format("%.4E", offset);
            // Squeeze out an extra digit here by E-03 to E-3
            humanFormattedOffset = humanFormattedOffset.replace("E-0", "E-");
        } else {
            // 0.00112945678 -> .001129
            humanFormattedOffset = String.format("%6f", offset);
            // I like the leading zero, but removing it lets us add another digit to the end
            humanFormattedOffset = humanFormattedOffset.replace("0.", ".");
        }
        return humanFormattedOffset;
    }

    private void giveOffsetLenienceNextTick(double offset) {
        // Don't let players carry more than 1 offset into the next tick
        // (I was seeing cheats try to carry 1,000,000,000 offset into the next tick!)
        //
        // This value so that setting back with high ping doesn't allow players to gather high client velocity
        double minimizedOffset = Math.min(offset, 1);

        // Normalize offsets
        player.uncertaintyHandler.lastHorizontalOffset = minimizedOffset;
        player.uncertaintyHandler.lastVerticalOffset = minimizedOffset;
    }

    private void removeOffsetLenience() {
        player.uncertaintyHandler.lastHorizontalOffset = 0;
        player.uncertaintyHandler.lastVerticalOffset = 0;
    }

    @Override
    public void onReload(@NotNull ConfigManager config) {
        setbackDecayMultiplier = config.getDoubleElse("Simulation.setback-decay-multiplier", 0.999);
        threshold = config.getDoubleElse("Simulation.threshold", 0.001);
        immediateSetbackThreshold = config.getDoubleElse("Simulation.immediate-setback-threshold", 0.1);
        maxAdvantage = config.getDoubleElse("Simulation.max-advantage", 1);
        maxCeiling = config.getDoubleElse("Simulation.max-ceiling", 4);
        setbackViolationThreshold = config.getDoubleElse("Simulation.setback-violation-threshold", 1);
        if (maxAdvantage == -1) maxAdvantage = Double.MAX_VALUE;
        if (immediateSetbackThreshold == -1) immediateSetbackThreshold = Double.MAX_VALUE;
    }

    public boolean doesOffsetFlag(double offset) {
        return offset >= threshold;
    }
}
