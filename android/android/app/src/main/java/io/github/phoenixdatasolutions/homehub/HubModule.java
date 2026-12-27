package io.github.phoenixdatasolutions.homehub;

import android.content.SharedPreferences;

import com.chaquo.python.Python;
import com.facebook.react.bridge.Arguments;
import com.facebook.react.bridge.Promise;
import com.facebook.react.bridge.ReactApplicationContext;
import com.facebook.react.bridge.ReactContextBaseJavaModule;
import com.facebook.react.bridge.ReactMethod;
import com.facebook.react.bridge.WritableMap;
import com.facebook.react.modules.core.DeviceEventManagerModule;

/** Between the hub and the screens of FreeKiosk. The other side of it is android/src/homehub.tsx. */
public class HubModule extends ReactContextBaseJavaModule {
    private static volatile HubModule now;

    HubModule(ReactApplicationContext c) { super(c); now = this; }

    @Override public String getName() { return "HomeHub"; }

    /** Waits for the hub, and says which page to show and how the hub reaches FreeKiosk. */
    @ReactMethod public void ready(Promise answer) {
        new Thread(() -> {
            try {
                HubService.start(getReactApplicationContext());
                while (!HubService.ready) {
                    if (HubService.problem != null) throw new IllegalStateException(HubService.problem);
                    Thread.sleep(100);
                }
                WritableMap m = Arguments.createMap();
                m.putString("url", "http://127.0.0.1:" + HubService.PORT);
                m.putString("start", Python.getInstance().getModule("phonehub").callAttr("first_page").toString());
                m.putString("main", Python.getInstance().getModule("phonehub").callAttr("main_hub").toString());
                m.putString("trouble", Python.getInstance().getModule("phonehub").callAttr("trouble").toString());
                m.putInt("port", Device.get(getReactApplicationContext()).port());
                m.putString("key", Device.get(getReactApplicationContext()).key());
                SharedPreferences old = getReactApplicationContext().getSharedPreferences("screen", 0);        // where 1.1.0 kept the brightness
                if (old.contains("follow")) {
                    m.putBoolean("follow", old.getBoolean("follow", true));
                    m.putInt("light", old.getInt("light", 60));
                }
                answer.resolve(m);
            } catch (Throwable e) {
                answer.reject("hub", String.valueOf(e.getMessage()));
            }
        }).start();
    }

    /** The Stop on the sign of the camera. */
    @ReactMethod public void cameraOff() { new Thread(() -> Python.getInstance().getModule("phonehub").callAttr("camera_off")).start(); }

    /** The code of a main hub, read by the scanner. The page of this device then asks the person. */
    @ReactMethod public void scanned(String code) { new Thread(() -> Python.getInstance().getModule("phonehub").callAttr("scanned", code)).start(); }

    /** The page of this device, also while it shows another hub. */
    @ReactMethod public void thisDevice() {
        new Thread(() -> {
            try {
                Python.getInstance().getModule("phonehub").callAttr("own_page");
            } catch (Exception e) {
                android.util.Log.w(HubService.TAG, "The page of this device does not open", e);
            }
        }).start();
    }

    /** Whether other devices reach FreeKiosk's REST API, for Home Assistant. Closed until somebody opens it on this device. */
    @ReactMethod public void door(Promise answer) {
        Device d = Device.get(getReactApplicationContext());
        WritableMap m = Arguments.createMap();
        m.putBoolean("open", d.open());
        m.putInt("port", d.port());
        m.putString("key", d.key());
        answer.resolve(m);
    }

    @ReactMethod public void setDoor(boolean open, Promise answer) { Device.get(getReactApplicationContext()).open(open); answer.resolve(null); }

    static void tell(String what, boolean on) { tell(what, on, null); }

    static void tell(String what, boolean on, String text) {
        HubModule m = now;
        if (m == null || !m.getReactApplicationContext().hasActiveReactInstance()) throw new IllegalStateException("Home Hub is not open on this device. Open it there first.");
        WritableMap w = Arguments.createMap();
        w.putString("what", what);
        w.putBoolean("on", on);
        if (text != null) w.putString("text", text);
        m.getReactApplicationContext().getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter.class).emit("homehub", w);
    }

    @ReactMethod public void addListener(String name) { }

    @ReactMethod public void removeListeners(double count) { }
}
