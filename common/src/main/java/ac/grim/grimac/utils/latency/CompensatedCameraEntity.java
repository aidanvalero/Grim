package ac.grim.grimac.utils.latency;

import ac.grim.grimac.checks.GrimProcessor;
import ac.grim.grimac.checks.type.PreViaPacketSendListener;
import ac.grim.grimac.player.GrimPlayer;
import ac.grim.grimac.utils.data.packetentity.PacketEntity;
import com.github.retrooper.packetevents.event.PacketSendEvent;
import com.github.retrooper.packetevents.protocol.packettype.PacketType;
import com.github.retrooper.packetevents.wrapper.play.server.WrapperPlayServerCamera;
import lombok.Getter;
import org.jetbrains.annotations.Contract;
import org.jetbrains.annotations.NotNull;
import org.jetbrains.annotations.Nullable;

public class CompensatedCameraEntity extends GrimProcessor implements PreViaPacketSendListener {
    private @NotNull PacketEntity camera;
    private @Nullable PacketEntity splitCamera;

    @Getter
    private boolean isSelf;

    // TEST ONLY: 2.0's version next to this one, every change logged with both answers
    private java.util.ArrayDeque<PacketEntity> old;

    private void both(String when) {
        PacketEntity self = player.compensatedEntities.self;
        boolean oldSelf = true;
        for (PacketEntity e : old) if (e != self) oldSelf = false;
        java.util.Set<PacketEntity> a = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>()), b = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
        a.addAll(old); b.addAll(java.util.Arrays.asList(getPossibilities()));
        ac.grim.grimac.utils.anticheat.LogUtil.info("CAMERA " + when + " old=" + oldSelf + " new=" + isSelf + " oldN=" + a.size() + " newN=" + b.size() + (oldSelf == isSelf && a.equals(b) ? " same" : " DIFFERENT"));
    }

    public CompensatedCameraEntity(@NotNull GrimPlayer player) {
        super(player);
        reset();
    }

    @Override
    public void onPreViaPacketSend(@NotNull PacketSendEvent event) {
        if (event.getPacketType() != PacketType.Play.Server.CAMERA) return;
        int camera = new WrapperPlayServerCamera(event).getCameraId();
        player.sendTransaction();

        player.addRealTimeTaskNow(() -> {
            PacketEntity entity = player.compensatedEntities.getEntity(camera);
            if (entity != null) old.add(entity);
            if (entity == null || entity == this.camera) { both("now-nochange"); return; }
            this.splitCamera = this.camera;
            this.camera = entity;
            update();
            both("now");
        });

        player.addRealTimeTaskNext(() -> {
            while (old.size() > 1) old.poll();
            if (old.isEmpty()) old.add(player.compensatedEntities.self);
            if (this.splitCamera == null) { both("next-nochange"); return; }
            this.splitCamera = null;
            update();
            both("next");
        });
    }

    @Contract(mutates = "this")
    public void reset() {
        this.camera = player.compensatedEntities.self;
        this.splitCamera = null;
        update();
        boolean first = old == null;
        if (first) old = new java.util.ArrayDeque<>();
        old.clear(); old.add(player.compensatedEntities.self);
        if (!first) both("reset");
    }

    public @Nullable PacketEntity getSinglePossibilityOrNull() {
        return splitCamera == null ? camera : null;
    }

    public PacketEntity[] getPossibilities() {
        return splitCamera == null
                ? new PacketEntity[] { camera }
                : new PacketEntity[] { camera, splitCamera};
    }

    @Contract(mutates = "this")
    private void update() {
        PacketEntity self = player.compensatedEntities.self;
        isSelf = camera == self && (splitCamera == null || splitCamera == self);
    }
}
