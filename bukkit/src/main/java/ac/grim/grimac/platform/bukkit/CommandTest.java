package ac.grim.grimac.platform.bukkit;

import com.destroystokyo.paper.event.server.AsyncTabCompleteEvent;
import org.bukkit.Bukkit;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.plugin.Plugin;

// Test only: once two players are on, one of them and the console run every command that takes a player
public final class CommandTest {
    private static int step = -1, waited;

    public static void start(Plugin plugin) {
        Bukkit.getScheduler().runTaskTimer(plugin, () -> {
            Player one = Bukkit.getPlayerExact("AidanFuzz1"), two = Bukkit.getPlayerExact("AidanFuzz2");
            // The rig sets everybody to survival right after they join
            if (one == null || two == null || step > 12 || waited++ < 40) return;
            CommandSender console = Bukkit.getConsoleSender();
            say(plugin, "step " + ++step + " AidanFuzz1 is in " + one.getGameMode() + ", " + Math.round(one.getLocation().distance(two.getLocation())) + " blocks from AidanFuzz2");
            switch (step) {
                case 0 -> one.setOp(true);
                case 1 -> run(plugin, one, "grim spectate AidanFuzz2");
                case 2 -> run(plugin, one, "grim stopspectating");
                case 3 -> run(plugin, console, "grim profile AidanFuzz2");
                case 4 -> run(plugin, console, "grim profile aidanfuzz2");
                case 5 -> run(plugin, console, "grim profile @a[name=AidanFuzz2]");
                case 6 -> run(plugin, console, "grim profile Nobody");
                case 7 -> run(plugin, console, "grim consoledebug AidanFuzz2");
                case 8 -> run(plugin, console, "grim consoledebug AidanFuzz2");
                case 9 -> run(plugin, one, "grim debug AidanFuzz2");
                case 10 -> run(plugin, one, "grim debug AidanFuzz2");
                case 11 -> {
                    say(plugin, "tab /grim spec: " + Bukkit.getCommandMap().tabComplete(one, "grim spec"));
                    say(plugin, "tab /grim spectate Aid: " + Bukkit.getCommandMap().tabComplete(one, "grim spectate Aid"));
                    Bukkit.getScheduler().runTaskAsynchronously(plugin, () -> {
                        AsyncTabCompleteEvent event = new AsyncTabCompleteEvent(one, "/grim spectate Aid", true, null);
                        event.callEvent();
                        say(plugin, "async tab /grim spectate Aid: handled " + event.isHandled() + " " + event.getCompletions());
                    });
                }
                case 12 -> one.setOp(false);
            }
        }, 40, 10);
    }

    private static void run(Plugin plugin, CommandSender sender, String command) {
        boolean known = Bukkit.dispatchCommand(sender, command);
        say(plugin, sender.getName() + " ran /" + command + ": " + known);
    }

    private static void say(Plugin plugin, String what) {
        plugin.getLogger().info("CMDTEST " + what);
    }
}
