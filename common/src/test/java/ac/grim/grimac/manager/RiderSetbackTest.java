package ac.grim.grimac.manager;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.data.Pair;
import ac.grim.grimac.utils.data.SetBackData;
import ac.grim.grimac.utils.data.TeleportData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.math.Vector3dm;
import ac.grim.grimac.utils.nmsutil.GetBoundingBox;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.protocol.teleport.RelativeFlag;
import com.github.retrooper.packetevents.util.Vector3d;
import com.github.retrooper.packetevents.wrapper.PacketWrapper;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerAttachEntity;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerSetPassengers;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.ArgumentCaptor;
import org.mockito.MockedStatic;

import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class RiderSetbackTest {
    private static class SetBack extends RuntimeException {
    }

    private final GrimPlayer player = mock(GrimPlayer.class);
    private final PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
    private PacketEventsAPI<?> previousApi;
    private SetbackTeleportUtil setbacks;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);

        player.boundingBox = new SimpleCollisionBox(0, 64, 0, 0.6, 65.8, 0.6);
        set(GrimPlayer.class, player, "compensatedEntities", mock(CompensatedEntities.class));
        setbacks = new SetbackTeleportUtil(player);
        Vector3d position = new Vector3d(0.3, 64, 0.3);
        setbacks.lastKnownGoodPosition = new SetbackTeleportUtil.SetbackPosWithVector(position, new Vector3dm());
        SetBackData last = new SetBackData(new TeleportData(position, 0, 0, null, RelativeFlag.NONE, 0, 0), 0, 0, null, false, false);
        last.setComplete(true);
        set(SetbackTeleportUtil.class, setbacks, "requiredSetBack", last);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    // In between the server seating them and their client hearing about it there's nothing to set back. They never sit if they don't know the vehicle
    @ParameterizedTest
    @CsvSource({"false, false, false, true", "true, false, false, false", "true, true, false, true", "true, false, true, true"})
    void waitsForTheSeat(boolean seated, boolean sits, boolean unknownVehicle, boolean setBack) {
        when(player.inVehicle()).thenReturn(sits);
        player.compensatedEntities.serverPlayerVehicle = seated ? 7 : null;
        player.compensatedEntities.untrackedVehicle = unknownVehicle ? 7 : null;
        doThrow(new SetBack()).when(player).resyncPositions(any()); // The first thing a setback does
        if (setBack) assertThrows(SetBack.class, setbacks::executeForceResync);
        else assertDoesNotThrow(setbacks::executeForceResync);
    }

    // Before 1.9 it's the passenger that gets a vehicle, not the other way round
    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {"V_26_3 | 7 without 1", "V_1_8_8 | 1 off"})
    void takesRidersOff(ServerVersion server, String expected) throws ReflectiveOperationException {
        CheckManager checks = mock(CheckManager.class, RETURNS_DEEP_STUBS);
        when(checks.getKnockbackHandler().getFutureKnockback()).thenReturn(new Pair<>(null, null));
        when(checks.getExplosionHandler().getFutureExplosion()).thenReturn(null);
        User user = mock(User.class);
        doThrow(new SetBack()).when(user).sendPacket(any(PacketWrapper.class));
        set(GrimPlayer.class, player, "user", user);
        set(GrimPlayer.class, player, "checkManager", checks);
        set(GrimPlayer.class, player, "lastTransactionSent", new AtomicInteger());
        when(player.inVehicle()).thenReturn(true);
        when(player.getRidingVehicleId()).thenReturn(7);
        player.entityID = 1;
        player.compensatedEntities.serverPlayerVehicle = 7;
        when(api.getServerManager().getVersion()).thenReturn(server);

        try (MockedStatic<GetBoundingBox> boxes = mockStatic(GetBoundingBox.class)) {
            boxes.when(() -> GetBoundingBox.getPlayerBoundingBox(any(), anyDouble(), anyDouble(), anyDouble())).thenReturn(player.boundingBox);
            assertThrows(SetBack.class, setbacks::executeNonSimulatingSetback);
        }
        ArgumentCaptor<PacketWrapper<?>> first = ArgumentCaptor.captor();
        verify(user).sendPacket(first.capture());
        if (first.getValue() instanceof WrapperPlayServerAttachEntity attach) {
            assertEquals(expected, attach.getAttachedId() + (attach.getHoldingId() == -1 ? " off" : " on " + attach.getHoldingId()));
        } else {
            WrapperPlayServerSetPassengers passengers = (WrapperPlayServerSetPassengers) first.getValue();
            for (int passenger : passengers.getPassengers()) assertNotEquals(1, passenger);
            assertEquals(expected, passengers.getEntityId() + " without 1");
        }
    }

    private static void set(Class<?> type, Object object, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        field.set(object, value);
    }
}
