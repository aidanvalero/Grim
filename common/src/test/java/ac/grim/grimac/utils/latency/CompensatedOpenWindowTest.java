package ac.grim.grimac.utils.latency;

import ac.grim.grimac.api.storage.verbose.Verbose;
import ac.grim.grimac.api.storage.verbose.VerboseBuf;
import ac.grim.grimac.checks.Check;
import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.checks.impl.inventory.WrongInventoryWindow;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.predictionengine.PointThreeEstimator;
import ac.grim.grimac.utils.inventory.inventory.MenuType;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketReceiveEvent;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.packettype.PacketTypeCommon;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.wrapper.PacketWrapper;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientClientStatus;
import com.github.retrooper.packetevents.wrapper.play.client.WrapperPlayClientCloseWindow;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerOpenWindow;
import net.kyori.adventure.text.Component;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.*;

class CompensatedOpenWindowTest {
    private PacketEventsAPI<?> previousApi;
    private GrimPlayer player;
    private WrongInventoryWindow check;

    @BeforeEach
    void setUp() {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class, RETURNS_DEEP_STUBS);
        when(api.getServerManager().getVersion()).thenReturn(ServerVersion.V_26_4);
        PacketEvents.setAPI(api);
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

    private void join(ClientVersion version) throws ReflectiveOperationException {
        player = mock(GrimPlayer.class);
        when(player.getClientVersion()).thenReturn(version);
        set(GrimPlayer.class, player, "lastTransactionSent", new AtomicInteger());
        set(GrimPlayer.class, player, "lastTransactionReceived", new AtomicInteger());
        set(GrimPlayer.class, player, "latencyUtils", new LatencyUtils(player));
        set(GrimPlayer.class, player, "pointThreeEstimator", mock(PointThreeEstimator.class));
        when(player.getLastTransactionSent()).thenCallRealMethod();
        when(player.getLastTransactionReceived()).thenCallRealMethod();
        doCallRealMethod().when(player).addRealTimeTask(anyInt(), any());
        doCallRealMethod().when(player).addRealTimeTaskNow(any());
        doCallRealMethod().when(player).addRealTimeTaskNext(any());
        doAnswer(call -> player.lastTransactionSent.incrementAndGet()).when(player).sendTransaction();
        set(GrimPlayer.class, player, "openWindow", new CompensatedOpenWindow(player));

        check = mock(WrongInventoryWindow.class, CALLS_REAL_METHODS);
        set(GrimProcessor.class, check, "player", player);
        set(Check.class, check, "verbose", new VerboseBuf());
        doReturn(true).when(check).flag(any(Verbose.Writer.class));
        doReturn(false).when(check).shouldModifyPackets();
    }

    private void open(int id, MenuType type) {
        ClientVersion version = player.getClientVersion();
        WrapperPlayServerOpenWindow packet;
        if (version.isOlderThan(ClientVersion.V_1_14)) {
            packet = new WrapperPlayServerOpenWindow(id, type == MenuType.BEACON ? "minecraft:beacon" : "minecraft:chest", Component.empty(), type == MenuType.BEACON ? 1 : 27, 0);
        } else {
            int menu = 0;
            while (MenuType.getMenuType(menu, 27, version) != type) menu++;
            packet = new WrapperPlayServerOpenWindow(id, menu, Component.empty());
        }

        List<Runnable> afterSend = new ArrayList<>();
        PacketSendEvent event = mock(PacketSendEvent.class);
        when(event.getUser()).thenReturn(mock(User.class));
        when(event.getServerVersion()).thenReturn(ServerVersion.V_26_4);
        when(event.getPacketType()).thenReturn(PacketType.Play.Server.OPEN_WINDOW);
        when(event.getTasksAfterSend()).thenReturn(afterSend);
        when(event.getLastUsedWrapper()).thenCallRealMethod();
        doCallRealMethod().when(event).setLastUsedWrapper(any());
        event.setLastUsedWrapper(packet);
        player.openWindow.onPreViaPacketSend(event);
        afterSend.forEach(Runnable::run);
    }

    private void receive(PacketTypeCommon type, PacketWrapper<?> wrapper) {
        PacketReceiveEvent event = mock(PacketReceiveEvent.class);
        when(event.getUser()).thenReturn(mock(User.class));
        when(event.getServerVersion()).thenReturn(ServerVersion.V_26_4);
        when(event.getPacketType()).thenReturn(type);
        when(event.getLastUsedWrapper()).thenCallRealMethod();
        doCallRealMethod().when(event).setLastUsedWrapper(any());
        event.setLastUsedWrapper(wrapper);
        check.onPreViaPacketReceive(event);
        player.openWindow.onPreViaPacketReceive(event);
    }

    private void pong() {
        player.latencyUtils.handleNettySyncTransaction(player.lastTransactionReceived.incrementAndGet());
    }

    private void close(int id) {
        receive(PacketType.Play.Client.CLOSE_WINDOW, new WrapperPlayClientCloseWindow(id));
    }

    private void openInventory() {
        receive(PacketType.Play.Client.CLIENT_STATUS, new WrapperPlayClientClientStatus(WrapperPlayClientClientStatus.Action.OPEN_INVENTORY_ACHIEVEMENT));
    }

    private void tickNearPortal() {
        player.pointThreeEstimator.isNearPortal = true;
        receive(PacketType.Play.Client.PLAYER_FLYING, null);
    }

    @Test
    void portalClosesALectern() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.LECTERN);
        pong();
        pong();
        assertTrue(player.openWindow.mustBeOpen());
        tickNearPortal();
        assertFalse(player.openWindow.mustBeOpen());
    }

    @Test
    void inventoryAfterTheBeaconButtons() throws ReflectiveOperationException {
        join(ClientVersion.V_1_16_4);
        open(1, MenuType.BEACON);
        pong();
        pong();
        close(1); // the button
        close(1); // their own inventory, the client still has the beacon's id
        verify(check, never()).flag(any(Verbose.Writer.class));
    }

    @Test
    void inventoryAfterAPortalClosesAChest() throws ReflectiveOperationException {
        join(ClientVersion.V_1_8);
        open(1, MenuType.GENERIC_9x3);
        pong();
        pong();
        tickNearPortal();
        openInventory();
        close(1);
        verify(check, never()).flag(any(Verbose.Writer.class));
    }

    @Test
    void closedBeforeTheSecondTransaction() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.GENERIC_9x3);
        pong();
        close(1);
        pong();
        assertFalse(player.openWindow.mustBeOpen());
    }

    @Test
    void closedBeforeTheSecondTransactionWithTheSameId() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.GENERIC_9x3);
        pong();
        pong();
        open(1, MenuType.GENERIC_9x3); // plugins do this to change the title
        pong();
        close(1); // either one
        pong();
        assertFalse(player.openWindow.mustBeOpen());
        verify(check, never()).flag(any(Verbose.Writer.class));
    }

    // These three have to stay the way they are

    @Test
    void chestInAPortalSendsAClose() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.GENERIC_9x3);
        pong();
        pong();
        tickNearPortal();
        assertTrue(player.openWindow.mustBeOpen());
    }

    @Test
    void closingTheOldOneInTheSplit() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.GENERIC_9x3);
        pong();
        pong();
        open(2, MenuType.GENERIC_9x3);
        pong();
        close(1);
        assertFalse(player.openWindow.mustBeOpen());
        pong();
        assertTrue(player.openWindow.mustBeOpen());
        verify(check, never()).flag(any(Verbose.Writer.class));
    }

    @Test
    void closingAWindowThatWasNeverOpen() throws ReflectiveOperationException {
        join(ClientVersion.V_26_4);
        open(1, MenuType.GENERIC_9x3);
        pong();
        pong();
        close(5);
        verify(check).flag(any(Verbose.Writer.class));
    }
}
