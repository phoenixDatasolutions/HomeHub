package io.github.phoenixdatasolutions.homehub;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.YuvImage;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.hardware.display.DisplayManager;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Log;
import android.util.Range;
import android.util.Size;
import android.view.Display;

import com.chaquo.python.Python;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The camera of this device, for its main hub. It runs only while the window is on the screen and somebody looks, and a sign over the page says so and stops it.
 *  No picture is kept: each goes to the main hub, and the next one is made when it has arrived.
 *  It can also wait for somebody to walk by while the screen is dark. Those pictures are only compared with each other and never leave this class. */
final class Eyes {
    private static final int WIDTH = 640, HEIGHT = 480, PAUSE = 120, GOOD = 72;
    private final Device d;
    private final CameraManager cameras;
    private final Handler work;                         // everything about the camera happens on this thread
    private final ExecutorService post = Executors.newSingleThreadExecutor();
    private volatile String side = "";                  // empty: nobody looks
    private Motion motion;                              // not null: it waits for somebody to walk by
    volatile String stuck = "";                         // why there is no picture although somebody looks: closed, busy or failed
    private volatile boolean sending;
    private volatile Boolean lamp;                      // null: no flashlight
    private Object turn;                                // changes with each opening, so that a late answer of Android is not mistaken for the current one
    private CameraDevice camera;
    private CameraCaptureSession session;
    private CaptureRequest.Builder wish;
    private ImageReader reader;
    private int sensor;
    private long last;

    Eyes(Device d) {
        this.d = d;
        cameras = d.c.getSystemService(CameraManager.class);
        HandlerThread t = new HandlerThread("eyes");
        t.start();
        work = new Handler(t.getLooper());
        if (flash() == null) return;
        lamp = false;
        cameras.registerTorchCallback(new CameraManager.TorchCallback() {
            @Override public void onTorchModeChanged(String id, boolean on) { if (side.isEmpty() && id.equals(flash())) lamp = on; }
        }, work);
    }

    boolean allowed() { return d.c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED; }

    JSONObject about() throws JSONException {
        JSONArray sides = new JSONArray();
        for (String s : new String[]{"front", "back"}) if (find(s) != null) sides.put(s);
        return new JSONObject().put("allowed", allowed()).put("sides", sides).put("side", side).put("stuck", stuck).put("torch", lamp == null ? JSONObject.NULL : lamp);
    }

    private <T> T part(String id, CameraCharacteristics.Key<T> key) {
        try {
            return cameras.getCameraCharacteristics(id).get(key);
        } catch (CameraAccessException | RuntimeException e) {
            return null;
        }
    }

    private String[] all() {
        try {
            return cameras == null ? new String[0] : cameras.getCameraIdList();
        } catch (CameraAccessException | RuntimeException e) {
            return new String[0];
        }
    }

    private String find(String want) {
        int facing = "front".equals(want) ? CameraMetadata.LENS_FACING_FRONT : CameraMetadata.LENS_FACING_BACK;
        for (String id : all()) {
            Integer f = part(id, CameraCharacteristics.LENS_FACING);
            if (f != null && f == facing) return id;
        }
        return null;
    }

    private String flash() {
        String id = find("back");
        return id != null && Boolean.TRUE.equals(part(id, CameraCharacteristics.FLASH_INFO_AVAILABLE)) ? id : null;
    }

    void torch(boolean on) throws CameraAccessException {
        String id = flash();
        if (id == null) throw new IllegalStateException("This device has no flashlight");
        lamp = on;
        if (side.isEmpty()) cameras.setTorchMode(id, on);
        else work.post(this::go);                       // the camera is open, so the light is a part of its pictures
    }

    void open(String want, String hub) {
        if (!allowed()) throw new IllegalStateException("The camera is not allowed on this device");
        work.post(() -> {
            if (side.equals(want)) return;
            shut();
            String id = find(want);
            if (id == null || !MainActivity.seen) { stuck = id == null ? "failed" : "closed"; return; }
            side = want;
            sending = false;
            Integer s = part(id, CameraCharacteristics.SENSOR_ORIENTATION);
            sensor = s == null ? 0 : s;
            sign(hub);
            start(id);
        });
    }

    private void start(String id) {
        Object mine = turn = new Object();
        Size z = size(id);
        reader = ImageReader.newInstance(z.getWidth(), z.getHeight(), ImageFormat.YUV_420_888, 2);
        reader.setOnImageAvailableListener(r -> { if (motion == null) seen(r, mine); else compare(r, mine); }, work);
        try {
            cameras.openCamera(id, new CameraDevice.StateCallback() {
                @Override public void onOpened(CameraDevice c) { if (turn == mine) { camera = c; begin(mine); } else c.close(); }
                @Override public void onDisconnected(CameraDevice c) { c.close(); if (turn == mine) fail("busy"); }
                @Override public void onError(CameraDevice c, int e) { Log.w(HubService.TAG, "The camera stopped: " + e); c.close(); if (turn == mine) fail(e == ERROR_CAMERA_IN_USE || e == ERROR_MAX_CAMERAS_IN_USE ? "busy" : "failed"); }
            }, work);
        } catch (CameraAccessException | SecurityException | IllegalArgumentException e) {
            Log.w(HubService.TAG, "The camera cannot be used", e);
            fail(why(e));
        }
    }

    private static String why(Exception e) {
        int r = e instanceof CameraAccessException ? ((CameraAccessException) e).getReason() : 0;
        return r == CameraAccessException.CAMERA_IN_USE || r == CameraAccessException.MAX_CAMERAS_IN_USE ? "busy" : "failed";
    }

    /** No picture. Whoever looks is told why, and the main hub asks again every few seconds. */
    private void fail(String why) {
        if (motion == null) tell(why);
        shut();
    }

    private void tell(String why) {
        if (why.equals(stuck)) return;
        stuck = why;
        news();
    }

    /** Something is new for the main hub: why there is no picture, or whether this app is on the screen. */
    private void news() {
        if (HubService.ready) post.execute(() -> {
            try {
                Python.getInstance().getModule("phonehub").callAttr("stuck");
            } catch (RuntimeException e) {
                Log.w(HubService.TAG, "The main hub was not told", e);
            }
        });
    }

    /** The window is not on the screen any more, and nobody could see the sign. */
    void hidden() {
        work.post(() -> {
            boolean was = !side.isEmpty();
            shut();
            stuck = was ? "closed" : "";
            news();
        });
    }

    /** The window is back. Whoever still looks gets the picture now and not only when the main hub asks the next time. Android allows the camera a moment after the window is there. */
    void back() { work.postDelayed(() -> { if (!MainActivity.seen) return; if (side.isEmpty()) stuck = ""; news(); }, 700); }

    void close() { work.post(() -> { shut(); stuck = ""; }); }

    /** Wait for somebody to walk by, or stop that: only while the screen is dark, the window is there, and the person at this device wants it. */
    void guard() {
        work.post(() -> {
            work.removeCallbacks(again);
            boolean want = d.guards() && !d.lit() && MainActivity.seen && side.isEmpty() && allowed();
            if (want) work.postDelayed(again, 30000);   // another app may have taken the camera
            if (want == (motion != null)) return;
            if (!want) { shut(); return; }
            String id = find("front");
            if (id == null) id = find("back");
            if (id == null) return;
            motion = new Motion();
            start(id);
        });
    }

    private final Runnable again = this::guard;

    private void compare(ImageReader r, Object mine) {
        try (Image i = r.acquireLatestImage()) {
            if (i == null || turn != mine || !motion.moved(i)) return;
        } catch (IllegalStateException e) {
            return;
        }
        shut();
        d.stir();
    }

    /** As few pictures as the camera can make: enough to see a person, and the device stays cool. */
    private Range<Integer> slow() {
        Range<Integer>[] all = part(camera.getId(), CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
        Range<Integer> best = null;
        if (all != null) for (Range<Integer> x : all) if (best == null || x.getUpper() < best.getUpper()) best = x;
        return best;
    }

    /** About 640 x 480: enough to see a room, and small enough for each Wi-Fi. */
    private Size size(String id) {
        StreamConfigurationMap m = part(id, CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        Size[] all = m == null ? null : m.getOutputSizes(ImageFormat.YUV_420_888);
        Size best = null;
        if (all != null) for (Size s : all) if (best == null || far(s) < far(best)) best = s;
        return best == null ? new Size(WIDTH, HEIGHT) : best;
    }

    private static long far(Size s) { return Math.abs((long) s.getWidth() * s.getHeight() - WIDTH * HEIGHT); }

    @SuppressWarnings("deprecation")                    // the newer way needs Android 9
    private void begin(Object mine) {
        try {
            wish = camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            wish.addTarget(reader.getSurface());
            wish.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);
            if (motion != null && slow() != null) wish.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, slow());
            camera.createCaptureSession(Collections.singletonList(reader.getSurface()), new CameraCaptureSession.StateCallback() {
                @Override public void onConfigured(CameraCaptureSession s) { if (turn == mine) { session = s; go(); } }
                @Override public void onConfigureFailed(CameraCaptureSession s) { if (turn == mine) fail("failed"); }
            }, work);
        } catch (CameraAccessException | RuntimeException e) {
            Log.w(HubService.TAG, "The camera cannot be used", e);
            fail(why(e));
        }
    }

    private void go() {
        if (session == null) return;
        try {
            wish.set(CaptureRequest.FLASH_MODE, side.equals("back") && Boolean.TRUE.equals(lamp) ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
            session.setRepeatingRequest(wish.build(), null, work);
        } catch (CameraAccessException | RuntimeException e) {
            fail(why(e));
        }
    }

    private void seen(ImageReader r, Object mine) {
        byte[] jpeg;
        int right;
        try (Image i = r.acquireLatestImage()) {
            long t = SystemClock.elapsedRealtime();
            if (i == null || turn != mine || sending || t - last < PAUSE) return;
            last = t;
            jpeg = jpeg(i);
            right = right();
        } catch (IllegalStateException e) {             // it was closed a moment ago
            return;
        }
        sending = true;
        stuck = "";
        String from = side;
        post.execute(() -> {
            boolean more = false;
            try {
                more = Python.getInstance().getModule("phonehub").callAttr("picture", jpeg, from, right).toBoolean();
            } catch (RuntimeException e) {
                Log.w(HubService.TAG, "A picture did not arrive", e);
            }
            boolean go = more;
            work.post(() -> { if (turn == mine) { sending = false; if (!go) shut(); } });
        });
    }

    /** How far the page has to turn the picture to the right, so that it stands upright. */
    private int right() {
        Display s = d.c.getSystemService(DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY);
        int held = s == null ? 0 : s.getRotation() * 90;
        return side.equals("front") ? (sensor + held) % 360 : (sensor - held + 360) % 360;
    }

    private static byte[] jpeg(Image i) {
        int w = i.getWidth(), h = i.getHeight();
        byte[] all = new byte[w * h * 3 / 2];
        Image.Plane[] p = i.getPlanes();
        copy(p[0], w, h, all, 0, 1);
        copy(p[2], w / 2, h / 2, all, w * h, 2);
        copy(p[1], w / 2, h / 2, all, w * h + 1, 2);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        new YuvImage(all, ImageFormat.NV21, w, h, null).compressToJpeg(new Rect(0, 0, w, h), GOOD, out);
        return out.toByteArray();
    }

    private static void copy(Image.Plane p, int w, int h, byte[] to, int at, int step) {
        ByteBuffer b = p.getBuffer();
        int row = p.getRowStride(), each = p.getPixelStride();
        byte[] line = new byte[(w - 1) * each + 1];
        for (int y = 0; y < h; y++) {
            b.position(y * row);
            b.get(line, 0, line.length);
            for (int x = 0; x < w; x++, at += step) to[at] = line[x * each];
        }
    }

    private void shut() {
        turn = null;
        motion = null;
        boolean was = !side.isEmpty(), light = side.equals("back") && Boolean.TRUE.equals(lamp);
        side = "";
        sending = false;
        if (session != null) session.close();
        if (camera != null) camera.close();
        if (reader != null) reader.close();
        session = null;
        camera = null;
        reader = null;
        if (was) sign(null);
        if (light) try { torch(true); } catch (CameraAccessException | RuntimeException e) { lamp = false; }
    }

    private void sign(String hub) { d.ui.post(() -> { if (MainActivity.now != null) MainActivity.now.sign(hub); }); }
}
