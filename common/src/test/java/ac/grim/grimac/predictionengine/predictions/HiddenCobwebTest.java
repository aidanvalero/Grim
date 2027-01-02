package ac.grim.grimac.predictionengine.predictions;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.predictionengine.PointThreeEstimator;
import ac.grim.grimac.predictionengine.UncertaintyHandler;
import ac.grim.grimac.utils.data.IndexedVector3d;
import ac.grim.grimac.utils.data.LastInstance;
import ac.grim.grimac.utils.data.PacketStateData;
import ac.grim.grimac.utils.data.VectorData;
import ac.grim.grimac.utils.data.packetentity.PacketEntitySelf;
import ac.grim.grimac.utils.enums.Pose;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.latency.CompensatedFireworks;
import ac.grim.grimac.utils.latency.CompensatedWorld;
import ac.grim.grimac.utils.math.TrigHandler;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.StuckSpeed;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.world.states.WrappedBlockState;
import com.github.retrooper.packetevents.protocol.world.states.type.StateType;
import com.github.retrooper.packetevents.protocol.world.states.type.StateTypes;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import it.unimi.dsi.fastutil.floats.FloatArrayList;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.OptionalInt;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

// A cobweb that gets put on somebody or broken while they move too little to send it
class HiddenCobwebTest {
    private static PacketEventsAPI<?> previousApi;
    private final WrappedBlockState air = block(StateTypes.AIR), cobweb = block(StateTypes.COBWEB), bush = block(StateTypes.SWEET_BERRY_BUSH);
    private GrimPlayer player;
    private UncertaintyHandler uncertainty;

    @BeforeAll
    static void enableMappings() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        ServerManager server = mock(ServerManager.class);
        when(api.getServerManager()).thenReturn(server);
        when(server.getVersion()).thenReturn(ServerVersion.V_26_3);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        when(api.getLogManager()).thenReturn(mock(LogManager.class));
        PacketEvents.setAPI(api);
    }

    @AfterAll
    static void restoreApi() {
        PacketEvents.setAPI(previousApi);
    }

    @BeforeEach
    void falling() throws ReflectiveOperationException {
        player = mock(GrimPlayer.class);
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_12_2);
        when(player.isPointThree()).thenCallRealMethod();
        when(player.getMovementThreshold()).thenCallRealMethod();
        when(player.isForceStuckSpeed()).thenReturn(true);
        CompensatedEntities entities = mock(CompensatedEntities.class);
        when(entities.getPotionLevelForPlayer(any())).thenReturn(OptionalInt.empty());
        PacketEntitySelf self = mock(PacketEntitySelf.class);
        when(self.getAttributeValue(Attributes.GRAVITY)).thenReturn(0.08);
        when(self.getAttributeValue(Attributes.SCALE)).thenReturn(1.0);
        entities.self = self;
        when(entities.getPossiblePlayerSpeeds()).thenReturn(new FloatArrayList());
        set(GrimPlayer.class, player, "compensatedEntities", entities);
        set(GrimPlayer.class, player, "trigHandler", mock(TrigHandler.class));
        set(GrimPlayer.class, player, "fireworks", mock(CompensatedFireworks.class));
        CompensatedWorld world = mock(CompensatedWorld.class);
        when(world.getBlockType(anyDouble(), anyDouble(), anyDouble())).thenReturn(StateTypes.AIR);
        when(world.getBlock(anyInt(), anyInt(), anyInt())).thenReturn(air);
        set(GrimPlayer.class, player, "compensatedWorld", world);
        set(GrimPlayer.class, player, "packetStateData", mock(PacketStateData.class));
        set(GrimPlayer.class, player, "pointThreeEstimator", mock(PointThreeEstimator.class));
        uncertainty = mock(UncertaintyHandler.class);
        set(GrimPlayer.class, player, "uncertaintyHandler", uncertainty);
        set(UncertaintyHandler.class, uncertainty, "player", player);
        set(UncertaintyHandler.class, uncertainty, "lastFlyingTicks", mock(LastInstance.class));
        when(uncertainty.isCertainlyStuck(any())).thenCallRealMethod();
        when(uncertainty.getVerticalOffset(any())).thenCallRealMethod();
        uncertainty.stuckSpeedMultiplierMask = uncertainty.minimumStuckSpeedMultiplierMask = StuckSpeed.NONE.getIndex();
        player.stuckSpeedMultiplier = StuckSpeed.NONE;
        player.clientVelocity = new Vector3dm(0, -0.2305, 0);
        player.hasGravity = true;
        player.pose = Pose.STANDING;
    }

    private static WrappedBlockState block(StateType type) {
        WrappedBlockState block = mock(WrappedBlockState.class);
        when(block.getType()).thenReturn(type);
        return block;
    }

    private static void set(Class<?> owner, Object target, String name, Object value) throws ReflectiveOperationException {
        Field field = owner.getDeclaredField(name);
        field.setAccessible(true);
        field.set(target, value);
    }

    private List<Double> heightsOfAJump(VectorData.VectorType... types) {
        VectorData jump = null;
        for (VectorData.VectorType type : types) jump = new VectorData(new Vector3dm(0, 0.42, 0), jump, type);
        List<VectorData> results = new ArrayList<>();
        new PredictionEngineNormal().loopVectors(player, Set.of(jump), 0.1F, results, true);
        return results.stream().map(result -> result.vector.getY()).distinct().sorted().toList();
    }

    private List<Double> startsAfterSkippedTicks() throws ReflectiveOperationException {
        List<VectorData> results = new ArrayList<>();
        Method method = PredictionEngine.class.getDeclaredMethod("addZeroPointThreeToPossibilities", float.class, GrimPlayer.class, List.class);
        method.setAccessible(true);
        method.invoke(new PredictionEngineNormal(), 0.1F, player, results);
        assertTrue(results.stream().allMatch(VectorData::isZeroPointZeroThree));
        return results.stream().filter(result -> result.stuckSpeedMultiplier == StuckSpeed.NONE).map(result -> Math.round(result.vector.getY() * 1e4) / 1e4).distinct().sorted().toList();
    }

    private static VectorData movement(VectorData.VectorType type, IndexedVector3d stuckSpeed) {
        VectorData movement = new VectorData(new Vector3dm(0, -0.0784, 0), type);
        movement.stuckSpeedMultiplier = stuckSpeed;
        return movement;
    }

    private void cobwebAround() {
        uncertainty.stuckSpeedMultiplierMask = uncertainty.minimumStuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
    }

    @Test
    void aCobwebPutOnSomebodyStandingStillSlowsTheirJump() {
        cobwebAround();
        assertEquals(List.of(0.42 * 0.05F, 0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree));
    }

    @Test
    void powderSnowAndBerryBushesDoTheSame() {
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_18);
        player.lastOnGround = true;
        uncertainty.stuckSpeedMultiplierMask = uncertainty.minimumStuckSpeedMultiplierMask = StuckSpeed.POWDER_SNOW.getIndex();
        assertEquals(List.of(0.42, 0.42 * 1.5), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree, VectorData.VectorType.Jump));
        uncertainty.stuckSpeedMultiplierMask = uncertainty.minimumStuckSpeedMultiplierMask = StuckSpeed.SWEET_BERRY_BUSH.getIndex();
        player.lastX = 1.5;
        assertEquals(List.of(0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree, VectorData.VectorType.Jump)); // Into it
        when(player.compensatedWorld.getBlock(eq(1), anyInt(), anyInt())).thenReturn(bush);
        assertEquals(List.of(0.42 * 0.75, 0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree, VectorData.VectorType.Jump));
    }

    @Test
    void oldClientsCouldBeTakingTheirFirstStepIntoABerryBush() {
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_18);
        uncertainty.stuckSpeedMultiplierMask = uncertainty.minimumStuckSpeedMultiplierMask = StuckSpeed.SWEET_BERRY_BUSH.getIndex();
        when(player.compensatedWorld.getBlock(anyInt(), anyInt(), anyInt())).thenReturn(bush);
        assertEquals(List.of(0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree));
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_21);
        assertEquals(List.of(0.42 * 0.75, 0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree));
    }

    @Test
    void withoutTheGroundOnlyTheSlowedJumpIsPossible() {
        uncertainty.shouldSimulateStuckSpeed = true; // At the edge, so it could slow them or not
        uncertainty.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
        assertEquals(List.of(0.42 * 0.05F), heightsOfAJump(VectorData.VectorType.Jump));
        player.lastOnGround = true;
        assertEquals(List.of(0.42 * 0.05F, 0.42), heightsOfAJump(VectorData.VectorType.Jump));
    }

    @Test
    void aCobwebTheyWalkIntoOnlySlowsTheNextMovement() {
        cobwebAround();
        assertEquals(List.of(0.42), heightsOfAJump(VectorData.VectorType.Normal));
    }

    @Test
    void nothingSlowsThemWithoutACobweb() {
        assertEquals(List.of(0.42), heightsOfAJump(VectorData.VectorType.ZeroPointZeroThree));
    }

    @Test
    void theCobwebTheyWereInResetTheirFall() throws ReflectiveOperationException {
        uncertainty.shouldSimulateStuckSpeed = true; // It was there for the last movement and now it's gone
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        assertEquals(List.of(-0.2305, -0.0784), startsAfterSkippedTicks());
        player.stuckSpeedMultiplier = StuckSpeed.NONE;
        assertEquals(List.of(-0.2305), startsAfterSkippedTicks());
    }

    @Test
    void theyCouldHaveSunkInItBefore() {
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        assertEquals(0.03, uncertainty.getVerticalOffset(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE)));
        VectorData goingUp = movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE);
        goingUp.vector.setY(0.3332);
        assertEquals(0, uncertainty.getVerticalOffset(goingUp));
        assertEquals(0, uncertainty.getVerticalOffset(movement(VectorData.VectorType.Normal, StuckSpeed.NONE)));
        assertEquals(0, uncertainty.getVerticalOffset(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.COBWEB)));
        player.stuckSpeedMultiplier = StuckSpeed.NONE;
        assertEquals(0, uncertainty.getVerticalOffset(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE)));
    }

    @Test
    void theyHaveToEndOutsideOfIt() {
        when(player.compensatedWorld.getBlock(eq(-1), anyInt(), anyInt())).thenReturn(cobweb);
        uncertainty.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex(); // It's within 0.03 both times
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        player.x = 0.32;
        assertEquals(0.03, uncertainty.getVerticalOffset(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE)));
        player.x = 0.28;
        assertEquals(0, uncertainty.getVerticalOffset(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE)));
    }

    @Test
    void stillSlowedMeansStuckInEveryTickSinceTheLastMovement() {
        VectorData slowed = movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.COBWEB);
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        assertTrue(uncertainty.isCertainlyStuck(slowed));
        assertFalse(uncertainty.isCertainlyStuck(movement(VectorData.VectorType.ZeroPointZeroThree, StuckSpeed.NONE)));
        assertFalse(uncertainty.isCertainlyStuck(movement(VectorData.VectorType.Knockback, StuckSpeed.COBWEB)));
        assertFalse(uncertainty.isCertainlyStuck(slowed.returnNewModified(VectorData.VectorType.Jump)));
        player.stuckSpeedMultiplier = StuckSpeed.NONE;
        assertFalse(uncertainty.isCertainlyStuck(slowed));
        cobwebAround();
        assertTrue(uncertainty.isCertainlyStuck(slowed));
    }
}
