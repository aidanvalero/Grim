package ac.grim.grimac.utils.latency;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.predictionengine.PointThreeEstimator;
import ac.grim.grimac.predictionengine.blockeffects.CompensatedGeysers;
import ac.grim.grimac.utils.change.PlayerBlockHistory;
import ac.grim.grimac.utils.chunks.Column;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.DiggingAction;
import com.github.retrooper.packetevents.protocol.world.BlockFace;
import com.github.retrooper.packetevents.protocol.world.chunk.BaseChunk;
import com.github.retrooper.packetevents.protocol.world.states.type.StateType;
import com.github.retrooper.packetevents.protocol.world.states.type.StateTypes;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import com.github.retrooper.packetevents.util.Vector3i;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerDigging;
import io.github.retrooper.packetevents.impl.netty.NettyManagerImpl;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;

import java.lang.reflect.Field;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.*;

class CompensatedWorldTest {
    private static final Vector3i BLOCK = new Vector3i(4, 8, 2);
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final ServerManager server = mock(ServerManager.class);
    private PacketEventsAPI<?> previousApi;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        when(api.getNettyManager()).thenReturn(new NettyManagerImpl());
        when(api.getServerManager()).thenReturn(server);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        when(api.getLogManager()).thenReturn(mock(LogManager.class));
        when(server.getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);

        when(player.getClientVersion()).thenReturn(ClientVersion.V_26_3);
        set("lastTransactionSent", new AtomicInteger());
        set("lastTransactionReceived", new AtomicInteger());
        set("placeUseItemPackets", new LinkedBlockingQueue<>());
        set("blockHistory", new PlayerBlockHistory());
        set("compensatedGeysers", mock(CompensatedGeysers.class));
        set("pointThreeEstimator", mock(PointThreeEstimator.class));
        set("latencyUtils", new LatencyUtils(player));
        player.boundingBox = new SimpleCollisionBox(0, 100, 0, 1, 102, 1);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    private void set(String name, Object value) throws ReflectiveOperationException {
        Field field = GrimPlayer.class.getField(name);
        field.setAccessible(true);
        field.set(player, value);
    }

    private static void breakBlock(CompensatedWorld world, int sequence) {
        world.startPredicting();
        world.updateBlock(BLOCK, 0);
        world.stopPredicting(new WrapperPlayClientPlayerDigging(DiggingAction.FINISHED_DIGGING, BLOCK, BlockFace.UP, sequence));
    }

    private static void assertBlock(StateType type, CompensatedWorld world) {
        assertEquals(type, world.getBlock(BLOCK).getType());
    }

    private static void placeDirt(CompensatedWorld world) {
        world.addToCache(new Column(0, 0, new BaseChunk[16], new long[16], 0), 0, 0, null);
        world.updateBlock(BLOCK, StateTypes.DIRT.createBlockState(CompensatedWorld.blockVersion).getGlobalId());
    }

    // Up to 1.18.2 it's Via that confirms, with the newest sequence and not one by one
    @ParameterizedTest
    @EnumSource(value = ServerVersion.class, names = {"V_1_8_8", "V_1_12_2", "V_1_18_2", "V_26_3"})
    void predictionsLastUntilTheyGetConfirmed(ServerVersion version) {
        CompensatedWorld world = new CompensatedWorld(player);
        when(server.getVersion()).thenReturn(version);
        placeDirt(world);

        breakBlock(world, 5);
        world.handlePredictionConfirmation(0); // cancelling a dig has no sequence, and Via confirms that one too
        world.handlePredictionConfirmation(4);
        assertBlock(StateTypes.AIR, world);
        world.handlePredictionConfirmation(7); // before the server broke it, so the client has it back until it does
        assertBlock(StateTypes.DIRT, world);

        breakBlock(world, 8);
        world.updateBlock(BLOCK, 0);
        world.handlePredictionConfirmation(8);
        assertBlock(StateTypes.AIR, world);
    }

    // ViaFabric confirms as soon as it reads the dig, so before we know about it
    @Test
    void confirmedBeforeItsPredicted() {
        CompensatedWorld world = new CompensatedWorld(player);
        when(server.getVersion()).thenReturn(ServerVersion.V_1_18_2);
        placeDirt(world);
        doAnswer(call -> player.lastTransactionSent.incrementAndGet()).when(player).sendTransaction();

        world.handlePredictionConfirmation(5);
        breakBlock(world, 5);
        assertBlock(StateTypes.AIR, world);
        player.lastTransactionReceived.set(1);
        player.latencyUtils.handleNettySyncTransaction(1);
        assertBlock(StateTypes.DIRT, world);
    }
}
