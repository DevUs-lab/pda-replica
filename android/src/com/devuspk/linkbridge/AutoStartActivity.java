package com.devuspk.linkbridge;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;

/**
 * Invisible entry point the desktop app starts over adb so the user never has
 * to touch the phone. It turns sharing on or off and finishes immediately.
 */
public class AutoStartActivity extends Activity {

    public static final String EXTRA_ACTION = "com.devuspk.linkbridge.EXTRA_ACTION";
    public static final String ACTION_START = "start";
    public static final String ACTION_STOP = "stop";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        boolean stop = false;
        if (getIntent() != null) {
            stop = ACTION_STOP.equals(getIntent().getStringExtra(EXTRA_ACTION));
        }
        Intent service = new Intent(this, ProxyService.class)
                .setAction(stop ? ProxyService.ACTION_STOP : ProxyService.ACTION_START);
        if (!stop && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(service);
        } else {
            startService(service);
        }
        finish();
    }
}
