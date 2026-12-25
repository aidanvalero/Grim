package ac.grim.grimac.utils.data;

import ac.grim.grimac.utils.math.Vector3dm;
import org.jetbrains.annotations.Nullable;

/**
 * Since 1.21.2 the client finishes interpolating a vehicle to its last position from the server after it took control
 * of it. These are the client's own values for that.
 */
public final class VehicleLerp {
    public Vector3dm position;
    public Vector3dm target;
    // Where the last step put it, before it moved by itself
    public @Nullable Vector3dm lastPosition;
    public int steps;
    public int hiddenTicksLeft;
    public final boolean onGround;

    public VehicleLerp(Vector3dm position, Vector3dm target, int steps, boolean onGround) {
        this.position = position;
        this.target = target;
        this.steps = steps;
        this.hiddenTicksLeft = Math.max(steps, 3);
        this.onGround = onGround;
    }

    public void step() {
        if (steps <= 0) return;
        position = position.clone().add(target.clone().subtract(position).multiply(1D / steps));
        steps--;
    }
}
