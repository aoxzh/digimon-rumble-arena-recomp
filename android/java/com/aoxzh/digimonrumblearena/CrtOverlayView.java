package com.aoxzh.digimonrumblearena;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.view.MotionEvent;
import android.view.View;

/**
 * Lightweight hardware-accelerated CRT / Scanlines / Sony Trinitron aperture-grille
 * overlay drawn directly above the Vulkan SDL surface on Android.
 *
 * Uses tiny pre-baked repeating BitmapShader tiles + a cached RadialGradient
 * vignette so rendering costs only 1-2 GPU quad draws per frame with zero readback.
 */
public class CrtOverlayView extends View {
    private String crtFilter = "raw";
    private boolean scanlines = false;
    private float scanlineStrength = 0.45f;

    private final Paint tilePaint = new Paint();
    private final Paint vignettePaint = new Paint();
    private final Paint tintPaint = new Paint();
    private Bitmap patternBmp;
    private int cachedW = 0;
    private int cachedH = 0;

    public CrtOverlayView(Context context) {
        super(context);
        setClickable(false);
        setFocusable(false);
        setFocusableInTouchMode(false);
        setWillNotDraw(false);
    }

    public void configure(String filter, boolean scanlinesOn, float strength) {
        this.crtFilter = (filter != null) ? filter : "raw";
        this.scanlines = scanlinesOn;
        this.scanlineStrength = Math.max(0.10f, Math.min(0.90f, strength));
        rebuildPattern();
        boolean active = isEffectActive();
        setVisibility(active ? VISIBLE : GONE);
        invalidate();
    }

    public String getCrtFilter() {
        return crtFilter;
    }

    public boolean isScanlinesEnabled() {
        return scanlines;
    }

    public float getScanlineStrength() {
        return scanlineStrength;
    }

    private boolean isEffectActive() {
        return scanlines || !"raw".equals(crtFilter);
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        return false;
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        cachedW = w;
        cachedH = h;
        rebuildVignette();
    }

    private void rebuildVignette() {
        if (cachedW <= 0 || cachedH <= 0) {
            vignettePaint.setShader(null);
            return;
        }
        float cx = cachedW * 0.5f;
        float cy = cachedH * 0.5f;
        float r = (float) Math.hypot(cx, cy);
        int edgeAlpha = "crt".equals(crtFilter) ? 135
                : "trinitron".equals(crtFilter) ? 105
                : "composite".equals(crtFilter) ? 85 : 0;
        if (edgeAlpha > 0) {
            vignettePaint.setShader(new RadialGradient(
                    cx, cy, r,
                    new int[]{ Color.TRANSPARENT, Color.TRANSPARENT, Color.argb(edgeAlpha, 0, 0, 8) },
                    new float[]{ 0.0f, 0.68f, 1.0f },
                    Shader.TileMode.CLAMP
            ));
        } else {
            vignettePaint.setShader(null);
        }
    }

    private void rebuildPattern() {
        if (patternBmp != null) {
            patternBmp.recycle();
            patternBmp = null;
        }
        tilePaint.setShader(null);
        tintPaint.setColor(Color.TRANSPARENT);

        if (!isEffectActive()) {
            rebuildVignette();
            return;
        }

        boolean showScan = scanlines || "crt".equals(crtFilter) || "trinitron".equals(crtFilter);
        float effStrength = scanlines ? scanlineStrength : Math.min(scanlineStrength, 0.35f);
        int darkAlpha = Math.round(effStrength * 195f);

        if ("trinitron".equals(crtFilter)) {
            // 6x4 repeating Sony Trinitron RGB aperture grille + crisp scanline rows
            patternBmp = Bitmap.createBitmap(6, 4, Bitmap.Config.ARGB_8888);
            int gA = 28;
            int[] cols = {
                    Color.argb(gA, 255, 48, 48), Color.argb(gA, 255, 48, 48),
                    Color.argb(gA, 48, 255, 72), Color.argb(gA, 48, 255, 72),
                    Color.argb(gA, 64, 120, 255), Color.argb(gA, 64, 120, 255)
            };
            int scanRow = Color.argb(darkAlpha, 0, 0, 0);
            int midRow = Color.argb(darkAlpha / 3, 0, 0, 0);
            for (int y = 0; y < 4; y++) {
                for (int x = 0; x < 6; x++) {
                    if (y == 3) {
                        patternBmp.setPixel(x, y, scanRow);
                    } else if (y == 2) {
                        patternBmp.setPixel(x, y, midRow);
                    } else {
                        patternBmp.setPixel(x, y, cols[x]);
                    }
                }
            }
        } else if ("composite".equals(crtFilter)) {
            // Warm NTSC composite tint + softer alternating scan rows
            tintPaint.setColor(Color.argb(18, 255, 224, 180));
            patternBmp = Bitmap.createBitmap(4, 4, Bitmap.Config.ARGB_8888);
            int soft = Color.argb(showScan ? (int) (darkAlpha * 0.72f) : 42, 16, 8, 24);
            int subtle = Color.argb(14, 255, 240, 210);
            for (int y = 0; y < 4; y++) {
                for (int x = 0; x < 4; x++) {
                    patternBmp.setPixel(x, y, (y == 3) ? soft : ((x & 1) == 0 ? subtle : Color.TRANSPARENT));
                }
            }
        } else if (showScan) {
            // Pure scanlines / classic CRT phosphor scanline bands
            patternBmp = Bitmap.createBitmap(2, 4, Bitmap.Config.ARGB_8888);
            int scanRow = Color.argb(darkAlpha, 0, 0, 0);
            int halfRow = Color.argb(darkAlpha / 3, 0, 0, 0);
            for (int y = 0; y < 4; y++) {
                int c = (y == 3) ? scanRow : (y == 2 ? halfRow : Color.TRANSPARENT);
                patternBmp.setPixel(0, y, c);
                patternBmp.setPixel(1, y, c);
            }
        }

        if (patternBmp != null) {
            tilePaint.setShader(new BitmapShader(patternBmp, Shader.TileMode.REPEAT, Shader.TileMode.REPEAT));
        }
        rebuildVignette();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        if (!isEffectActive()) return;
        int w = getWidth();
        int h = getHeight();
        if (tintPaint.getColor() != Color.TRANSPARENT) {
            canvas.drawRect(0, 0, w, h, tintPaint);
        }
        if (tilePaint.getShader() != null) {
            canvas.drawRect(0, 0, w, h, tilePaint);
        }
        if (vignettePaint.getShader() != null) {
            canvas.drawRect(0, 0, w, h, vignettePaint);
        }
    }
}
