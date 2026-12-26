package io.github.phoenixdatasolutions.homehub;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebBackForwardList;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Shows the pages of the hub on the whole screen. */
public class MainActivity extends Activity {
    static MainActivity now;
    static volatile String at = "";                       // the page that is open
    static volatile boolean seen;                         // is the window on the screen?
    static final String SETUP = "/a/thisphone";
    private String HUB;                                   // this device's own hub
    static final int PICK = 7, CAMERA = 8, NOTES = 9, OLDEST = 111;            // the pages need this version of the browser inside Android
    static final long REST = 5 * 60 * 1000;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private WebView web;
    private View video;
    private TextView cover;                               // the dark screen
    private TextView way;                                 // to the page of this device. It belongs to the app, so no page can press it.
    private LinearLayout sign;                            // over everything while somebody looks through the camera
    private TextView signed;
    private WebChromeClient.CustomViewCallback videoDone;
    private LinearLayout hello;
    private TextView say;
    private ValueCallback<Uri[]> picked;
    private String first, code;                           // code: of a main hub, read by the camera while the hub here was still starting
    private long touched = SystemClock.elapsedRealtime();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        MainActivity older = now;               // Android makes a second window when the hub becomes the home screen. One is enough: two would both play.
        now = this;
        HUB = "http://127.0.0.1:" + HubService.port(this);
        if (older != null && !older.isDestroyed()) { if (older.getTaskId() == getTaskId()) older.finish(); else older.finishAndRemoveTask(); }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 28) getWindow().getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true); }
        root = new FrameLayout(this);
        root.setBackgroundColor(getColor(R.color.ground));
        setContentView(root);
        hello = new LinearLayout(this);
        hello.setOrientation(LinearLayout.VERTICAL);
        hello.setGravity(Gravity.CENTER);
        int gap = Math.round(28 * getResources().getDisplayMetrics().density);
        hello.setPadding(gap, gap, gap, gap);
        say = new TextView(this);
        say.setTextSize(21);
        say.setGravity(Gravity.CENTER);
        say.setTextColor(getColor(R.color.ink));
        say.setText(R.string.starting);
        hello.addView(say);
        root.addView(hello, full());
        cover = new TextView(this);
        cover.setBackgroundColor(Color.BLACK);
        cover.setTextColor(0xFF4A4A4A);
        cover.setTextSize(14);
        cover.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        cover.setPadding(gap, gap, gap, gap);
        cover.setVisibility(View.GONE);
        cover.setOnClickListener(v -> Device.get(this).wake());
        root.addView(cover, full());
        sign = new LinearLayout(this);
        sign.setGravity(Gravity.CENTER_VERTICAL);
        sign.setPadding(gap, gap / 4, gap / 4, gap / 4);
        GradientDrawable pill = new GradientDrawable();
        pill.setColor(0xFF13203A);
        pill.setStroke(2, 0xFF8DB9FF);
        pill.setCornerRadius(gap * 2);
        sign.setBackground(pill);
        signed = new TextView(this);
        signed.setTextSize(16);
        signed.setTextColor(Color.WHITE);
        sign.addView(signed, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button enough = new Button(this);
        enough.setText(R.string.stop_eyes);
        enough.setAllCaps(false);
        enough.setOnClickListener(v -> {
            Device.get(this).eyes.close();
            new Thread(() -> Python.getInstance().getModule("phonehub").callAttr("stop_eyes")).start();
            Toast.makeText(this, R.string.eyes_off, Toast.LENGTH_LONG).show();
        });
        sign.addView(enough);
        sign.setVisibility(View.GONE);
        DisplayMetrics m = getResources().getDisplayMetrics();
        FrameLayout.LayoutParams top = new FrameLayout.LayoutParams(Math.min(Math.round(440 * m.density), Math.min(m.widthPixels, m.heightPixels) - gap), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        top.topMargin = gap * 3 / 2;
        root.addView(sign, top);
        way = new TextView(this);
        way.setText(R.string.device);
        way.setTextSize(15);
        way.setTextColor(Color.WHITE);
        way.setGravity(Gravity.CENTER);
        way.setPadding(gap * 2 / 3, 0, gap * 2 / 3, 0);
        way.setFocusable(true);
        GradientDrawable round = new GradientDrawable();
        round.setColor(0xF013203A);
        round.setStroke(2, 0xFF8DB9FF);
        round.setCornerRadius(gap);
        way.setBackground(round);
        way.setOnClickListener(v -> { away(); open(SETUP); });
        way.setVisibility(View.GONE);
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, Math.round(44 * m.density), Gravity.TOP | Gravity.END);
        corner.topMargin = Math.round(8 * m.density);
        corner.setMarginEnd(Math.round(16 * m.density));
        root.addView(way, corner);
        HubService.start(this);
        if (b == null) came(getIntent());
        await();
        ui.postDelayed(this::rest, 30000);
    }

    private static FrameLayout.LayoutParams full() { return new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT); }

    private void await() {
        if (isDestroyed()) return;
        if (HubService.problem != null) { say.setText(getString(R.string.failed, HubService.problem)); return; }
        if (!HubService.ready) { ui.postDelayed(this::await, 150); return; }
        new Thread(() -> {
            PyObject hub = Python.getInstance().getModule("phonehub");
            String page = hub.callAttr("first_page").toString(), read = code;
            code = null;
            String to = read == null ? page : read.startsWith("/") ? read : hub.callAttr("offer", read).toString();
            ui.post(() -> { first = page; begin(to); });
        }).start();
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); came(i); }

    /** The camera read the code of a main hub, or somebody wants the page of this device. Joining is only a question there. */
    private void came(Intent i) {
        String read = i == null ? null : i.getBooleanExtra("setup", false) ? SETUP : i.getDataString();
        if (read == null || !read.equals(SETUP) && !read.startsWith("homehub:")) return;
        i.setData(null).removeExtra("setup");
        if (web == null) { code = read; return; }
        if (read.equals(SETUP)) { open(SETUP); return; }
        new Thread(() -> {
            String page = Python.getInstance().getModule("phonehub").callAttr("offer", read).toString();
            ui.post(() -> open(page));
        }).start();
    }

    /** hub: who looks through the camera of this device. null: nobody. No page can cover this sign. */
    void sign(String hub) {
        if (hub != null) signed.setText(getString(R.string.eyes_on, hub));
        sign.setVisibility(hub == null ? View.GONE : View.VISIBLE);
        sign.bringToFront();
    }

    /** After a touch on the photo frame, StandBy or the home page: the way to the switches of this device. The pages of a main hub have no link to them. */
    private void offerWay() {
        String url = web == null ? null : web.getUrl();
        if (url == null || video != null || cover.getVisibility() == View.VISIBLE || sign.getVisibility() == View.VISIBLE || !calm(url) && !"/".equals(Uri.parse(url).getPath())) { away(); return; }
        way.setVisibility(View.VISIBLE);
        way.bringToFront();
        ui.removeCallbacks(hide);
        ui.postDelayed(hide, 6000);
    }

    private final Runnable hide = this::away;

    private void away() { ui.removeCallbacks(hide); way.setVisibility(View.GONE); }

    void askForNotes() { if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, NOTES); }

    void askForCamera() { requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA); }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] said) {
        super.onRequestPermissionsResult(code, names, said);
        boolean yes = said.length > 0 && said[0] == PackageManager.PERMISSION_GRANTED;
        if (code == NOTES && yes) HubService.start(this);           // shows its notification again, now for real
        if (code != CAMERA) return;
        new Thread(() -> Python.getInstance().getModule("phonehub").callAttr("allowed", yes)).start();
    }

    @Override protected void onStart() { super.onStart(); seen = true; Device.get(this).eyes.guard(); Device.get(this).eyes.back(); }

    @Override protected void onStop() {
        super.onStop();
        if (now != this) return;
        seen = false;
        Device.get(this).eyes.hidden();         // never while the sign cannot be seen
    }

    /** The photo frame or StandBy, here or on the main hub. */
    private static boolean calm(String url) {
        String path = url == null ? "" : String.valueOf(Uri.parse(url).getPath());
        return path.equals("/frame") || path.equals("/a/standby");
    }

    private static String origin(Uri u) { return u.getScheme() + "://" + u.getEncodedAuthority(); }

    /** Is it a page of the main hub that this device is a screen of? */
    private boolean there(String url) { String hub = Device.get(this).there; return url != null && !hub.isEmpty() && url.startsWith(hub + "/"); }

    private void begin(String page) {
        if (isDestroyed()) return;
        try {
            web = new WebView(this);
        } catch (RuntimeException e) {          // Android is just updating it, or it is switched off
            old();
            return;
        }
        Matcher m = Pattern.compile("Chrome/(\\d+)").matcher(web.getSettings().getUserAgentString());
        if (m.find() && Integer.parseInt(m.group(1)) < OLDEST) { old(); return; }
        web.setBackgroundColor(calm(page) ? Color.BLACK : getColor(R.color.ground));     // no white flash next to the bed
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);       // music and the bell of a timer start by themselves
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Extras());
        root.addView(web, 0, full());
        hello.setVisibility(View.GONE);
        light();
        open(page);
    }

    private void old() {
        hello.setVisibility(View.VISIBLE);
        say.setText(R.string.old_browser);
        if (hello.getChildCount() > 1) return;
        Button b = new Button(this);
        b.setText(R.string.update);
        b.setOnClickListener(v -> {
            for (String at : new String[]{"market://details?id=", "https://play.google.com/store/apps/details?id="})
                try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(at + "com.google.android.webview"))); return; } catch (Exception ignored) { }
        });
        hello.addView(b, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
    }

    /** A page of this device's own hub, or with the whole address one of the main hub. */
    void open(String page) {
        if (web == null) return;
        if (picked != null) { answer(null); finishActivity(PICK); }
        web.loadUrl(page.startsWith("/") ? HUB + page : page);
    }

    void reload() { if (web != null && picked == null) web.reload(); }

    /** Give the page the files it asked for. It has to get an answer before another page opens, or no page can ask for files again. */
    private void answer(Uri[] files) {
        ValueCallback<Uri[]> p = picked;
        picked = null;
        if (p != null) p.onReceiveValue(files);
    }

    /** The light of the screen, and black when it is switched off. A touch brings it back. */
    void light() {
        Device d = Device.get(this);
        WindowManager.LayoutParams p = getWindow().getAttributes();
        p.screenBrightness = !d.lit() ? 0.004f : d.follows() ? WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE : Math.max(0.004f, d.brightness() / 100f);
        getWindow().setAttributes(p);
        cover.setText(d.guards() && d.eyes.allowed() ? getString(R.string.guards) : "");           // the camera is on, so the dark screen says so
        cover.setVisibility(d.lit() ? View.GONE : View.VISIBLE);
        if (!d.lit()) away();
    }

    /** The words on the dark screen move a little now and then: some screens keep a trace of what stands at the same place for hours. */
    private void elsewhere() {
        int gap = Math.round(28 * getResources().getDisplayMetrics().density);
        cover.setPadding(gap, gap, gap, gap + (int) (Math.random() * cover.getHeight() * .6));
    }

    /** After five minutes without a touch, back to the photo frame or StandBy when that is what the phone starts with. */
    private void rest() {
        if (isDestroyed()) return;
        ui.postDelayed(this::rest, 30000);
        if (cover.getVisibility() == View.VISIBLE) elsewhere();
        if (web == null || first == null || picked != null || SystemClock.elapsedRealtime() - touched < REST) return;
        new Thread(() -> {
            String page = Python.getInstance().getModule("phonehub").callAttr("first_page").toString();
            ui.post(() -> {
                first = page;
                if (web == null) return;
                if (calm(web.getUrl()) || !calm(page)) return;
                // Not while somebody chooses files, or while the page still sends them.
                web.evaluateJavascript("window.busy === true", busy -> { if (picked == null && !"true".equals(busy)) open(page); });
            });
        }).start();
    }

    @Override public boolean dispatchTouchEvent(MotionEvent e) { touched = SystemClock.elapsedRealtime(); Device.get(this).touched(); if (e.getActionMasked() == MotionEvent.ACTION_DOWN) ui.post(this::offerWay); return super.dispatchTouchEvent(e); }

    /** The phone went from light to dark, or back. The window stays, so that the music goes on. */
    @Override public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        setTheme(R.style.Hub);
        root.setBackgroundColor(getColor(R.color.ground));
        say.setTextColor(getColor(R.color.ink));
    }

    @Override public void onWindowFocusChanged(boolean has) { super.onWindowFocusChanged(has); if (has) whole(); }

    @SuppressWarnings("deprecation")
    private void whole() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) { c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE); c.hide(WindowInsets.Type.systemBars()); }
        }
        // Also the older way: on Android 11 the first touch would only bring the buttons back.
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (video != null) { videoDone.onCustomViewHidden(); return; }
        String url = web == null ? null : web.getUrl();
        if (url == null || url.startsWith(HUB + SETUP)) { moveTaskToBack(true); return; }
        // One page back, but from a home page always to the page of this device, and from there out. So it never goes round in a circle.
        String hub = there(url) ? Device.get(this).there : HUB;
        WebBackForwardList l = web.copyBackForwardList();
        String before = l.getCurrentIndex() > 0 ? l.getItemAtIndex(l.getCurrentIndex() - 1).getUrl() : "";
        if ("/".equals(Uri.parse(url).getPath())) open(SETUP);
        else if (before.startsWith(hub + "/")) web.goBack();
        else open(!there(url) && !Device.get(this).there.isEmpty() ? SETUP : hub + "/");
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != PICK || picked == null) return;
        touched = SystemClock.elapsedRealtime();            // choosing files is not a rest
        Uri[] files = null;
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                files = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < files.length; i++) files[i] = data.getClipData().getItemAt(i).getUri();
            } else if (data.getData() != null) files = new Uri[]{data.getData()};
        }
        answer(files);
    }

    @Override protected void onResume() { super.onResume(); if (now != this) { now = this; if (web != null) light(); } }

    @Override protected void onDestroy() {
        if (now == this) now = null;
        if (web != null) { root.removeView(web); web.destroy(); web = null; }
        super.onDestroy();
    }

    private class Pages extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if (!r.isForMainFrame() || HUB.equals(origin(u)) || there(origin(u) + "/")) return false;
            if ("http".equals(u.getScheme()) || "https".equals(u.getScheme()))
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
            return true;                        // other pages open in the browser, never inside the hub
        }

        @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (!r.isForMainFrame()) return;
            String url = r.getUrl().toString();             // the hub is just starting again, or the main hub is away: then the page here waits for it
            ui.postDelayed(() -> { if (web == v) v.loadUrl(there(url) ? HUB + SETUP + "?wait" : url.startsWith(HUB + "/") ? url : HUB + SETUP); }, 1000);
        }

        @Override public void doUpdateVisitedHistory(WebView v, String url, boolean again) { at = url == null ? "" : url; }

        @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            String was = v.getUrl();
            root.removeView(v);
            v.destroy();
            if (web == v) { web = null; begin(was != null && (was.startsWith(HUB + "/") || there(was)) ? was : first); }
            return true;
        }
    }

    private class Extras extends WebChromeClient {
        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> done, FileChooserParams p) {
            answer(null);
            picked = done;
            Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE);
            String[] kinds = p.getAcceptTypes();
            boolean photos = kinds != null && kinds.length > 0 && kinds[0].contains("image"), music = kinds != null && kinds.length > 0 && kinds[0].contains("audio");
            i.setType(photos ? "image/*" : music ? "audio/*" : "*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            // Android starts with "Recent files", which is often empty although there is music on the phone.
            if (music && Build.VERSION.SDK_INT >= 26) i.putExtra(DocumentsContract.EXTRA_INITIAL_URI, DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Music"));
            try {
                startActivityForResult(i, PICK);
            } catch (Exception e) {
                picked = null;
                return false;
            }
            return true;
        }

        @Override public void onShowCustomView(View v, CustomViewCallback done) {
            if (video != null) { done.onCustomViewHidden(); return; }
            video = v;
            videoDone = done;
            root.addView(v, full());
            cover.bringToFront();
            sign.bringToFront();
        }

        @Override public void onHideCustomView() {
            if (video != null) root.removeView(video);
            video = null;
            videoDone = null;
            whole();
        }
    }
}
