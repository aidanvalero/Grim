package ac.grim.grimac.events.packets;

import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;

class PacketPlayerRespawnTest {

    @ParameterizedTest
    @CsvSource({
            // New attributes in the new world. #2145
            "V_1_8, V_1_8_8, 0, false",
            "V_1_14_4, V_1_8_8, 0, false",
            "V_1_14_4, V_1_15_2, 0, false",
            // ViaBackwards sends them again if the server keeps them
            "V_1_8, V_1_21_11, 1, true",
            "V_1_8, V_1_21_11, 2, false",
            // Copied every time
            "V_1_15, V_1_8_8, 0, true",
            "V_1_15_2, V_1_21_11, 0, true",
            // What the server's version does
            "V_1_16, V_1_14_4, 0, false",
            "V_1_16, V_1_15_2, 0, true",
            "V_1_21_11, V_1_15_2, 0, true",
            "V_1_21_11, V_1_21_11, 0, false",
            "V_1_21_11, V_1_21_11, 3, true"
    })
    void keepsAttributes(ClientVersion client, ServerVersion server, byte keptData, boolean kept) {
        assertEquals(kept, PacketPlayerRespawn.keepsAttributes(client, server, keptData));
    }

    @ParameterizedTest
    @CsvSource({"V_1_8_8, 0, true", "V_1_15_2, 0, true", "V_1_21_11, 1, false", "V_1_21_11, 2, true"})
    void keepsTrackedData(ServerVersion server, byte keptData, boolean kept) {
        assertEquals(kept, PacketPlayerRespawn.keepsTrackedData(server, keptData));
    }
}
