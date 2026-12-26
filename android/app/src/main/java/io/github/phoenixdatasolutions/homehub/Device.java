package io.github.phoenixdatasolutions.homehub;

import android.Manifest;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.ImageDecoder;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.media.AudioManager;
import android.media.ToneGenerator;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.StatFs;
import android.provider.Settings;
import android.speech.tts.TextToSpeech;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.util.Locale;

/** What the hub may do with this phone. Python calls ask() with the same paths as the REST API of FreeKiosk. */
public class Device implements SensorEventListener {
    private static Device one;
    final Context c;
    final SharedPreferences keep;
    final Handler ui = new Handler(Looper.getMainLooper());
    private final SensorManager sensors;
    private volatile float light = -1, near = -1;
    private volatile float[] push;
    private volatile boolean on = true, guards;          // guards: a dark screen goes on when somebody walks by
    private static final long STAY = 5 * 60 * 1000;     // and dark again after this time without a touch
    volatile String there = "";              // the address of the main hub, when this device is a screen of it
    final Eyes eyes;
    private boolean feeling;
    private TextToSpeech voice;
    private boolean canSpeak;

    static synchronized Device get(Context c) {
        if (one == null) one = new Device(c.getApplicationContext());
        return one;
    }

    private Device(Context c) {
        this.c = c;
        keep = c.getSharedPreferences("screen", Context.MODE_PRIVATE);
        sensors = c.getSystemService(SensorManager.class);
        eyes = new Eyes(this);
        listen(Sensor.TYPE_LIGHT, SensorManager.SENSOR_DELAY_NORMAL);
    }

    // ---- for Python ----
    public String ask(String path, String body) {
        JSONObject out = new JSONObject();
        try {
            JSONObject b = new JSONObject(body);
            switch (path) {
                case "/api/status": return status().toString();
                case "/api/sensors": return feel().toString();
                case "/api/brightness": keep.edit().putInt("light", limit(b.getInt("value"))).putBoolean("follow", false).apply(); show(); break;
                case "/api/autoBrightness/enable": keep.edit().putBoolean("follow", true).apply(); show(); break;
                case "/api/autoBrightness/disable": keep.edit().putInt("light", brightness()).putBoolean("follow", false).apply(); show(); break;
                case "/api/volume": volume(limit(b.getInt("value"))); break;
                case "/api/screen/on": turn(true); break;
                case "/api/screen/off": eyes.close(); turn(false); break;
                case "/api/tts": speak(b.getString("text")); break;
                case "/api/url": open(b.optString("hub"), b.getString("url")); break;
                case "/app/role": there = b.optString("hub"); break;
                case "/app/about": return about().toString();
                case "/app/reload": window(); ui.post(() -> { if (MainActivity.now != null) MainActivity.now.reload(); }); break;
                case "/app/find": find(); break;
                case "/app/eyes": return eyes.about().toString();
                case "/app/eyes/ask": window(); ui.post(() -> { if (MainActivity.now != null) MainActivity.now.askForCamera(); }); break;
                case "/app/eyes/open":
                    if (!MainActivity.seen) { eyes.stuck = "closed"; throw new IllegalStateException("Home Hub is not open on this device"); }
                    wake();                 // whoever is in the room must see the sign
                    eyes.open(b.getString("side"), b.getString("hub"));
                    break;
                case "/app/eyes/close": eyes.close(); break;
                case "/app/ring": stir(); break;
                case "/app/motion": guards = b.getBoolean("on"); show(); break;
                case "/app/torch": eyes.torch(b.getBoolean("on")); break;
                case "/app/state": out.put("saver", !c.getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(c.getPackageName())).put("home", isHome()).put("notes", hidden()); break;
                case "/app/notes":
                    window();
                    keep.edit().putBoolean("notes", true).apply();          // asked once, whatever the answer is
                    if (b.getBoolean("ask")) ui.post(() -> { if (MainActivity.now != null) MainActivity.now.askForNotes(); });
                    break;
                case "/app/battery": screen(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + c.getPackageName()))); break;
                case "/app/home": home(b.getBoolean("on")); break;
                default: out.put("error", "This phone cannot do that");
            }
        } catch (Exception e) {
            try { out.put("error", e.getMessage() == null ? "This phone cannot do that" : e.getMessage()); } catch (JSONException ignored) { }
        }
        return out.toString();
    }

    public boolean canHeic() { return Build.VERSION.SDK_INT >= 28; }

    /** A photo in a format that Python cannot read, the right way up and not larger than a screen needs. */
    public byte[] jpeg(byte[] photo) throws Exception {
        if (Build.VERSION.SDK_INT < 28) return null;
        Bitmap b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(photo)), (d, info, src) -> {
            d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            d.setTargetSampleSize(Math.max(1, Math.max(info.getSize().getWidth(), info.getSize().getHeight()) / 2400));
        });
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 92, out);
        b.recycle();
        return out.toByteArray();
    }

    // ---- the parts ----
    private static int limit(int v) { return Math.max(0, Math.min(100, v)); }

    private JSONObject status() throws JSONException {
        Intent i = c.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        JSONObject battery = new JSONObject();
        if (i != null && i.getBooleanExtra(BatteryManager.EXTRA_PRESENT, true))
            battery.put("level", 100 * i.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) / Math.max(1, i.getIntExtra(BatteryManager.EXTRA_SCALE, 100)))
                    .put("charging", i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0).put("temperature", i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0);
        AudioManager a = c.getSystemService(AudioManager.class);
        StatFs disk = new StatFs(c.getFilesDir().getPath());
        return new JSONObject().put("battery", battery)
                .put("screen", new JSONObject().put("on", on).put("brightness", brightness()))
                .put("audio", new JSONObject().put("volume", Math.round(100f * a.getStreamVolume(AudioManager.STREAM_MUSIC) / a.getStreamMaxVolume(AudioManager.STREAM_MUSIC))))
                .put("autoBrightness", new JSONObject().put("enabled", follows()))
                .put("sensors", new JSONObject().put("light", light < 0 ? JSONObject.NULL : (Object) (double) light))
                .put("storage", new JSONObject().put("usedPercent", Math.round(100 - 100.0 * disk.getAvailableBytes() / Math.max(1, disk.getTotalBytes()))));
    }

    boolean follows() { return keep.getBoolean("follow", true); }

    int brightness() {
        if (!follows()) return keep.getInt("light", 60);
        return limit(Math.round(100f * Settings.System.getInt(c.getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, 128) / 255));
    }

    boolean lit() { return on; }

    boolean guards() { return guards; }

    void wake() { turn(true); }

    /** Somebody decided it, so it stays that way. */
    private void turn(boolean want) { on = want; show(); ui.post(() -> { passing = false; ui.removeCallbacks(dark); }); }

    private boolean passing;                            // on only for a while. Used on the thread of the window.
    private final Runnable dark = this::rest;

    private void rest() { passing = false; on = false; eyes.close(); show(); }

    /** Somebody walks by, or something rings. A dark screen goes on for a while, and then it is dark again. One that is lit because somebody wanted it stays as it is. */
    void stir() {
        ui.post(() -> {
            if (on && !passing) return;
            on = passing = true;
            show();
            ui.removeCallbacks(dark);
            ui.postDelayed(dark, STAY);
        });
    }

    /** A touch: whoever is there still needs it. On the thread of the window. */
    void touched() { if (passing) { ui.removeCallbacks(dark); ui.postDelayed(dark, STAY); } }

    private void show() { ui.post(() -> { if (MainActivity.now != null) MainActivity.now.light(); }); eyes.guard(); }

    private void volume(int percent) {
        AudioManager a = c.getSystemService(AudioManager.class);
        a.setStreamVolume(AudioManager.STREAM_MUSIC, Math.round(percent * a.getStreamMaxVolume(AudioManager.STREAM_MUSIC) / 100f), 0);
    }

    /** hub: empty for this device's own hub, or the main hub. Nothing else can be opened. */
    private void open(String hub, String path) {
        if (!path.startsWith("/") || !hub.isEmpty() && !hub.equals(there)) throw new IllegalArgumentException("Only pages of the hub can be opened");
        window();
        turn(true);
        ui.post(() -> { if (MainActivity.now != null) MainActivity.now.open(hub + path); });
    }

    /** What the main hub shows about this device. */
    @SuppressWarnings("deprecation")
    private JSONObject about() throws Exception {
        String made = Build.MANUFACTURER, model = Build.MODEL, page = MainActivity.at;
        JSONObject out = new JSONObject().put("front", MainActivity.seen).put("model", model.toLowerCase(Locale.ROOT).startsWith(made.toLowerCase(Locale.ROOT)) ? model : made + " " + model).put("android", Build.VERSION.RELEASE)
                .put("version", c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName);
        if (!there.isEmpty() && page.startsWith(there + "/")) out.put("page", Uri.parse(page).getPath());
        WifiInfo w = ((WifiManager) c.getSystemService(Context.WIFI_SERVICE)).getConnectionInfo();
        if (w != null && w.getRssi() > -120 && w.getRssi() < 0) out.put("wifi", WifiManager.calculateSignalLevel(w.getRssi(), 101));
        return out;
    }

    /** Somebody looks for this device: five beeps, as loud as its alarms, and the screen goes on. */
    private void find() {
        wake();
        ToneGenerator tone = new ToneGenerator(AudioManager.STREAM_ALARM, 100);
        for (int i = 0; i < 5; i++) ui.postDelayed(() -> tone.startTone(ToneGenerator.TONE_PROP_BEEP2, 300), i * 600);
        ui.postDelayed(tone::release, 3600);
    }

    /** Better an answer than a silent nothing. */
    private void window() { if (MainActivity.now == null) throw new IllegalStateException("Home Hub is not open on this phone. Open it there first."); }

    private void screen(Intent i) {
        window();
        ui.post(() -> {
            try {
                if (MainActivity.now != null) MainActivity.now.startActivity(i);
            } catch (Exception e) {
                android.widget.Toast.makeText(c, R.string.no_setting, android.widget.Toast.LENGTH_LONG).show();
            }
        });
    }

    private ComponentName alias() { return new ComponentName(c, "io.github.phoenixdatasolutions.homehub.HomeScreen"); }

    /** Android 13 and newer hide the notification of an app until somebody allows it. Everything works without it. */
    private boolean hidden() { return Build.VERSION.SDK_INT >= 33 && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED && !keep.getBoolean("notes", false); }

    private boolean isHome() { return c.getPackageManager().getComponentEnabledSetting(alias()) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED; }

    private void home(boolean want) {
        if (want) window();
        c.getPackageManager().setComponentEnabledSetting(alias(), want ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
        if (want) screen(new Intent(Settings.ACTION_HOME_SETTINGS));        // the person picks it there
    }

    private synchronized void speak(String words) {
        if (voice == null)
            voice = new TextToSpeech(c, r -> {
                synchronized (this) { canSpeak = r == TextToSpeech.SUCCESS; }
                if (canSpeak) { voice.setLanguage(Locale.getDefault()); voice.speak(words, TextToSpeech.QUEUE_ADD, null, "hub"); }
            });
        else if (canSpeak) voice.speak(words, TextToSpeech.QUEUE_ADD, null, "hub");
        else throw new IllegalStateException("This phone has no voice installed");
    }

    // ---- sensors: the light always, a bump or a hand only while StandBy asks ----
    private void listen(int type, int speed) {
        Sensor s = sensors.getDefaultSensor(type);
        if (s != null) sensors.registerListener(this, s, speed, ui);
    }

    private final Runnable rest = () -> { feeling = false; push = null; near = -1; quiet(Sensor.TYPE_PROXIMITY); quiet(Sensor.TYPE_ACCELEROMETER); };

    private void quiet(int type) {
        Sensor s = sensors.getDefaultSensor(type);
        if (s != null) sensors.unregisterListener(this, s);
    }

    private JSONObject feel() throws JSONException {
        ui.post(() -> {
            if (!feeling) { feeling = true; listen(Sensor.TYPE_PROXIMITY, SensorManager.SENSOR_DELAY_NORMAL); listen(Sensor.TYPE_ACCELEROMETER, SensorManager.SENSOR_DELAY_NORMAL); }
            ui.removeCallbacks(rest);
            ui.postDelayed(rest, 10000);
        });
        JSONObject out = new JSONObject();
        if (light >= 0) out.put("light", light);
        if (near >= 0) out.put("proximity", near);
        float[] p = push;
        if (p != null) out.put("accelerometer", new JSONObject().put("x", p[0]).put("y", p[1]).put("z", p[2]));
        return out;
    }

    @Override public void onSensorChanged(SensorEvent e) {
        int t = e.sensor.getType();
        if (t == Sensor.TYPE_LIGHT) light = e.values[0];
        else if (t == Sensor.TYPE_PROXIMITY) near = e.values[0];
        else push = e.values.clone();
    }

    @Override public void onAccuracyChanged(Sensor s, int a) { }
}
