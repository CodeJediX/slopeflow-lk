package lk.floodsentinel.citizen;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import java.util.ArrayList;
import java.util.Comparator;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class AlertInbox {
    static final String DRILL_CHANNEL = "demo_watch";
    private static final String CRITICAL = "critical_alarm";
    private static final String MODERATE = "moderate_warning";

    static void createChannels(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel critical = new NotificationChannel(CRITICAL, "Critical warnings", NotificationManager.IMPORTANCE_HIGH);
        critical.setSound(null, null);
        manager.createNotificationChannel(critical);
        manager.createNotificationChannel(new NotificationChannel(MODERATE, "Moderate warnings", NotificationManager.IMPORTANCE_HIGH));
        manager.createNotificationChannel(new NotificationChannel(DRILL_CHANNEL, "Drill background connection", NotificationManager.IMPORTANCE_LOW));
    }

    static PendingIntent openApp(Context context) {
        Intent intent = new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return PendingIntent.getActivity(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static synchronized void clearDisplayed(Context context) {
        CriticalAlarm.stop();
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        for (var current : manager.getActiveNotifications()) {
            if ("alert".equals(current.getTag())) manager.cancel(current.getTag(), current.getId());
        }
    }

    static synchronized void beginChange(Context context, CitizenStore store) {
        store.pending(true);
        clearDisplayed(context);
    }

    static synchronized void finishChange(CitizenStore store, JSONObject profile) throws JSONException {
        store.applyRegistration(profile);
    }

    static void sync(Context context, CitizenStore store) throws Exception {
        if (!store.registered()) return;
        String user = store.user();
        int revision = store.revision();
        long cursor = store.cursor();
        for (int page = 0; page < 5; page++) {
            JSONObject response = store.object("/api/citizens/me/alerts?after=" + cursor, null, true);
            synchronized (AlertInbox.class) {
                if (!store.registered() || !store.user().equals(user) || revision != store.revision()
                        || response.getInt("location_revision") != revision) return;
                JSONArray messages = response.getJSONArray("alerts");
                for (int index = 0; index < messages.length(); index++) {
                    JSONObject message = messages.getJSONObject(index);
                    accept(context, store, message, user, revision);
                    cursor = Math.max(cursor, message.getLong("alert_id"));
                }
                store.cursor(Math.max(cursor, store.cursor()));
                if (messages.length() < 100) return;
            }
        }
    }

    static synchronized void accept(Context context, CitizenStore store, JSONObject alert, String user, int revision)
            throws JSONException {
        if (!store.registered() || !store.user().equals(user) || store.revision() != revision
                || !store.district().equals(alert.optString("district")) || !store.town().equals(alert.optString("town"))) return;
        long id = alert.getLong("alert_id");
        JSONArray stored = store.inbox();
        ArrayList<JSONObject> items = new ArrayList<>();
        for (int index = 0; index < stored.length(); index++) {
            JSONObject existing = stored.getJSONObject(index);
            if (existing.getLong("alert_id") == id) return;
            items.add(existing);
        }
        items.add(alert);
        items.sort(Comparator.comparingLong((JSONObject item) -> item.optLong("alert_id")).reversed());
        store.inbox(new JSONArray(items.subList(0, Math.min(75, items.size()))));
        double ageSeconds = System.currentTimeMillis() / 1000.0 - alert.getDouble("created_at");
        if (ageSeconds > 3600 || (Build.VERSION.SDK_INT >= 33 && context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED)) return;
        createChannels(context);
        boolean critical = "CRITICAL".equals(alert.getString("severity"));
        Notification.Builder notification = new Notification.Builder(context, critical ? CRITICAL : MODERATE)
                .setSmallIcon(R.drawable.ic_alert).setContentTitle(alert.getString("title"))
                .setContentText(alert.getString("message"))
                .setStyle(new Notification.BigTextStyle().bigText(alert.getString("message")))
                .setSubText(alert.getString("town") + " · " + alert.getString("severity"))
                .setShowWhen(true).setWhen((long) (alert.getDouble("created_at") * 1000))
                .setCategory(Notification.CATEGORY_EVENT).setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true).setContentIntent(openApp(context));
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (critical) {
            var stop = PendingIntent.getBroadcast(context, 0, new Intent(context, CriticalAlarm.class),
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            notification.addAction(new Notification.Action.Builder(null, "Stop alarm", stop).build());
            if (manager.getNotificationChannel(CRITICAL).getImportance() != NotificationManager.IMPORTANCE_NONE)
                CriticalAlarm.start(context);
        }
        manager.notify("alert", Long.hashCode(id), notification.build());
    }
}
