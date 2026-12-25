package ac.grim.grimac.utils.data;

import ac.grim.grimac.utils.math.Vector3dm;

/**
 * Since 1.21.2 the client finishes interpolating a vehicle to its last position from the server after it took control
 * of it. These are the client's own values for that.
 */
public final class VehicleLerp {
    public Vector3dm position;
    public Vector3dm target;
    public int steps;
    public int ticks;

    public VehicleLerp(Vector3dm position, Vector3dm target, int steps) {
        this.position = position;
        this.target = target;
        this.steps = steps;
    }

    public void step() {
        if (steps <= 0) return;
        position = position.clone().add(target.clone().subtract(position).multiply(1D / steps));
        steps--;
    }
}
