package com.aoxzh.digimonrumblearena;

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
 * and hosts VirtualPadView over the SDL surface.
 */
public class GameActivity extends SDLActivity {
    static {
        System.loadLibrary("draloader");
    }

    private static native String nativePrepareAndLoad(String runtimeDir, String libPath);

    @Override
    protected String[] getLibraries() {
        /* libDigimonRumbleArena.so is already loaded via dlopen(RTLD_GLOBAL)
         * by libdraloader.so; return draloader so SDLActivity completes its
         * normal init without requiring a game .so inside the APK. */
        File bundled = new File(getApplicationInfo().nativeLibraryDir, "libDigimonRumbleArena.so");
        if (bundled.isFile()) {
            return new String[]{ "DigimonRumbleArena" };
        }
        return new String[]{ "draloader" };
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        String rt = getIntent().getStringExtra("runtime_dir");
        String lp = getIntent().getStringExtra("game_lib");
        if (rt == null) rt = new File(getFilesDir(), "runtime").getAbsolutePath();
        if (lp == null) lp = new File(new File(getFilesDir(), "game"), "libDigimonRumbleArena.so").getAbsolutePath();

        String err = nativePrepareAndLoad(rt, lp);
        if (err != null && !err.isEmpty()) {
            Toast.makeText(this, err, Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        super.onCreate(savedInstanceState);
        runOnUiThread(() -> {
            if (mLayout == null) return;
            ViewGroup.LayoutParams vl = new ViewGroup.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT);
            mLayout.addView(new VirtualPadView(GameActivity.this), vl);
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
