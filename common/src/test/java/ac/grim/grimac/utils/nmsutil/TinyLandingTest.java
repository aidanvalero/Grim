package ac.grim.grimac.utils.nmsutil;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.math.Vector3dm;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.*;

class TinyLandingTest {
    private static PacketEventsAPI<?> previousApi;

    @BeforeAll
    static void setUp() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);
    }

    @AfterAll
    static void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    private static boolean staysAbove(ClientVersion version, double fall, double left) {
        GrimPlayer player = mock(GrimPlayer.class);
        when(player.getClientVersion()).thenReturn(version);
        return Collisions.isTooSmallToMove(player, new Vector3dm(0, -fall, 0), new Vector3dm(0, -left, 0));
    }

    @Test
    void landingStopsAHairAboveTheGround() {
        for (ClientVersion version : new ClientVersion[]{ClientVersion.V_1_8, ClientVersion.V_1_18, ClientVersion.V_1_21_2, ClientVersion.V_26_4}) {
            assertTrue(staysAbove(version, 0.0784, 0.0003), version.name());
            assertFalse(staysAbove(version, 0.0784, 0.0004), version.name());
        }
    }

    @Test
    void newerClientsStillMoveThatLittleWithoutACollision() {
        assertTrue(staysAbove(ClientVersion.V_1_18, 0.0002, 0.0002));
        assertFalse(staysAbove(ClientVersion.V_1_21_2, 0.0002, 0.0002));
    }
}
