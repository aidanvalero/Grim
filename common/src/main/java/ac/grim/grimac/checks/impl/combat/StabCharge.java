package ac.grim.grimac.checks.impl.combat;

import java.util.ArrayDeque;
import java.util.Objects;

/**
 * The client's own attack charge (Player#attackStrengthTicker) as far as its packets show it, rounded up wherever they
 * can't tell. On 1.21.11+ the client adds 1 at the end of every tick, sets it to 0 when it attacks or stabs, and sets
 * it to 0 at the end of a tick in which its main hand changed to a different item. It doesn't reset when it swings at
 * a block, so mining doesn't touch it. A miss and letting go of a half mined block do reset it, but a packet can't
 * tell those apart from a swing that doesn't, so those are left out and the count can only be higher than the client's.
 */
final class StabCharge {
    // Before the first reset we can see, the client could have any charge
    static final int UNKNOWN = 1 << 20;

    private int ticks = UNKNOWN;
    private boolean handPacket;
    private Object hand;
    // Attack speeds the server sent, each with the transaction that proves the client has moved past it. We apply a
    // new attack speed at the transaction before its packet, so the client can still be on an older one, and one we
    // replaced before the next tick end would be missed by anything that only looks at tick ends
    private final ArrayDeque<double[]> sentSpeeds = new ArrayDeque<>();

    /** A slot change or a hand swap from the client since the last tick end. */
    void onHandPacket() {
        handPacket = true;
    }

    /** MultiPlayerGameMode#attack resets the charge right after it sends the attack. */
    void onAttack() {
        ticks = 0;
    }

    /** MultiPlayerGameMode#piercingAttack resets it right after it sends the stab (Player#onAttack). */
    void onStab() {
        ticks = 0;
    }

    /**
     * Player#tick adds 1, then resets if the main hand isn't the same item it was the tick before. A slot change from a
     * hotbar key without an attack only goes out at the start of the next tick, so the client may have reset a tick
     * before we see it. 1 is what it has after that, and more than what it has if it reset this tick.
     */
    void onTickEnd(Object handType) {
        ticks = Math.min(ticks + 1, UNKNOWN);
        if (!Objects.equals(handType, hand)) {
            // A change the client didn't send (the server set the slot, an inventory click) can land a tick off, so only
            // the ones it sent itself reset the count
            if (handPacket) ticks = 1;
            hand = handType;
        }
        handPacket = false;
    }

    /**
     * The server sent the client a new attack speed. Once a transaction sent after it comes back, the client has it,
     * so the one before stops being possible then. With nothing in flight, the one before is the one we have now.
     */
    void onSpeedSent(double speed, int transactionAfter, double current) {
        double[] last = sentSpeeds.peekLast();
        if (last != null) last[1] = transactionAfter;
        else sentSpeeds.add(new double[]{current, transactionAfter});
        sentSpeeds.add(new double[]{speed, Integer.MAX_VALUE});
    }

    /** Forgets the attack speeds the client is past. */
    void prune(int lastTransactionReceived) {
        while (!sentSpeeds.isEmpty() && sentSpeeds.peekFirst()[1] <= lastTransactionReceived) sentSpeeds.pollFirst();
    }

    /** The highest attack speed the client could be using right now. */
    double attackSpeed(double current, int lastTransactionReceived) {
        prune(lastTransactionReceived);
        double speed = current;
        for (double[] sent : sentSpeeds) speed = Math.max(speed, sent[0]);
        return speed;
    }

    int ticks() {
        return ticks;
    }

    /** Player#cannotAttackWithItem(stack, 0), which the client checks before it stabs, in the same float math. */
    static float charge(int ticks, double attackSpeed) {
        float delay = (float) (1.0 / attackSpeed * 20.0);
        return (float) ticks / delay;
    }

    static boolean tooEarly(float minimumCharge, int ticks, double attackSpeed) {
        return minimumCharge > 0.0F && charge(ticks, attackSpeed) < minimumCharge;
    }
}
