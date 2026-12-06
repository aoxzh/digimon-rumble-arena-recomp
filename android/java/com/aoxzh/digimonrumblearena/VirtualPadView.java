package com.aoxzh.digimonrumblearena;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.hardware.input.InputManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.util.SparseArray;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;

import java.util.Locale;

/**
 * Foldable-aware on-screen PSX DualShock pad drawn over the Vulkan SDL surface.
 *
 * - Responsive layout scales cleanly on both 20:9 phones and near-square foldables
 *   (e.g. Samsung Galaxy Z Fold inner displays).
 * - Includes D-Pad / Left Analog Stick, Face buttons, L1/R1, L2/R2, START, SELECT.
 * - Polls DualShock rumble motors from native code via nativePollRumble() and drives
 *   Android's amplitude-controlled Vibrator motor in real time.
 * - Multilingual (EN / ZH / JA) live settings sheet with instant CRT Filter & Scanlines
 *   switching wired directly into CrtOverlayView.
 */
public class VirtualPadView extends View {
    private static final int BIT_SELECT = 0x0001, BIT_L3 = 0x0002,
            BIT_R3 = 0x0004, BIT_START = 0x0008, BIT_UP = 0x0010,
            BIT_RIGHT = 0x0020, BIT_DOWN = 0x0040, BIT_LEFT = 0x0080,
            BIT_L2 = 0x0100, BIT_R2 = 0x0200, BIT_L1 = 0x0400, BIT_R1 = 0x0800,
            BIT_TRIANGLE = 0x1000, BIT_CIRCLE = 0x2000, BIT_CROSS = 0x4000,
            BIT_SQUARE = 0x8000;

    private static final int K_BTN = 0, K_DPAD = 1, K_STICK = 2, K_MENU = 3;
    private static final int SH_CIRCLE = 0, SH_PILL = 1;
    private static final int BTN_COUNT = 10;

    private static final String[] CRT_MODES = { "raw", "crt", "trinitron", "composite" };

    private static class Ctrl {
        int kind, bit, shape;
        float cx, cy, r;
        float hw, hh;
        boolean pressed;
        String label;
        int sym;
    }

    private final Ctrl[] ctrls = new Ctrl[13];
    private Ctrl dpad, stick, menu;
    private float unit = 1f;

    private int dpadBits, dpadPtr = -1, stickPtr = -1;
    private float stickDx, stickDy;

    /* settings sheet */
    private boolean settingsOpen, editingSlider;
    private int editRow = -1;
    private RectF panelRect;
    private final RectF[] rowRects = new RectF[8];
    private float opacity = 0.48f, scale = 1.0f;
    private boolean touchHapticOn = true, stickMode = false;
    private boolean gameRumbleOn = true;
    private int rumbleStrengthPct = 100;
    private boolean hiddenByGamepad = false;

    private CrtOverlayView crtOverlay;
    private String crtFilter = "raw";
    private boolean scanlinesOn = false;
    private float scanlineStrength = 0.45f;

    private final Handler rumbleHandler = new Handler(Looper.getMainLooper());
    private boolean rumbleLoopRunning = false;
    private boolean lastWasRumbling = false;
    private Vibrator cachedVibrator;

    private final Paint pFill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint pEdge = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint pSym  = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint pTxt  = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path  path  = new Path();

    private static final int SYM_TRI = 0, SYM_CIRC = 1, SYM_CROSS = 2, SYM_SQ = 3;
    private static final int[] SYM_COL = { 0xFF54D67A, 0xFFFF6B6B,
                                           0xFF8AB8FF, 0xFFFF8AD8 };

    public VirtualPadView(Context c) {
        super(c);
        SharedPreferences sp = prefs();
        opacity = clamp(sp.getFloat("opacity", 0.48f), 0.20f, 0.85f);
        scale   = clamp(sp.getFloat("scale", 1.0f), 0.6f, 1.5f);
        touchHapticOn = sp.getBoolean("vib", true);
        stickMode = sp.getBoolean("stick", false);

        SharedPreferences lsp = launcherPrefs();
        gameRumbleOn = lsp.getBoolean("rumble", true);
        try {
            rumbleStrengthPct = Integer.parseInt(lsp.getString("rumble_strength", "100"));
        } catch (Exception ignored) {
            rumbleStrengthPct = 100;
        }
        crtFilter = lsp.getString("crt_filter", "raw");
        scanlinesOn = lsp.getBoolean("scanlines", false);
        try {
            scanlineStrength = Float.parseFloat(lsp.getString("scanline_strength", "0.45"));
        } catch (Exception ignored) {
            scanlineStrength = 0.45f;
        }

        setFocusable(false);
        buildCtrls();
    }

    public void attachCrtOverlay(CrtOverlayView overlay) {
        this.crtOverlay = overlay;
        if (overlay != null) {
            crtFilter = overlay.getCrtFilter();
            scanlinesOn = overlay.isScanlinesEnabled();
            scanlineStrength = overlay.getScanlineStrength();
        }
    }

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences("digimon_vpad", Context.MODE_PRIVATE);
    }

    private SharedPreferences launcherPrefs() {
        return getContext().getSharedPreferences("dra_launcher", Context.MODE_PRIVATE);
    }

    private static float clamp(float v, float lo, float hi) {
        return v < lo ? lo : (v > hi ? hi : v);
    }

    private boolean isZh() {
        return Locale.getDefault().getLanguage().startsWith("zh");
    }

    private boolean isJa() {
        return Locale.getDefault().getLanguage().startsWith("ja");
    }

    private String t(String en, String zh, String ja) {
        if (isZh()) return zh;
        if (isJa()) return ja;
        return en;
    }

    private void buildCtrls() {
        int i = 0;
        ctrls[i++] = face(BIT_TRIANGLE, SYM_TRI);
        ctrls[i++] = face(BIT_CIRCLE, SYM_CIRC);
        ctrls[i++] = face(BIT_CROSS, SYM_CROSS);
        ctrls[i++] = face(BIT_SQUARE, SYM_SQ);
        ctrls[i++] = pill(BIT_L1, "L1");
        ctrls[i++] = pill(BIT_R1, "R1");
        ctrls[i++] = pill(BIT_L2, "L2");
        ctrls[i++] = pill(BIT_R2, "R2");
        ctrls[i++] = pill(BIT_START, "START");
        ctrls[i++] = pill(BIT_SELECT, "SELECT");
        dpad = new Ctrl(); dpad.kind = K_DPAD; ctrls[i++] = dpad;
        stick = new Ctrl(); stick.kind = K_STICK; ctrls[i++] = stick;
        menu = new Ctrl(); menu.kind = K_MENU; ctrls[i] = menu;
    }

    private Ctrl face(int bit, int sym) {
        Ctrl c = new Ctrl();
        c.kind = K_BTN; c.bit = bit; c.shape = SH_CIRCLE; c.sym = sym;
        return c;
    }

    private Ctrl pill(int bit, String label) {
        Ctrl c = new Ctrl();
        c.kind = K_BTN; c.bit = bit; c.shape = SH_PILL; c.label = label;
        return c;
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        InputManager im = (InputManager) getContext().getSystemService(Context.INPUT_SERVICE);
        if (im != null) im.registerInputDeviceListener(padListener, null);
        updateHidden();
        startRumbleLoop();
    }

    @Override protected void onDetachedFromWindow() {
        stopRumbleLoop();
        InputManager im = (InputManager) getContext().getSystemService(Context.INPUT_SERVICE);
        if (im != null) im.unregisterInputDeviceListener(padListener);
        releaseAll();
        try { nativeSetLive(false); } catch (UnsatisfiedLinkError ignored) {}
        super.onDetachedFromWindow();
    }

    private final InputManager.InputDeviceListener padListener =
            new InputManager.InputDeviceListener() {
        @Override public void onInputDeviceAdded(int id) { updateHidden(); }
        @Override public void onInputDeviceRemoved(int id) { updateHidden(); }
        @Override public void onInputDeviceChanged(int id) { updateHidden(); }
    };

    private static boolean gamepadPresent() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d == null) continue;
            int s = d.getSources();
            if ((s & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                    || (s & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK)
                return true;
        }
        return false;
    }

    private void updateHidden() {
        boolean hide = gamepadPresent();
        if (hide != hiddenByGamepad) {
            hiddenByGamepad = hide;
            setVisibility(hide ? GONE : VISIBLE);
            if (hide) releaseAll();
        }
        try { nativeSetLive(!hide); } catch (UnsatisfiedLinkError ignored) {}
    }

    /* ── real DualShock game rumble -> Android Vibrator ─────────────────── */

    private final Runnable rumbleTick = new Runnable() {
        @Override public void run() {
            if (!rumbleLoopRunning) return;
            pollGameRumble();
            rumbleHandler.postDelayed(this, 45);
        }
    };

    private void startRumbleLoop() {
        if (rumbleLoopRunning) return;
        rumbleLoopRunning = true;
        rumbleHandler.postDelayed(rumbleTick, 100);
    }

    private void stopRumbleLoop() {
        rumbleLoopRunning = false;
        rumbleHandler.removeCallbacks(rumbleTick);
        if (lastWasRumbling) {
            Vibrator v = getVibrator();
            if (v != null) v.cancel();
            lastWasRumbling = false;
        }
    }

    private void pollGameRumble() {
        if (!gameRumbleOn || hiddenByGamepad || rumbleStrengthPct <= 0) {
            if (lastWasRumbling) {
                Vibrator v = getVibrator();
                if (v != null) v.cancel();
                lastWasRumbling = false;
            }
            return;
        }
        int packed;
        try {
            packed = nativePollRumble();
        } catch (UnsatisfiedLinkError ignored) {
            return;
        }
        int small = (packed >> 8) & 0xFF;
        int large = packed & 0xFF;
        if (small == 0 && large == 0) {
            if (lastWasRumbling) {
                Vibrator v = getVibrator();
                if (v != null) v.cancel();
                lastWasRumbling = false;
            }
            return;
        }
        int rawAmp = Math.max(large, small > 0 ? 155 : 0);
        int amp = Math.max(18, Math.min(255, (rawAmp * rumbleStrengthPct) / 100));
        Vibrator v = getVibrator();
        if (v != null && v.hasVibrator()) {
            v.vibrate(VibrationEffect.createOneShot(55, amp));
            lastWasRumbling = true;
        }
    }

    /* ── foldable-aware layout ──────────────────────────────────────────── */

    @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
        super.onSizeChanged(w, h, ow, oh);
        if (w <= 0 || h <= 0) return;

        float aspect = (float) w / (float) h;
        boolean foldableSquare = aspect < 1.48f;
        boolean tallPortrait = h > w * 0.95f;

        /* Cap unit by BOTH width and height so near-square foldable inner
         * screens (e.g. Galaxy Z Fold 5 1812x2176) never produce giant buttons. */
        unit = Math.min(w / 1450f, h / 820f) * scale;

        float cyL = tallPortrait ? (h - 240 * unit)
                : (foldableSquare ? (h - 215 * unit) : (h - 195 * unit));
        float edgePad = foldableSquare ? 185 * unit : 178 * unit;
        float cxL = edgePad;
        float cxR = w - edgePad;

        dpad.cx = cxL; dpad.cy = cyL; dpad.r = 148 * unit;
        stick.cx = cxL; stick.cy = cyL; stick.r = 158 * unit;

        float d = 88 * unit, br = 54 * unit;
        ctrls[0].cx = cxR;     ctrls[0].cy = cyL - d;  // triangle
        ctrls[1].cx = cxR + d; ctrls[1].cy = cyL;      // circle
        ctrls[2].cx = cxR;     ctrls[2].cy = cyL + d;  // cross
        ctrls[3].cx = cxR - d; ctrls[3].cy = cyL;      // square
        for (int k = 0; k < 4; k++) { ctrls[k].r = br; }

        /* On tall/unfolded portrait foldables, anchor L1/L2/R1/R2 directly above
         * the thumb controls instead of the unreachable top corners. */
        float shY1 = tallPortrait ? (cyL - 290 * unit) : (foldableSquare ? 96 * unit : 72 * unit);
        float shY2 = shY1 + 68 * unit;
        pillAt(ctrls[4], 112 * unit,     shY1, 86 * unit, 30 * unit); // L1
        pillAt(ctrls[5], w - 112 * unit, shY1, 86 * unit, 30 * unit); // R1
        pillAt(ctrls[6], 112 * unit,     shY2, 76 * unit, 26 * unit); // L2
        pillAt(ctrls[7], w - 112 * unit, shY2, 76 * unit, 26 * unit); // R2

        float bottomPillY = h - 48 * unit;
        pillAt(ctrls[8], w / 2f + 92 * unit, bottomPillY, 58 * unit, 22 * unit); // START
        pillAt(ctrls[9], w / 2f - 92 * unit, bottomPillY, 58 * unit, 22 * unit); // SELECT

        menu.cx = w / 2f;
        menu.cy = 44 * unit;
        menu.r = 28 * unit;
    }

    private void pillAt(Ctrl c, float cx, float cy, float hw, float hh) {
        c.cx = cx; c.cy = cy; c.hw = hw; c.hh = hh; c.r = 0;
    }

    /* ── input ──────────────────────────────────────────────────────────── */

    private final SparseArray<Ctrl> held = new SparseArray<>();

    @SuppressLint("ClickableViewAccessibility")
    @Override public boolean onTouchEvent(MotionEvent ev) {
        if (settingsOpen) return onSettingsTouch(ev);
        switch (ev.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_POINTER_DOWN: {
                int i = ev.getActionIndex();
                grab(ev.getPointerId(i), ev.getX(i), ev.getY(i));
                return true;
            }
            case MotionEvent.ACTION_MOVE: {
                for (int i = 0; i < ev.getPointerCount(); i++)
                    drag(ev.getPointerId(i), ev.getX(i), ev.getY(i));
                return true;
            }
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_POINTER_UP: {
                int i = ev.getActionIndex();
                lift(ev.getPointerId(i));
                return true;
            }
            case MotionEvent.ACTION_CANCEL:
                releaseAll();
                return true;
        }
        return false;
    }

    private Ctrl hit(float x, float y) {
        if (hitMenu(x, y)) return menu;
        if (stickMode && inside(x, y, stick.cx, stick.cy, stick.r)) return stick;
        if (!stickMode && inside(x, y, dpad.cx, dpad.cy, dpad.r)) return dpad;
        for (int k = 0; k < BTN_COUNT; k++) {
            Ctrl c = ctrls[k];
            if (c.shape == SH_CIRCLE) {
                if (inside(x, y, c.cx, c.cy, c.r * 1.18f)) return c;
            } else if (Math.abs(x - c.cx) <= c.hw && Math.abs(y - c.cy) <= c.hh) {
                return c;
            }
        }
        return null;
    }

    private boolean hitMenu(float x, float y) {
        return inside(x, y, menu.cx, menu.cy, menu.r * 1.6f);
    }

    private static boolean inside(float x, float y, float cx, float cy, float r) {
        float dx = x - cx, dy = y - cy;
        return dx * dx + dy * dy <= r * r;
    }

    private void grab(int pid, float x, float y) {
        if (hitMenu(x, y)) {
            settingsOpen = true;
            releaseAll();
            invalidate();
            return;
        }
        Ctrl c = hit(x, y);
        if (c == null) { held.put(pid, null); return; }
        held.put(pid, c);
        if (c.kind == K_DPAD) {
            dpadPtr = pid;
            moveDpad(x, y);
        } else if (c.kind == K_STICK) {
            stickPtr = pid;
            moveStick(x, y);
            buzz(10);
        } else if (c.kind == K_BTN) {
            c.pressed = true;
            buzz(12);
        }
        submit();
    }

    private void drag(int pid, float x, float y) {
        if (pid == dpadPtr) { moveDpad(x, y); return; }
        if (pid == stickPtr) { moveStick(x, y); return; }
        Ctrl c = held.get(pid);
        if (c == null || c.kind != K_BTN) return;
        boolean over = c.shape == SH_CIRCLE
                ? inside(x, y, c.cx, c.cy, c.r * 1.18f)
                : Math.abs(x - c.cx) <= c.hw && Math.abs(y - c.cy) <= c.hh;
        if (over != c.pressed) { c.pressed = over; submit(); }
    }

    private void lift(int pid) {
        if (pid == dpadPtr) { dpadPtr = -1; dpadBits = 0; }
        if (pid == stickPtr) { stickPtr = -1; stickDx = stickDy = 0f; }
        Ctrl c = held.get(pid);
        if (c != null) c.pressed = false;
        held.remove(pid);
        submit();
    }

    private void releaseAll() {
        held.clear();
        dpadPtr = stickPtr = -1;
        dpadBits = 0;
        stickDx = stickDy = 0f;
        for (Ctrl c : ctrls) if (c != null && c.kind == K_BTN) c.pressed = false;
        submit();
    }

    private void moveDpad(float x, float y) {
        float dx = x - dpad.cx, dy = y - dpad.cy;
        int bits = 0;
        if ((float) Math.hypot(dx, dy) > dpad.r * 0.22f)
            bits = sectorToBits(Math.atan2(dy, dx));
        if (bits != dpadBits) {
            dpadBits = bits;
            buzz(8);
            submit();
        }
    }

    private static int sectorToBits(double ang) {
        double a = Math.toDegrees(ang);
        if (a > -112.5 && a <= -67.5)  return BIT_UP;
        if (a >  -67.5 && a <= -22.5)  return BIT_UP | BIT_RIGHT;
        if (a >  -22.5 && a <=  22.5)  return BIT_RIGHT;
        if (a >   22.5 && a <=  67.5)  return BIT_DOWN | BIT_RIGHT;
        if (a >   67.5 && a <= 112.5)  return BIT_DOWN;
        if (a >  112.5 && a <= 157.5)  return BIT_DOWN | BIT_LEFT;
        if (a >  157.5 || a <= -157.5) return BIT_LEFT;
        return BIT_UP | BIT_LEFT;
    }

    private void moveStick(float x, float y) {
        float dx = x - stick.cx, dy = y - stick.cy;
        float max = 82 * unit;
        float dist = (float) Math.hypot(dx, dy);
        if (dist > max) { dx = dx / dist * max; dy = dy / dist * max; }
        stickDx = dx; stickDy = dy;
        submit();
    }

    /* ── native bridge ──────────────────────────────────────────────────── */

    private void submit() {
        int b = 0;
        for (int k = 0; k < BTN_COUNT; k++)
            if (ctrls[k].pressed) b |= ctrls[k].bit;
        b |= dpadBits;
        int lx = 0x80, ly = 0x80;
        boolean active = stickPtr != -1;
        if (active) {
            float max = 82 * unit;
            lx = Math.round(0x80 + stickDx / max * 0x7F);
            ly = Math.round(0x80 + stickDy / max * 0x7F);
            lx = Math.max(0, Math.min(255, lx));
            ly = Math.max(0, Math.min(255, ly));
        }
        try { nativeSubmit(b, lx, ly, active); } catch (UnsatisfiedLinkError ignored) {}
        invalidate();
    }

    private static native void nativeSubmit(int buttons, int lx, int ly, boolean stickActive);
    private static native void nativeSetLive(boolean live);
    private static native int nativePollRumble();

    /* ── drawing ────────────────────────────────────────────────────────── */

    private static final int COL_PANEL = 0xEC0E1626;

    @Override protected void onDraw(Canvas cv) {
        super.onDraw(cv);
        if (settingsOpen) { drawSettings(cv); return; }

        int ea = Math.round(215 * opacity);
        int fa = Math.round(48 * opacity);
        int ha = Math.round(145 * opacity);
        pEdge.setStyle(Paint.Style.STROKE);
        pEdge.setStrokeWidth(2.8f * unit);

        for (int k = 0; k < BTN_COUNT; k++) {
            Ctrl c = ctrls[k];
            if (c.shape == SH_CIRCLE) drawFace(cv, c, ea, fa, ha);
            else drawPill(cv, c, ea, fa, ha);
        }
        if (stickMode) drawStick(cv, ea, fa, ha);
        else drawDpad(cv, ea, fa, ha);
        drawMenu(cv, ea, fa);
    }

    private void drawFace(Canvas cv, Ctrl c, int ea, int fa, int ha) {
        pFill.setColor(c.pressed ? (ha << 24) | 0x00FF9D2E : (fa << 24) | 0x00FFFFFF);
        pEdge.setColor((ea << 24) | 0x00FFFFFF);
        cv.drawCircle(c.cx, c.cy, c.r, pFill);
        cv.drawCircle(c.cx, c.cy, c.r, pEdge);
        int col = c.pressed ? 0xFF1A2840 : SYM_COL[c.sym];
        pSym.setColor(col);
        pSym.setStyle(Paint.Style.STROKE);
        pSym.setStrokeWidth(5.5f * unit);
        float r = c.r * 0.50f;
        if (c.bit == BIT_TRIANGLE) {
            path.reset();
            path.moveTo(c.cx, c.cy - r);
            path.lineTo(c.cx + r * 0.9f, c.cy + r * 0.7f);
            path.lineTo(c.cx - r * 0.9f, c.cy + r * 0.7f);
            path.close();
            cv.drawPath(path, pSym);
        } else if (c.bit == BIT_CIRCLE) {
            cv.drawCircle(c.cx, c.cy, r * 0.9f, pSym);
        } else if (c.bit == BIT_CROSS) {
            cv.drawLine(c.cx - r * 0.78f, c.cy - r * 0.78f,
                        c.cx + r * 0.78f, c.cy + r * 0.78f, pSym);
            cv.drawLine(c.cx - r * 0.78f, c.cy + r * 0.78f,
                        c.cx + r * 0.78f, c.cy - r * 0.78f, pSym);
        } else {
            cv.drawRect(c.cx - r * 0.74f, c.cy - r * 0.74f,
                        c.cx + r * 0.74f, c.cy + r * 0.74f, pSym);
        }
    }

    private void drawPill(Canvas cv, Ctrl c, int ea, int fa, int ha) {
        pFill.setColor(c.pressed ? (ha << 24) | 0x00FF9D2E : (fa << 24) | 0x00FFFFFF);
        pEdge.setColor((ea << 24) | 0x00FFFFFF);
        RectF r = new RectF(c.cx - c.hw, c.cy - c.hh, c.cx + c.hw, c.cy + c.hh);
        cv.drawRoundRect(r, c.hh, c.hh, pFill);
        cv.drawRoundRect(r, c.hh, c.hh, pEdge);
        pTxt.setColor((ea << 24) | 0x00FFFFFF);
        pTxt.setTextAlign(Paint.Align.CENTER);
        pTxt.setTextSize(19 * unit);
        cv.drawText(c.label, c.cx, c.cy + 7 * unit, pTxt);
    }

    private void drawDpad(Canvas cv, int ea, int fa, int ha) {
        float arm = dpad.r, th = 26 * unit;
        pEdge.setColor((ea << 24) | 0x00FFFFFF);
        pFill.setColor((fa << 24) | 0x00FFFFFF);
        path.reset();
        rectPath(path, dpad.cx - arm, dpad.cy - th, dpad.cx + arm, dpad.cy + th, th * 0.6f);
        rectPath(path, dpad.cx - th, dpad.cy - arm, dpad.cx + th, dpad.cy + arm, th * 0.6f);
        cv.drawPath(path, pFill);
        cv.drawPath(path, pEdge);

        pFill.setColor((ha << 24) | 0x00FF9D2E);
        if ((dpadBits & BIT_UP) != 0)
            cv.drawRoundRect(dpad.cx - th, dpad.cy - arm, dpad.cx + th,
                             dpad.cy - arm * 0.15f, th * 0.5f, th * 0.5f, pFill);
        if ((dpadBits & BIT_DOWN) != 0)
            cv.drawRoundRect(dpad.cx - th, dpad.cy + arm * 0.15f, dpad.cx + th,
                             dpad.cy + arm, th * 0.5f, th * 0.5f, pFill);
        if ((dpadBits & BIT_LEFT) != 0)
            cv.drawRoundRect(dpad.cx - arm, dpad.cy - th, dpad.cx - arm * 0.15f,
                             dpad.cy + th, th * 0.5f, th * 0.5f, pFill);
        if ((dpadBits & BIT_RIGHT) != 0)
            cv.drawRoundRect(dpad.cx + arm * 0.15f, dpad.cy - th, dpad.cx + arm,
                             dpad.cy + th, th * 0.5f, th * 0.5f, pFill);
        cv.drawCircle(dpad.cx, dpad.cy, th * 0.72f, pFill);
        cv.drawCircle(dpad.cx, dpad.cy, th * 0.72f, pEdge);
    }

    private void rectPath(Path p, float l, float t, float r2, float b, float rad) {
        p.addRoundRect(l, t, r2, b, rad, rad, Path.Direction.CW);
    }

    private void drawStick(Canvas cv, int ea, int fa, int ha) {
        float base = 114 * unit;
        pEdge.setColor((ea << 24) | 0x00FFFFFF);
        pFill.setColor((fa << 24) | 0x00FFFFFF);
        cv.drawCircle(stick.cx, stick.cy, base, pFill);
        cv.drawCircle(stick.cx, stick.cy, base, pEdge);
        float tx = stick.cx + stickDx, ty = stick.cy + stickDy;
        pFill.setColor(stickPtr != -1 ? (ha << 24) | 0x00FF9D2E : (fa * 2 << 24) | 0x00FFFFFF);
        cv.drawCircle(tx, ty, 52 * unit, pFill);
        cv.drawCircle(tx, ty, 52 * unit, pEdge);
    }

    private void drawMenu(Canvas cv, int ea, int fa) {
        pFill.setColor((fa * 2 << 24) | 0x00FFFFFF);
        pEdge.setColor((ea << 24) | 0x0038C8FF);
        cv.drawCircle(menu.cx, menu.cy, menu.r, pFill);
        cv.drawCircle(menu.cx, menu.cy, menu.r, pEdge);
        pSym.setColor(0xFFFFFFFF);
        pSym.setStrokeWidth(3.2f * unit);
        for (int k = -1; k <= 1; k++)
            cv.drawLine(menu.cx - menu.r * 0.44f, menu.cy + k * 7.5f * unit,
                        menu.cx + menu.r * 0.44f, menu.cy + k * 7.5f * unit, pSym);
    }

    /* ── multilingual quick settings sheet ──────────────────────────────── */

    private void drawSettings(Canvas cv) {
        float w = getWidth(), h = getHeight();
        float pw = Math.min(540 * unit, w * 0.84f);
        float ph = Math.min(560 * unit, h * 0.88f);
        panelRect = new RectF(w / 2f - pw / 2f, h / 2f - ph / 2f,
                              w / 2f + pw / 2f, h / 2f + ph / 2f);
        pFill.setColor(COL_PANEL);
        pEdge.setStyle(Paint.Style.STROKE);
        pEdge.setStrokeWidth(2.5f * unit);
        pEdge.setColor(0xCC38C8FF);
        cv.drawRoundRect(panelRect, 24 * unit, 24 * unit, pFill);
        cv.drawRoundRect(panelRect, 24 * unit, 24 * unit, pEdge);

        pTxt.setColor(0xFFFFB35C);
        pTxt.setTextAlign(Paint.Align.CENTER);
        pTxt.setTextSize(25 * unit);
        cv.drawText(t("Quick Settings", "快捷游戏设置", "クイック設定"),
                w / 2f, panelRect.top + 42 * unit, pTxt);

        String[] names = {
                t("Opacity", "按键透明度", "不透明度"),
                t("Button Size", "按键大小", "ボタンサイズ"),
                t("CRT Filter", "CRT 画面滤镜", "CRTフィルター"),
                t("Scanlines", "CRT 扫描线", "走査線"),
                t("Game Rumble", "游戏震动反馈", "ゲーム振動"),
                t("Touch Haptics", "触摸按键震动", "タッチ振動"),
                t("Left Stick", "左侧模拟摇杆", "左スティック"),
                t("Quit Game", "退出游戏", "ゲーム終了"),
        };
        float top = panelRect.top + 66 * unit;
        float rh = (ph - 84 * unit) / rowRects.length;
        for (int i = 0; i < rowRects.length; i++) {
            rowRects[i] = new RectF(panelRect.left + 28 * unit, top + i * rh,
                                    panelRect.right - 28 * unit, top + (i + 1) * rh);
            drawRow(cv, i, names[i], rowRects[i]);
        }
    }

    private void drawRow(Canvas cv, int i, String name, RectF r) {
        float cy = r.centerY();
        pTxt.setColor(0xFFF0F5FF);
        pTxt.setTextAlign(Paint.Align.LEFT);
        pTxt.setTextSize(20 * unit);
        cv.drawText(name, r.left, cy + 7 * unit, pTxt);

        String onTxt = t("ON", "开", "オン");
        String offTxt = t("OFF", "关", "オフ");

        if (i == 0 || i == 1) {
            float val = i == 0 ? (opacity - 0.20f) / 0.65f : (scale - 0.6f) / 0.9f;
            float slLeft = r.left + 175 * unit;
            RectF track = new RectF(slLeft, cy - 5 * unit, r.right, cy + 5 * unit);
            pFill.setColor(0xFF2B3B58);
            cv.drawRoundRect(track, 5 * unit, 5 * unit, pFill);
            RectF fillR = new RectF(track.left, track.top,
                                    track.left + track.width() * clamp(val, 0, 1),
                                    track.bottom);
            pFill.setColor(0xFF38C8FF);
            cv.drawRoundRect(fillR, 5 * unit, 5 * unit, pFill);
            pTxt.setTextAlign(Paint.Align.RIGHT);
            pTxt.setColor(0xFFB9C6DC);
            pTxt.setTextSize(16 * unit);
            String vs = i == 0 ? Math.round(opacity * 100) + "%" : Math.round(scale * 100) + "%";
            cv.drawText(vs, r.right, track.top - 6 * unit, pTxt);
        } else if (i == 2) {
            pTxt.setTextAlign(Paint.Align.RIGHT);
            pTxt.setTextSize(20 * unit);
            pTxt.setColor("raw".equals(crtFilter) ? 0xFF8B95A8 : 0xFF38C8FF);
            cv.drawText(crtFilter.toUpperCase(Locale.US), r.right, cy + 7 * unit, pTxt);
        } else if (i >= 3 && i <= 6) {
            boolean on = (i == 3) ? scanlinesOn
                    : (i == 4) ? gameRumbleOn
                    : (i == 5) ? touchHapticOn : stickMode;
            pTxt.setTextAlign(Paint.Align.RIGHT);
            pTxt.setTextSize(20 * unit);
            pTxt.setColor(on ? 0xFF5CE08A : 0xFF8B95A8);
            cv.drawText(on ? onTxt : offTxt, r.right, cy + 7 * unit, pTxt);
        } else {
            pTxt.setTextAlign(Paint.Align.RIGHT);
            pTxt.setTextSize(20 * unit);
            pTxt.setColor(0xFFFF6B6B);
            cv.drawText(t("EXIT", "退出", "終了"), r.right, cy + 7 * unit, pTxt);
        }
    }

    private boolean onSettingsTouch(MotionEvent ev) {
        switch (ev.getActionMasked()) {
            case MotionEvent.ACTION_DOWN: {
                float x = ev.getX(), y = ev.getY();
                if (panelRect == null || !panelRect.contains(x, y)) {
                    settingsOpen = false;
                    invalidate();
                    return true;
                }
                editRow = -1;
                for (int i = 0; i < rowRects.length; i++) {
                    if (rowRects[i] != null && rowRects[i].contains(x, y)) {
                        editRow = i;
                        break;
                    }
                }
                if (editRow == 0 || editRow == 1) {
                    editingSlider = true;
                    applySlider(x);
                } else if (editRow == 2) {
                    cycleCrtFilter();
                    buzz(12);
                } else if (editRow == 3) {
                    scanlinesOn = !scanlinesOn;
                    applyCrtOverlay();
                    buzz(12);
                } else if (editRow == 4) {
                    gameRumbleOn = !gameRumbleOn;
                    launcherPrefs().edit().putBoolean("rumble", gameRumbleOn).apply();
                    if (gameRumbleOn) buzz(35);
                } else if (editRow == 5) {
                    touchHapticOn = !touchHapticOn;
                    savePrefs();
                    buzz(15);
                } else if (editRow == 6) {
                    stickMode = !stickMode;
                    savePrefs();
                    buzz(12);
                } else if (editRow == 7) {
                    quitApp();
                    return true;
                }
                invalidate();
                return true;
            }
            case MotionEvent.ACTION_MOVE:
                if (editingSlider) applySlider(ev.getX());
                invalidate();
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                editingSlider = false;
                editRow = -1;
                return true;
        }
        return false;
    }

    private void cycleCrtFilter() {
        int idx = 0;
        for (int i = 0; i < CRT_MODES.length; i++) {
            if (CRT_MODES[i].equals(crtFilter)) { idx = i; break; }
        }
        crtFilter = CRT_MODES[(idx + 1) % CRT_MODES.length];
        applyCrtOverlay();
    }

    private void applyCrtOverlay() {
        launcherPrefs().edit()
                .putString("crt_filter", crtFilter)
                .putBoolean("scanlines", scanlinesOn)
                .apply();
        if (crtOverlay != null) {
            crtOverlay.configure(crtFilter, scanlinesOn, scanlineStrength);
        }
    }

    private void applySlider(float x) {
        if (editRow != 0 && editRow != 1) return;
        RectF r = rowRects[editRow];
        float left = r.left + 175 * unit;
        float t = clamp((x - left) / (r.width() - 175 * unit), 0f, 1f);
        if (editRow == 0) opacity = clamp(0.20f + t * 0.65f, 0.20f, 0.85f);
        else scale = clamp(0.6f + t * 0.9f, 0.6f, 1.5f);
        onSizeChanged(getWidth(), getHeight(), getWidth(), getHeight());
        savePrefs();
    }

    private void savePrefs() {
        prefs().edit()
                .putFloat("opacity", opacity)
                .putFloat("scale", scale)
                .putBoolean("vib", touchHapticOn)
                .putBoolean("stick", stickMode)
                .apply();
    }

    private void quitApp() {
        stopRumbleLoop();
        releaseAll();
        try { nativeSetLive(false); } catch (UnsatisfiedLinkError ignored) {}
        android.os.Process.killProcess(android.os.Process.myPid());
    }

    /* ── vibrator helper ────────────────────────────────────────────────── */

    private Vibrator getVibrator() {
        if (cachedVibrator != null) return cachedVibrator;
        Vibrator v = null;
        if (Build.VERSION.SDK_INT >= 31) {
            Object vm = getContext().getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
            if (vm instanceof VibratorManager) {
                v = ((VibratorManager) vm).getDefaultVibrator();
            }
        }
        if (v == null) {
            v = (Vibrator) getContext().getSystemService(Context.VIBRATOR_SERVICE);
        }
        cachedVibrator = v;
        return v;
    }

    private void buzz(int ms) {
        if (!touchHapticOn) return;
        Vibrator v = getVibrator();
        if (v == null || !v.hasVibrator()) return;
        v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
    }
}
