package ac.grim.grimac.predictionengine.predictions;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.predictionengine.UncertaintyHandler;
import ac.grim.grimac.utils.data.VectorData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.latency.CompensatedWorld;
import ac.grim.grimac.utils.math.TrigHandler;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.StuckSpeed;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.world.states.type.StateTypes;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.HashSet;
import java.util.List;
import java.util.OptionalInt;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyFloat;
import static org.mockito.Mockito.*;

class HiddenJumpTest {
    private static PacketEventsAPI<?> previousApi;
    private GrimPlayer player;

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

    // They were on the ground, and then a packet without a position said that they left it
    @BeforeEach
    void leaveTheGroundWithoutAPosition() throws ReflectiveOperationException {
        player = mock(GrimPlayer.class);
        when(player.isPointThree()).thenCallRealMethod();
        CompensatedEntities entities = mock(CompensatedEntities.class);
        when(entities.getPotionLevelForPlayer(any())).thenReturn(OptionalInt.empty());
        set(GrimPlayer.class, player, "compensatedEntities", entities);
        CompensatedWorld world = mock(CompensatedWorld.class);
        when(world.getBlockType(anyDouble(), anyDouble(), anyDouble())).thenReturn(StateTypes.AIR);
        set(GrimPlayer.class, player, "compensatedWorld", world);
        UncertaintyHandler uncertainty = mock(UncertaintyHandler.class);
        set(GrimPlayer.class, player, "uncertaintyHandler", uncertainty);
        uncertainty.onGroundUncertain = true;
        uncertainty.stuckSpeedMultiplierMask = StuckSpeed.NONE.getIndex();
        player.stuckSpeedMultiplier = StuckSpeed.NONE;
        player.clientClaimsLastOnGround = false;
        player.lastOnGround = false;
        player.onGround = false;
    }

    private static void set(Class<?> owner, Object target, String name, Object value) throws ReflectiveOperationException {
        Field field = owner.getField(name);
        field.setAccessible(true);
        field.set(target, value);
    }

    private double highestStart(ClientVersion version) {
        when(player.getClientVersion()).thenReturn(version);
        Set<VectorData> starts = new HashSet<>(List.of(new VectorData(new Vector3dm(0, -0.0784, 0), VectorData.VectorType.Normal)));
        new PredictionEngineNormal().addJumpsToPossibilities(player, starts);
        return starts.stream().mapToDouble(start -> start.vector.getY()).max().orElseThrow();
    }

    @Test
    void oldClientsDontSendAJumpInACobweb() {
        player.uncertaintyHandler.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
        for (ClientVersion version : List.of(ClientVersion.V_1_8, ClientVersion.V_1_12_2, ClientVersion.V_1_18)) {
            assertEquals(0.42F, highestStart(version), version.name());
        }
    }

    @Test
    void theyCanStartToSprintAfterAHiddenJump() throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_12_2);
        TrigHandler trig = mock(TrigHandler.class);
        when(trig.cos(anyFloat())).thenReturn(1F);
        set(GrimPlayer.class, player, "trigHandler", trig);
        player.uncertaintyHandler.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
        player.isSprinting = true;
        Set<VectorData> starts = new HashSet<>(List.of(new VectorData(new Vector3dm(0, -0.0784, 0), VectorData.VectorType.Normal)));
        new PredictionEngineNormal().addJumpsToPossibilities(player, starts);
        assertEquals(List.of(0.0, (double) 0.2F), starts.stream().filter(VectorData::isJump).map(start -> start.vector.getZ()).sorted().toList());
    }

    @Test
    void nobodyJumpsWhileGliding() {
        player.uncertaintyHandler.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
        player.isGliding = true;
        assertEquals(-0.0784, highestStart(ClientVersion.V_1_12_2));
    }

    @Test
    void theyCanComeOutOfTheCobwebWithTheNextMovement() {
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        assertEquals(0.42F, highestStart(ClientVersion.V_1_12_2));
    }

    @Test
    void theySendAJumpInABerryBushOrPowderSnow() {
        player.uncertaintyHandler.stuckSpeedMultiplierMask = StuckSpeed.SWEET_BERRY_BUSH.getIndex() | StuckSpeed.POWDER_SNOW.getIndex();
        player.stuckSpeedMultiplier = StuckSpeed.SWEET_BERRY_BUSH;
        assertEquals(-0.0784, highestStart(ClientVersion.V_1_18));
    }

    @Test
    void newerClientsSendAJumpInACobweb() {
        player.uncertaintyHandler.stuckSpeedMultiplierMask = StuckSpeed.COBWEB.getIndex();
        player.stuckSpeedMultiplier = StuckSpeed.COBWEB;
        for (ClientVersion version : List.of(ClientVersion.V_1_18_2, ClientVersion.V_1_21)) {
            assertEquals(-0.0784, highestStart(version), version.name());
        }
    }

    @Test
    void nobodyJumpsInTheAirWithoutACobweb() {
        for (ClientVersion version : List.of(ClientVersion.V_1_8, ClientVersion.V_1_18, ClientVersion.V_1_18_2, ClientVersion.V_1_21)) {
            assertEquals(-0.0784, highestStart(version), version.name());
        }
    }

    @Test
    void everybodyCanJumpFromTheGround() {
        player.lastOnGround = true;
        assertTrue(highestStart(ClientVersion.V_1_12_2) > 0.4);
    }
}
