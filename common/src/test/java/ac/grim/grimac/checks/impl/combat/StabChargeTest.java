package ac.grim.grimac.checks.impl.combat;

import org.junit.jupiter.api.Test;

import java.util.ArrayDeque;
import java.util.Random;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * A 26.3 client's own attack charge rules (Player#tick, Minecraft#startAttack, MultiPlayerGameMode#attack and
 * #piercingAttack, #stopDestroyBlock, #ensureHasSentCarriedItem), played at random against StabCharge, with the
 * server's attack speed updates arriving late and our copy applying each one up to a tick before the client does.
 * Every stab this client sends passed its own charge check, so StabCharge must never call one of them early.
 */
class StabChargeTest {
    // what's in each hotbar slot: an item, its attack speed, its minimum attack charge
    private static final String[] ITEM = {"netherite_sword", "iron_spear", "air", "netherite_pickaxe", "iron_spear", "wooden_spear"};
    private static final double[] SPEED = {1.6, 1.0 / 0.95, 4.0, 1.2, 1.0 / 0.95, 1.0 / 0.75};
    private static final float[] MINIMUM = {0.0F, 1.0F, 0.0F, 0.0F, 1.0F, 1.0F};

    private static final class Game {
        final Random random;
        final StabCharge grim = new StabCharge();
        final boolean skipCheck;
        final int lag;
        int ticker, clientSlot, lastHandSlot, sentSlot;
        boolean mining;
        double clientSpeed = SPEED[0], grimSpeed = SPEED[0];
        // {tick, speed} for the client and for our copy, {tick, transaction} for the transaction after each update
        final ArrayDeque<double[]> forClient = new ArrayDeque<>(), forGrim = new ArrayDeque<>(), acks = new ArrayDeque<>();
        int nextTransaction, lastReceived = -1;
        int tick, stabs, early, firstTick;
        final ArrayDeque<String> trace = new ArrayDeque<>();
        final StringBuilder now = new StringBuilder();
        String firstEarly;

        Game(long seed, boolean skipCheck) {
            random = new Random(seed);
            this.skipCheck = skipCheck;
            lag = random.nextInt(16);
        }

        /** MultiPlayerGameMode#ensureHasSentCarriedItem: sends the slot only if it isn't the last one sent. */
        void sendSlot() {
            if (clientSlot == sentSlot) return;
            sentSlot = clientSlot;
            grim.onHandPacket();
            now.append(" slot>").append(sentSlot);
            // The server applies the new item's attributes and sends them with a transaction on each side. We apply them
            // when the first one comes back, which can be a tick before the client gets to the packet itself
            nextTransaction++;
            int after = nextTransaction++;
            int clientAt = tick + lag;
            forClient.add(new double[]{clientAt, SPEED[sentSlot]});
            forGrim.add(new double[]{Math.max(tick, clientAt - random.nextInt(2)), SPEED[sentSlot]});
            acks.add(new double[]{clientAt + random.nextInt(3), after});
            grim.onSpeedSent(SPEED[sentSlot], after, grimSpeed);
        }

        void packets() {
            while (!forClient.isEmpty() && forClient.peek()[0] <= tick) clientSpeed = forClient.poll()[1];
            while (!forGrim.isEmpty() && forGrim.peek()[0] <= tick) grimSpeed = forGrim.poll()[1];
            while (!acks.isEmpty() && acks.peek()[0] <= tick) lastReceived = (int) acks.poll()[1];
        }

        void stab() {
            stabs++;
            // the first tick this client would have let it through
            if ((float) (ticker - 1) / (float) (1.0 / clientSpeed * 20.0) < MINIMUM[clientSlot]) firstTick++;
            double speed = grim.attackSpeed(grimSpeed, lastReceived);
            now.append(" STAB(client ").append(ticker).append(" at ").append(clientSpeed)
                    .append(", grim ").append(grim.ticks()).append(" at ").append(speed).append(')');
            if (StabCharge.tooEarly(MINIMUM[clientSlot], grim.ticks(), speed)) {
                early++;
                if (firstEarly == null) firstEarly = String.join("\n", trace) + "\n" + tick + ":" + now;
            }
            grim.onStab();
            ticker = 0;      // Player#onAttack
        }

        void clientTick() {
            packets();       // what the client handles before its tick
            sendSlot();      // MultiPlayerGameMode#tick
            // handleKeybinds: hotbar keys first, then the attack key
            if (random.nextInt(6) == 0) {
                clientSlot = random.nextInt(ITEM.length);
                now.append(" key").append(clientSlot);
            }
            // spears get clicked a lot, so plenty of stabs land on the first tick they can
            if (random.nextInt(MINIMUM[clientSlot] > 0.0F ? 2 : 3) == 0) {
                float minimum = MINIMUM[clientSlot];
                boolean charged = !(minimum > 0.0F && (float) ticker / (float) (1.0 / clientSpeed * 20.0) < minimum);
                if (minimum > 0.0F) {
                    if (charged || skipCheck) {
                        sendSlot();
                        stab();
                    }
                    mining = false;
                } else {
                    switch (random.nextInt(4)) {
                        case 0 -> {      // hit an entity
                            sendSlot();
                            grim.onAttack();
                            ticker = 0;
                            mining = false;
                            now.append(" hit");
                        }
                        case 1 -> {      // a miss resets, but nothing tells us
                            ticker = 0;
                            mining = false;
                            now.append(" miss");
                        }
                        default -> mining = true;   // swinging at a block doesn't reset
                    }
                }
            } else if (mining && random.nextInt(8) == 0) {
                ticker = 0;      // let go of a half mined block
                mining = false;
                now.append(" letgo");
            }

            // Player#tick: +1, then reset if the main hand is a different item than last tick
            ticker++;
            if (!ITEM[clientSlot].equals(ITEM[lastHandSlot])) ticker = 0;
            lastHandSlot = clientSlot;

            // the tick end packet: we only know the slots the client has sent
            grim.onTickEnd(ITEM[sentSlot]);
            grim.prune(lastReceived);
            trace.add(tick + ":" + now + " | client " + ticker + ", grim " + grim.ticks());
            if (trace.size() > 40) trace.poll();
            now.setLength(0);
            tick++;
        }
    }

    @Test
    void neverCallsAVanillaStabEarly() {
        int stabs = 0, firstTick = 0;
        for (long seed = 0; seed < 4000; seed++) {
            Game game = new Game(seed, false);
            for (int i = 0; i < 400; i++) game.clientTick();
            assertEquals(0, game.early, "seed " + seed + " (attack speed lag " + game.lag + " ticks)\n" + game.firstEarly);
            stabs += game.stabs;
            firstTick += game.firstTick;
        }
        assertTrue(stabs > 10_000 && firstTick > 2_000, stabs + " stabs, " + firstTick + " on the first tick they could");
    }

    @Test
    void stabsThatSkipTheChargeCheckAreCaught() {
        int stabs = 0, early = 0;
        for (long seed = 0; seed < 500; seed++) {
            Game game = new Game(seed, true);
            for (int i = 0; i < 400; i++) game.clientTick();
            stabs += game.stabs;
            early += game.early;
        }
        assertTrue(early > stabs / 4, early + " of " + stabs);
    }

    @Test
    void fullChargeIsEnoughAndOneTickShortIsNot() {
        StabCharge charge = new StabCharge();
        double spear = 1.0 / 0.95;      // 19 ticks
        charge.onStab();
        for (int i = 0; i < 18; i++) charge.onTickEnd("iron_spear");
        assertTrue(StabCharge.tooEarly(1.0F, charge.ticks(), spear));
        charge.onTickEnd("iron_spear");
        assertFalse(StabCharge.tooEarly(1.0F, charge.ticks(), spear));
    }

    @Test
    void anAttackSpeedTheClientMightStillHaveCounts() {
        StabCharge charge = new StabCharge();
        charge.onSpeedSent(4.0, 10, 1.2);  // the 1.2 we had lasts until transaction 10 comes back
        charge.onSpeedSent(1.6, 12, 4.0);  // the 4.0 lasts until transaction 12 comes back
        assertEquals(4.0, charge.attackSpeed(1.2, 9));
        assertEquals(4.0, charge.attackSpeed(1.6, 11));
        assertEquals(1.6, charge.attackSpeed(1.6, 12));
    }

    @Test
    void unknownChargeBeforeTheFirstReset() {
        assertFalse(StabCharge.tooEarly(1.0F, new StabCharge().ticks(), 1.0));
    }
}
