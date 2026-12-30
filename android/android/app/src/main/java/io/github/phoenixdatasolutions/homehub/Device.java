package io.github.phoenixdatasolutions.homehub;

import android.Manifest;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.ImageDecoder;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.Settings;
import android.widget.Toast;

import com.freekiosk.R;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.security.SecureRandom;

/** What the hub asks Android itself. Light, sound, camera and everything else on the screen are FreeKiosk's: see phonehub.py. */
public class Device {
    private static Device one;
    private final Context c;
    private final SharedPreferences keep;

    static synchronized Device get(Context c) {
        if (one == null) one = new Device(c.getApplicationContext());
        return one;
    }

    private Device(Context c) { this.c = c; keep = c.getSharedPreferences("link", Context.MODE_PRIVATE); }

    /** Where FreeKiosk listens to the hub. The app FreeKiosk itself uses 8080, and may be on the same device. */
    public int port() { return HubService.PORT + 2; }

    boolean open() { return keep.getBoolean("open", false); }

    void open(boolean on) { keep.edit().putBoolean("open", on).commit(); }

    /** The address FreeKiosk's REST API listens at: only this device, or the home network too. */
    public static String door(Context c) { return get(c).open() ? "0.0.0.0" : "127.0.0.1"; }

    public static final String BLIND = "The camera is off. Switch it on in Home Hub on this device.";

    /** May a picture of the camera leave this device? Only while somebody has switched it on here. When in doubt, no. */
    public static boolean looks(Context c) {
        try (InputStream in = new FileInputStream(new File(c.getFilesDir(), "hub/thisphone_app.json"))) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
            return new JSONObject(out.toString("UTF-8")).optBoolean("camera", false);
        } catch (Exception e) {
            return false;
        }
    }

    /** Home Assistant takes a photo with the camera of this device: say so on the screen, when Home Hub is open there. */
    public static void photoSign() {
        try {
            HubModule.tell("photo", true);
        } catch (Exception ignored) { }
    }

    /** Other apps on this device cannot use that door without it. */
    public synchronized String key() {
        String k = keep.getString("key", "");
        if (k.isEmpty()) {
            byte[] b = new byte[24];
            new SecureRandom().nextBytes(b);
            StringBuilder s = new StringBuilder();
            for (byte x : b) s.append(String.format("%02x", x));
            k = s.toString();
            keep.edit().putString("key", k).apply();
        }
        return k;
    }

    // ---- for Python ----
    public String ask(String path, String body) {
        JSONObject out = new JSONObject();
        try {
            JSONObject b = new JSONObject(body);
            switch (path) {
                case "/app/state":
                    out.put("saver", !c.getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(c.getPackageName())).put("home", isHome())
                            .put("sees", c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED);
                    break;
                case "/app/battery": screen(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + c.getPackageName()))); break;
                case "/app/home": home(b.getBoolean("on")); break;
                case "/app/camera": HubModule.tell("camera", b.getBoolean("on")); break;
                case "/app/install": Installer.install(c, new File(b.getString("path"))); break;
                case "/app/settings": HubModule.tell("settings", true, b.getString("group")); break;
                default: out.put("error", "This device cannot do that");
            }
        } catch (Exception e) {
            try { out.put("error", e.getMessage() == null ? "This device cannot do that" : e.getMessage()); } catch (JSONException ignored) { }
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
    private void screen(Intent i) {
        new Handler(Looper.getMainLooper()).post(() -> {
            try {
                c.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (Exception e) {
                Toast.makeText(c, R.string.hub_no_setting, Toast.LENGTH_LONG).show();
            }
        });
    }

    private ComponentName alias() { return new ComponentName(c, "io.github.phoenixdatasolutions.homehub.HomeScreen"); }

    private boolean isHome() { return c.getPackageManager().getComponentEnabledSetting(alias()) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED; }

    private void home(boolean want) {
        c.getPackageManager().setComponentEnabledSetting(alias(), want ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
        if (want) screen(new Intent(Settings.ACTION_HOME_SETTINGS));        // the person picks it there
    }
}
