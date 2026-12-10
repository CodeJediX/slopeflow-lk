package lk.floodsentinel.citizen;

import android.app.Notification;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

public final class DemoWatchService extends Service {
    static boolean running;
    private ScheduledExecutorService scheduler;

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        CitizenStore store = new CitizenStore(this);
        AlertInbox.createChannels(this);
        startForeground(7000, new Notification.Builder(this, AlertInbox.DRILL_CHANNEL)
                .setSmallIcon(R.drawable.ic_alert).setContentTitle(getString(R.string.app_name) + " drill monitoring")
                .setContentText("Listening for test alerts in your registered town")
                .setContentIntent(AlertInbox.openApp(this)).setOngoing(true).build());
        if (!store.demoWatching() || !store.registered()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        running = true;
        if (scheduler == null) {
            scheduler = Executors.newSingleThreadScheduledExecutor();
            scheduler.scheduleWithFixedDelay(() -> {
                try { AlertInbox.sync(getApplicationContext(), store); }
                catch (Exception ignored) { /* Retry while the user keeps the drill service active. */ }
            }, 0, BuildConfig.HOSTED_BUILD ? 5 : 2, TimeUnit.SECONDS);
        }
        return START_NOT_STICKY;
    }

    @Override public void onTimeout(int startId, int fgsType) { stopSelf(); }
    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public void onDestroy() {
        running = false;
        CriticalAlarm.stop();
        if (scheduler != null) scheduler.shutdownNow();
        new CitizenStore(this).demoWatching(false);
        super.onDestroy();
    }
}
