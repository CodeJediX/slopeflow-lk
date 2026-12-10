package lk.floodsentinel.citizen;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class CitizenStore {
    private static final int RESPONSE_LIMIT = 512 * 1024;
    private final SharedPreferences prefs;

    CitizenStore(Context context) {
        prefs = context.getSharedPreferences("citizen", Context.MODE_PRIVATE);
    }

    String backend() {
        String fallback = BuildConfig.DEFAULT_BACKEND;
        if (fallback.isEmpty() && BuildConfig.DEBUG && (Build.FINGERPRINT.startsWith("generic")
                || Build.PRODUCT.startsWith("sdk") || Build.MODEL.contains("sdk"))) {
            fallback = "http://10.0.2.2:8000";
        }
        return prefs.getString("backend", fallback);
    }

    static String normalizeBackend(String input) {
        URI uri = URI.create(input.trim());
        String host = uri.getHost();
        boolean https = "https".equalsIgnoreCase(uri.getScheme());
        boolean localDemo = BuildConfig.DEBUG && !BuildConfig.HOSTED_BUILD && "http".equalsIgnoreCase(uri.getScheme())
                && host != null && (host.equals("localhost") || host.endsWith(".local")
                || host.matches("127\\..+|10\\..+|192\\.168\\..+|172\\.(1[6-9]|2[0-9]|3[01])\\..+"));
        if ((!https && !localDemo) || host == null || uri.getUserInfo() != null
                || uri.getQuery() != null || uri.getFragment() != null
                || !(uri.getPath().isEmpty() || uri.getPath().equals("/"))) {
            throw new IllegalArgumentException("Enter an HTTPS backend origin or a local demo address.");
        }
        return uri.getScheme().toLowerCase() + "://" + uri.getAuthority();
    }

    synchronized void setBackend(String backend) {
        if (backend.equals(backend())) return;
        resetRegistration(prefs.edit()).putString("backend", backend).commit();
    }

    synchronized boolean applyHostedOrigin() {
        String origin = BuildConfig.DEFAULT_BACKEND;
        if (!BuildConfig.HOSTED_BUILD || origin.equals(prefs.getString("applied_hosted_origin", ""))) return false;
        boolean changed = !origin.equals(prefs.getString("backend", ""));
        SharedPreferences.Editor update = prefs.edit().putString("applied_hosted_origin", origin);
        if (changed) resetRegistration(update).putString("backend", origin);
        update.commit();
        return changed;
    }

    private static SharedPreferences.Editor resetRegistration(SharedPreferences.Editor update) {
        return update.remove("installation").remove("district").remove("town").remove("user_id")
                .remove("inbox").remove("cursor").remove("revision").remove("pending");
    }

    String name() { return prefs.getString("name", ""); }
    String district() { return prefs.getString("district", ""); }
    String town() { return prefs.getString("town", ""); }
    String user() { return prefs.getString("user_id", ""); }
    int revision() { return prefs.getInt("revision", 0); }
    boolean pending() { return prefs.getBoolean("pending", false); }
    boolean registered() { return revision() > 0 && !pending(); }
    String pushToken() { return prefs.getString("push", ""); }
    long cursor() { return prefs.getLong("cursor", 0); }
    void cursor(long value) { prefs.edit().putLong("cursor", value).apply(); }
    boolean demoWatching() { return prefs.getBoolean("demo_watch", false); }
    void demoWatching(boolean value) { prefs.edit().putBoolean("demo_watch", value).apply(); }

    void pushToken(String value) { prefs.edit().putString("push", value).commit(); }

    synchronized String installation() {
        String value = prefs.getString("installation", "");
        if (!value.isEmpty()) return value;
        byte[] random = new byte[32];
        new SecureRandom().nextBytes(random);
        StringBuilder result = new StringBuilder(64);
        for (byte b : random) result.append(Character.forDigit((b >>> 4) & 15, 16)).append(Character.forDigit(b & 15, 16));
        value = result.toString();
        prefs.edit().putString("installation", value).commit();
        return value;
    }

    JSONArray inbox() {
        try { return new JSONArray(prefs.getString("inbox", "[]")); }
        catch (JSONException error) { return new JSONArray(); }
    }

    void inbox(JSONArray items) { prefs.edit().putString("inbox", items.toString()).apply(); }

    void pending(boolean value) { prefs.edit().putBoolean("pending", value).commit(); }

    void applyRegistration(JSONObject profile) throws JSONException {
        int nextRevision = profile.getInt("location_revision");
        SharedPreferences.Editor editor = prefs.edit();
        if (nextRevision != revision() || !profile.getString("user_id").equals(user())) {
            editor.remove("inbox").remove("cursor");
        }
        editor.putString("name", profile.getString("name")).putString("district", profile.getString("district"))
                .putString("town", profile.getString("town")).putString("user_id", profile.getString("user_id"))
                .putInt("revision", nextRevision).putBoolean("pending", false).commit();
    }

    JSONObject profilePayload(String name, String district, String town) throws JSONException {
        return new JSONObject().put("name", name).put("district", district).put("town", town)
                .put("push_token", pushToken().isEmpty() ? JSONObject.NULL : pushToken());
    }

    JSONObject object(String path, JSONObject body, boolean privateRoute) throws Exception {
        return new JSONObject(request(path, body, privateRoute));
    }

    JSONArray coverage() throws Exception { return new JSONArray(request("/api/coverage", null, false)); }

    private String request(String path, JSONObject body, boolean privateRoute) throws Exception {
        String base = backend();
        if (base.isEmpty()) throw new IOException("Set the backend address to load the covered towns.");
        HttpURLConnection connection = (HttpURLConnection) new URL(base + path).openConnection();
        try {
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(4000);
            connection.setReadTimeout(4000);
            connection.setRequestProperty("Accept", "application/json");
            if (privateRoute) connection.setRequestProperty("Authorization", "Bearer " + installation());
            if (body != null) {
                connection.setRequestMethod("POST");
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                try (var output = connection.getOutputStream()) {
                    output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int code = connection.getResponseCode();
            if (code < 200 || code >= 300) {
                if (code == 409) throw new IOException("This location could not be registered. Check covered towns.");
                throw new IOException("The backend returned HTTP " + code + ".");
            }
            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream data = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[4096];
                for (int size; (size = input.read(buffer)) != -1;) {
                    if (data.size() + size > RESPONSE_LIMIT) throw new IOException("The backend response is too large.");
                    data.write(buffer, 0, size);
                }
                return new String(data.toByteArray(), StandardCharsets.UTF_8);
            }
        } finally {
            connection.disconnect();
        }
    }
}
