package io.github.phoenixdatasolutions.homehub;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** Keeps the hub running, also while another app is in front. */
public class HubService extends Service {
    static final String TAG = "HomeHub", STOP = "stop";
    static volatile boolean ready;
    static volatile String problem;
    private static boolean starting;
    private PowerManager.WakeLock awake;
    private WifiManager.WifiLock wifi;
    private ConnectivityManager.NetworkCallback net;

    /** The test version runs next to the real one, so it has a number of its own. */
    static int port(Context c) { return c.getPackageName().endsWith(".test") ? 8091 : 8090; }

    static void start(Context c) {
        Intent i = new Intent(c, HubService.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
    }

    static boolean wantsBoot(Context c) {
        try (InputStream in = new FileInputStream(new File(c.getFilesDir(), "hub/thisphone_app.json"))) {
            return new JSONObject(new String(all(in), "UTF-8")).optBoolean("boot", true);
        } catch (Exception e) {
            return new File(c.getFilesDir(), "hub").exists();        // never opened yet: leave the phone alone
        }
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        if (i != null && STOP.equals(i.getAction())) {
            if (MainActivity.now != null) MainActivity.now.finishAndRemoveTask();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            System.exit(0);                 // Python has no other way to stop
        }
        show();
        synchronized (HubService.class) {
            if (!ready && !starting) {
                starting = true;
                new Thread(this::run, "hub").start();
            }
        }
        return START_STICKY;
    }

    private void show() {
        NotificationManager m = getSystemService(NotificationManager.class);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel("hub", getString(R.string.channel), NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            m.createNotificationChannel(ch);
            b = new Notification.Builder(this, "hub");
        } else {
            b = new Notification.Builder(this);
        }
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getService(this, 1, new Intent(this, HubService.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent setup = PendingIntent.getActivity(this, 2, new Intent(this, MainActivity.class).putExtra("setup", true), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification n = b.setSmallIcon(R.drawable.small).setContentTitle(getString(R.string.running)).setContentText(getString(R.string.running_more))
                .setContentIntent(open).setOngoing(true).addAction(new Notification.Action.Builder(null, getString(R.string.device), setup).build()).addAction(new Notification.Action.Builder(null, getString(R.string.stop), stop).build()).build();
        if (Build.VERSION.SDK_INT >= 34) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE); else startForeground(1, n);
    }

    private void run() {
        try {
            awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "homehub:server");
            awake.acquire();
            wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "homehub:server");
            wifi.acquire();
            Device device = Device.get(this);
            if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
            PyObject hub = Python.getInstance().getModule("phonehub");
            hub.callAttr("start", device, unpack().getPath(), getFilesDir().getPath(), port(this));
            problem = null;
            ready = true;
            net = new ConnectivityManager.NetworkCallback() {               // the Wi-Fi is back, or it is another one: try the main hub at once
                @Override public void onAvailable(Network n) { new Thread(() -> hub.callAttr("network")).start(); }
            };
            getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(net);
        } catch (Throwable e) {
            Log.e(TAG, "The hub could not start", e);
            problem = String.valueOf(e.getMessage());
        } finally {
            synchronized (HubService.class) { starting = false; }
        }
    }

    /** The hub's own files, once for each version of the app. */
    private File unpack() throws Exception {
        long when = getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime;
        File root = new File(getFilesDir(), "code"), dir = new File(root, String.valueOf(when)), done = new File(dir, "done");
        if (done.exists()) return dir;
        remove(root);
        try (ZipInputStream zip = new ZipInputStream(getAssets().open("hub.zip"))) {
            for (ZipEntry e; (e = zip.getNextEntry()) != null; ) {
                File f = new File(dir, e.getName());
                if (!f.getCanonicalPath().startsWith(dir.getCanonicalPath() + File.separator)) throw new IOException("Bad file name in hub.zip");
                if (e.isDirectory()) { f.mkdirs(); continue; }
                f.getParentFile().mkdirs();
                try (FileOutputStream out = new FileOutputStream(f)) { copy(zip, out); }
            }
        }
        if (!done.createNewFile()) throw new IOException("Could not unpack the hub");
        return dir;
    }

    private static void remove(File f) {
        File[] inside = f.listFiles();
        if (inside != null) for (File x : inside) remove(x);
        f.delete();
    }

    static void copy(InputStream in, java.io.OutputStream out) throws IOException {
        byte[] b = new byte[65536];
        for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
    }

    static byte[] all(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        copy(in, out);
        return out.toByteArray();
    }

    @Override public void onDestroy() {
        if (net != null) getSystemService(ConnectivityManager.class).unregisterNetworkCallback(net);
        if (awake != null && awake.isHeld()) awake.release();
        if (wifi != null && wifi.isHeld()) wifi.release();
        super.onDestroy();
    }
}
