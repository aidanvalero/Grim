package ac.grim.grimac.events.packets;

import ac.grim.grimac.manager.AttackCooldownHandler;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.PacketStateData;
import ac.grim.grimac.utils.inventory.Inventory;
import ac.grim.grimac.utils.latency.CompensatedInventory;
import ac.grim.grimac.utils.latency.LatencyUtils;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.item.ItemStack;
import com.github.retrooper.packetevents.protocol.item.type.ItemType;
import com.github.retrooper.packetevents.protocol.item.type.ItemTypes;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import io.github.retrooper.packetevents.impl.netty.NettyManagerImpl;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

// #595
class LegacyItemUseTest {
    private PacketEventsAPI<?> previousApi;
    private GrimPlayer player;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        ServerManager server = mock(ServerManager.class);
        when(api.getNettyManager()).thenReturn(new NettyManagerImpl());
        when(api.getServerManager()).thenReturn(server);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        when(api.getLogManager()).thenReturn(mock(LogManager.class));
        when(server.getVersion()).thenReturn(ServerVersion.V_1_8_8);
        PacketEvents.setAPI(api);

        player = mock(GrimPlayer.class);
        when(player.getClientVersion()).thenReturn(ClientVersion.V_1_8);
        set("lastTransactionSent", new AtomicInteger());
        set("lastTransactionReceived", new AtomicInteger());
        set("packetStateData", new PacketStateData());
        set("attackCooldown", mock(AttackCooldownHandler.class));
        set("latencyUtils", new LatencyUtils(player));
        set("inventory", new CompensatedInventory(player));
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

    private static ItemStack item(ItemType type, int amount) {
        return ItemStack.builder().type(type).amount(amount).build();
    }

    private void serverFinishesWhileUsing(ItemStack item, boolean using) {
        player.inventory.inventory.getInventoryStorage().setItem(Inventory.HOTBAR_OFFSET, item);
        player.packetStateData.setSlowedByUsingItem(using);
        assertEquals(using, PacketPlayerDigging.finishLegacyItemUse(player));
        assertFalse(player.packetStateData.isSlowedByUsingItem());
    }

    private void assertHolding(ItemType type, int amount) {
        assertEquals(type, player.inventory.getHeldItem().getType());
        assertEquals(amount, player.inventory.getHeldItem().getAmount());
    }

    // The apple is done, but they have already started on the potion. For the client that one is empty now
    @Test
    void theNextItemGetsFinishedInstead() {
        serverFinishesWhileUsing(item(ItemTypes.POTION, 1), true);
        assertHolding(ItemTypes.GLASS_BOTTLE, 1);
    }

    @Test
    void notUsingAnythingAnymore() {
        serverFinishesWhileUsing(item(ItemTypes.POTION, 1), false);
        assertHolding(ItemTypes.POTION, 1);
    }

    @Test
    void foodGetsOneLess() {
        serverFinishesWhileUsing(item(ItemTypes.GOLDEN_APPLE, 5), true);
        assertHolding(ItemTypes.GOLDEN_APPLE, 4);
    }

    @Test
    void blockingWithASwordOnlyStops() {
        serverFinishesWhileUsing(item(ItemTypes.DIAMOND_SWORD, 1), true);
        assertHolding(ItemTypes.DIAMOND_SWORD, 1);
    }

    @Test
    void containersStay() {
        serverFinishesWhileUsing(item(ItemTypes.MILK_BUCKET, 1), true);
        assertHolding(ItemTypes.BUCKET, 1);
        serverFinishesWhileUsing(item(ItemTypes.MUSHROOM_STEW, 1), true);
        assertHolding(ItemTypes.BOWL, 1);
    }
}
