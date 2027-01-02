package ac.grim.grimac.checks.impl.timer;

import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.manager.SetbackTeleportUtil;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.PacketStateData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.nmsutil.Collisions;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.protocol.world.Location;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientPlayerFlying;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.MockedStatic;

import java.lang.reflect.Field;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class TimerTest {
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final SetbackTeleportUtil setbacks = mock(SetbackTeleportUtil.class);
    private final Timer timer = mock(Timer.class, CALLS_REAL_METHODS);

    private PacketEventsAPI<?> previousApi;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);

        set(GrimProcessor.class, timer, "player", player);
        set(GrimPlayer.class, player, "compensatedEntities", mock(CompensatedEntities.class));
        set(GrimPlayer.class, player, "packetStateData", new PacketStateData());
        when(player.getSetbackTeleportUtil()).thenReturn(setbacks);
        doReturn(true).when(timer).flag();
        doReturn(true).when(timer).shouldModifyPackets();
        doReturn(false).when(timer).shouldSetback();
        timer.timerBalanceRealTime = System.nanoTime() + (long) 1e12;
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    private static void set(Class<?> type, Object owner, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        field.set(owner, value);
    }

    // Nobody else has that movement then, so the client has to go back. Not if there is none in it, if we don't check them, or if they ride.
    // Somebody the server just seated would never answer the setback
    @ParameterizedTest
    @CsvSource({"true,false,false,false,1", "false,false,false,false,0", "true,true,false,false,0", "true,false,true,false,0", "true,false,false,true,0"})
    void cancelledMovementIsSetBackAtOnce(boolean hasPosition, boolean riding, boolean justSeated, boolean flying, int setbackCount) {
        when(player.inVehicle()).thenReturn(riding);
        player.compensatedEntities.serverPlayerVehicle = justSeated ? 5 : null;
        player.isFlying = flying;
        player.lastOnGround = true;
        assertTrue(cancel(hasPosition, false).isCancelled());
        verify(setbacks, times(setbackCount)).executeResyncAfterCancel(any());
        assertEquals(setbackCount == 0, player.lastOnGround);
    }

    // The setback doesn't change whether the client thinks it's on the ground, and it can only be there if there is one
    @ParameterizedTest
    @CsvSource({"true,true,true", "true,false,false", "false,true,false"})
    void clientKeepsItsGroundStatus(boolean claimed, boolean ground, boolean expected) {
        player.lastOnGround = !expected;
        try (MockedStatic<Collisions> collisions = mockStatic(Collisions.class)) {
            collisions.when(() -> Collisions.couldHaveLanded(player, 0, 0, 1, 64, 2)).thenReturn(ground);
            cancel(true, claimed);
        }
        assertEquals(expected, player.lastOnGround);
        assertEquals(expected, player.packetStateData.packetPlayerOnGround);
    }

    private PacketReceiveEvent cancel(boolean hasPosition, boolean onGround) {
        PacketReceiveEvent event = mock(PacketReceiveEvent.class);
        when(event.getUser()).thenReturn(mock(User.class));
        when(event.getPacketType()).thenReturn(hasPosition ? PacketType.Play.Client.PLAYER_POSITION : PacketType.Play.Client.PLAYER_ROTATION);
        when(event.getLastUsedWrapper()).thenCallRealMethod();
        doCallRealMethod().when(event).setLastUsedWrapper(any());
        event.setLastUsedWrapper(new WrapperPlayClientPlayerFlying(hasPosition, !hasPosition, onGround, new Location(1, 64, 2, 0, 0)));
        doCallRealMethod().when(event).setCancelled(anyBoolean());
        when(event.isCancelled()).thenCallRealMethod();
        timer.doCheck(event);
        return event;
    }
}
