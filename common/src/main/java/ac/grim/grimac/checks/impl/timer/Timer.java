package ac.grim.grimac.checks.impl.timer;

import ac.grim.grimac.api.config.ConfigManager;
import ac.grim.grimac.checks.Check;
import ac.grim.grimac.checks.CheckData;
import ac.grim.grimac.checks.type.PrePredictionPacketReceiveListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.LogUtil;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import org.jetbrains.annotations.NotNull;

@CheckData(name = "Timer", stableKey = "grim.timer.timer", configName = "TimerA", description = "The players game is running faster than normal", setback = 10)
public class Timer extends Check implements PrePredictionPacketReceiveListener {
    protected long timerBalanceRealTime = 0;

    // Default value is real time minus max keep-alive time
    protected long knownPlayerClockTime = (long) (System.nanoTime() - 6e10);
    protected long lastMovementPlayerClock = (long) (System.nanoTime() - 6e10);

    // How long should the player be able to fall back behind their ping? (nanos)
    // Default: 120 milliseconds
    protected long clockDrift;

    protected boolean hasGottenMovementAfterTransaction = false;

    // Proof for this timer check
    // https://i.imgur.com/Hk2Wb6c.png
    //
    // The largest gap will always be the transaction ping (server -> client -> server)
    // Proof lies that client -> server ping will always be lower
    //
    // The largest gap is the floor for movements
    // If the smaller gap surpasses the larger gap, the player is cheating
    //
    // This usually flags 1.01 on low ping extremely quickly
    // Higher ping/low fps scales proportionately, and will flag less quickly but will still always flag 1.01
    // Players standing still will reset this amount of time
    //
    // This is better than traditional timer checks because ping fluctuations will never affect this check
    // As we are tying this check to the player's ping, rather than real time.
    //
    // Tested 10/20/30 fps and f3 + t spamming for lag spikes at 0 ping localhost/200 ping clumsy, no falses
    // Also didn't false when going from 0 -> 2000 ms ping, and 2000 ms -> 0 ms ping
    // it's a very nice check, in my opinion.  I guess I will find out if netty lag can false it

    // You might notice that we deviate a bit from this to handle lag
    // We take the FIRST transaction after each movement, to avoid issues with this packet order at low FPS:
    // TRANSACTION TRANSACTION TRANSACTION MOVEMENT MOVEMENT MOVEMENT
    // TRANSACTION TRANSACTION TRANSACTION MOVEMENT MOVEMENT MOVEMENT
    //
    // We then take the last transaction before this to increase stability with these lag spikes and
    // to guarantee that we are at least 50 ms back before adding the time
    public Timer(GrimPlayer player) {
        super(player);
    }

    // JOINLOG, debug branch only, never for a PR: what the timer sees in the first 10 seconds of a connection.
    // Times are microseconds; bal and lmc are relative to now (negative = behind real time).
    private final long joinLogStart = System.nanoTime();

    private void joinLog(String what, PacketReceiveEvent event) {
        long now = System.nanoTime();
        if (now - joinLogStart > 10e9) return;
        if (getClass() != Timer.class && getClass() != TimerLimit.class) return;
        if (getClass() == TimerLimit.class && !what.startsWith("TICK")) return;
        LogUtil.info("JT " + player.getName() + " " + getClass().getSimpleName() + " t=" + (now - joinLogStart) / 1000
                + " " + what + " " + event.getPacketType()
                + " bal=" + (timerBalanceRealTime - now) / 1000 + " lmc=" + (lastMovementPlayerClock - now) / 1000
                + " sent=" + player.lastTransactionSent.get() + " recv=" + player.lastTransactionReceived.get());
    }

    @Override
    public void onPrePredictionPacketReceive(final PacketReceiveEvent event) {
        if (checkForTransaction(event.getPacketType())) {
            boolean used = hasGottenMovementAfterTransaction;
            if (used) {
                knownPlayerClockTime = lastMovementPlayerClock;
                lastMovementPlayerClock = player.getPlayerClockAtLeast();
                hasGottenMovementAfterTransaction = false;
            }
            joinLog(used ? "PONG-used" : "PONG-skip", event);
        }

        if (!shouldCountPacketForTimer(event.getPacketType())) {
            String name = String.valueOf(event.getPacketType());
            if (name.contains("POSITION") || name.contains("FLYING") || name.contains("ROTATION")
                    || name.contains("TICK_END") || name.contains("TELEPORT")) {
                joinLog("NOTICK", event);
            }
            return;
        }

        hasGottenMovementAfterTransaction = true;
        timerBalanceRealTime += 50e6;
        joinLog(timerBalanceRealTime > System.nanoTime() ? "TICK-OVER" : "TICK", event);

        doCheck(event);
    }

    public void doCheck(final PacketReceiveEvent event) {
        if (timerBalanceRealTime > System.nanoTime()) {
            if (flag()) {
                // Cancel the packet
                if (shouldModifyPackets()) {
                    event.setCancelled(true);
                    player.onPacketCancel();
                }

                if (shouldSetback()) {
                    player.getSetbackTeleportUtil().executeNonSimulatingSetback();
                }
            }

            // Reset the violation by 1 movement
            timerBalanceRealTime -= 50e6;
        }

        limitFallBehind();
    }

    protected void limitFallBehind() {
        timerBalanceRealTime = Math.max(timerBalanceRealTime, lastMovementPlayerClock - clockDrift);
    }

    public boolean checkForTransaction(PacketTypeCommon packetType) {
        return packetType == PacketType.Play.Client.PONG ||
                packetType == PacketType.Play.Client.WINDOW_CONFIRMATION;
    }

    public boolean shouldCountPacketForTimer(PacketTypeCommon packetType) {
        // If not flying, or this was a teleport, or this was a duplicate 1.17 mojang stupidity packet
        return isTickPacket(packetType);
    }

    @Override
    public void onReload(@NotNull ConfigManager config) {
        clockDrift = (long) (config.getDoubleElse(getConfigName() + ".drift", 120.0) * 1e6);
    }
}
