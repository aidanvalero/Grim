package ac.grim.grimac.events.packets;

import ac.grim.grimac.GrimAPI;
import ac.grim.grimac.platform.api.PlatformLoader;
import ac.grim.grimac.platform.api.entity.GrimEntity;
import ac.grim.grimac.platform.api.player.PlatformPlayer;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.VehicleData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.wrapper.PacketWrapper;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAttachEntity;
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

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class PacketServerTeleportTest {
    private final User user = mock(User.class);
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final PlatformLoader loader = mock(PlatformLoader.class, RETURNS_DEEP_STUBS);
    private final List<String> sent = new ArrayList<>();
    private PacketEventsAPI<?> previousApi;
    private Object previousLoader;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);
        previousLoader = set(GrimAPI.class, GrimAPI.INSTANCE, "loader", loader);

        set(GrimPlayer.class, player, "user", user);
        set(GrimPlayer.class, player, "vehicleData", new VehicleData());
        set(GrimPlayer.class, player, "compensatedEntities", mock(CompensatedEntities.class));
        player.entityID = 1;
        player.platformPlayer = mock(PlatformPlayer.class);
        player.vehicleData.serverPassengers = new int[]{1, 2};
        player.compensatedEntities.serverPlayerVehicle = 7;
        doAnswer(call -> sent.add(name(call.getArgument(0)))).when(user).writePacket(any(PacketWrapper.class));
        doAnswer(call -> sent.add(name(call.getArgument(0)))).when(user).sendPacket(any(PacketWrapper.class));
    }

    @AfterEach
    void tearDown() throws ReflectiveOperationException {
        PacketEvents.setAPI(previousApi);
        set(GrimAPI.class, GrimAPI.INSTANCE, "loader", previousLoader);
    }

    // 1.21.2+ clients ignore a teleport while they ride, and older servers only take them off after it. 1.8 wants them to stay seated whenever it teleports a rider
    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "V_1_21_4 | V_1_8_8 | 1 off, teleport, 1 on 7",
            "V_1_21_4 | V_1_16_5 | 7 [], teleport",
            "V_1_21_2 | V_1_21_1 | 7 [], teleport",
            "V_1_21_4 | V_1_21_2 | teleport",
            "V_1_21   | V_1_16_5 | teleport",
            "V_1_8    | V_1_8_8 | teleport"})
    void ridersGetOffBeforeATeleport(ClientVersion client, ServerVersion server, String expected) {
        teleport(client, server);
        assertEquals(expected, String.join(", ", sent));
    }

    @Test
    void nobodyGetsOffOnFoot() {
        player.compensatedEntities.serverPlayerVehicle = null;
        teleport(ClientVersion.V_1_21_4, ServerVersion.V_1_16_5);
        assertEquals(List.of("teleport"), sent);
    }

    // The server only says who sits where when that changes
    @ParameterizedTest
    @CsvSource({"true,false,true", "false,false,false", "true,true,false"})
    void getsBackOnIfTheServerKeepsThemSeated(boolean rides, boolean seatedAgain, boolean expected) {
        teleport(ClientVersion.V_1_21_4, ServerVersion.V_1_16_5);
        sent.clear();

        ArgumentCaptor<Runnable> nextTick = ArgumentCaptor.forClass(Runnable.class);
        verify(loader.getScheduler().getEntityScheduler()).execute(eq(player.platformPlayer), any(), nextTick.capture(), isNull(), eq(1L));
        player.compensatedEntities.serverPlayerVehicle = seatedAgain ? 7 : null;
        when(player.platformPlayer.getVehicle()).thenReturn(rides ? mock(GrimEntity.class) : null);
        nextTick.getValue().run();
        assertEquals(expected ? List.of("7 [1, 2]") : List.of(), sent);
    }

    private void teleport(ClientVersion client, ServerVersion server) {
        when(player.getClientVersion()).thenReturn(client);
        List<Runnable> after = new ArrayList<>();
        PacketSendEvent event = mock(PacketSendEvent.class);
        when(event.getServerVersion()).thenReturn(server);
        when(event.getTasksAfterSend()).thenReturn(after);
        PacketServerTeleport.dismountBeforeTeleport(event, player);
        sent.add("teleport");
        after.forEach(Runnable::run);
    }

    private static String name(PacketWrapper<?> packet) {
        if (packet instanceof WrapperPlayServerAttachEntity attach) return attach.getAttachedId() + (attach.getHoldingId() == -1 ? " off" : " on " + attach.getHoldingId());
        WrapperPlayServerSetPassengers passengers = (WrapperPlayServerSetPassengers) packet;
        return passengers.getEntityId() + " " + Arrays.toString(passengers.getPassengers());
    }

    private static Object set(Class<?> type, Object owner, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        Object previous = field.get(owner);
        field.set(owner, value);
        return previous;
    }
}
