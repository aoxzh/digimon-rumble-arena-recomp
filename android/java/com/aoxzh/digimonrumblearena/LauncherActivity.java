package com.aoxzh.digimonrumblearena;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

/**
 * Zero-game-data Android launcher for Digimon Rumble Arena Recomp.
 * Lets the player pick their legally owned JP (SLPS-03357) or US (SLUS-01404)
 * disc image via Android's document picker, configure video/audio/input
 * settings, and launch the native Vulkan runtime.
 */
public class LauncherActivity extends Activity {
    private static final int REQ_PICK_DISC = 1001;
    private static final String PREFS = "dra_launcher";

    private TextView statusView;
    private TextView discView;
    private Button playBtn;

    private String resScale = "2.0";
    private String aspectRatio = "4:3";
    private String texFilter = "nearest";
    private String audioBuf = "200";
    private String ctrlMode = "digital";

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

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        loadPrefs();
        extractBundledBios();
        setContentView(buildUi());
        refreshStatus();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
    }

    private File runtimeDir() {
        File d = new File(getFilesDir(), "runtime");
        d.mkdirs();
        new File(d, "disc").mkdirs();
        new File(d, "bios").mkdirs();
        new File(d, "saves").mkdirs();
        return d;
    }

    private File gameLibFile() {
        File d = new File(getFilesDir(), "game");
        d.mkdirs();
        return new File(d, "libDigimonRumbleArena.so");
    }

    private boolean hasNativeGameLib() {
        if (gameLibFile().isFile()) return true;
        File bundled = new File(getApplicationInfo().nativeLibraryDir, "libDigimonRumbleArena.so");
        return bundled.isFile();
    }

    private File activeCueFile() {
        File discDir = new File(runtimeDir(), "disc");
        File[] files = discDir.listFiles();
        if (files != null) {
            for (File f : files) {
                if (f.getName().toLowerCase(Locale.US).endsWith(".cue")) return f;
            }
        }
        return null;
    }

    private void loadPrefs() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        resScale = sp.getString("supersample", "2.0");
        aspectRatio = sp.getString("aspect_ratio", "4:3");
        texFilter = sp.getString("texture_filtering", "nearest");
        audioBuf = sp.getString("audio_buffer_ms", "200");
        ctrlMode = sp.getString("controller_mode", "digital");
    }

    private void savePrefs() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                .putString("supersample", resScale)
                .putString("aspect_ratio", aspectRatio)
                .putString("texture_filtering", texFilter)
                .putString("audio_buffer_ms", audioBuf)
                .putString("controller_mode", ctrlMode)
                .apply();
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private GradientDrawable cardBg(int fill, int stroke) {
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(fill);
        gd.setCornerRadius(dp(12));
        if (stroke != 0) gd.setStroke(dp(1), stroke);
        return gd;
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.parseColor("#0A101E"));
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(24), dp(20), dp(24));
        scroll.addView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView title = new TextView(this);
        title.setText(t("Digimon Rumble Arena Recomp",
                "数码宝贝格斗进化 Recomp",
                "デジモンテイマーズ バトルエボリューション Recomp"));
        title.setTextColor(Color.parseColor("#F0F5FF"));
        title.setTextSize(22);
        root.addView(title);

        TextView sub = new TextView(this);
        sub.setText(t("Native Android ARM64 · Vulkan · 13-Overlay Static AOT",
                "Android ARM64 原生静态重编译 · Vulkan · 全13场景 AOT",
                "Android ARM64 ネイティブ静的再コンパイル · Vulkan"));
        sub.setTextColor(Color.parseColor("#38C8FF"));
        sub.setTextSize(12);
        sub.setPadding(0, dp(4), 0, dp(16));
        root.addView(sub);

        // Status card
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(cardBg(Color.parseColor("#111B30"), Color.parseColor("#243B63")));
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        root.addView(card);

        statusView = new TextView(this);
        statusView.setTextSize(14);
        statusView.setTextColor(Color.parseColor("#FFA23A"));
        card.addView(statusView);

        discView = new TextView(this);
        discView.setTextSize(12);
        discView.setTextColor(Color.parseColor("#90A6C8"));
        discView.setPadding(0, dp(6), 0, dp(12));
        card.addView(discView);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        card.addView(actions);

        playBtn = makeButton(t("Play Game", "开始游戏", "ゲーム開始"), "#FFA23A", "#09101C");
        playBtn.setOnClickListener(v -> launchGame());
        LinearLayout.LayoutParams lp1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lp1.rightMargin = dp(8);
        actions.addView(playBtn, lp1);

        Button pickBtn = makeButton(t("Select Disc (.bin/.pbp)", "导入正版镜像", "ディスクを選択"), "#192847", "#38C8FF");
        pickBtn.setOnClickListener(v -> openDiscPicker());
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        actions.addView(pickBtn, lp2);

        // Settings card
        LinearLayout settings = new LinearLayout(this);
        settings.setOrientation(LinearLayout.VERTICAL);
        settings.setBackground(cardBg(Color.parseColor("#111B30"), Color.parseColor("#243B63")));
        settings.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.topMargin = dp(14);
        root.addView(settings, sp);

        TextView sh = new TextView(this);
        sh.setText(t("Graphics & Input Settings", "画面与手柄设置", "映像・入力設定"));
        sh.setTextColor(Color.parseColor("#F0F5FF"));
        sh.setTextSize(15);
        sh.setPadding(0, 0, 0, dp(8));
        settings.addView(sh);

        addChoiceRow(settings, t("Internal Resolution", "内部分辨率倍率", "内部解像度"),
                new String[]{"1.0", "2.0", "3.0", "4.0"}, resScale, v -> { resScale = v; savePrefs(); });
        addChoiceRow(settings, t("Aspect Ratio", "画面比例", "アスペクト比"),
                new String[]{"4:3", "16:9", "21:9"}, aspectRatio, v -> { aspectRatio = v; savePrefs(); });
        addChoiceRow(settings, t("Texture Filtering", "纹理过滤", "テクスチャ補間"),
                new String[]{"nearest", "bilinear", "xbr"}, texFilter, v -> { texFilter = v; savePrefs(); });
        addChoiceRow(settings, t("Audio Buffer (ms)", "音频缓冲 (ms)", "音声バッファ (ms)"),
                new String[]{"180", "200", "220", "260"}, audioBuf, v -> { audioBuf = v; savePrefs(); });
        addChoiceRow(settings, t("Controller Mode", "手柄模式", "コントローラー"),
                new String[]{"digital", "analog"}, ctrlMode, v -> { ctrlMode = v; savePrefs(); });

        TextView note = new TextView(this);
        note.setText(t(
                "No game files are included. Supply your own JP (SLPS-03357) or US (SLUS-01404) disc image, or use the desktop launcher's 'Send to Phone' button to build & install over USB.",
                "本应用不含任何游戏文件。请导入您合法持有的日版 (SLPS-03357) 或美版 (SLUS-01404) 镜像，或使用电脑端启动器的“一键推送到手机”功能通过 USB 编译安装。",
                "ゲームデータは含まれません。所有する日本版 (SLPS-03357) または北米版 (SLUS-01404) ディスクを選択するか、PC ランチャーから USB 送信してください。"));
        note.setTextColor(Color.parseColor("#7D93B8"));
        note.setTextSize(11);
        note.setPadding(dp(4), dp(14), dp(4), 0);
        root.addView(note);

        return scroll;
    }

    private Button makeButton(String text, String bgHex, String fgHex) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.parseColor(fgHex));
        b.setBackground(cardBg(Color.parseColor(bgHex), 0));
        b.setPadding(dp(12), dp(10), dp(12), dp(10));
        return b;
    }

    private interface StrCb { void onPick(String v); }

    private void addChoiceRow(LinearLayout parent, String label, String[] opts, String cur, StrCb cb) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(4), 0, dp(4));

        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextColor(Color.parseColor("#B6C8E5"));
        tv.setTextSize(13);
        row.addView(tv, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Spinner sp = new Spinner(this);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, opts);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        for (int i = 0; i < opts.length; i++) {
            if (opts[i].equals(cur)) { sp.setSelection(i); break; }
        }
        sp.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int pos, long id) {
                if (v instanceof TextView) ((TextView) v).setTextColor(Color.parseColor("#F0F5FF"));
                cb.onPick(opts[pos]);
            }
            @Override public void onNothingSelected(AdapterView<?> p) {}
        });
        row.addView(sp, new LinearLayout.LayoutParams(dp(130), ViewGroup.LayoutParams.WRAP_CONTENT));
        parent.addView(row);
    }

    private void refreshStatus() {
        boolean hasLib = hasNativeGameLib();
        File cue = activeCueFile();
        if (hasLib && cue != null) {
            statusView.setText(t("Ready to Play (Native ARM64 + Vulkan)",
                    "就绪：可启动原生版（ARM64 + Vulkan）",
                    "プレイ可能（ARM64 + Vulkan）"));
            statusView.setTextColor(Color.parseColor("#5CE08A"));
            discView.setText(t("Disc: ", "已导入镜像：", "ディスク: ") + cue.getName());
            playBtn.setEnabled(true);
            playBtn.setAlpha(1f);
        } else if (!hasLib) {
            statusView.setText(t("Native Game Library Not Built Yet",
                    "尚未构建原生游戏库（libDigimonRumbleArena.so）",
                    "ネイティブゲームライブラリ未ビルド"));
            statusView.setTextColor(Color.parseColor("#FFA23A"));
            discView.setText(t(
                    "Connect to your PC and click 'Send to Phone' in the desktop launcher to compile your disc into native ARM64 code.",
                    "请在电脑端启动器点击“一键推送到手机”，将你的正版镜像编译为原生 ARM64 库并自动安装。",
                    "PC ランチャーの「Android 端末へ送信」から所有ディスクを ARM64 ビルド＆送信してください。"));
            playBtn.setEnabled(false);
            playBtn.setAlpha(0.45f);
        } else {
            statusView.setText(t("Select Your Disc Image to Start",
                    "请导入你的正版镜像 (.bin / .iso / .pbp)",
                    "ディスクイメージを選択してください"));
            statusView.setTextColor(Color.parseColor("#FFA23A"));
            discView.setText(t("No disc imported yet.", "尚未导入镜像。", "ディスク未選択"));
            playBtn.setEnabled(false);
            playBtn.setAlpha(0.45f);
        }
    }

    private void openDiscPicker() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        startActivityForResult(i, REQ_PICK_DISC);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_PICK_DISC || res != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        String name = queryDisplayName(uri);
        if (name == null || name.isEmpty()) name = "disc.bin";
        final String finalName = name;
        Toast.makeText(this, t("Importing disc...", "正在导入镜像...", "ディスクを読込中..."), Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                File discDir = new File(runtimeDir(), "disc");
                File outBin = new File(discDir, finalName);
                try (InputStream in = getContentResolver().openInputStream(uri);
                     OutputStream os = new FileOutputStream(outBin)) {
                    byte[] buf = new byte[1 << 20];
                    int n;
                    while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                }
                if (!finalName.toLowerCase(Locale.US).endsWith(".cue")) {
                    String cueName = finalName.replaceAll("\\.[^.]+$", "") + ".cue";
                    String cueBody = "FILE \"" + finalName + "\" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n";
                    try (FileOutputStream fos = new FileOutputStream(new File(discDir, cueName))) {
                        fos.write(cueBody.getBytes("UTF-8"));
                    }
                }
                runOnUiThread(() -> {
                    Toast.makeText(this, t("Disc imported!", "镜像导入成功！", "ディスク読込完了！"), Toast.LENGTH_SHORT).show();
                    refreshStatus();
                });
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(this, "Import error: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }).start();
    }

    private String queryDisplayName(Uri uri) {
        try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) return c.getString(idx);
            }
        } catch (Exception ignored) {}
        return null;
    }

    private void extractBundledBios() {
        File dst = new File(new File(runtimeDir(), "bios"), "openbios.bin");
        if (dst.isFile() && dst.length() > 0) return;
        try (InputStream in = getAssets().open("bios/openbios.bin");
             OutputStream os = new FileOutputStream(dst)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
        } catch (Exception ignored) {}
    }

    private void writeRuntimeToml(File cue) {
        boolean isUs = cue.getName().toLowerCase(Locale.US).contains("rumble")
                || cue.getName().toLowerCase(Locale.US).contains("usa")
                || cue.getName().toLowerCase(Locale.US).contains("slus");
        String id = isUs ? "SLUS-01404" : "SLPS-03357";
        String exe = isUs ? "disc/SLUS_014.04" : "disc/SLPS_033.57";
        String entry = isUs ? "0x8003DD50" : "0x8003DD74";
        String toml =
                "[game]\n" +
                "name = \"DigimonRumbleArena\"\n" +
                "id = \"" + id + "\"\n" +
                "players = 2\n" +
                "exe = \"" + exe + "\"\n" +
                "disc = \"disc/" + cue.getName() + "\"\n" +
                "load_address = \"0x80010000\"\n" +
                "entry_pc = \"" + entry + "\"\n" +
                "text_size = \"0x0010C800\"\n" +
                "stack_base = \"0x801FFFF0\"\n\n" +
                "[runtime]\n" +
                "window_title = \"Digimon Rumble Arena Recomp\"\n" +
                "memcard_dir = \"saves\"\n" +
                "overlay_cache = false\n\n" +
                "[audio]\n" +
                "buffer_ms = " + audioBuf + "\n\n" +
                "[video]\n" +
                "renderer = \"vulkan\"\n" +
                "aspect_ratio = \"" + aspectRatio + "\"\n" +
                "supersample = " + resScale + "\n" +
                "texture_filtering = \"" + texFilter + "\"\n" +
                "vsync = \"on\"\n\n" +
                "[controller]\n" +
                "default_mode = \"" + ctrlMode + "\"\n" +
                "p1_device = \"auto\"\n";
        try (FileOutputStream fos = new FileOutputStream(new File(runtimeDir(), "game.toml"))) {
            fos.write(toml.getBytes("UTF-8"));
        } catch (Exception ignored) {}
    }

    private void launchGame() {
        File cue = activeCueFile();
        if (cue == null || !hasNativeGameLib()) {
            refreshStatus();
            return;
        }
        writeRuntimeToml(cue);
        Intent i = new Intent(this, GameActivity.class);
        i.putExtra("runtime_dir", runtimeDir().getAbsolutePath());
        i.putExtra("game_lib", gameLibFile().getAbsolutePath());
        startActivity(i);
    }
}
