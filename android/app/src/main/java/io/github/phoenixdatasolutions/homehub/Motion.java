package io.github.phoenixdatasolutions.homehub;

import android.media.Image;
import android.os.SystemClock;

import java.nio.ByteBuffer;

/** Does somebody move in front of the camera?
 *
 *  Copied from FreeKiosk, https://github.com/RushB-fr/freekiosk, commit 9b207af: analyseMotion() and its values in Camera2MjpegSource.kt.
 *  MIT License, Copyright (c) 2025 Rushb. The whole text is in android/hub/thisphone-notices.txt, and in the app under Licences.
 *  Changed here: Java instead of Kotlin, it reads the picture where the camera put it, and it waits longer at the start. */
final class Motion {
    private static final long EVERY = 500;              // how often two pictures are compared, in thousandths of a second
    /** From here on a point counts as changed (0 to 255). FreeKiosk measured a still room: with 10 up to 8 of 100 points change by themselves, with 20 only one. */
    private static final int DELTA = 20;
    private static final int STEP = 8;                  // one point out of 8 in each direction is enough to see a person
    private static final int WARM = 4;                  // comparisons to leave out while the camera gets used to the light, and to the screen that has just gone dark
    private static final double SHARE = .08;            // so many of the points have to change
    private int[] before;
    private int warm = WARM;
    private long last;

    boolean moved(Image i) {
        long now = SystemClock.elapsedRealtime();
        if (now - last < EVERY) return false;
        last = now;
        Image.Plane p = i.getPlanes()[0];               // how bright each point is. The colours are not needed.
        ByteBuffer b = p.getBuffer();
        int columns = i.getWidth() / STEP, rows = i.getHeight() / STEP, row = p.getRowStride(), each = p.getPixelStride(), n = 0;
        int[] points = new int[columns * rows];
        for (int y = 0; y < rows; y++)
            for (int x = 0; x < columns; x++) points[n++] = b.get(y * STEP * row + x * STEP * each) & 0xFF;
        int[] old = before;
        before = points;
        if (old == null || old.length != points.length) return false;
        if (warm > 0) { warm--; return false; }
        int changed = 0;
        for (int k = 0; k < points.length; k++) if (Math.abs(points[k] - old[k]) > DELTA) changed++;
        return (double) changed / points.length >= SHARE;
    }
}
