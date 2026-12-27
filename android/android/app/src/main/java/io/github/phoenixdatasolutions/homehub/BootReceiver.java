package io.github.phoenixdatasolutions.homehub;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Starts the hub again after the phone restarts or the app is updated, unless that is switched off on the welcome page. */
public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        String what = i.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(what) && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(what)) return;
        if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(what)) Installer.done(c);
        if (HubService.wantsBoot(c)) HubService.start(c);
    }
}
