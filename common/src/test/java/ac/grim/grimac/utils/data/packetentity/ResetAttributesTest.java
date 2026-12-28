package ac.grim.grimac.utils.data.packetentity;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.attribute.Attributes;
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
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class ResetAttributesTest {
    private final GrimPlayer player = mock(GrimPlayer.class);
    private PacketEventsAPI<?> previousApi;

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

        Field sent = GrimPlayer.class.getField("lastTransactionSent");
        sent.setAccessible(true);
        sent.set(player, new AtomicInteger());
    }

    @AfterEach
    void tearDown() {
        PacketEvents.setAPI(previousApi);
    }

    @ParameterizedTest
    @CsvSource({"V_1_7_10,.5", "V_1_8,.6", "V_1_14_4,.6"})
    void speedEffectsAreGoneAndTheStepHeightStays(ClientVersion client, float stepHeight) {
        when(player.getClientVersion()).thenReturn(client);
        PacketEntitySelf self = new CompensatedEntities(player).self;
        self.getAttribute(Attributes.MOVEMENT_SPEED).orElseThrow().with(new WrapperPlayServerUpdateAttributes.Property(Attributes.MOVEMENT_SPEED, .1, new ArrayList<>(List.of(
                new WrapperPlayServerUpdateAttributes.PropertyModifier(Attributes.MOVEMENT_SPEED.getName(), .4, WrapperPlayServerUpdateAttributes.PropertyModifier.Operation.MULTIPLY_TOTAL)))));
        assertEquals(.14, self.getAttributeValue(Attributes.MOVEMENT_SPEED), 1e-6);
        assertEquals(stepHeight, self.getAttributeValue(Attributes.STEP_HEIGHT), 1e-6);

        self.resetAttributes();
        assertEquals(.1, self.getAttributeValue(Attributes.MOVEMENT_SPEED), 1e-6);
        assertEquals(stepHeight, self.getAttributeValue(Attributes.STEP_HEIGHT), 1e-6);
    }
}
