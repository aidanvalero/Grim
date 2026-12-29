package ac.grim.grimac.events.packets;

import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;

class PacketPlayerRespawnTest {

    @ParameterizedTest
    @CsvSource({
            "V_1_15_2, true, false",
            "V_1_16, true, true",
            "V_1_16, false, true",
            "V_1_19_4, false, true",
            "V_1_20, true, true",
            "V_1_20, false, false",
            "V_26_3, true, true",
            "V_26_3, false, false"
    })
    void keepsSneaking(ClientVersion client, boolean keepsTrackedData, boolean kept) {
        assertEquals(kept, PacketPlayerRespawn.keepsSneaking(client, keepsTrackedData));
    }
}
