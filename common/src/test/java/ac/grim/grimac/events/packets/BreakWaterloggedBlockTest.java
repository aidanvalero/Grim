package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.manager.CheckManager;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.PlayerDataManager;
import ac.grim.grimac.utils.data.PacketStateData;
import ac.grim.grimac.utils.latency.CompensatedWorld;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.ConnectionState;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.DiggingAction;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.protocol.world.BlockFace;
import com.github.retrooper.packetevents.protocol.world.states.WrappedBlockState;
import com.github.retrooper.packetevents.protocol.world.states.type.StateTypes;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import com.github.retrooper.packetevents.util.Vector3i;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerDigging;
import io.github.retrooper.packetevents.impl.netty.NettyManagerImpl;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.lang.reflect.Field;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.*;

class BreakWaterloggedBlockTest {
    private static final Vector3i BLOCK = new Vector3i(1, 64, 2);
    private final User user = mock(User.class);
    private GrimPlayer player;
    private CompensatedWorld world;
    private PacketEventsAPI<?> previousApi;
    private Map<User, GrimPlayer> players;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        ServerManager server = mock(ServerManager.class);
        when(api.getNettyManager()).thenReturn(new NettyManagerImpl());
        when(api.getServerManager()).thenReturn(server);
        when(server.getVersion()).thenReturn(ServerVersion.V_26_3);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        when(api.getLogManager()).thenReturn(mock(LogManager.class));
        PacketEvents.setAPI(api);
        player = mock(GrimPlayer.class);
        world = mock(CompensatedWorld.class); // Needs the api for its static fields

        Field map = PlayerDataManager.class.getDeclaredField("playerDataMap");
        map.setAccessible(true);
        players = (Map<User, GrimPlayer>) map.get(GrimAPI.INSTANCE.getPlayerDataManager());
        players.put(user, player);
        set("checkManager", mock(CheckManager.class));
        set("packetStateData", new PacketStateData());
        set("queuedBreaks", new LinkedBlockingQueue<>());
        set("compensatedWorld", world);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
        players.remove(user);
    }

    private void set(String name, Object value) throws ReflectiveOperationException {
        Field field = GrimPlayer.class.getDeclaredField(name);
        field.setAccessible(true);
        field.set(player, value);
    }

    @ParameterizedTest
    @CsvSource({"V_1_18_2,true,air", "V_1_19,true,water", "V_26_3,true,water", "V_26_3,false,air"})
    void minedLeavesLeaveTheirWater(ClientVersion client, boolean waterlogged, String left) {
        WrappedBlockState leaves = WrappedBlockState.getDefaultState(ClientVersion.V_26_3, StateTypes.OAK_LEAVES);
        leaves.setWaterlogged(waterlogged);
        when(world.getBlock(BLOCK)).thenReturn(leaves);
        when(player.getClientVersion()).thenReturn(client);

        PacketReceiveEvent event = mock(PacketReceiveEvent.class);
        when(event.getUser()).thenReturn(user);
        when(event.getConnectionState()).thenReturn(ConnectionState.PLAY);
        when(event.getServerVersion()).thenReturn(ServerVersion.V_26_3);
        when(event.getPacketType()).thenReturn(PacketType.Play.Client.PLAYER_DIGGING);
        when(event.getLastUsedWrapper()).thenCallRealMethod();
        doCallRealMethod().when(event).setLastUsedWrapper(any());
        event.setLastUsedWrapper(new WrapperPlayClientPlayerDigging(DiggingAction.FINISHED_DIGGING, BLOCK, BlockFace.UP, 1));

        WrappedBlockState[] state = new WrappedBlockState[1];
        doAnswer(call -> {
            state[0] = call.getArgument(1);
            return null;
        }).when(world).updateBlock(eq(BLOCK), any(WrappedBlockState.class));
        doAnswer(call -> {
            state[0] = WrappedBlockState.getByGlobalId(ClientVersion.V_26_3, call.getArgument(1));
            return null;
        }).when(world).updateBlock(eq(BLOCK), anyInt());
        new CheckManagerListener().onPacketReceive(event);
        assertEquals(StateTypes.getByName(left), state[0].getType());
    }
}
