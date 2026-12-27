package io.github.phoenixdatasolutions.homehub;

import android.app.ActivityManager;
import android.app.PendingIntent;
import android.app.admin.DevicePolicyManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;

import com.freekiosk.BuildConfig;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.HashSet;

/** Hands a newer Home Hub to Android. It goes over this one, never beside it, so photos and settings stay. Android asks the person first. */
final class Installer {
    private Installer() { }

    static void install(Context c, File app) throws Exception {
        if (BuildConfig.PLAY_STORE_BUILD) throw new IllegalStateException("The Play Store updates this app");
        fits(c, app);
        boolean owner = c.getSystemService(DevicePolicyManager.class).isDeviceOwnerApp(c.getPackageName());       // then Android does not ask
        if (!owner && c.getSystemService(ActivityManager.class).getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_NONE)
            throw new IllegalStateException("The screen is locked to Home Hub. Unlock it first, then tap the button again");
        if (!owner && Build.VERSION.SDK_INT >= 26 && !c.getPackageManager().canRequestPackageInstalls()) {
            c.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + c.getPackageName())).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            throw new IllegalStateException("Android asks once: allow Home Hub to install apps, go back and tap the button again");
        }

        PackageInstaller all = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        int id = all.createSession(p);
        try (PackageInstaller.Session s = all.openSession(id)) {
            try (InputStream in = new FileInputStream(app); OutputStream out = s.openWrite("app", 0, app.length())) {
                byte[] b = new byte[1 << 16];
                for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
                s.fsync(out);
            }
            String action = c.getPackageName() + ".INSTALL." + id;
            IntentFilter f = new IntentFilter(action);
            BroadcastReceiver r = answer();
            if (Build.VERSION.SDK_INT >= 33) c.registerReceiver(r, f, Context.RECEIVER_NOT_EXPORTED); else c.registerReceiver(r, f);
            c.getSharedPreferences("link", Context.MODE_PRIVATE).edit().putLong("updating", System.currentTimeMillis()).commit();
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);     // Android writes its answer into it
            s.commit(PendingIntent.getBroadcast(c, id, new Intent(action).setPackage(c.getPackageName()), flags).getIntentSender());
        } catch (Exception e) {
            try { all.abandonSession(id); } catch (Exception ignored) { }
            throw e;
        }
    }

    /** The new version runs for the first time. Android closed the screen for it, so open it again. Android allows that for the home app and with "Display over other apps". */
    static void done(Context c) {
        SharedPreferences keep = c.getSharedPreferences("link", Context.MODE_PRIVATE);
        if (System.currentTimeMillis() - keep.getLong("updating", 0) > 10 * 60 * 1000) return;       // somebody else installed it
        keep.edit().remove("updating").apply();
        Intent open = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
        if (open != null) c.startActivity(open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    /** What Android says: first that the person must agree, and later how it went. After a success this app is already replaced. */
    private static BroadcastReceiver answer() {
        return new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                int how = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                if (how == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                    Intent ask = i.getParcelableExtra(Intent.EXTRA_INTENT);
                    if (ask != null) c.startActivity(ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                    return;
                }
                c.unregisterReceiver(this);
                if (how != PackageInstaller.STATUS_SUCCESS && how != PackageInstaller.STATUS_FAILURE_ABORTED)
                    Toast.makeText(c, "The update did not work, and nothing was changed. " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE), Toast.LENGTH_LONG).show();
            }
        };
    }

    /** Say in plain words what Android would refuse with a code. */
    private static void fits(Context c, File app) throws Exception {
        PackageManager all = c.getPackageManager();
        int what = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo next = all.getPackageArchiveInfo(app.getPath(), what), now = all.getPackageInfo(c.getPackageName(), what);
        if (next == null) throw new IllegalStateException("This file is not a complete app. Send it again");
        if (!now.packageName.equals(next.packageName)) throw new IllegalStateException("This file is another app, not Home Hub");
        if (next.versionCode < now.versionCode) throw new IllegalStateException("This file is older than the Home Hub you have");
        Signature[] a = signed(now), b = signed(next);
        if (a != null && b != null && !new HashSet<>(Arrays.asList(a)).equals(new HashSet<>(Arrays.asList(b))))
            throw new IllegalStateException("This file was not signed by the maker of your Home Hub, so it cannot replace it");
    }

    private static Signature[] signed(PackageInfo p) {
        if (Build.VERSION.SDK_INT < 28) return p.signatures;
        return p.signingInfo == null ? null : p.signingInfo.getApkContentsSigners();
    }
}
