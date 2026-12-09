# Transparent tethering (Linux, root)

This recipe routes all traffic through the phone's tethering proxy. It is
optional: the normal HTTP/SOCKS proxies from `linkbridge run` are enough for
browsers and most CLI tools.

The approach is:

```
all traffic ──► TUN device (tun0) ──► tun2socks ──► SOCKS5 (127.0.0.1:1080)
                                                        └─► LinkBridge ─► phone
```

## 1. Start LinkBridge

Wi-Fi mode:

```bash
linkbridge run --host 192.168.49.1 --listen 127.0.0.1
```

USB mode:

```bash
linkbridge run --usb --listen 127.0.0.1
```

Leave it running.

## 2. Install tun2socks

Download a release from <https://github.com/xjasonlyu/tun2socks/releases>, or
build it with Go. Example:

```bash
go install github.com/xjasonlyu/tun2socks/v2@latest
```

## 3. Create the TUN device and run tun2socks

```bash
sudo ip tuntap add dev tun0 mode tun user "$USER"
sudo ip addr add 198.18.0.1/15 dev tun0
sudo ip link set tun0 up

sudo tun2socks -device tun0 -proxy socks5://127.0.0.1:1080
```

tun2socks installs the routes it needs. If it does not, add them manually:

```bash
sudo ip route add default dev tun0 table 100
sudo ip rule add from 198.18.0.1/15 lookup 100
sudo ip rule add to 198.18.0.1/15 lookup 100
```

## 4. Keep the phone and local services reachable

In **Wi-Fi mode**, the phone address must not be routed into the tunnel, or
LinkBridge loses its upstream. Find the real gateway first:

```bash
ip route show default
# default via 192.168.49.1 dev wlan0 ...
```

Then exclude the phone:

```bash
sudo ip route add 192.168.49.1 via 192.168.49.1 dev wlan0
```

In **USB mode** the upstream is `127.0.0.1` (adb forward), so it is enough to
keep loopback out of the tunnel:

```bash
sudo ip route add 127.0.0.0/8 dev lo table 100
```

Also exclude the LAN subnet if you need local access, and make sure DNS is
handled. Either let tun2socks carry UDP DNS, or point the system resolver at a
DNS server reachable through the tunnel:

```bash
resolvectl dns tun0 1.1.1.1
resolvectl domain tun0 '~.'
```

## 5. Verify and clean up

```bash
curl https://ifconfig.me     # should show the phone's mobile IP
ip route get 1.1.1.1
```

To undo:

```bash
sudo ip rule del from 198.18.0.1/15 lookup 100
sudo ip rule del to 198.18.0.1/15 lookup 100
sudo ip route flush table 100
sudo ip link del tun0
```

Stop LinkBridge with Ctrl+C; it removes the adb forward automatically.
