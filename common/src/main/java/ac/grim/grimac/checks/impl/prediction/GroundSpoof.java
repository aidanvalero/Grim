package ac.grim.grimac.checks.impl.prediction;

import ac.grim.grimac.api.storage.verbose.Verbose;
import ac.grim.grimac.checks.Check;
import ac.grim.grimac.checks.CheckData;
import ac.grim.grimac.checks.type.PostPredictionListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.update.PredictionComplete;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.GameMode;

@CheckData(name = "GroundSpoof", stableKey = "grim.groundspoof.fake", description = "Claimed to be on ground when predicted otherwise", setback = 10, decay = 0.01f)
public class GroundSpoof extends Check implements PostPredictionListener {
    private static final Verbose V = Verbose.of("claimed {bool}");

    public GroundSpoof(GrimPlayer player) {
        super(player);
    }

    @Override
    public void onPredictionComplete(final PredictionComplete predictionComplete) {
        String now = String.format(java.util.Locale.ROOT, "tick %.4f %.4f %.4f from %.4f %.4f %.4f claims %s ours %s offset %.6f checked %s tp %s below %s", player.x, player.y, player.z, player.lastX, player.lastY, player.lastZ, player.clientClaimsLastOnGround, player.onGround,
                predictionComplete.getOffset(), predictionComplete.isChecked(), player.packetStateData.lastPacketWasTeleport, player.compensatedWorld.getBlock(player.x, Math.min(player.y, player.lastY) - .01, player.z).getType().getName());
        player.compensatedWorld.dbg(now);
        if (predictionComplete.isChecked() && predictionComplete.getOffset() > .001 && player.clientClaimsLastOnGround == player.onGround) ac.grim.grimac.utils.anticheat.LogUtil.info("DBG " + String.join(" | ", player.compensatedWorld.dbg));
        // Exemptions
        // Don't check players in spectator
        if (PacketEvents.getAPI().getServerManager().getVersion().isNewerThanOrEquals(ServerVersion.V_1_8) && player.gamemode == GameMode.SPECTATOR)
            return;
        // And don't check this long list of ground exemptions
        if (player.exemptOnGround() || !predictionComplete.isChecked()) return;
        // Don't check if the player was on a ghost block
        if (player.getSetbackTeleportUtil().blockOffsets) return;
        // Viaversion sends wrong ground status... (doesn't matter but is annoying)
        if (player.packetStateData.lastPacketWasTeleport) return;

        boolean claimed = player.clientClaimsLastOnGround;
        if (claimed != player.onGround) ac.grim.grimac.utils.anticheat.LogUtil.info("DBG " + String.join(" | ", player.compensatedWorld.dbg));
        if (claimed != player.onGround && flagWithSetback(V.write(verbose()).bool(claimed))
                && shouldModifyPackets()) {
            player.checkManager.getNoFall().flipPlayerGroundStatus = true;
        }
    }
}
