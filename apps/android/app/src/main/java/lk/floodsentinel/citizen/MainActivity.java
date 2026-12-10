package lk.floodsentinel.citizen;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.text.InputType;
import android.view.View;
import android.view.Gravity;
import android.view.WindowInsets;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final int INK = 0xff152c45;
    private static final int MUTED = 0xff4a6177;
    private static final int SURFACE = 0xffedf3f9;
    private static final int ACCENT = 0xff185789;
    private static final int OUTLINE = 0xffbdcddd;
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("d MMM, h:mm a", Locale.ENGLISH)
            .withZone(ZoneId.of("Asia/Colombo"));

    private final Handler handler = new Handler();
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private CitizenStore store;
    private LinearLayout root;
    private LinearLayout cards;
    private TextView status;
    private boolean showingInbox;
    private boolean active;
    private boolean locationLoading;
    private boolean saving;
    private boolean pollInProgress;
    private int renders;
    private String renderedInbox;
    private final Runnable sync = new Runnable() {
        @Override public void run() {
            if (!active) return;
            if (showingInbox && !pollInProgress) refreshAlerts();
            handler.postDelayed(this, BuildConfig.HOSTED_BUILD ? 4500 : 2400);
        }
    };

    @Override public void onCreate(Bundle state) {
        setTheme(R.style.AppTheme);
        super.onCreate(state);
        store = new CitizenStore(this);
        if (store.applyHostedOrigin()) AlertInbox.clearDisplayed(this);
        if (!DemoWatchService.running) store.demoWatching(false);
        AlertInbox.createChannels(this);
        if (BuildConfig.FIREBASE_ENABLED) {
            try {
                Class.forName("lk.floodsentinel.citizen.AlertMessagingService")
                        .getMethod("refreshToken", android.content.Context.class).invoke(null, this);
            } catch (ReflectiveOperationException error) {
                android.util.Log.w("SlopeFlowLK", "Firebase initialization unavailable", error);
            }
        }
        if (store.registered()) showInbox();
        else showOnboarding();
    }

    @Override protected void onResume() {
        super.onResume();
        active = true;
        handler.post(sync);
    }

    @Override protected void onPause() {
        active = false;
        handler.removeCallbacks(sync);
        super.onPause();
    }

    @Override protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        work.shutdownNow();
        super.onDestroy();
    }

    private int dp(float value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private GradientDrawable background(int color, int radius) {
        GradientDrawable fill = new GradientDrawable();
        fill.setColor(color);
        fill.setCornerRadius(dp(radius));
        return fill;
    }

    private GradientDrawable outline(int color, int stroke, int radius) {
        GradientDrawable fill = background(color, radius);
        fill.setStroke(dp(1), stroke);
        return fill;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView item = new TextView(this);
        item.setText(value);
        item.setTextSize(size);
        item.setTextColor(color);
        item.setLineSpacing(dp(3), 1);
        if (bold) item.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return item;
    }

    private void append(LinearLayout parent, View child, int top) {
        LinearLayout.LayoutParams position = new LinearLayout.LayoutParams(-1, -2);
        position.topMargin = dp(top);
        parent.addView(child, position);
    }

    private Button button(String caption, boolean primary, View.OnClickListener action) {
        Button view = new Button(this);
        view.setText(caption);
        view.setAllCaps(false);
        view.setTextColor(primary ? Color.WHITE : ACCENT);
        GradientDrawable fill = primary ? background(ACCENT, 9) : outline(0xffe3edf7, OUTLINE, 9);
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(primary ? 0x40ffffff : 0x24185789), fill, null));
        view.setStateListAnimator(null);
        view.setMinHeight(dp(48));
        view.setPadding(dp(13), dp(9), dp(13), dp(9));
        view.setOnClickListener(action);
        return view;
    }

    private EditText edit(String value, String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setTextColor(INK);
        field.setText(value);
        field.setHint(hint);
        field.setTextSize(16);
        field.setPadding(dp(12), 0, dp(12), 0);
        field.setMinHeight(dp(50));
        field.setBackground(outline(Color.WHITE, OUTLINE, 8));
        field.setOnFocusChangeListener((view, focused) ->
                field.setBackground(outline(Color.WHITE, focused ? ACCENT : OUTLINE, 8)));
        return field;
    }

    private void label(String value, View view) {
        TextView label = text(value, 14, INK, true);
        view.setId(View.generateViewId());
        label.setLabelFor(view.getId());
        append(root, label, 14);
        append(root, view, 6);
    }

    private int page(String title, String detail) {
        int screen = ++renders;
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(SURFACE);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(24), dp(24), dp(24), dp(32));
        if (Build.VERSION.SDK_INT >= 30) {
            scroll.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets edges = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                scroll.setPadding(edges.left, edges.top, edges.right, edges.bottom);
                return insets;
            });
        }
        scroll.addView(root);
        setContentView(scroll);
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(16), dp(16), dp(16), dp(17));
        GradientDrawable banner = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{0xff10263d, 0xff193955});
        banner.setCornerRadius(dp(14));
        header.setBackground(banner);
        LinearLayout identity = new LinearLayout(this);
        identity.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.ic_slopeflow);
        logo.setScaleType(ImageView.ScaleType.FIT_XY);
        logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams logoSpace = new LinearLayout.LayoutParams(dp(83), dp(83));
        logoSpace.setMarginEnd(dp(10));
        identity.addView(logo, logoSpace);
        TextView product = text(getString(R.string.app_name), 18, 0xffcce8fe, true);
        identity.addView(product);
        append(header, identity, 0);
        TextView heading = text(title, 31, Color.WHITE, true);
        if (Build.VERSION.SDK_INT >= 28) heading.setAccessibilityHeading(true);
        append(header, heading, 7);
        append(header, text(detail, 15, 0xffdce9f6, false), 6);
        append(root, header, 0);
        status = text("", 14, MUTED, false);
        status.setVisibility(View.GONE);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        return screen;
    }

    private void setStatus(String message) {
        status.setText(message);
        status.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private Spinner spinner(String purpose) {
        Spinner field = new Spinner(this, Spinner.MODE_DROPDOWN);
        field.setContentDescription(purpose);
        field.setMinimumHeight(dp(50));
        return field;
    }

    private void choices(Spinner spinner, ArrayList<String> values, String selected) {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, values);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        int current = values.indexOf(selected);
        if (current >= 0) spinner.setSelection(current);
    }

    private void showOnboarding() {
        showingInbox = false;
        int screen = page("Your warning area", "Receive flood and landslide alerts for one covered town.");
        EditText name = edit(store.name(), "Full name");
        name.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        Spinner district = spinner("District");
        Spinner town = spinner("Town or city");
        label("Name", name);
        label("District", district);
        label("Town or city", town);
        append(root, status, 12);
        Button retry = button("Retry loading towns", false, view -> showOnboarding());
        retry.setVisibility(View.GONE);
        append(root, retry, 8);
        Button save = button("Save warning area", true, view -> saveProfile(screen, name, district, town));
        save.setEnabled(false);
        append(root, save, 12);
        append(root, button("Backend connection", false, view -> connectionDialog()), 8);
        if (store.registered()) append(root, button("Back to alerts", false, view -> showInbox()), 8);
        append(root, text(getString(R.string.technology_credit), 12, MUTED, false), 18);
        if (store.pending()) setStatus("Confirm your warning area to resume delivery.");
        if (store.backend().isEmpty()) {
            setStatus("Connect to the backend to load covered towns.");
            return;
        }
        locationLoading = true;
        setStatus("Loading covered towns…");
        work.execute(() -> {
            try {
                JSONArray coverage = store.coverage();
                runOnUiThread(() -> {
                    if (screen != renders) return;
                    locationLoading = false;
                    ArrayList<String> districts = new ArrayList<>();
                    districts.add("Select district");
                    for (int i = 0; i < coverage.length(); i++) districts.add(coverage.optJSONObject(i).optString("district"));
                    choices(district, districts, store.district());
                    district.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                        @Override public void onNothingSelected(AdapterView<?> parent) { save.setEnabled(false); }
                        @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                            ArrayList<String> towns = new ArrayList<>();
                            towns.add("Select town");
                            if (position > 0) {
                                JSONArray covered = coverage.optJSONObject(position - 1).optJSONArray("towns");
                                for (int i = 0; i < covered.length(); i++) towns.add(covered.optString(i));
                            }
                            choices(town, towns, store.town());
                            save.setEnabled(position > 0);
                        }
                    });
                    setStatus(coverage.length() == 0 ? "This backend has no covered towns."
                            : store.pending() ? "Confirm your warning area to resume delivery." : "");
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (screen != renders) return;
                    locationLoading = false;
                    setStatus("Could not load towns. Check the backend connection.");
                    retry.setVisibility(View.VISIBLE);
                });
            }
        });
    }

    private void saveProfile(int screen, EditText field, Spinner district, Spinner town) {
        if (saving || locationLoading) return;
        String name = field.getText().toString().trim();
        if (name.isEmpty() || name.length() > 100 || district.getSelectedItemPosition() < 1 || town.getSelectedItemPosition() < 1) {
            setStatus("Enter a name and select a district and town.");
            return;
        }
        String selectedDistrict = district.getSelectedItem().toString();
        String selectedTown = town.getSelectedItem().toString();
        saving = true;
        AlertInbox.beginChange(this, store);
        setStatus("Saving your warning area…");
        work.execute(() -> {
            try {
                JSONObject profile = store.object("/api/citizens", store.profilePayload(name, selectedDistrict, selectedTown), true);
                AlertInbox.finishChange(store, profile);
                runOnUiThread(() -> {
                    saving = false;
                    if (screen == renders) { showInbox(); askNotifications(); }
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    saving = false;
                    if (screen == renders) setStatus("Could not confirm your area. Reconnect and try saving again.");
                });
            }
        });
    }

    private void connectionDialog() {
        if (saving) return;
        EditText address = edit(store.backend(), "https://your-backend.example");
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        LinearLayout content = new LinearLayout(this);
        content.setPadding(dp(18), 0, dp(18), 0);
        content.addView(address, new LinearLayout.LayoutParams(-1, -2));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Backend origin")
                .setMessage("Enter the shared backend address used by the Windows host.").setView(content)
                .setNegativeButton("Cancel", null).setPositiveButton("Connect", null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            try {
                String base = CitizenStore.normalizeBackend(address.getText().toString());
                if (!base.equals(store.backend())) {
                    stopService(new Intent(this, DemoWatchService.class));
                    AlertInbox.beginChange(this, store);
                    store.setBackend(base);
                }
                dialog.dismiss();
                if (store.registered()) showInbox();
                else showOnboarding();
            } catch (IllegalArgumentException error) {
                address.setError(BuildConfig.HOSTED_BUILD ? "Enter the HTTPS hosting address."
                        : "Use an HTTPS origin or a private-network demo address.");
            }
        }));
        dialog.show();
    }

    private void showInbox() {
        showingInbox = true;
        renderedInbox = null;
        int screen = page("Town alerts", store.town() + ", " + store.district());
        append(root, status, 12);
        LinearLayout alarmPanel = new LinearLayout(this);
        alarmPanel.setOrientation(LinearLayout.VERTICAL);
        alarmPanel.setPadding(dp(16), dp(14), dp(16), dp(14));
        alarmPanel.setBackground(outline(0xffffece8, 0xffdfa49b, 12));
        append(alarmPanel, text("Critical alert alarm", 18, 0xff8c352b, true), 0);
        append(alarmPanel, text("Silence the sound here or from the alert notification.", 13, INK, false), 4);
        append(alarmPanel, button("Stop alarm", false, view -> CriticalAlarm.stop()), 8);
        append(root, alarmPanel, 10);
        append(root, button("Update warning area", false, view -> showOnboarding()), 12);
        LinearLayout delivery = new LinearLayout(this);
        delivery.setOrientation(LinearLayout.VERTICAL);
        append(root, delivery, 0);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            append(delivery, button("Allow notifications", false, view -> askNotifications()), 8);
        TextView inboxHeading = text("Alert history", 18, INK, true);
        if (Build.VERSION.SDK_INT >= 28) inboxHeading.setAccessibilityHeading(true);
        append(root, inboxHeading, 19);
        cards = new LinearLayout(this);
        cards.setOrientation(LinearLayout.VERTICAL);
        append(root, cards, 0);
        append(root, button("Backend connection", false, view -> connectionDialog()), 14);
        append(root, text(getString(R.string.technology_credit), 12, MUTED, false), 18);
        drawInbox();
        refreshAlerts();
        if (BuildConfig.DEBUG || BuildConfig.HOSTED_BUILD) work.execute(() -> {
            try {
                JSONObject health = store.object("/api/health", null, false);
                if (!"demo".equals(health.optString("mode")) || (BuildConfig.FIREBASE_ENABLED && health.optBoolean("firebase_push"))) return;
                runOnUiThread(() -> {
                    if (screen != renders) return;
                    Button watch = button(watchCaption(), false, view -> {
                        Intent service = new Intent(this, DemoWatchService.class);
                        if (store.demoWatching()) {
                            store.demoWatching(false);
                            stopService(service);
                        } else {
                            askNotifications();
                            store.demoWatching(true);
                            startForegroundService(service);
                        }
                        ((Button) view).setText(watchCaption());
                    });
                    append(delivery, watch, 8);
                });
            } catch (Exception ignored) { /* Background drill delivery is offered after connecting. */ }
        });
    }

    private String watchCaption() {
        return store.demoWatching() ? "Stop background drill delivery" : "Enable background drill delivery";
    }

    private void askNotifications() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 720);
        }
    }

    private void refreshAlerts() {
        if (pollInProgress) return;
        pollInProgress = true;
        work.execute(() -> {
            String message = "";
            try { AlertInbox.sync(this, store); }
            catch (Exception error) { message = "Connection unavailable. Showing saved alerts."; }
            String connection = message;
            runOnUiThread(() -> {
                pollInProgress = false;
                if (!showingInbox || isDestroyed()) return;
                setStatus(connection);
                drawInbox();
            });
        });
    }

    private void drawInbox() {
        JSONArray alerts = store.inbox();
        if (alerts.toString().equals(renderedInbox)) return;
        renderedInbox = alerts.toString();
        cards.removeAllViews();
        if (alerts.length() == 0) {
            TextView empty = text("No alerts for your town yet.", 16, MUTED, true);
            empty.setPadding(dp(16), dp(20), dp(16), dp(20));
            empty.setBackground(outline(Color.WHITE, OUTLINE, 12));
            append(cards, empty, 10);
        }
        for (int i = 0; i < alerts.length(); i++) {
            JSONObject alert = alerts.optJSONObject(i);
            boolean critical = "CRITICAL".equals(alert.optString("severity"));
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(16), dp(16), dp(16), dp(16));
            card.setBackground(outline(critical ? 0xffffece8 : 0xfffff4dd,
                    critical ? 0xffdfa49b : 0xffd9be82, 12));
            int header = critical ? 0xff8c352b : 0xff6d4408;
            TextView severity = text(alert.optString("hazard_type") + "  /  " + alert.optString("severity"), 11, header, true);
            severity.setLetterSpacing(.08f);
            append(card, severity, 0);
            TextView alertTitle = text(alert.optString("title"), 21, INK, true);
            if (Build.VERSION.SDK_INT >= 28) alertTitle.setAccessibilityHeading(true);
            append(card, alertTitle, 6);
            String timestamp = TIME.format(Instant.ofEpochMilli((long) (alert.optDouble("created_at", 0) * 1000)));
            append(card, text(alert.optString("town") + " · " + timestamp + " SLST", 13, MUTED, false), 4);
            append(card, text(alert.optString("message"), 16, INK, false), 9);
            append(cards, card, 10);
        }
    }
}
