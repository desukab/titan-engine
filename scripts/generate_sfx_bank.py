#!/usr/bin/env python3
import os
import subprocess

SFX_DIR = os.path.expanduser("~/titan_engine/sfx")
os.makedirs(SFX_DIR, exist_ok=True)

print("[*] Generating Master Cinematic SFX Bank...")

# 1. Sub Bass Impact (45Hz deep cinematic drop, stereo 48k broadcast master)
subprocess.run([
    "ffmpeg", "-y", "-f", "lavfi",
    "-i", "sine=frequency=45:duration=1.4",
    "-af", "aformat=channel_layouts=stereo:sample_rates=48000,"
           "afade=t=in:st=0:d=0.01,afade=t=out:st=0.08:d=1.3,volume=3.0",
    f"{SFX_DIR}/sub_impact.wav"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
print("  [✓] sub_impact.wav built.")

# 2. Cinematic Tension Riser (Logarithmic pitch sweep)
subprocess.run([
    "ffmpeg", "-y", "-f", "lavfi",
    "-i", "aevalsrc=sin(2*PI*(150+1250*t*t)*t):d=1.2:s=48000",
    "-af", "aformat=channel_layouts=stereo,afade=t=in:st=0:d=0.3,afade=t=out:st=0.9:d=0.3,volume=0.85",
    f"{SFX_DIR}/riser.wav"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
print("  [✓] riser.wav built.")

# 3. High-Velocity Stereo Transition Whoosh (Explicit stereo conversion)
subprocess.run([
    "ffmpeg", "-y", "-f", "lavfi",
    "-i", "anoisesrc=d=0.4:c=pink:r=48000:a=0.8",
    "-af", "aformat=channel_layouts=stereo,highpass=f=350,lowpass=f=2800,afade=t=in:st=0:d=0.08,afade=t=out:st=0.15:d=0.25,volume=1.4",
    f"{SFX_DIR}/whoosh_fast.wav"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
print("  [✓] whoosh_fast.wav built.")

# 4. Mechanical Accent Thud (stereo 48k broadcast master)
subprocess.run([
    "ffmpeg", "-y", "-f", "lavfi",
    "-i", "sine=frequency=110:duration=0.15",
    "-af", "aformat=channel_layouts=stereo:sample_rates=48000,"
           "afade=t=in:st=0:d=0.005,afade=t=out:st=0.02:d=0.13,volume=2.2",
    f"{SFX_DIR}/accent_thud.wav"
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
print("  [✓] accent_thud.wav built.")

print("[💎] All SFX compiled cleanly into ~/titan_engine/sfx/")
