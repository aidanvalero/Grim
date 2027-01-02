package ac.grim.grimac.manager;

import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.collisions.datatypes.SimpleCollisionBox;
import ac.grim.grimac.utils.data.SetBackData;
import ac.grim.grimac.utils.data.TeleportData;
import ac.grim.grimac.utils.latency.CompensatedEntities;
import ac.grim.grimac.utils.math.Vector3dm;
import com.github.retrooper.packetevents.protocol.teleport.RelativeFlag;
import com.github.retrooper.packetevents.util.Vector3d;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.lang.reflect.Field;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class SetbackBeforeSeatTest {
    private static class SetBack extends RuntimeException {
    }

    // In between the server seating them and their client hearing about it there's nothing to set back
    @ParameterizedTest
    @CsvSource({"false, false, true", "true, false, false", "true, true, true"})
    void waitsForTheSeat(boolean seated, boolean knowsAboutIt, boolean setBack) throws ReflectiveOperationException {
        GrimPlayer player = mock(GrimPlayer.class);
        player.boundingBox = new SimpleCollisionBox(0, 64, 0, 0.6, 65.8, 0.6);
        when(player.inVehicle()).thenReturn(knowsAboutIt);
        doThrow(new SetBack()).when(player).resyncPositions(any()); // The first thing a setback does
        CompensatedEntities entities = mock(CompensatedEntities.class);
        entities.serverPlayerVehicle = seated ? 7 : null;
        set(GrimPlayer.class, player, "compensatedEntities", entities);

        SetbackTeleportUtil setbacks = new SetbackTeleportUtil(player);
        Vector3d position = new Vector3d(0.3, 64, 0.3);
        setbacks.lastKnownGoodPosition = new SetbackTeleportUtil.SetbackPosWithVector(position, new Vector3dm());
        SetBackData last = new SetBackData(new TeleportData(position, 0, 0, null, RelativeFlag.NONE, 0, 0), 0, 0, null, false, false);
        last.setComplete(true);
        set(SetbackTeleportUtil.class, setbacks, "requiredSetBack", last);

        if (setBack) assertThrows(SetBack.class, setbacks::executeForceResync);
        else assertDoesNotThrow(setbacks::executeForceResync);
    }

    private static void set(Class<?> type, Object object, String name, Object value) throws ReflectiveOperationException {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        field.set(object, value);
    }
}
