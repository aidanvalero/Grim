package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.manager.SetbackTeleportUtil;
import ac.grim.grimac.platform.api.PlatformLoader;
import ac.grim.grimac.platform.api.entity.GrimEntity;
import ac.grim.grimac.platform.api.player.PlatformPlayer;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.anticheat.PlayerDataManager;
import ac.grim.grimac.utils.data.SetBackData;
import ac.grim.grimac.utils.data.VehicleData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.latency.LatencyUtils;
import ac.grim.grimac.utils.math.Location;
import ac.grim.grimac.utils.math.Vector3dm;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.wrapper.PacketWrapper;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAttachEntity;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerPlayerPositionAndLook;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerSetPassengers;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.ArgumentCaptor;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class PacketServerTeleportTest {
    private final User user = mock(User.class);
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final SetbackTeleportUtil setbacks = mock(SetbackTeleportUtil.class);
    private final PlatformLoader loader = mock(PlatformLoader.class, RETURNS_DEEP_STUBS);
    private final List<String> sent = new ArrayList<>();
    private PacketEventsAPI<?> previousApi;
    private Object previousLoader;
    private Map<User, GrimPlayer> players;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);
        previousLoader = get(GrimAPI.class, GrimAPI.INSTANCE, "loader");
        set(GrimAPI.class, GrimAPI.INSTANCE, "loader", loader);
        players = (Map<User, GrimPlayer>) get(PlayerDataManager.class, GrimAPI.INSTANCE.getPlayerDataManager(), "playerDataMap");
        players.put(user, player);

        set(GrimPlayer.class, player, "user", user);
        set(GrimPlayer.class, player, "vehicleData", new VehicleData());
        set(GrimPlayer.class, player, "latencyUtils", mock(LatencyUtils.class));
        set(GrimPlayer.class, player, "lastTransactionSent", new AtomicInteger());
        set(GrimPlayer.class, player, "compensatedEntities", mock(CompensatedEntities.class));
        player.entityID = 1;
        player.platformPlayer = mock(PlatformPlayer.class);
        when(player.getSetbackTeleportUtil()).thenReturn(setbacks);
        when(setbacks.getRequiredSetBack()).thenReturn(mock(SetBackData.class));
        setbacks.lastKnownGoodPosition = new SetbackTeleportUtil.SetbackPosWithVector(new Vector3d(0.5, 65, 0.5), new Vector3dm());

        doAnswer(call -> sent.add(send(call.getArgument(0)))).when(user).writePacket(any(PacketWrapper.class));
        doAnswer(call -> sent.add(send(call.getArgument(0)))).when(user).sendPacket(any(PacketWrapper.class));
        doAnswer(call -> sent.add("teleport to " + ((Location) call.getArgument(0)).getX())).when(setbacks).addSentTeleport(any(), any(), anyInt(), any(), anyBoolean(), anyInt());

        // They sit on 7 together with somebody else
        PacketEntityReplication replication = mock(PacketEntityReplication.class, CALLS_REAL_METHODS);
        set(GrimProcessor.class, replication, "player", player);
        replication.onPacketSend(event(ServerVersion.V_1_16_5, PacketType.Play.Server.SET_PASSENGERS, new WrapperPlayServerSetPassengers(7, new int[]{1, 2})));
        player.compensatedEntities.serverPlayerVehicle = 7;
    }

    @AfterEach
    void tearDown() throws ReflectiveOperationException {
        PacketEvents.setAPI(previousApi);
        set(GrimAPI.class, GrimAPI.INSTANCE, "loader", previousLoader);
        players.remove(user);
    }

    // 1.21.2+ clients ignore a teleport while they ride, and older servers only take them off after it. 1.8 wants them to stay seated whenever it teleports a rider
    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "V_1_21_4 | V_1_8_8  | 1 off, teleport to 5.0, 1 on 7",
            "V_1_21_4 | V_1_16_5 | 7 [], teleport to 5.0",
            "V_1_21_2 | V_1_21_1 | 7 [], teleport to 5.0",
            "V_1_21_4 | V_1_21_2 | teleport to 0.5",
            "V_1_21   | V_1_16_5 | teleport to 5.0",
            "V_1_8    | V_1_8_8  | teleport to 5.0"})
    void ridersGetOffBeforeATeleport(ClientVersion client, ServerVersion server, String expected) {
        teleport(client, server);
        assertEquals(expected, String.join(", ", sent));
    }

    @Test
    void nobodyGetsOffOnFoot() {
        player.compensatedEntities.serverPlayerVehicle = null;
        teleport(ClientVersion.V_1_21_4, ServerVersion.V_1_16_5);
        assertEquals(List.of("teleport to 5.0"), sent);
    }

    // The server only says who sits where when that changes, and the packet for another seat can still be on its way
    @ParameterizedTest
    @CsvSource({"true,false,true", "false,false,false", "true,true,false"})
    void getsBackOnIfTheServerKeepsThemSeated(boolean rides, boolean otherSeat, boolean expected) {
        List<Runnable> eventLoop = new ArrayList<>();
        doAnswer(call -> eventLoop.add(call.getArgument(0))).when(player).runSafely(any());
        teleport(ClientVersion.V_1_21_4, ServerVersion.V_1_16_5);
        sent.clear();

        ArgumentCaptor<Runnable> nextTick = ArgumentCaptor.forClass(Runnable.class);
        verify(loader.getScheduler().getEntityScheduler()).execute(eq(player.platformPlayer), any(), nextTick.capture(), isNull(), eq(1L));
        when(player.platformPlayer.getVehicle()).thenReturn(rides ? mock(GrimEntity.class) : null);
        nextTick.getValue().run();
        if (otherSeat) player.compensatedEntities.serverPlayerVehicle = 8;
        eventLoop.forEach(Runnable::run);
        assertEquals(expected ? List.of("7 [1, 2]") : List.of(), sent);
    }

    private void teleport(ClientVersion client, ServerVersion server) {
        when(player.getClientVersion()).thenReturn(client);
        PacketSendEvent event = event(server, PacketType.Play.Server.PLAYER_POSITION_AND_LOOK, new WrapperPlayServerPlayerPositionAndLook(5, 64, 5, 0, 0, (byte) 0, 1, false));
        new PacketServerTeleport().onPacketSend(event);
        event.getTasksAfterSend().forEach(Runnable::run);
    }

    private PacketSendEvent event(ServerVersion server, PacketTypeCommon type, PacketWrapper<?> packet) {
        List<Runnable> after = new ArrayList<>();
        PacketSendEvent event = mock(PacketSendEvent.class);
        when(event.getUser()).thenReturn(user);
        when(event.getServerVersion()).thenReturn(server);
        when(event.getPacketType()).thenReturn(type);
        when(event.getTasksAfterSend()).thenReturn(after);
        when(event.getLastUsedWrapper()).thenCallRealMethod();
        doCallRealMethod().when(event).setLastUsedWrapper(any());
        event.setLastUsedWrapper(packet);
        return event;
    }

    private String send(PacketWrapper<?> packet) {
        if (packet instanceof WrapperPlayServerAttachEntity attach) {
            player.compensatedEntities.serverPlayerVehicle = attach.getHoldingId() == -1 ? null : (Integer) attach.getHoldingId();
            return attach.getAttachedId() + (attach.getHoldingId() == -1 ? " off" : " on " + attach.getHoldingId());
        }
        WrapperPlayServerSetPassengers passengers = (WrapperPlayServerSetPassengers) packet;
        if (passengers.getPassengers().length == 0) player.compensatedEntities.serverPlayerVehicle = null;
        return passengers.getEntityId() + " " + Arrays.toString(passengers.getPassengers());
    }

    private static Object get(Class<?> type, Object owner, String name) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        return field.get(owner);
    }

    private static void set(Class<?> type, Object owner, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        field.set(owner, value);
    }
}
