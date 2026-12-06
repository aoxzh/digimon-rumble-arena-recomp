package com.aoxzh.digimonrumblearena;

import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.Toast;

import org.libsdl.app.SDLActivity;

import java.io.File;

/**
 * Native SDL3 + Vulkan game activity. Loads libdraloader.so first so a
 * zero-game-data release APK can dlopen the player's on-device built
 * libDigimonRumbleArena.so (or fall back to the APK library in dev builds),
 * mounts CrtOverlayView directly above the Vulkan surface, and hosts
 * VirtualPadView with live CRT/rumble settings on top.
 */
public class GameActivity extends SDLActivity {
    static {
        System.loadLibrary("draloader");
    }

    private static native String nativePrepareAndLoad(
            String runtimeDir, String libPath, boolean rumbleOn, int rumbleStrength);

    @Override
    protected String[] getLibraries() {
        File bundled = new File(getApplicationInfo().nativeLibraryDir, "libDigimonRumbleArena.so");
        if (bundled.isFile()) {
            return new String[]{ "DigimonRumbleArena" };
        }
        return new String[]{ "draloader" };
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        SharedPreferences sp = getSharedPreferences("dra_launcher", MODE_PRIVATE);
        String rt = getIntent().getStringExtra("runtime_dir");
        String lp = getIntent().getStringExtra("game_lib");
        if (rt == null) {
            File base = getExternalFilesDir(null);
            if (base == null) base = getFilesDir();
            rt = new File(base, "runtime").getAbsolutePath();
        }
        if (lp == null) lp = new File(new File(getFilesDir(), "game"), "libDigimonRumbleArena.so").getAbsolutePath();

        boolean rumbleOn = sp.getBoolean("rumble", true);
        int rumblePct = 100;
        try {
            rumblePct = Integer.parseInt(sp.getString("rumble_strength", "100"));
        } catch (Exception ignored) {}

        String err = nativePrepareAndLoad(rt, lp, rumbleOn, rumblePct);
        if (err != null && !err.isEmpty()) {
            Toast.makeText(this, err, Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        super.onCreate(savedInstanceState);

        final String crtFilter = sp.getString("crt_filter", "raw");
        final boolean scanlines = sp.getBoolean("scanlines", false);
        float scanStr = 0.45f;
        try {
            scanStr = Float.parseFloat(sp.getString("scanline_strength", "0.45"));
        } catch (Exception ignored) {}
        final float finalScanStr = scanStr;

        runOnUiThread(() -> {
            if (mLayout == null) return;
            ViewGroup.LayoutParams vl = new ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT);
            CrtOverlayView crt = new CrtOverlayView(GameActivity.this);
            crt.configure(crtFilter, scanlines, finalScanStr);
            mLayout.addView(crt, vl);

            VirtualPadView vpad = new VirtualPadView(GameActivity.this);
            vpad.attachCrtOverlay(crt);
            mLayout.addView(vpad, vl);
        });
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemUi();
    }

    private void hideSystemUi() {
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 30) {
            w.setDecorFitsSystemWindows(false);
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            w.getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }
}
