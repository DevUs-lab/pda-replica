package com.devuspk.linkbridge;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.TextUtils;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.Locale;

/**
 * Single-screen companion app: start or stop the phone-side proxy and show the
 * addresses the desktop app needs.
 */
public class MainActivity extends Activity {

    private static final String STATE_RUNNING = "running";
    private static final String STATE_PORT = "port";
    private static final int NAVY = 0xFF0B1F3A;
    private static final int ACCENT = 0xFF1F7A8C;
    private static final int INK = 0xFF243447;
    private static final int MUTED = 0xFF5A6B7B;
    private static final int BACKGROUND = 0xFFF5F7FA;
    private static final int CARD_BORDER = 0xFFE1E7ED;

    private TextView statusText;
    private TextView detailsText;
    private TextView speedText;
    private TextView dataText;
    private TextView messageText;
    private Button toggleButton;
    private boolean receiverRegistered;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private Runnable ticker;
    private long lastBytesUp;
    private long lastBytesDown;
    private long lastTick;

    private final BroadcastReceiver statusReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            boolean running = intent.getBooleanExtra(
                    ProxyService.EXTRA_RUNNING, ProxyService.isRunning());
            int port = intent.getIntExtra(ProxyService.EXTRA_PORT, ProxyService.getPort());
            String message = intent.getStringExtra(ProxyService.EXTRA_MESSAGE);
            render(running, port, message);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(buildContent());
        boolean running = savedInstanceState != null
                && savedInstanceState.getBoolean(STATE_RUNNING);
        int port = savedInstanceState == null ? 0 : savedInstanceState.getInt(STATE_PORT);
        render(ProxyService.isRunning() || running, port, null);
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(ProxyService.ACTION_STATUS);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(statusReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(statusReceiver, filter);
        }
        receiverRegistered = true;
        render(ProxyService.isRunning(), ProxyService.getPort(), null);
    }

    @Override
    protected void onStop() {
        stopTicker();
        if (receiverRegistered) {
            unregisterReceiver(statusReceiver);
            receiverRegistered = false;
        }
        super.onStop();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        outState.putBoolean(STATE_RUNNING, ProxyService.isRunning());
        outState.putInt(STATE_PORT, ProxyService.getPort());
    }

    private View buildContent() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(BACKGROUND);

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(24);
        column.setPadding(pad, pad, pad, pad);
        scroll.addView(column, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT,
                ScrollView.LayoutParams.WRAP_CONTENT
        ));

        TextView title = text(getString(R.string.app_name), 30, NAVY, true);
        column.addView(title);

        TextView tagline = text(getString(R.string.tagline), 14, MUTED, false);
        tagline.setPadding(0, dp(2), 0, dp(20));
        column.addView(tagline);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(16), dp(18), dp(16));
        GradientDrawable cardBackground = new GradientDrawable();
        cardBackground.setColor(Color.WHITE);
        cardBackground.setCornerRadius(dp(14));
        cardBackground.setStroke(dp(1), CARD_BORDER);
        card.setBackground(cardBackground);
        card.setElevation(dp(1));
        column.addView(card, matchWrapWithBottom(dp(20)));

        statusText = text(getString(R.string.status_stopped), 22, NAVY, true);
        card.addView(statusText);

        detailsText = text(getString(R.string.details_stopped), 13, MUTED, false);
        detailsText.setPadding(0, dp(6), 0, dp(16));
        card.addView(detailsText);

        speedText = text("", 20, ACCENT, true);
        speedText.setPadding(0, dp(2), 0, dp(4));
        speedText.setVisibility(View.GONE);
        card.addView(speedText);

        dataText = text("", 13, MUTED, false);
        dataText.setPadding(0, dp(0), 0, dp(16));
        dataText.setVisibility(View.GONE);
        card.addView(dataText);

        toggleButton = new Button(this);
        toggleButton.setText(getString(R.string.button_start));
        toggleButton.setTextColor(Color.WHITE);
        toggleButton.setTextSize(16);
        toggleButton.setAllCaps(false);
        toggleButton.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable buttonBackground = new GradientDrawable();
        buttonBackground.setColor(NAVY);
        buttonBackground.setCornerRadius(dp(12));
        toggleButton.setBackground(buttonBackground);
        toggleButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                if (ProxyService.isRunning()) {
                    stopSharing();
                } else {
                    startSharing();
                }
            }
        });
        card.addView(toggleButton, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, dp(52)
        ));

        messageText = text("", 12, 0xFFB3261E, false);
        messageText.setPadding(0, dp(10), 0, 0);
        messageText.setVisibility(View.GONE);
        card.addView(messageText);

        column.addView(section(getString(R.string.usb_title), getString(R.string.usb_body)));
        column.addView(section(getString(R.string.wifi_title), getString(R.string.wifi_body)));

        TextView notice = text(getString(R.string.notice), 12, MUTED, false);
        notice.setPadding(0, dp(4), 0, dp(18));
        column.addView(notice);

        TextView footer = text(getString(R.string.footer), 11, 0xFF8A9AAA, false);
        column.addView(footer);

        return scroll;
    }

    private LinearLayout section(String heading, String body) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(0, dp(8), 0, dp(10));

        TextView headingView = text(heading, 15, INK, true);
        box.addView(headingView);

        TextView bodyView = text(body, 13, MUTED, false);
        bodyView.setLineSpacing(dp(3), 1f);
        bodyView.setPadding(0, dp(4), 0, 0);
        box.addView(bodyView);
        return box;
    }

    private void startSharing() {
        requestNotificationPermission();
        Intent intent = new Intent(this, ProxyService.class)
                .setAction(ProxyService.ACTION_START);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent);
        } else {
            startService(intent);
        }
        render(true, 0, null);
    }

    private void stopSharing() {
        Intent intent = new Intent(this, ProxyService.class)
                .setAction(ProxyService.ACTION_STOP);
        startService(intent);
        render(false, 0, null);
    }

    private void requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(
                    new String[]{Manifest.permission.POST_NOTIFICATIONS}, 10);
        }
    }

    private void render(boolean running, int port, String message) {
        if (statusText == null) {
            return;
        }
        if (running) {
            int shownPort = port > 0 ? port : 8000;
            statusText.setText(getString(R.string.status_waiting));
            statusText.setTextColor(NAVY);
            detailsText.setText(getString(R.string.details_running, shownPort));
            toggleButton.setText(getString(R.string.button_stop));
            speedText.setVisibility(View.VISIBLE);
            dataText.setVisibility(View.VISIBLE);
            startTicker();
            updateStats();
            GradientDrawable background = new GradientDrawable();
            background.setColor(ACCENT);
            background.setCornerRadius(dp(12));
            toggleButton.setBackground(background);
        } else {
            statusText.setText(getString(R.string.status_stopped));
            statusText.setTextColor(NAVY);
            detailsText.setText(getString(R.string.details_stopped));
            toggleButton.setText(getString(R.string.button_start));
            speedText.setVisibility(View.GONE);
            dataText.setVisibility(View.GONE);
            stopTicker();
            GradientDrawable background = new GradientDrawable();
            background.setColor(NAVY);
            background.setCornerRadius(dp(12));
            toggleButton.setBackground(background);
        }
        if (TextUtils.isEmpty(message)) {
            messageText.setVisibility(View.GONE);
        } else {
            messageText.setText(message);
            messageText.setVisibility(View.VISIBLE);
        }
    }

    // -------------------------------------------------------------------- traffic
    private void startTicker() {
        if (ticker != null) {
            return;
        }
        ProxyServer.Stats stats = ProxyService.getStats();
        lastBytesUp = stats == null ? 0 : stats.bytesUp;
        lastBytesDown = stats == null ? 0 : stats.bytesDown;
        lastTick = SystemClock.elapsedRealtime();
        ticker = new Runnable() {
            @Override
            public void run() {
                updateStats();
                handler.postDelayed(this, 1000);
            }
        };
        handler.postDelayed(ticker, 1000);
    }

    private void stopTicker() {
        if (ticker != null) {
            handler.removeCallbacks(ticker);
            ticker = null;
        }
    }

    private void updateStats() {
        ProxyServer.Stats stats = ProxyService.getStats();
        if (stats == null) {
            stopTicker();
            speedText.setVisibility(View.GONE);
            dataText.setVisibility(View.GONE);
            statusText.setText(getString(R.string.status_stopped));
            statusText.setTextColor(NAVY);
            return;
        }

        long now = SystemClock.elapsedRealtime();
        long elapsed = Math.max(200, now - lastTick);
        long up = Math.max(0, stats.bytesUp - lastBytesUp) * 1000 / elapsed;
        long down = Math.max(0, stats.bytesDown - lastBytesDown) * 1000 / elapsed;
        lastBytesUp = stats.bytesUp;
        lastBytesDown = stats.bytesDown;
        lastTick = now;

        long idle = System.currentTimeMillis() - stats.lastActivityMillis;
        boolean connected = stats.activeTunnels > 0
                || (stats.bytesUp + stats.bytesDown > 0 && idle < 120000);
        statusText.setText(getString(
                connected ? R.string.status_connected : R.string.status_waiting));
        statusText.setTextColor(connected ? ACCENT : NAVY);
        speedText.setText(getString(
                R.string.speed_line, formatBytes(down), formatBytes(up)));
        dataText.setText(getString(
                R.string.data_line, formatBytes(stats.bytesDown), formatBytes(stats.bytesUp)));
    }

    private static String formatBytes(long bytes) {
        if (bytes < 1024) {
            return bytes + " B";
        }
        double value = bytes / 1024.0;
        if (value < 1024) {
            return String.format(Locale.US, "%.1f KB", value);
        }
        value /= 1024.0;
        if (value < 1024) {
            return String.format(Locale.US, "%.1f MB", value);
        }
        return String.format(Locale.US, "%.2f GB", value / 1024.0);
    }

    private TextView text(String value, int sizeSp, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(sizeSp);
        view.setTextColor(color);
        if (bold) {
            view.setTypeface(Typeface.DEFAULT_BOLD);
        }
        return view;
    }

    private LinearLayout.LayoutParams matchWrapWithBottom(int bottomMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        );
        params.bottomMargin = bottomMargin;
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
