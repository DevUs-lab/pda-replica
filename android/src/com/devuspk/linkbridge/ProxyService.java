package com.devuspk.linkbridge;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import java.io.IOException;

/**
 * Foreground service that keeps the phone-side proxy alive while the screen is
 * off or another app is in front.
 */
public class ProxyService extends Service implements ProxyServer.Listener {

    public static final String ACTION_START = "com.devuspk.linkbridge.action.START";
    public static final String ACTION_STOP = "com.devuspk.linkbridge.action.STOP";
    public static final String ACTION_STATUS = "com.devuspk.linkbridge.action.STATUS";
    public static final String EXTRA_RUNNING = "running";
    public static final String EXTRA_PORT = "port";
    public static final String EXTRA_MESSAGE = "message";

    private static final String TAG = "LinkBridge";
    private static final String CHANNEL_ID = "linkbridge-proxy";
    private static final int NOTIFICATION_ID = 1;
    private static final int DEFAULT_PORT = 8000;

    private static volatile boolean running;
    private static volatile int port;
    private static volatile ProxyServer active;

    private ProxyServer server;

    public static boolean isRunning() {
        return running;
    }

    public static int getPort() {
        return port;
    }

    public static ProxyServer.Stats getStats() {
        ProxyServer current = active;
        return current == null ? null : current.stats();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? ACTION_START : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            stopProxy();
            stopSelf();
            return START_NOT_STICKY;
        }
        startProxy();
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        stopProxy();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onLog(String message) {
        Log.i(TAG, message);
    }

    private void startProxy() {
        if (server != null) {
            return;
        }
        startForegroundCompat(getString(R.string.notification_starting));

        ProxyServer created = new ProxyServer(DEFAULT_PORT, this);
        try {
            int boundPort = created.start();
            server = created;
            active = created;
            running = true;
            port = boundPort;
            updateNotification(getString(R.string.notification_running, boundPort));
            broadcast(true, boundPort, null);
            Log.i(TAG, "proxy listening on port " + boundPort);
        } catch (IOException error) {
            running = false;
            port = 0;
            Log.e(TAG, "could not start proxy", error);
            updateNotification(getString(R.string.notification_failed));
            broadcast(false, 0, error.getMessage());
            stopForeground(true);
            stopSelf();
        }
    }

    private void stopProxy() {
        ProxyServer current = server;
        server = null;
        active = null;
        if (current != null) {
            current.stop();
        }
        if (running || port != 0) {
            running = false;
            port = 0;
            broadcast(false, 0, null);
        }
        stopForeground(true);
    }

    private void startForegroundCompat(String text) {
        Notification notification = buildNotification(text);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    private void updateNotification(String text) {
        NotificationManager manager =
                (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (manager != null) {
            manager.notify(NOTIFICATION_ID, buildNotification(text));
        }
    }

    private Notification buildNotification(String text) {
        PendingIntent open = PendingIntent.getActivity(
                this,
                0,
                new Intent(this, MainActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
        PendingIntent stop = PendingIntent.getService(
                this,
                1,
                new Intent(this, ProxyService.class).setAction(ACTION_STOP),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        return builder
                .setSmallIcon(R.drawable.ic_stat_link)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(text)
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(0, getString(R.string.action_stop), stop)
                .build();
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                getString(R.string.channel_name),
                NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription(getString(R.string.channel_description));
        NotificationManager manager =
                (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (manager != null) {
            manager.createNotificationChannel(channel);
        }
    }

    private void broadcast(boolean isRunning, int boundPort, String message) {
        Intent intent = new Intent(ACTION_STATUS);
        intent.setPackage(getPackageName());
        intent.putExtra(EXTRA_RUNNING, isRunning);
        intent.putExtra(EXTRA_PORT, boundPort);
        if (message != null) {
            intent.putExtra(EXTRA_MESSAGE, message);
        }
        sendBroadcast(intent);
    }
}
