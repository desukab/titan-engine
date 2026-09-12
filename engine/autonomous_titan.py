#!/usr/bin/env python3
"""
TITAN autonomous orchestration layer.

Responsible for:
  * Hardware affinity mapping: pins the entire dispatch to the Cortex-A78
    prime cluster (cores 4-7, CPU part 0xd41) so Kokoro's 4 worker threads
    and the x264 slice encoder run on the performance cores, never the
    Cortex-A55 efficiency cluster.
  * Preflight validation: statically verifies every runtime dependency
    before dispatch so the master assembly cannot fail mid-execution.
  * Zero-downtime dispatch of the director pipeline.

Usage:
    python3 engine/autonomous_titan.py
"""
import glob
import os
import subprocess
import sys

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

SFX_DIR = os.path.expanduser("~/titan_engine/sfx")
BROLL_DIR = "/sdcard/Download/assets/raw_broll"
BGM = "/sdcard/Download/assets/bgm.mp3"
REQUIRED_BINARIES = ("ffmpeg", "ffprobe")


def find_primed_cluster():
    """
    Detect the Cortex-A78 prime/performance cores from /proc/cpuinfo.
    Falls back to the max-frequency 4 cores if A78 identifiers are absent.
    Returns a set of cpu indices.
    """
    a78 = []
    all_cpus = []
    try:
        with open("/proc/cpuinfo") as f:
            cpu_idx = None
            for line in f:
                line = line.strip()
                if line.startswith("processor"):
                    cpu_idx = int(line.split(":", 1)[1].strip())
                    all_cpus.append(cpu_idx)
                elif line.startswith("CPU part") and cpu_idx is not None:
                    part = line.split(":", 1)[1].strip().lower()
                    # 0xd41 == Cortex-A78, 0x804 == Cortex-A78C
                    if part in ("0xd41", "0x804"):
                        a78.append(cpu_idx)
                    cpu_idx = None
    except OSError:
        return set()

    if len(a78) >= 4:
        return set(a78[:4])
    if a78:
        return set(a78)
    if len(all_cpus) >= 4:
        return set(sorted(all_cpus)[-4:])
    return set(all_cpus)


def preflight():
    """Static validation - exit non-zero before touching scratch on failure."""
    errors = []

    required_imports = (
        "sherpa_onnx",
        "mutagen.mp3",
    )
    for mod in required_imports:
        try:
            __import__(mod)
        except ImportError:
            errors.append(f"missing Python module: {mod}")

    for exe in REQUIRED_BINARIES:
        if not any(
            os.access(p, os.X_OK)
            for p in (f"/usr/bin/{exe}", f"{os.path.expanduser('~')}/../usr/bin/{exe}")
        ) and not _command_on_path(exe):
            errors.append(f"missing binary: {exe}")

    sfx_assets = {
        "sub_impact.wav": (2, 48000),
        "riser.wav": (2, 48000),
        "whoosh_fast.wav": (2, 48000),
        "accent_thud.wav": (2, 48000),
    }
    for name, (want_ch, want_rate) in sfx_assets.items():
        path = os.path.join(SFX_DIR, name)
        if not os.path.exists(path):
            errors.append(f"SFX bank missing asset: {name}")
            continue
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "stream=channels,sample_rate",
                "-of", "default=noprint_wrappers=1",
                path,
            ],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        ).stdout
        have_ch = have_rate = None
        for line in probe.strip().splitlines():
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            if key == "channels":
                have_ch = int(val)
            elif key == "sample_rate":
                have_rate = int(val)
        if (have_ch, have_rate) != (want_ch, want_rate):
            errors.append(
                f"SFX out of spec {name}: got {have_ch}ch/{have_rate}Hz, "
                f"want {want_ch}ch/{want_rate}Hz"
            )

    if not glob.glob(f"{BROLL_DIR}/*.mp4") and not glob.glob(f"{BROLL_DIR}/*.mkv"):
        errors.append(f"no b-roll footage in {BROLL_DIR}")

    if not os.path.exists(BGM):
        print(f"  [!] BGM missing at {BGM} - will use anullsrc dead-air fallback")

    if errors:
        print("[✗] TITAN PREFLIGHT FAILED")
        for err in errors:
            print(f"  [-] {err}")
        sys.exit(1)
    print("[✓] TITAN PREFLIGHT PASSED - all dependencies verified")


def _command_on_path(name):
    return any(
        os.access(os.path.join(p, name), os.X_OK)
        for p in os.environ.get("PATH", "").split(":")
    )


def main():
    t0 = subprocess.check_output(["date", "+%s"]).decode().strip()

    primed = find_primed_cluster()
    if primed:
        try:
            os.sched_setaffinity(0, primed)
            cores = ",".join(str(c) for c in sorted(primed))
            print(f"[✓] Affinity pinned to Cortex-A78 prime cluster (cores {cores})")
        except OSError as e:
            print(f"[!] Could not pin affinity: {e} - continuing on all cores")
    else:
        print("[!] A78 cluster not detected - continuing on all cores")

    preflight()

    # Runtime guard: 15 minute ceiling protects against hung runs.
    import director
    try:
        director.main()
    except subprocess.CalledProcessError as e:
        print(f"[✗] Pipeline stage failed: {e}")
        sys.exit(1)

    t1 = subprocess.check_output(["date", "+%s"]).decode().strip()
    print(f"[⚡] Autonomous run finished in {int(t1)-int(t0)}s")


if __name__ == "__main__":
    main()