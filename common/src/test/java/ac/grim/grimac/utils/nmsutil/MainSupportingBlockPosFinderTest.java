package ac.grim.grimac.utils.nmsutil;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.data.MainSupportingBlockData;
import ac.grim.grimac.utils.functions.BlockAndPositionConsumer;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.util.Vector3i;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.mockito.MockedStatic;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class MainSupportingBlockPosFinderTest {
    private static PacketEventsAPI<?> previousApi;

    @BeforeAll
    static void enableMappings() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        ServerManager server = mock(ServerManager.class);
        when(api.getServerManager()).thenReturn(server);
        when(server.getVersion()).thenReturn(ServerVersion.V_26_3);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        PacketEvents.setAPI(api);
    }

    @AfterAll
    static void restoreApi() {
        PacketEvents.setAPI(previousApi);
    }

    private static Vector3i standOn(double x, double z, Vector3i... blocks) {
        GrimPlayer player = mock(GrimPlayer.class);
        player.x = x;
        player.y = 64;
        player.z = z;
        try (MockedStatic<Collisions> collisions = mockStatic(Collisions.class)) {
            collisions.when(() -> Collisions.forEachCollisionBox(any(), any(), any())).thenAnswer(call -> {
                for (Vector3i block : blocks) call.<BlockAndPositionConsumer>getArgument(2).accept(null, block.x, block.y, block.z);
                return null;
            });
            return MainSupportingBlockPosFinder.findMainSupportingBlockPos(player, MainSupportingBlockData.AIR_OFF_GROUND, new Vector3d(),
                    new SimpleCollisionBox(x - 0.3, 64, z - 0.3, x + 0.3, 65.8, z + 0.3), true).blockPos();
        }
    }

    private static void assertStandsOn(Vector3i expected, double x, double z, Vector3i first, Vector3i second) {
        assertEquals(expected, standOn(x, z, first, second));
        assertEquals(expected, standOn(x, z, second, first));
    }

    @Test
    void theHigherZWinsWhenTwoBlocksAreEquallyFarAway() {
        // The corner at 2, 2 is air, they are exactly on the diagonal over it
        Vector3i ice = new Vector3i(2, 63, 1);
        Vector3i stone = new Vector3i(1, 63, 2);

        assertStandsOn(stone, 2.25, 2.25, ice, stone);
        assertStandsOn(ice, 2.25, 2.2, ice, stone);
        assertStandsOn(stone, 2.2, 2.25, ice, stone);
    }

    @Test
    void theHigherXWinsNextToEachOther() {
        assertStandsOn(new Vector3i(0, 63, 0), 0, 0.5, new Vector3i(-1, 63, 0), new Vector3i(0, 63, 0));
    }
}
