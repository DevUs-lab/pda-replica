package com.devuspk.linkbridge;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Small HTTP CONNECT and SOCKS5 proxy server.
 *
 * <p>This class uses only the Java standard library so that it can run on
 * Android and be exercised by a desktop JVM test.</p>
 */
public final class ProxyServer {

    public interface Listener {
        void onLog(String message);
    }

    /** A point-in-time copy of the traffic counters, for the app screen. */
    public static final class Stats {
        public final int activeTunnels;
        public final long bytesUp;
        public final long bytesDown;
        public final long lastActivityMillis;

        Stats(int activeTunnels, long bytesUp, long bytesDown, long lastActivityMillis) {
            this.activeTunnels = activeTunnels;
            this.bytesUp = bytesUp;
            this.bytesDown = bytesDown;
            this.lastActivityMillis = lastActivityMillis;
        }
    }

    private static final int CONNECT_TIMEOUT_MS = 15000;
    private static final int HEADER_TIMEOUT_MS = 30000;
    private static final int MAX_HEADER_BYTES = 16 * 1024;
    private static final int BUFFER_SIZE = 16 * 1024;

    private final int requestedPort;
    private final Listener listener;
    private final AtomicBoolean running = new AtomicBoolean(false);
    private final Set<Socket> sockets =
            Collections.synchronizedSet(new HashSet<Socket>());
    private final AtomicInteger tunnels = new AtomicInteger();
    private final AtomicLong bytesUp = new AtomicLong();
    private final AtomicLong bytesDown = new AtomicLong();
    private volatile long lastActivity = System.currentTimeMillis();
    private final ExecutorService clients = Executors.newCachedThreadPool(
            new ThreadFactory() {
                @Override
                public Thread newThread(Runnable task) {
                    Thread thread = new Thread(task, "linkbridge-client");
                    thread.setDaemon(true);
                    return thread;
                }
            });

    private volatile ServerSocket serverSocket;

    public ProxyServer(int requestedPort, Listener listener) {
        this.requestedPort = requestedPort;
        this.listener = listener;
    }

    /** Binds the server and starts accepting clients. Returns the bound port. */
    public synchronized int start() throws IOException {
        if (running.get()) {
            return serverSocket.getLocalPort();
        }
        ServerSocket socket = new ServerSocket();
        socket.setReuseAddress(true);
        socket.bind(new InetSocketAddress(requestedPort), 50);
        serverSocket = socket;
        running.set(true);

        Thread acceptThread = new Thread(new Runnable() {
            @Override
            public void run() {
                acceptLoop();
            }
        }, "linkbridge-accept");
        acceptThread.setDaemon(true);
        acceptThread.start();
        return socket.getLocalPort();
    }

    public synchronized void stop() {
        if (!running.getAndSet(false)) {
            return;
        }
        closeQuietly(serverSocket);
        serverSocket = null;
        clients.shutdownNow();

        List<Socket> open;
        synchronized (sockets) {
            open = new ArrayList<Socket>(sockets);
            sockets.clear();
        }
        for (Socket socket : open) {
            closeQuietly(socket);
        }
    }

    public boolean isRunning() {
        return running.get();
    }

    public int getPort() {
        ServerSocket socket = serverSocket;
        return socket == null ? 0 : socket.getLocalPort();
    }

    public Stats stats() {
        return new Stats(tunnels.get(), bytesUp.get(), bytesDown.get(), lastActivity);
    }

    private void acceptLoop() {
        while (running.get()) {
            Socket client = null;
            try {
                client = serverSocket.accept();
                client.setTcpNoDelay(true);
                lastActivity = System.currentTimeMillis();
                clients.execute(new ClientTask(client));
            } catch (IOException error) {
                closeQuietly(client);
                if (running.get()) {
                    log("accept failed: " + error.getMessage());
                }
            } catch (RuntimeException error) {
                // A client that cannot be queued must never stop accepting.
                closeQuietly(client);
                if (running.get()) {
                    log("client rejected: " + error);
                }
            }
        }
    }

    private final class ClientTask implements Runnable {
        private final Socket client;

        ClientTask(Socket client) {
            this.client = client;
        }

        @Override
        public void run() {
            String peer = client.getInetAddress() == null
                    ? "unknown"
                    : client.getInetAddress().getHostAddress();
            sockets.add(client);
            try {
                client.setSoTimeout(HEADER_TIMEOUT_MS);
                BufferedInputStream in = new BufferedInputStream(client.getInputStream());
                OutputStream out = client.getOutputStream();

                in.mark(1);
                int first = in.read();
                in.reset();
                if (first < 0) {
                    return;
                }
                if (first == 5) {
                    handleSocks5(client, in, out);
                } else if (first == 4) {
                    sendHttpError(out, "SOCKS4 is not supported. Use SOCKS5 or an "
                            + "HTTP CONNECT proxy.");
                } else {
                    handleHttp(client, in, out);
                }
            } catch (IOException error) {
                log("client " + peer + ": " + error.getMessage());
            } finally {
                sockets.remove(client);
                closeQuietly(client);
            }
        }
    }

    // ------------------------------------------------------------------ HTTP CONNECT

    private void handleHttp(Socket client, InputStream in, OutputStream out)
            throws IOException {
        byte[] headerBytes = readHeader(in);
        String header = new String(headerBytes, StandardCharsets.ISO_8859_1);
        int lineEnd = header.indexOf("\r\n");
        String requestLine = lineEnd < 0 ? header : header.substring(0, lineEnd);
        String[] parts = requestLine.split(" ");
        if (parts.length != 3 || !"CONNECT".equalsIgnoreCase(parts[0])) {
            sendHttpError(out, "LinkBridge only accepts HTTP CONNECT requests on this "
                    + "port. Configure this address as an HTTPS proxy.");
            return;
        }

        String[] target = splitAuthority(parts[1]);
        String host = target[0];
        int port = Integer.parseInt(target[1]);

        Socket remote = connect(host, port);
        sockets.add(remote);
        try {
            out.write("HTTP/1.1 200 Connection established\r\n\r\n"
                    .getBytes(StandardCharsets.ISO_8859_1));
            out.flush();
            log("HTTP CONNECT " + host + ":" + port);
            relay(client, in, out, remote);
        } finally {
            sockets.remove(remote);
            closeQuietly(remote);
        }
    }

    private static byte[] readHeader(InputStream in) throws IOException {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream(512);
        int state = 0;
        while (buffer.size() < MAX_HEADER_BYTES) {
            int value = in.read();
            if (value < 0) {
                throw new EOFException("connection closed before request headers");
            }
            buffer.write(value);
            if (value == '\r') {
                if (state == 0) {
                    state = 1;
                } else if (state == 2) {
                    state = 3;
                } else {
                    state = 0;
                }
            } else if (value == '\n') {
                if (state == 1) {
                    state = 2;
                } else if (state == 3) {
                    return buffer.toByteArray();
                } else {
                    state = 0;
                }
            } else {
                state = 0;
            }
        }
        throw new IOException("request headers are too large");
    }

    private static void sendHttpError(OutputStream out, String message)
            throws IOException {
        byte[] body = message.getBytes(StandardCharsets.UTF_8);
        String head = "HTTP/1.1 501 Not Implemented\r\n"
                + "Content-Type: text/plain; charset=utf-8\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Connection: close\r\n\r\n";
        out.write(head.getBytes(StandardCharsets.ISO_8859_1));
        out.write(body);
        out.flush();
    }

    // ------------------------------------------------------------------------ SOCKS5

    private void handleSocks5(Socket client, InputStream in, OutputStream out)
            throws IOException {
        int version = readByte(in);
        if (version != 5) {
            throw new IOException("not a SOCKS5 handshake");
        }
        int methodCount = readByte(in);
        byte[] methods = readBytes(in, methodCount);
        boolean offersNoAuth = false;
        for (byte method : methods) {
            if (method == 0) {
                offersNoAuth = true;
                break;
            }
        }
        if (!offersNoAuth) {
            out.write(new byte[]{5, (byte) 0xFF});
            out.flush();
            return;
        }
        out.write(new byte[]{5, 0});
        out.flush();

        int requestVersion = readByte(in);
        int command = readByte(in);
        readByte(in); // reserved
        int addressType = readByte(in);
        if (requestVersion != 5) {
            throw new IOException("bad SOCKS5 request version");
        }

        String host;
        switch (addressType) {
            case 1: {
                byte[] address = readBytes(in, 4);
                host = (address[0] & 0xff) + "." + (address[1] & 0xff) + "."
                        + (address[2] & 0xff) + "." + (address[3] & 0xff);
                break;
            }
            case 3: {
                int length = readByte(in);
                host = new String(readBytes(in, length), StandardCharsets.ISO_8859_1);
                break;
            }
            case 4: {
                byte[] address = readBytes(in, 16);
                StringBuilder text = new StringBuilder();
                for (int index = 0; index < 16; index += 2) {
                    if (index > 0) {
                        text.append(':');
                    }
                    text.append(Integer.toHexString(
                            ((address[index] & 0xff) << 8) | (address[index + 1] & 0xff)));
                }
                host = text.toString();
                break;
            }
            default:
                socksReply(out, 8); // address type not supported
                return;
        }

        int port = (readByte(in) << 8) | readByte(in);
        if (command != 1) {
            socksReply(out, 7); // command not supported
            return;
        }

        Socket remote;
        try {
            remote = connect(host, port);
        } catch (IOException error) {
            log("SOCKS5 " + host + ":" + port + " failed: " + error.getMessage());
            socksReply(out, 5); // connection refused / general failure
            return;
        }

        sockets.add(remote);
        try {
            socksReply(out, 0);
            log("SOCKS5 CONNECT " + host + ":" + port);
            relay(client, in, out, remote);
        } finally {
            sockets.remove(remote);
            closeQuietly(remote);
        }
    }

    private static void socksReply(OutputStream out, int status) throws IOException {
        out.write(new byte[]{5, (byte) status, 0, 1, 0, 0, 0, 0, 0, 0});
        out.flush();
    }

    // ---------------------------------------------------------------------- tunneling

    private void relay(final Socket client, final InputStream clientIn,
            final OutputStream clientOut, final Socket remote) {
        try {
            client.setSoTimeout(0);
        } catch (IOException ignored) {
            // A failed timeout change does not prevent relaying.
        }
        try {
            remote.setSoTimeout(0);
        } catch (IOException ignored) {
            // A failed timeout change does not prevent relaying.
        }

        final Thread pump = new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    copy(remote.getInputStream(), clientOut, bytesDown);
                } catch (IOException ignored) {
                    // Closing the sockets unblocks the client-to-remote copy.
                } finally {
                    closeQuietly(remote);
                    closeQuietly(client);
                }
            }
        }, "linkbridge-upstream");
        pump.setDaemon(true);
        pump.start();

        tunnels.incrementAndGet();
        try {
            copy(clientIn, remote.getOutputStream(), bytesUp);
        } catch (IOException ignored) {
            // The peer may close either direction at any time.
        } finally {
            tunnels.decrementAndGet();
            closeQuietly(remote);
            closeQuietly(client);
        }
        try {
            pump.join(1000);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
        }
    }

    private void copy(InputStream in, OutputStream out, AtomicLong counter)
            throws IOException {
        byte[] buffer = new byte[BUFFER_SIZE];
        int count;
        while ((count = in.read(buffer)) >= 0) {
            if (count == 0) {
                continue;
            }
            out.write(buffer, 0, count);
            out.flush();
            counter.addAndGet(count);
            lastActivity = System.currentTimeMillis();
        }
    }

    // ------------------------------------------------------------------------ helpers

    private static Socket connect(String host, int port) throws IOException {
        Socket socket = new Socket();
        try {
            socket.connect(new InetSocketAddress(host, port), CONNECT_TIMEOUT_MS);
            socket.setTcpNoDelay(true);
            socket.setSoTimeout(0);
            return socket;
        } catch (IOException error) {
            closeQuietly(socket);
            throw error;
        }
    }

    private static String[] splitAuthority(String authority) throws IOException {
        String host;
        int port;
        if (authority.startsWith("[")) {
            int end = authority.indexOf(']');
            if (end < 0) {
                throw new IOException("invalid IPv6 address in request");
            }
            host = authority.substring(1, end);
            String rest = authority.substring(end + 1);
            port = rest.startsWith(":") ? parsePort(rest.substring(1)) : 443;
        } else {
            int colon = authority.lastIndexOf(':');
            if (colon < 0) {
                host = authority;
                port = 443;
            } else {
                host = authority.substring(0, colon);
                port = parsePort(authority.substring(colon + 1));
            }
        }
        if (host.isEmpty()) {
            throw new IOException("missing host in request");
        }
        return new String[]{host, Integer.toString(port)};
    }

    private static int parsePort(String text) throws IOException {
        try {
            int port = Integer.parseInt(text);
            if (port < 1 || port > 65535) {
                throw new IOException("port out of range");
            }
            return port;
        } catch (NumberFormatException error) {
            throw new IOException("invalid port: " + text);
        }
    }

    private static int readByte(InputStream in) throws IOException {
        int value = in.read();
        if (value < 0) {
            throw new EOFException("unexpected end of stream");
        }
        return value;
    }

    private static byte[] readBytes(InputStream in, int length) throws IOException {
        byte[] data = new byte[length];
        int offset = 0;
        while (offset < length) {
            int count = in.read(data, offset, length - offset);
            if (count < 0) {
                throw new EOFException("unexpected end of stream");
            }
            offset += count;
        }
        return data;
    }

    private void log(String message) {
        if (listener != null) {
            listener.onLog(message);
        }
    }

    private static void closeQuietly(ServerSocket socket) {
        if (socket != null) {
            try {
                socket.close();
            } catch (IOException ignored) {
                // Nothing useful to do.
            }
        }
    }

    private static void closeQuietly(Socket socket) {
        if (socket != null) {
            try {
                socket.close();
            } catch (IOException ignored) {
                // Nothing useful to do.
            }
        }
    }
}
