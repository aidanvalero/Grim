package ac.grim.grimac.manager;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.data.SetBackData;
import ac.grim.grimac.utils.data.TeleportData;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.Collisions;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.teleport.RelativeFlag;
import com.github.retrooper.packetevents.util.Vector3d;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.MockedStatic;

import java.lang.reflect.Field;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class SetbackTeleportUtilTest {
    private final GrimPlayer player = mock(GrimPlayer.class);
    private PacketEventsAPI<?> previousApi;
    private SetbackTeleportUtil setbacks;

    @BeforeEach
    void setUp() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);
        player.boundingBox = new SimpleCollisionBox(9.7, 64, -0.3, 10.3, 65.8, 0.3);
        setbacks = new SetbackTeleportUtil(player);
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
        when(player.getMovementThreshold()).thenReturn(0.03);
        when(player.isPointThree()).thenReturn(true);
        player.lastOnGround = onGround;
        stand(10, 64);
        player.lastX = 10 - movedX;
        player.lastY = 64 - movedY;
        cancelStepTo(10.28, free);
        assertPosition(x, y);
    }

    // There's no last movement right after a teleport. Two in a row go back and forth, and since 1.18.2 it's enough to go away from the step
    @ParameterizedTest
    @CsvSource({"true, 9.955, 10, 9.955", "false, 9.9997, 10, 9.9997"})
    void nextCancelledStepNeverBeginsOnTheSameSpot(boolean pointThree, double first, double second, double third) {
        when(player.getMovementThreshold()).thenReturn(pointThree ? 0.03 : 0.0002);
        when(player.isPointThree()).thenReturn(pointThree);
        stand(10, 64);
        if (pointThree) player.lastX = 9.7;
        for (double x : new double[]{first, second, third}) {
            cancelStepTo(10.28, true);
            assertPosition(x, 64);
            stand(x, 64);
        }
    }

    // Like respawning twice at one spawn point
    @Test
    void stepsBackOnTheSameSpotAgain() {
        when(player.getMovementThreshold()).thenReturn(0.0002);
        for (int i = 0; i < 3; i++) {
            stand(10, 64);
            cancelStepTo(10.28, true);
            assertPosition(9.9997, 64);
        }
    }

    @Test
    void stepsBackAfterStandingStill() {
        when(player.getMovementThreshold()).thenReturn(0.0002);
        stand(10, 64);
        cancelStepTo(10, true);
        assertPosition(10, 64);
        cancelStepTo(10.28, true);
        assertPosition(9.9997, 64);
    }

    // The setback that's on its way still goes to the old spot
    @Test
    void pendingSetbackStaysWhereItIs() throws ReflectiveOperationException {
        when(player.getMovementThreshold()).thenReturn(0.03);
        stand(10, 64);
        player.lastX = 9.7;
        Field required = SetbackTeleportUtil.class.getDeclaredField("requiredSetBack");
        required.setAccessible(true);
        required.set(setbacks, new SetBackData(new TeleportData(new Vector3d(10, 64, 0), 0, 0, null, RelativeFlag.NONE, 0, 0), 0, 0, null, false, false));
        cancelStepTo(10.28, true);
        assertPosition(10, 64);
    }

    private void stand(double x, double y) {
        player.x = player.lastX = x;
        player.y = player.lastY = y;
        setbacks.lastKnownGoodPosition = new SetbackTeleportUtil.SetbackPosWithVector(new Vector3d(x, y, 0), new Vector3dm());
    }

    private void cancelStepTo(double x, boolean free) {
        try (MockedStatic<Collisions> collisions = mockStatic(Collisions.class)) {
            collisions.when(() -> Collisions.isEmpty(any(), any())).thenReturn(free);
            setbacks.executeResyncAfterCancel(new Vector3d(x, player.y, 0));
        }
    }

    private void assertPosition(double x, double y) {
        assertEquals(x, setbacks.lastKnownGoodPosition.getPos().getX(), 1e-9);
        assertEquals(y, setbacks.lastKnownGoodPosition.getPos().getY(), 1e-9);
    }
}
