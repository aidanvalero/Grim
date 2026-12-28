package ac.grim.grimac.utils.data.packetentity;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.latency.CompensatedInventory;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.attribute.Attribute;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
import com.github.retrooper.packetevents.protocol.item.ItemStack;
import com.github.retrooper.packetevents.protocol.item.enchantment.type.EnchantmentTypes;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerUpdateAttributes;
import io.github.retrooper.packetevents.impl.netty.NettyManagerImpl;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.*;

class PacketEntitySelfTest {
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
        when(server.getVersion()).thenReturn(ServerVersion.V_1_18_2);
        PacketEvents.setAPI(api);

        ItemStack boots = mock(ItemStack.class);
        when(boots.getEnchantmentLevel(EnchantmentTypes.DEPTH_STRIDER)).thenReturn(3);
        ItemStack leggings = mock(ItemStack.class);
        when(leggings.getEnchantmentLevel(EnchantmentTypes.SWIFT_SNEAK)).thenReturn(3);
        CompensatedInventory inventory = mock(CompensatedInventory.class);
        when(inventory.getHelmet()).thenReturn(ItemStack.EMPTY);
        when(inventory.getChestplate()).thenReturn(ItemStack.EMPTY);
        when(inventory.getLeggings()).thenReturn(leggings);
        when(inventory.getBoots()).thenReturn(boots);
        set("inventory", inventory);
        set("lastTransactionSent", new AtomicInteger());
    }

    private void set(String name, Object value) throws ReflectiveOperationException {
        Field field = GrimPlayer.class.getField(name);
        field.setAccessible(true);
        field.set(player, value);
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    private static void send(CompensatedEntities entities, Attribute attribute, double base, double enchantment) {
        List<WrapperPlayServerUpdateAttributes.PropertyModifier> modifiers = new ArrayList<>(List.of(new WrapperPlayServerUpdateAttributes.PropertyModifier(
                attribute.getName(), enchantment, WrapperPlayServerUpdateAttributes.PropertyModifier.Operation.ADDITION)));
        entities.updateAttributes(0, List.of(new WrapperPlayServerUpdateAttributes.Property(attribute, base, modifiers)));
    }

    // On a 1.18.2 server. 1.21+ clients only have what ViaVersion told them, and it doesn't when they join
    @ParameterizedTest
    @CsvSource({"V_1_20,3,.75,3,.75", "V_1_21,0,.3,1,.75", "V_26_3,0,.3,1,.75"})
    void enchantmentsCountOnceTheClientHasThem(ClientVersion client, float depthStrider, float swiftSneak, float depthStriderSent, float swiftSneakSent) throws ReflectiveOperationException {
        when(player.getClientVersion()).thenReturn(client);
        CompensatedEntities entities = new CompensatedEntities(player);
        set("compensatedEntities", entities);
        assertEquals(depthStrider, entities.self.getAttributeValue(Attributes.WATER_MOVEMENT_EFFICIENCY), 1e-6);
        assertEquals(swiftSneak, entities.self.getAttributeValue(Attributes.SNEAKING_SPEED), 1e-6);

        send(entities, Attributes.WATER_MOVEMENT_EFFICIENCY, 0, 1);
        send(entities, Attributes.SNEAKING_SPEED, .3, .45);
        assertEquals(depthStriderSent, entities.self.getAttributeValue(Attributes.WATER_MOVEMENT_EFFICIENCY), 1e-6);
        assertEquals(swiftSneakSent, entities.self.getAttributeValue(Attributes.SNEAKING_SPEED), 1e-6);
    }
}
