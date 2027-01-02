package seatprobe;

import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.block.Block;
import org.bukkit.block.BlockFace;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.ArmorStand;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.plugin.java.JavaPlugin;

/** Rig only: /seatprobe sit|up <player> [GSIT or an entity type]. Sits a player down and gets them up again like a plugin does. */
public final class SeatProbe extends JavaPlugin {
    private Entity seat;
    private org.bukkit.scheduler.BukkitTask looks;

    @Override
    @SuppressWarnings("deprecation")
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        Player player = Bukkit.getPlayerExact(args[1]);
        if (player == null) return true;
        if (args[0].equals("up")) {
            final Entity old = seat;
            if (looks != null) looks.cancel();
            looks = null;
            player.leaveVehicle(); // GSit listens to the dismount event, the same way as when they sneak
            Bukkit.getScheduler().runTaskLater(this, () -> { if (old != null) old.remove(); }, 20);
            seat = null;
            say("up", player);
            return true;
        }
        if (args[2].equals("GSIT")) {
            Block below = player.getLocation().getBlock().getRelative(BlockFace.DOWN);
            try {
                Object made = Class.forName("dev.geco.gsit.api.GSitAPI").getMethod("createSeat", Block.class, LivingEntity.class).invoke(null, below, player);
                getLogger().info("PROBE gsit seat " + (made != null));
            } catch (ReflectiveOperationException e) {
                getLogger().info("PROBE gsit failed " + e + " " + e.getCause());
            }
        } else {
            Location at = player.getLocation().add(1.3, 0, 0.4);
            seat = player.getWorld().spawnEntity(at, EntityType.valueOf(args[2]));
            if (seat instanceof ArmorStand) {
                ((ArmorStand) seat).setGravity(false);
                ((ArmorStand) seat).setVisible(false);
                ((ArmorStand) seat).setSmall(true);
                ((ArmorStand) seat).setMarker(true);
            }
            seat.setPassenger(player);
        }
        say("sit " + args[2], player);
        // where the server thinks they look while they ride
        looks = Bukkit.getScheduler().runTaskTimer(this, () -> getLogger().info("PROBE yaw " + player.getName() + " " + player.getLocation().getYaw() + " riding " + player.isInsideVehicle()), 5, 8);
        return true;
    }

    private void say(String what, Player player) {
        Location at = player.getLocation();
        getLogger().info("PROBE " + what + " " + player.getName() + " riding " + player.isInsideVehicle() + " at " + at.getX() + " " + at.getY() + " " + at.getZ());
    }
}
