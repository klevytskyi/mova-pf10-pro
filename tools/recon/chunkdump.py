#!/usr/bin/env python3
"""Read-only dump of the N32G435's 128 KB flash over SWD, robust to a flaky probe.

Why chunked double reads instead of one dump_image: with hand-held probe contacts the
ST-Link occasionally drops a word inside a block read, shifting the rest of the block
by 4 bytes. That is not bit noise, so majority-voting several whole dumps does not
work. Instead: halt once, read 8 KB chunks, re-read each until two consecutive reads
match, do two full passes and compare hashes. The core is resumed in `finally`.

Usage (board self-powered, ST-Link SWDIO/SWCLK/GND only):
    python3 chunkdump.py            # writes pass1.bin / pass2.bin in the cwd
Writes nothing to the MCU: halt, memory reads and resume only.
"""
import hashlib, os, socket, subprocess, sys, time

CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'n32g435-swd.cfg')
CHUNK = 0x2000; BASE = 0x08000000; SIZE = 0x20000; TRIES = 12

p = subprocess.Popen(['openocd', '-f', CFG, '-c', 'gdb_port disabled',
                      '-c', 'telnet_port disabled', '-c', 'tcl_port 6666'],
                     stdout=subprocess.DEVNULL, stderr=open('ocd.log', 'w'))
time.sleep(2)
s = socket.create_connection(('127.0.0.1', 6666))

def cmd(c):
    s.sendall(c.encode() + b'\x1a'); buf = b''
    while not buf.endswith(b'\x1a'): buf += s.recv(4096)
    return buf[:-1].decode(errors='replace')

def rd(addr, fn):
    if os.path.exists(fn): os.remove(fn)
    # catch{}: a failing command must not abort the session and leave the core halted
    cmd(f'catch {{dump_image {fn} {addr:#x} {CHUNK:#x}}}')
    return open(fn, 'rb').read() if os.path.exists(fn) else b''

try:
    cmd('halt')
    for pas in (1, 2):
        out = bytearray(); retries = 0
        for off in range(0, SIZE, CHUNK):
            prev = rd(BASE + off, 'c.bin')
            for _ in range(TRIES):
                cur = rd(BASE + off, 'c.bin')
                if len(cur) == CHUNK and cur == prev: break
                prev = cur; retries += 1
            else:
                print(f'pass{pas} chunk {off:#x} never stabilised'); sys.exit(1)
            out += cur
        open(f'pass{pas}.bin', 'wb').write(out)
        print(f'pass{pas} sha256 {hashlib.sha256(out).hexdigest()} retries {retries}')
finally:
    print('resume ->', cmd('resume') or 'ok', '| state:', cmd('n32.cpu curstate'))
    s.close(); p.terminate(); p.wait()
