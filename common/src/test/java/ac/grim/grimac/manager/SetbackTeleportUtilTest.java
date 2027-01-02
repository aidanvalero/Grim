package ac.grim.grimac.manager;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.Collisions;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.util.Vector3d;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.MockedStatic;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class SetbackTeleportUtilTest {
    private PacketEventsAPI<?> previousApi;

    @BeforeEach
    void setUp() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    // The client only sends its next step if that ends far enough from the last one it sent. Never further back than it was, never up from the ground
    @ParameterizedTest
    @CsvSource({
            "0.28, 0, false, true, 9.955, 64",
            "0.01, 0, false, true, 9.99, 64",
            "0, -0.4, false, true, 10, 64.045",
            "0, -0.4, true, true, 10, 64",
            "0.28, 0, false, false, 10, 64"})
    void cancelledStepGoesBackAHairFurtherThanItBegan(double movedX, double movedY, boolean onGround, boolean free, double x, double y) {
        GrimPlayer player = mock(GrimPlayer.class);
        when(player.getMovementThreshold()).thenReturn(0.03);
        player.boundingBox = new SimpleCollisionBox(9.7, 64, -0.3, 10.3, 65.8, 0.3);
        player.lastX = 10 - movedX;
        player.lastY = 64 - movedY;
        player.x = 10;
        player.y = 64;
        player.lastOnGround = onGround;
        SetbackTeleportUtil setbacks = new SetbackTeleportUtil(player);
        setbacks.lastKnownGoodPosition = new SetbackTeleportUtil.SetbackPosWithVector(new Vector3d(10, 64, 0), new Vector3dm());

        try (MockedStatic<Collisions> collisions = mockStatic(Collisions.class)) {
            collisions.when(() -> Collisions.isEmpty(any(), any())).thenReturn(free);
            setbacks.executeResyncAfterCancel();
        }
        assertEquals(x, setbacks.lastKnownGoodPosition.getPos().getX(), 1e-9);
        assertEquals(y, setbacks.lastKnownGoodPosition.getPos().getY(), 1e-9);
    }
}
