package ac.grim.grimac.manager;

import ac.grim.grimac.checks.impl.badpackets.BadPacketsN;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.SetBackData;
import ac.grim.grimac.utils.data.TeleportData;
import ac.grim.grimac.utils.math.Vector3dm;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.teleport.RelativeFlag;
import com.github.retrooper.packetevents.util.Vector3d;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class SetbackTeleportUtilTest {
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final AtomicInteger received = new AtomicInteger();
    private final AtomicInteger sent = new AtomicInteger();
    private final BadPacketsN ignored = mock(BadPacketsN.class);
    private final ServerManager server = mock(ServerManager.class);
    private PacketEventsAPI<?> previousApi;
    private SetbackTeleportUtil teleports;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        when(api.getServerManager()).thenReturn(server);
        PacketEvents.setAPI(api);

        CheckManager manager = mock(CheckManager.class);
        when(manager.get(BadPacketsN.class)).thenReturn(ignored);
        set(GrimPlayer.class, player, "checkManager", manager);
        set(GrimPlayer.class, player, "lastTransactionReceived", received);
        set(GrimPlayer.class, player, "lastTransactionSent", sent);
        teleports = new SetbackTeleportUtil(player);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    private static void set(Class<?> type, Object owner, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        field.set(owner, value);
    }

    private void teleport(double x, int transaction) throws ReflectiveOperationException {
        TeleportData data = new TeleportData(new Vector3d(x, 64, 0), 0, 0, null, RelativeFlag.NONE, transaction, transaction);
        teleports.pendingTeleports.add(data);
        set(SetbackTeleportUtil.class, teleports, "requiredSetBack", new SetBackData(data, 0, 0, new Vector3dm(), false, true));
    }

    @ParameterizedTest
    @CsvSource({"V_26_3,V_1_8_8,true", "V_1_20_2,V_1_20_1,true", "V_26_3,V_1_20_2,false", "V_1_20,V_1_12_2,false"})
    void pingsOvertakeTeleportsWhileJoining(ClientVersion client, ServerVersion version, boolean overtake) throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(client);
        when(server.getVersion()).thenReturn(version);
        received.set(9);
        sent.set(12);
        teleport(1, 5);
        teleport(2, 7);
        teleport(3, 20);
        assertEquals(overtake, teleports.checkTeleportQueue(1, 64, 0, 0, 0).isTeleport());
        received.set(11); // some can come in between the two as well
        assertEquals(overtake, teleports.checkTeleportQueue(2, 64, 0, 0, 0).isTeleport());
        verify(ignored, times(overtake ? 0 : 2)).flag();
    }

    // 1.20.2 to 1.21.3 clients don't wait for the loading screen
    @Test
    void theyCanMoveBetweenTwoHeldBackTeleports() throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_21);
        when(server.getVersion()).thenReturn(ServerVersion.V_1_8_8);
        received.set(9);
        sent.set(12);
        teleport(1, 5);
        teleport(2, 7);
        assertTrue(teleports.checkTeleportQueue(1, 64, 0, 0, 0).isTeleport());
        assertFalse(teleports.checkTeleportQueue(1.1, 64, 0, 0, 0).isTeleport());
        verify(ignored, never()).flag();
        received.set(12);
        assertTrue(teleports.checkTeleportQueue(2, 64, 0, 0, 0).isTeleport());
        verify(ignored, never()).flag();
    }

    @Test
    void heldBackTeleportsCantBeIgnoredForever() throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_21);
        when(server.getVersion()).thenReturn(ServerVersion.V_1_8_8);
        received.set(9);
        sent.set(12);
        teleport(1, 5);
        teleport(2, 7);
        teleport(3, 20);
        assertTrue(teleports.checkTeleportQueue(1, 64, 0, 0, 0).isTeleport());
        received.set(13); // sent after they answered the first one, so it got there after the second
        assertFalse(teleports.checkTeleportQueue(2, 64, 0, 0, 0).isTeleport());
        verify(ignored).flag();
    }

    @ParameterizedTest
    @CsvSource({"V_26_3,V_1_8_8", "V_26_3,V_26_3"})
    void teleportsAfterJoiningHaveToBeAnsweredInTime(ClientVersion client, ServerVersion version) throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(client);
        when(server.getVersion()).thenReturn(version);
        received.set(5);
        teleport(1, 5);
        assertEquals(true, teleports.checkTeleportQueue(1, 64, 0, 0, 0).isTeleport());
        teleport(2, 6);
        teleport(3, 20);
        received.set(7);
        assertEquals(false, teleports.checkTeleportQueue(2, 64, 0, 0, 0).isTeleport());
        verify(ignored).flag();
    }
}
