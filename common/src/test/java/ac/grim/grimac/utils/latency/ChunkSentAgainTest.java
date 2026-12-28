package ac.grim.grimac.utils.latency;

import ac.grim.grimac.events.packets.worldreader.PacketWorldReaderEight;
import ac.grim.grimac.manager.SetbackTeleportUtil;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.predictionengine.blockeffects.CompensatedGeysers;
import ac.grim.grimac.utils.chunks.Column;
import com.github.retrooper.packetevents.PacketEvents;
import com.github.retrooper.packetevents.PacketEventsAPI;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.manager.server.ServerManager;
import com.github.retrooper.packetevents.manager.server.ServerVersion;
import com.github.retrooper.packetevents.netty.buffer.ByteBufHelper;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.protocol.player.ClientVersion;
import com.github.retrooper.packetevents.protocol.player.User;
import com.github.retrooper.packetevents.protocol.world.chunk.BaseChunk;
import com.github.retrooper.packetevents.settings.PacketEventsSettings;
import com.github.retrooper.packetevents.util.LogManager;
import io.github.retrooper.packetevents.impl.netty.NettyManagerImpl;
import io.netty.buffer.ByteBuf;
import io.netty.buffer.Unpooled;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class ChunkSentAgainTest {
    private final GrimPlayer player = mock(GrimPlayer.class);
    private final AtomicInteger sent = new AtomicInteger();
    private final AtomicInteger received = new AtomicInteger();
    private PacketEventsAPI<?> previousApi;
    private SetbackTeleportUtil teleports;
    private CompensatedWorld world;

    @BeforeEach
    void setUp() throws ReflectiveOperationException {
        previousApi = PacketEvents.getAPI();
        PacketEventsAPI<?> api = mock(PacketEventsAPI.class);
        ServerManager server = mock(ServerManager.class);
        when(api.getNettyManager()).thenReturn(new NettyManagerImpl());
        when(api.getServerManager()).thenReturn(server);
        when(api.getSettings()).thenReturn(new PacketEventsSettings());
        when(api.getLogManager()).thenReturn(mock(LogManager.class));
        when(server.getVersion()).thenReturn(ServerVersion.V_26_3);
        PacketEvents.setAPI(api);

        when(player.getClientVersion()).thenReturn(ClientVersion.V_26_3);
        set("lastTransactionSent", sent);
        set("lastTransactionReceived", received);
        set("compensatedGeysers", mock(CompensatedGeysers.class));
        set("latencyUtils", new LatencyUtils(player));
        set("compensatedWorld", world = new CompensatedWorld(player));
        teleports = new SetbackTeleportUtil(player);
        teleports.hasAcceptedSpawnTeleport = true;
        when(player.getSetbackTeleportUtil()).thenReturn(teleports);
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

    private BaseChunk[] sendChunkBehind(int transaction) {
        sent.set(transaction);
        BaseChunk[] sections = new BaseChunk[24];
        world.addToCache(new Column(0, 0, sections, new long[sections.length], transaction), 0, 0, null);
        return sections;
    }

    private void answer(int transaction) {
        received.set(transaction);
        player.latencyUtils.handleNettySyncTransaction(transaction);
    }

    @Test
    void loadedWithTheAnswerAfterTheFirstOne() {
        sendChunkBehind(5);
        assertTrue(teleports.insideUnloadedChunk());
        answer(5); // the chunk comes right after this one, they can still be waiting for it
        assertTrue(teleports.insideUnloadedChunk());
        answer(6);
        assertFalse(teleports.insideUnloadedChunk());
    }

    @Test
    void staysLoadedWhenItsSentAgain() {
        sendChunkBehind(5);
        answer(6);
        BaseChunk[] changed = sendChunkBehind(9);
        assertNotSame(changed, world.getChunk(0, 0).chunks());
        assertFalse(teleports.insideUnloadedChunk());
        answer(9);
        assertSame(changed, world.getChunk(0, 0).chunks());
        assertFalse(teleports.insideUnloadedChunk());
    }

    // PacketPlayOutMapChunk(chunk, true, 0)
    @Test
    void theWay18UnloadsThem() {
        sendChunkBehind(5);
        answer(6);
        ByteBuf packet = Unpooled.buffer().writeInt(0).writeInt(0).writeBoolean(true).writeShort(0);
        ByteBufHelper.writeVarInt(packet, 256);
        packet.writeZero(256);
        PacketSendEvent event = mock(PacketSendEvent.class);
        when(event.getUser()).thenReturn(mock(User.class));
        when(event.getServerVersion()).thenReturn(ServerVersion.V_1_8_8);
        when(event.getPacketType()).thenReturn(PacketType.Play.Server.CHUNK_DATA);
        when(event.getByteBuf()).thenReturn(packet);
        sent.set(9);
        new PacketWorldReaderEight().handleMapChunk(player, event);
        assertNotNull(world.getChunk(0, 0));
        answer(9);
        assertNull(world.getChunk(0, 0));
        assertTrue(teleports.insideUnloadedChunk());
    }

    // When they change worlds the unload comes before the respawn
    @Test
    void staysLoadedUntilTheyGetTheUnload() {
        sendChunkBehind(5);
        answer(6);
        sent.set(9);
        doAnswer(invocation -> sent.incrementAndGet()).when(player).sendTransaction();
        new PacketWorldReaderEight().unloadChunk(player, 0, 0);
        answer(9);
        assertFalse(teleports.insideUnloadedChunk());
        answer(10);
        assertTrue(teleports.insideUnloadedChunk());
    }

    @Test
    void unloadedOnesHaveToLoadAgain() {
        sendChunkBehind(5);
        answer(6);
        world.removeChunkLater(0, 0);
        sendChunkBehind(9);
        answer(9);
        assertTrue(teleports.insideUnloadedChunk());
        answer(10);
        assertFalse(teleports.insideUnloadedChunk());
    }
}
