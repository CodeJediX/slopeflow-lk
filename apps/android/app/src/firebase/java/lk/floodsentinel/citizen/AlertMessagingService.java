package lk.floodsentinel.citizen;

import android.content.Context;
import com.google.firebase.messaging.FirebaseMessaging;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;
import java.util.Map;
import org.json.JSONObject;

public final class AlertMessagingService extends FirebaseMessagingService {
    public static void refreshToken(Context context) {
        FirebaseMessaging.getInstance().getToken().addOnSuccessListener(token ->
            new Thread(() -> update(context.getApplicationContext(), token), "firebase-token").start()
        );
    }

    private static void update(Context context, String token) {
        CitizenStore store = new CitizenStore(context);
        store.pushToken(token);
        if (!store.registered()) return;
        try {
            store.object("/api/citizens/me/push-token", new JSONObject().put("push_token", token), true);
        } catch (Exception ignored) { /* The app retries the token update when reopened. */ }
    }

    @Override public void onNewToken(String token) { update(this, token); }

    @Override public void onMessageReceived(RemoteMessage message) {
        Map<String, String> data = message.getData();
        try {
            AlertInbox.accept(this, new CitizenStore(this), new JSONObject(data),
                    data.get("user_id"), Integer.parseInt(data.get("location_revision")));
        } catch (Exception ignored) { /* Inbox sync recovers valid messages missed by push. */ }
    }
}
