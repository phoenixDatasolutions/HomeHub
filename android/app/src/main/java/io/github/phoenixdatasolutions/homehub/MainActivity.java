package io.github.phoenixdatasolutions.homehub;

import android.app.Activity;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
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

import com.chaquo.python.Python;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Shows the pages of the hub on the whole screen. */
public class MainActivity extends Activity {
    static MainActivity now;
    static final String HUB = "http://127.0.0.1:8090";
    static final int PICK = 7, OLDEST = 111;            // the pages need this version of the browser inside Android
    static final long REST = 5 * 60 * 1000;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private WebView web;
    private View cover, video;
    private WebChromeClient.CustomViewCallback videoDone;
    private LinearLayout hello;
    private TextView say;
    private ValueCallback<Uri[]> picked;
    private String first;
    private long touched = SystemClock.elapsedRealtime();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        MainActivity older = now;               // Android makes a second window when the hub becomes the home screen. One is enough: two would both play.
        now = this;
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
        cover = new View(this);
        cover.setBackgroundColor(Color.BLACK);
        cover.setVisibility(View.GONE);
        cover.setOnClickListener(v -> Device.get(this).wake());
        root.addView(cover, full());
        HubService.start(this);
        await();
        ui.postDelayed(this::rest, 30000);
    }

    private static FrameLayout.LayoutParams full() { return new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT); }

    private void await() {
        if (isDestroyed()) return;
        if (HubService.problem != null) { say.setText(getString(R.string.failed, HubService.problem)); return; }
        if (!HubService.ready) { ui.postDelayed(this::await, 150); return; }
        new Thread(() -> {
            String page = Python.getInstance().getModule("phonehub").callAttr("first_page").toString();
            ui.post(() -> { first = page; begin(page); });
        }).start();
    }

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
        web.setBackgroundColor(page.startsWith("/frame") || page.startsWith("/a/standby") ? Color.BLACK : getColor(R.color.ground));     // no white flash next to the bed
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

    void open(String path) {
        if (web == null) return;
        if (picked != null) { answer(null); finishActivity(PICK); }
        web.loadUrl(HUB + path);
    }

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
        cover.setVisibility(d.lit() ? View.GONE : View.VISIBLE);
    }

    /** After five minutes without a touch, back to the photo frame or StandBy when that is what the phone starts with. */
    private void rest() {
        if (isDestroyed()) return;
        ui.postDelayed(this::rest, 30000);
        if (web == null || first == null || picked != null || SystemClock.elapsedRealtime() - touched < REST) return;
        new Thread(() -> {
            String page = Python.getInstance().getModule("phonehub").callAttr("first_page").toString();
            ui.post(() -> {
                first = page;
                if (web == null) return;
                String path = web.getUrl() == null ? "" : String.valueOf(Uri.parse(web.getUrl()).getPath());
                boolean calm = path.equals("/frame") || path.equals("/a/standby");
                if (calm || !page.startsWith("/frame") && !page.startsWith("/a/standby")) return;
                // Not while somebody chooses files, or while the page still sends them.
                web.evaluateJavascript("window.busy === true", busy -> { if (picked == null && !"true".equals(busy)) open(page); });
            });
        }).start();
    }

    @Override public boolean dispatchTouchEvent(MotionEvent e) { touched = SystemClock.elapsedRealtime(); return super.dispatchTouchEvent(e); }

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
        if (web != null && web.canGoBack()) { web.goBack(); return; }
        if (web != null && web.getUrl() != null && !"/".equals(Uri.parse(web.getUrl()).getPath())) { open("/"); return; }
        moveTaskToBack(true);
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
            if (!r.isForMainFrame() || HUB.equals(u.getScheme() + "://" + u.getAuthority())) return false;
            if ("http".equals(u.getScheme()) || "https".equals(u.getScheme()))
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
            return true;                        // other pages open in the browser, never inside the hub
        }

        @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r.isForMainFrame()) ui.postDelayed(() -> { if (web == v) v.loadUrl(r.getUrl().toString()); }, 1000);       // the hub is just starting again
        }

        @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            String at = v.getUrl();
            root.removeView(v);
            v.destroy();
            if (web == v) { web = null; begin(at != null && at.startsWith(HUB) ? at.substring(HUB.length()) : first); }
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
        }

        @Override public void onHideCustomView() {
            if (video != null) root.removeView(video);
            video = null;
            videoDone = null;
            whole();
        }
    }
}
