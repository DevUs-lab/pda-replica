package com.devuspk.linkbridge;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/**
 * Desktop JVM test for ProxyServer. It starts a local echo server and drives
 * the proxy over HTTP CONNECT and SOCKS5.
 *
 * <p>Run with {@code python android/build.py --test}.</p>
 */
public final class ProxyServerTest {

    private static int failures;

    private ProxyServerTest() {
    }

    public static void main(String[] args) throws Exception {
        ServerSocket echoServer = new ServerSocket(
                0, 10, InetAddress.getByName("127.0.0.1"));
        Thread echoThread = new Thread(new Runnable() {
            @Override
            public void run() {
                while (!echoServer.isClosed()) {
                    try {
                        Socket socket = echoServer.accept();
                        final Socket accepted = socket;
                        Thread worker = new Thread(new Runnable() {
                            @Override
                            public void run() {
                                try {
                                    InputStream in = accepted.getInputStream();
                                    OutputStream out = accepted.getOutputStream();
                                    byte[] buffer = new byte[4096];
                                    int count;
                                    while ((count = in.read(buffer)) >= 0) {
                                        out.write(buffer, 0, count);
                                        out.flush();
                                    }
                                } catch (IOException ignored) {
                                    // Client closed.
                                } finally {
                                    closeQuietly(accepted);
                                }
                            }
                        });
                        worker.setDaemon(true);
                        worker.start();
                    } catch (IOException error) {
                        return;
                    }
                }
            }
        }, "echo-server");
        echoThread.setDaemon(true);
        echoThread.start();

        int echoPort = echoServer.getLocalPort();
        ProxyServer proxy = new ProxyServer(0, new ProxyServer.Listener() {
            @Override
            public void onLog(String message) {
                System.out.println("  proxy: " + message);
            }
        });
        int proxyPort = proxy.start();
        System.out.println("proxy on " + proxyPort + ", echo on " + echoPort);

        try {
            testHttpConnect(proxyPort, echoPort);
            testHttpRejection(proxyPort);
            testSocks5(proxyPort, echoPort);
        } finally {
            proxy.stop();
            echoServer.close();
        }

        if (failures > 0) {
            System.out.println(failures + " test(s) failed");
            System.exit(1);
        }
        System.out.println("All proxy tests passed");
    }

    private static void testHttpConnect(int proxyPort, int echoPort) throws IOException {
        Socket socket = new Socket("127.0.0.1", proxyPort);
        socket.setSoTimeout(5000);
        try {
            OutputStream out = socket.getOutputStream();
            InputStream in = socket.getInputStream();
            String request = "CONNECT 127.0.0.1:" + echoPort + " HTTP/1.1\r\n"
                    + "Host: 127.0.0.1:" + echoPort + "\r\n\r\n";
            out.write(request.getBytes(StandardCharsets.ISO_8859_1));
            out.flush();

            String header = new String(readUntilHeaderEnd(in), StandardCharsets.ISO_8859_1);
            check("HTTP CONNECT status", header.startsWith("HTTP/1.1 200"), header);

            byte[] payload = "hello-http".getBytes(StandardCharsets.ISO_8859_1);
            out.write(payload);
            out.flush();
            byte[] returned = readExactly(in, payload.length);
            check("HTTP CONNECT echoes data",
                    new String(returned, StandardCharsets.ISO_8859_1)
                            .equals("hello-http"),
                    new String(returned, StandardCharsets.ISO_8859_1));
        } finally {
            closeQuietly(socket);
        }
        System.out.println("HTTP CONNECT test passed");
    }

    private static void testHttpRejection(int proxyPort) throws IOException {
        Socket socket = new Socket("127.0.0.1", proxyPort);
        socket.setSoTimeout(5000);
        try {
            OutputStream out = socket.getOutputStream();
            InputStream in = socket.getInputStream();
            out.write(("GET http://127.0.0.1/ HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                    .getBytes(StandardCharsets.ISO_8859_1));
            out.flush();
            String header = new String(readUntilHeaderEnd(in), StandardCharsets.ISO_8859_1);
            check("plain HTTP is rejected", header.startsWith("HTTP/1.1 501"), header);
        } finally {
            closeQuietly(socket);
        }
        System.out.println("Plain HTTP rejection test passed");
    }

    private static void testSocks5(int proxyPort, int echoPort) throws IOException {
        Socket socket = new Socket("127.0.0.1", proxyPort);
        socket.setSoTimeout(5000);
        try {
            OutputStream out = socket.getOutputStream();
            InputStream in = socket.getInputStream();

            out.write(new byte[]{5, 1, 0});
            out.flush();
            byte[] greeting = readExactly(in, 2);
            check("SOCKS5 method reply",
                    greeting[0] == 5 && greeting[1] == 0,
                    "version=" + greeting[0] + " method=" + greeting[1]);

            ByteArrayOutputStream request = new ByteArrayOutputStream();
            request.write(5);
            request.write(1);
            request.write(0);
            request.write(1);
            request.write(new byte[]{127, 0, 0, 1});
            request.write((echoPort >> 8) & 0xff);
            request.write(echoPort & 0xff);
            out.write(request.toByteArray());
            out.flush();

            byte[] reply = readExactly(in, 10);
            check("SOCKS5 connect reply",
                    reply[0] == 5 && reply[1] == 0,
                    "version=" + reply[0] + " status=" + reply[1]);

            byte[] payload = "hello-socks".getBytes(StandardCharsets.ISO_8859_1);
            out.write(payload);
            out.flush();
            byte[] returned = readExactly(in, payload.length);
            check("SOCKS5 echoes data",
                    new String(returned, StandardCharsets.ISO_8859_1)
                            .equals("hello-socks"),
                    new String(returned, StandardCharsets.ISO_8859_1));
        } finally {
            closeQuietly(socket);
        }
        System.out.println("SOCKS5 test passed");
    }

    private static byte[] readUntilHeaderEnd(InputStream in) throws IOException {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        int state = 0;
        while (buffer.size() < 16384) {
            int value = in.read();
            if (value < 0) {
                throw new IOException("stream ended before end of headers");
            }
            buffer.write(value);
            if (state == 0 && value == '\r') {
                state = 1;
            } else if (state == 1 && value == '\n') {
                state = 2;
            } else if (state == 2 && value == '\r') {
                state = 3;
            } else if (state == 3 && value == '\n') {
                return buffer.toByteArray();
            } else {
                state = 0;
            }
        }
        throw new IOException("headers too large");
    }

    private static byte[] readExactly(InputStream in, int length) throws IOException {
        byte[] data = new byte[length];
        int offset = 0;
        while (offset < length) {
            int count = in.read(data, offset, length - offset);
            if (count < 0) {
                throw new IOException("stream ended early");
            }
            offset += count;
        }
        return data;
    }

    private static void check(String name, boolean condition, String detail) {
        if (condition) {
            System.out.println("ok: " + name);
        } else {
            failures++;
            System.out.println("FAILED: " + name + " (" + detail + ")");
        }
    }

    private static void closeQuietly(Socket socket) {
        try {
            socket.close();
        } catch (IOException ignored) {
            // Nothing to do.
        }
    }
}
