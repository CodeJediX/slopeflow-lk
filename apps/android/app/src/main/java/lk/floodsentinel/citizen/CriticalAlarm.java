package lk.floodsentinel.citizen;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.os.Handler;
import android.os.Looper;

public final class CriticalAlarm extends BroadcastReceiver {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final Runnable TIMEOUT = CriticalAlarm::release;
    private static MediaPlayer player;

    static boolean sounding() { return player != null; }

    static void start(Context context) {
        Context app = context.getApplicationContext();
        MAIN.post(() -> {
            release();
            try {
                player = new MediaPlayer();
                player.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
                player.setDataSource(app, RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM));
                player.setLooping(true);
                player.setOnErrorListener((source, what, extra) -> {
                    if (player == source) release();
                    return true;
                });
                player.setOnPreparedListener(source -> {
                    if (player == source) source.start();
                });
                MAIN.postDelayed(TIMEOUT, 60_000);
                player.prepareAsync();
            } catch (Exception ignored) { release(); }
        });
    }

    private static void release() {
        MAIN.removeCallbacks(TIMEOUT);
        if (player != null) {
            player.release();
            player = null;
        }
    }

    static void stop() { MAIN.post(CriticalAlarm::release); }

    @Override public void onReceive(Context context, Intent intent) { stop(); }
}
