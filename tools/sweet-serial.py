#!/usr/bin/env python3
"""
PC side of the phone's USB serial link (kernel boot-arg sweetusb=3).

The phone shows up as a COM port (Windows) or /dev/ttyACM* (Linux).

  python sweet-serial.py                 auto-pick the port, show + save the live log
  python sweet-serial.py COM5            same, on COM5
  python sweet-serial.py COM5 get /private/var/mobile/Library/Logs/CrashReporter/x.ips [more ...]
  python sweet-serial.py COM5 crash      list the crash reports and download all of them
  python sweet-serial.py COM5 cmd "ls /private/var/mobile"

The live log is appended to sweet-log-YYYYmmdd-HHMMSS.txt next to this script.
Downloads go to ./pulled/ with the phone path flattened into the file name.
Needs pyserial:  python -m pip install pyserial
"""
import base64
import binascii
import datetime
import os
import re
import sys
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    sys.exit("pyserial is missing: run  python -m pip install pyserial")

HERE = os.path.dirname(os.path.abspath(__file__))
BEGIN = re.compile(rb"<<<SWEET-BEGIN (\d+) (.*?)>>>")
END = re.compile(rb"<<<SWEET-END (\d+) ([0-9a-f]{8}) err=(-?\d+)>>>")


def find_port():
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x1209 and p.pid == 0x0002:
            return p.device
    ports = [p.device for p in serial.tools.list_ports.comports()]
    sys.exit("phone not found (VID 1209 PID 0002). Ports seen: %s" % (", ".join(ports) or "none"))


def open_port(name):
    s = serial.Serial(name, 115200, timeout=0.2)
    s.dtr = True        # the phone starts sending when DTR is set
    return s


def find_port_quiet():
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x1209 and p.pid == 0x0002:
            return p.device
    return None


def live(s, port):
    """Log until Ctrl+C. If the cable is pulled or the phone reboots, wait and reopen the port."""
    path = os.path.join(HERE, datetime.datetime.now().strftime("sweet-log-%Y%m%d-%H%M%S.txt"))
    print("logging to", path, "(Ctrl+C to stop)")
    with open(path, "ab") as f:
        try:
            while True:
                try:
                    data = s.read(65536)
                except (serial.SerialException, OSError):
                    try:
                        s.close()
                    except Exception:
                        pass
                    msg = "\n[sweet-serial] port lost, waiting for the phone...\n"
                    sys.stdout.write(msg)
                    f.write(msg.encode())
                    f.flush()
                    while True:
                        time.sleep(1)
                        name = find_port_quiet() or port
                        try:
                            s = open_port(name)
                            break
                        except (serial.SerialException, OSError):
                            continue
                    msg = "[sweet-serial] reconnected on %s\n" % name
                    sys.stdout.write(msg)
                    f.write(msg.encode())
                    f.flush()
                    continue
                if data:
                    f.write(data)
                    f.flush()
                    sys.stdout.write(data.decode("utf-8", "replace"))
                    sys.stdout.flush()
        except KeyboardInterrupt:
            pass


def command(s, line, quiet_after=1.0):
    """Send one command line; return everything received until the link goes quiet."""
    s.reset_input_buffer()
    s.write(b"log off\r")
    time.sleep(0.3)
    s.reset_input_buffer()
    s.write(line.encode() + b"\r")
    out = bytearray()
    last = time.time()
    while time.time() - last < quiet_after:
        data = s.read(65536)
        if data:
            out += data
            last = time.time()
    return bytes(out)


def get(s, remote, outdir):
    s.reset_input_buffer()
    s.write(b"log off\r")
    time.sleep(0.3)
    s.reset_input_buffer()
    s.write(b"get " + remote.encode() + b"\r")
    buf = bytearray()
    deadline = time.time() + 30
    while time.time() < deadline:
        data = s.read(65536)
        if data:
            buf += data
            deadline = time.time() + 30
            m_end = END.search(buf)
            if m_end:
                break
        elif re.search(rb"get .*: error -?\d+", buf):
            print("  ", buf.decode("utf-8", "replace").strip().splitlines()[-1])
            return False
    m_begin, m_end = BEGIN.search(buf), END.search(buf)
    if not m_begin or not m_end:
        print("   no complete transfer for", remote)
        return False
    body = buf[m_begin.end():m_end.start()]
    data = base64.b64decode(b"".join(body.split()))
    size, crc, err = int(m_end.group(1)), int(m_end.group(2), 16), int(m_end.group(3))
    ok = len(data) == size and (binascii.crc32(data) & 0xffffffff) == crc and err == 0
    os.makedirs(outdir, exist_ok=True)
    local = os.path.join(outdir, remote.strip("/").replace("/", "__"))
    with open(local, "wb") as f:
        f.write(data)
    print("   %s  %d bytes  %s" % (local, len(data), "OK" if ok else "CHECK FAILED (crc/size/err=%d)" % err))
    return ok


def main():
    args = sys.argv[1:]
    port = args.pop(0) if args and (args[0].upper().startswith("COM") or args[0].startswith("/dev/")) else find_port()
    s = open_port(port)
    print("port", port)
    time.sleep(0.5)
    if not args:
        live(s, port)
    elif args[0] == "cmd":
        sys.stdout.write(command(s, " ".join(args[1:])).decode("utf-8", "replace"))
        s.write(b"log on\r")
    elif args[0] == "get":
        for r in args[1:]:
            get(s, r, os.path.join(HERE, "pulled"))
        s.write(b"log on\r")
    elif args[0] == "crash":
        d = "/private/var/mobile/Library/Logs/CrashReporter"
        listing = command(s, "ls " + d, 2.0).decode("utf-8", "replace")
        names = [l.split(None, 2)[2].strip() for l in listing.splitlines()
                 if re.match(r"^- +\d+ +\S", l)]
        print(len(names), "files")
        for n in names:
            get(s, d + "/" + n, os.path.join(HERE, "pulled"))
        s.write(b"log on\r")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
