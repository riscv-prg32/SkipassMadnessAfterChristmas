#!/usr/bin/env python3
"""Capture real Store media for Skipass Madness from the PRG32 QEMU target.

The script boots a clean copy of the PRG32 QEMU flash with only the freshly
built QEMU cartridge in cart0, then:

* paces and records the emulator's real 22050 Hz mono UART PCM stream,
* reads the emulated display's video memory (the 320x240 picture QEMU shows
  in its window) through the QEMU monitor, 30 times per second of that audio,
* injects documented UART keyboard bytes on an emulator-time schedule,
* crops the 320x200 cartridge viewport out of the firmware display and
  muxes an H.264/AAC MP4, an MP3 of the same captured PCM, a PNG
  screenshot and a 128x128 icon cropped from the same real frame.

Key events are scheduled on the PCM clock (samples received / 22050). Run it
after ``source $HOME/esp-idf/export.sh`` so the Espressif QEMU with SDL is used.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get("PRG32_REPO", HERE.parent / "PRG32")).resolve()
RATE = 22_050
AUDIO_PORT = 4421
CONSOLE_PORT = 4422
MONITOR_PORT = 4423
VRAM = 0x20000000        # QEMU's virtual RGB panel, RGB565, 320x240
VRAM_BYTES = 320 * 240 * 2

# Keys follow the PRG32 QEMU keyboard mapper: d=RIGHT a=LEFT w=UP s=DOWN
# h=A j=B Enter=START. Every byte holds its button for 120 ms, so a hold
# resends its keys every 100 ms. Timeline (seconds after recording starts),
# one ride per vehicle and weather: skis on K2 Crete Rosse under a clear sky,
# snowboard on E1 Aremogna at sunset, the bob on K2 again in a snowfall. MAESTRO assist (on by default) steers when no Left/Right is held.
TAPS: list[tuple[float, str]] = [
    (1.2, "a"), (2.0, "h"), (3.4, "h"),                      # K2, ride page, start (3 s countdown)
    (6.6, "j"), (7.1, "j"), (7.6, "j"), (8.1, "j"),          # pole pushes
    (15.0, "j"),                                             # a hop
    (21.0, "\r"), (21.7, "d"), (22.3, "h"), (22.8, "d"),      # title, on to E1, snowboard
    (23.2, "s"), (23.6, "s"), (24.0, "s"), (24.7, "h"),      # sunset, start
    (27.9, "j"), (28.4, "j"), (28.9, "j"), (36.5, "j"),      # pushes, an ollie
    (39.7, "\r"), (40.3, "a"), (40.8, "h"), (41.2, "d"),      # back to K2, bob
    (41.6, "w"), (42.0, "w"), (42.7, "h"),                   # snowfall, start
    (45.9, "j"), (46.4, "j"), (46.9, "j"),
]
HOLDS: list[tuple[float, float, str]] = [
    (8.4, 11.5, "w"), (11.7, 12.0, "d"), (12.2, 14.8, "w"), (15.3, 20.8, "w"),
    (29.2, 33.0, "w"), (33.2, 33.7, "d"), (33.9, 34.4, "a"), (34.6, 36.3, "w"), (36.7, 37.2, "d"), (37.4, 39.5, "w"),
    (47.2, 52.5, "w"), (52.7, 53.0, "s"), (53.2, 60.0, "w"),
]
SCRIPT = sorted(TAPS)


def compiled_server(firmware_dir: Path) -> str | None:
    """host:port of CONFIG_PRG32_MULTIPLAYER_SERVER_URL in the QEMU firmware build."""
    cfg = firmware_dir / "config/sdkconfig.h"
    if not cfg.exists():
        return None
    for line in cfg.read_text().splitlines():
        if "CONFIG_PRG32_MULTIPLAYER_SERVER_URL" in line and '"' in line:
            url = line.split('"')[1]
            return url.split("://", 1)[-1].split("/", 1)[0]
    return None


def nic_option(args: argparse.Namespace) -> str:
    """QEMU user network. The firmware can stall while it keeps reconnecting to
    an unreachable room server, so the compiled server address is forwarded
    to a local PRG32 Multiplayer Server (--mp-server) when one is given."""
    nic = "user,model=open_eth"
    target = compiled_server(args.firmware_dir)
    if args.mp_server and target and ":" in target:
        host, port = args.mp_server.rsplit(":", 1)
        # guestfwd needs the forwarded address inside the emulated network,
        # so the user network takes the /24 of the compiled server address.
        octets = target.split(":")[0].split(".")
        if len(octets) == 4 and all(o.isdigit() for o in octets):
            nic += f",net={'.'.join(octets[:3])}.0/24"
        nic += f",guestfwd=tcp:{target}-cmd:nc {host} {port}"
    return nic


class Stall(RuntimeError):
    """The emulator stopped producing audio/video before the capture finished."""


def connect(port: int, proc: subprocess.Popen, timeout: float = 20) -> socket.socket:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"QEMU exited early ({proc.returncode})")
        s = socket.socket()
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            s.connect(("127.0.0.1", port))
            return s
        except ConnectionRefusedError:
            s.close()
            time.sleep(0.1)
    raise TimeoutError(f"port {port}")


class Panel:
    """The emulated panel, read with the monitor's pmemsave command."""

    def __init__(self, proc: subprocess.Popen, path: Path) -> None:
        self.path = path
        self.sock = connect(MONITOR_PORT, proc)
        self.sock.settimeout(10)
        self.prompt()

    def prompt(self) -> None:
        data = b""
        while b"(qemu) " not in data:
            part = self.sock.recv(4096)
            if not part:
                raise Stall("QEMU monitor closed")
            data = data[-16:] + part

    def frame(self) -> bytes:
        self.sock.sendall(f'pmemsave 0x{VRAM:x} {VRAM_BYTES} "{self.path}"\n'.encode())
        self.prompt()
        data = self.path.read_bytes()
        if len(data) != VRAM_BYTES:
            raise Stall("short read of the panel memory")
        return data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cart", type=Path, default=HERE / "dist/skipass-madness-qemu.prg32")
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--warmup", type=float, default=8.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--screenshot-at", type=float, default=20.0)
    ap.add_argument("--preview", type=Path, default=HERE / "assets/preview.mp4")
    ap.add_argument("--screenshot", type=Path, default=HERE / "assets/screenshot.png")
    ap.add_argument("--mp3", type=Path, default=HERE / "assets/preview.mp3")
    ap.add_argument("--icon", type=Path, default=HERE / "assets/icon.png")
    ap.add_argument("--keep", type=Path, help="keep raw video, audio and console log here")
    ap.add_argument("--attempts", type=int, default=4,
                    help="retry a run whose emulator stalls (QEMU firmware can freeze while its "
                         "multiplayer client reconnects to an unreachable room server)")
    ap.add_argument("--firmware-dir", type=Path, default=SDK / "build-qemu",
                    help="directory holding qemu_flash.bin, qemu_efuse.bin (and config/sdkconfig.h)")
    ap.add_argument("--mp-server", default="127.0.0.1:8081",
                    help="local PRG32 Multiplayer Server (host:port) that receives the firmware's compiled "
                         "server address; empty string to disable")
    ap.add_argument("--keys", help="override the tap script, e.g. '6:h,8:d'")
    args = ap.parse_args()
    if args.keys:
        SCRIPT[:] = sorted((float(t), k) for t, k in (item.split(":") for item in args.keys.split(",")))
    for attempt in range(1, args.attempts + 1):
        try:
            capture(args)
            return
        except Stall as exc:
            print(f"attempt {attempt}/{args.attempts}: {exc}", file=sys.stderr)
    raise SystemExit("capture failed: emulator stalled on every attempt")


def capture(args: argparse.Namespace) -> None:
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")

    with tempfile.TemporaryDirectory(prefix="skipass-capture-") as tmp_name:
        tmp = Path(args.keep) if args.keep else Path(tmp_name)
        tmp.mkdir(parents=True, exist_ok=True)
        flash, efuse = tmp / "flash.bin", tmp / "efuse.bin"
        shutil.copy2(args.firmware_dir / "qemu_flash.bin", flash)
        shutil.copy2(args.firmware_dir / "qemu_efuse.bin", efuse)
        subprocess.run([sys.executable, "-m", "prg32", "qemu", "upload", str(args.cart.resolve()),
                        "--flash", str(flash)], cwd=SDK, check=True)
        cmd = ["qemu-system-riscv32", "-M", "esp32c3", "-m", "4M",
               "-drive", f"file={flash},if=mtd,format=raw",
               "-drive", f"file={efuse},if=none,format=raw,id=efuse",
               "-global", "driver=nvram.esp32c3.efuse,property=drive,value=efuse",
               "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=true",
               "-nic", nic_option(args),          # required: the firmware aborts without its NIC
               "-display", "sdl,show-cursor=off",
               "-monitor", f"tcp:127.0.0.1:{MONITOR_PORT},server=on,wait=off",
               "-serial", f"tcp::{CONSOLE_PORT},server=on,wait=off,nodelay=on",
               "-serial", f"tcp::{AUDIO_PORT},server=on,wait=on,nodelay=on"]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=(tmp / "qemu.log").open("wb"))
        pcm = bytearray()
        total = round(args.duration * RATE) * 2
        recording, done = threading.Event(), threading.Event()

        def audio() -> None:
            s = connect(AUDIO_PORT, proc)
            s.sendall(b"K")
            nxt = time.monotonic() + 0.02
            while proc.poll() is None and len(pcm) < total:
                chunk = bytearray()
                while len(chunk) < 882:
                    part = s.recv(882 - len(chunk))
                    if not part:
                        done.set()
                        return
                    chunk.extend(part)
                if recording.is_set():
                    pcm.extend(chunk[:total - len(pcm)])
                delay = nxt - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                nxt += 0.02
                s.sendall(b"K")
            done.set()

        th = threading.Thread(target=audio, daemon=True)
        th.start()
        console = connect(CONSOLE_PORT, proc)
        log = bytearray()

        def reader() -> None:
            console.settimeout(0.2)
            while proc.poll() is None:
                try:
                    data = console.recv(4096)
                except (TimeoutError, OSError):
                    continue
                if not data:
                    return
                log.extend(data)

        threading.Thread(target=reader, daemon=True).start()
        video = None
        lossless = tmp / "panel.mkv"
        try:
            # Firmware boots to PRG32 SETUP: RUN CARTRIDGE -> cart0.
            # Wait for the PRG32 SETUP menu (boot time varies with host load),
            # then RUN CARTRIDGE -> cart0 until the cartridge reports loading.
            end = time.monotonic() + 60
            while b"QEMU keyboard input enabled" not in log:
                if time.monotonic() > end:
                    raise Stall("firmware did not reach the setup menu")
                time.sleep(0.1)
            time.sleep(args.warmup / 2)
            for _ in range(4):
                for key in "hh":   # menu waits for release between presses
                    for _ in range(3):
                        console.sendall(key.encode())
                        time.sleep(0.03)
                    time.sleep(2.0)
                if b"loaded cartridge" in log:
                    break
            else:
                raise Stall("cartridge did not start")
            time.sleep(args.warmup / 2)
            panel = Panel(proc, tmp / "panel.rgb565")
            video = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb565le",
                                      "-s", "320x240", "-r", str(args.fps), "-i", "-", "-vf", "crop=320:200:0:20",
                                      "-c:v", "ffv1", str(lossless)], stdin=subprocess.PIPE)
            recording.set()
            # Frames and keys both follow the emulator's audio clock, so sound,
            # picture and input stay together however fast QEMU runs.
            event, next_hold, frames, late = 0, 0.0, 0, 0
            want = round(args.duration * args.fps)
            started = time.monotonic()
            while frames < want:
                if proc.poll() is not None or time.monotonic() - started > args.duration * 2 + 30:
                    raise Stall("emulator stopped producing audio")
                t = len(pcm) / 2 / RATE
                while event < len(SCRIPT) and SCRIPT[event][0] <= t:
                    console.sendall(SCRIPT[event][1].encode())
                    event += 1
                if t >= next_hold:
                    held = "".join(k for a, b, k in HOLDS if a <= t < b)
                    if held:
                        console.sendall(held.encode())
                    next_hold = t + 0.1
                due = want if done.is_set() else int(t * args.fps)
                if frames < due:
                    data = panel.frame()
                    late += due - frames - 1
                    while frames < due:      # a missed instant repeats the picture
                        video.stdin.write(data)
                        frames += 1
                time.sleep(0.002)
            video.stdin.close()
            if video.wait(timeout=60) != 0:
                raise SystemExit("ffmpeg could not store the frames")
            print(f"{frames} frames, {late} repeated; {time.monotonic() - started:.1f} s of wall time")
        finally:
            if video and video.poll() is None:
                video.kill()
            console.close()
            proc.terminate()
            proc.wait(timeout=10)
            (tmp / "console.log").write_bytes(bytes(log))
        if len(pcm) < total * 0.98:
            raise Stall(f"PCM capture short: {len(pcm) / 2 / RATE:.2f}s (emulator stalled)")
        wav = tmp / "audio.wav"
        with wave.open(str(wav), "wb") as w:
            w.setparams((1, 2, RATE, len(pcm) // 2, "NONE", "not compressed"))
            w.writeframes(bytes(pcm))
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(lossless), "-i", str(wav),
                        "-t", str(args.duration), "-r", str(args.fps), "-af", "apad",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(args.preview)],
                       check=True)
        # Indexed PNG: the packaged cartridge must fit a 128 KiB console slot.
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{args.screenshot_at:.3f}", "-i", str(lossless),
                        "-frames:v", "1", "-vf", "split[a][b];[a]palettegen=max_colors=256:reserve_transparent=0[p];"
                        "[b][p]paletteuse=dither=none", str(args.screenshot)], check=True)
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-t", str(args.duration),
                        "-c:a", "libmp3lame", "-b:a", "160k", str(args.mp3)], check=True)
        # Icon: a 100x100 square of the same screenshot around the skier, 128x128.
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(args.screenshot), "-vf",
                        "crop=100:100:110:70,scale=128:128:flags=neighbor", str(args.icon)], check=True)
        print(f"preview {args.preview} ({len(pcm) / 2 / RATE:.2f}s PCM), screenshot {args.screenshot}")


if __name__ == "__main__":
    main()
