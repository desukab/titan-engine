#!/usr/bin/env python3
import time
import os
import sys
import glob
import math
import random
import re
import subprocess
import sherpa_onnx
from mutagen.mp3 import MP3

BASE_DIR = os.path.expanduser("~/titan_engine")
SCRATCH = os.path.expanduser("~/.scratch/telugu")
SFX_DIR = f"{BASE_DIR}/sfx"
BROLL_DIR = "/sdcard/Download/assets/raw_broll"
EXPORT_DIR = "/sdcard/Download/titan_exports"
TELUGU_MODEL_DIR = os.path.expanduser("~/tts_models/vits-telugu")
KOKORO_MODEL_DIR = os.path.expanduser("~/tts_models/kokoro-en-v0_19")

WIDTH, HEIGHT, FPS = 1080, 1920, 30

TELUGU_SCRIPT = (
    "ఈ రహస్యం వెనుక ఉన్న అసలు నిజం ఎవరికీ తెలియదు. "
    "ఒక్క రాత్రిలో మొత్తం సామ్రాజ్యం తలకిందులైపోయింది. "
    "అందరూ అనుకున్నది ఒకటి, కానీ అక్కడ జరిగింది ఇంకొకటి. "
    "చివరికి బయటపడ్డ ఆ ఒక్క సాక్ష్యం అందరినీ షాక్‌కి గురిచేసింది."
)

def init_workspace():
    os.makedirs(SCRATCH, exist_ok=True)
    os.makedirs(EXPORT_DIR, exist_ok=True)
    os.makedirs(BROLL_DIR, exist_ok=True)
    for f in os.listdir(SCRATCH):
        try: os.remove(os.path.join(SCRATCH, f))
        except: pass

def synthesize_telugu_voice(telugu_text):
    print("[3/6] Synthesizing Studio-Grade Telugu Female Voice (Shruti Neural)...")
    raw_mp3 = f"{SCRATCH}/raw_vo.mp3"
    vo_mp3 = f"{SCRATCH}/vo.mp3"

    # edge-tts: +10% rate for high-retention recap cadence
    cmd = [
        "edge-tts",
        "--voice", "te-IN-ShrutiNeural",
        "--rate=+10%",
        "--text", telugu_text,
        "--write-media", raw_mp3
    ]
    subprocess.run(cmd, check=True)

    # Conformance to EBU R128 (-14 LUFS) with vocal clarity boost
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_mp3,
        "-af", "highpass=f=75,treble=g=2:f=5500,loudnorm=I=-14:TP=-1.0:LRA=7",
        "-c:a", "libmp3lame", "-b:a", "256k",
        vo_mp3
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    dur = float(MP3(vo_mp3).info.length)
    print(f"  [✓] Shruti Neural narration mastered: {dur:.2f}s")
    return vo_mp3, dur



def compile_telugu_typography(total_dur):
    print("[2/5] Formatting Akaya Telivigala Typography (.ASS)...")
    ass_path = f"{SCRATCH}/telugu_subtitles.ass"
    
    # Using Akaya Telivigala at 82pt for high-impact readability
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TeluguZen,Akaya Telivigala,82,&H00FFFFFF,&H002FE6FF,&H00000000,&HA0000000,-1,0,0,0,100,100,1,0,1,5,3,2,60,60,430,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    words = TELUGU_SCRIPT.replace('.', '').replace(',', '').split()
    chunks = [" ".join(words[i:i+2]) for i in range(0, len(words), 2)]
    dur_chunk = total_dur / len(chunks)
    events = []

    for i, chunk in enumerate(chunks):
        st = i * dur_chunk
        et = (i + 1) * dur_chunk
        c_words = chunk.split()
        weights = [max(1, len(w)) for w in c_words]
        total_w = sum(weights)

        k_line = ""
        for w, weight in zip(c_words, weights):
            w_time = (et - st) * (weight / total_w)
            cs = int(w_time * 100)
            k_line += f"{{\\k{cs}}}{w} "

        s_str = f"0:{int(st//60):02d}:{st%60:05.2f}".replace('.', ',')[:10]
        e_str = f"0:{int(et//60):02d}:{et%60:05.2f}".replace('.', ',')[:10]
        pop = "{\\t(0,40,\\fscx105\\fscy105)\\t(40,80,\\fscx100\\fscy100)}"
        events.append(f"Dialogue: 0,{s_str},{e_str},TeluguZen,,0,0,0,,{pop}{k_line.strip()}")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))
    return ass_path

def decouple_and_harvest_recap_cuts(total_dur):
    print("[3/5] Decoupling Source Video & Slicing Dynamic Cuts...")
    sources = glob.glob(f"{BROLL_DIR}/*.mp4") + glob.glob(f"{BROLL_DIR}/*.mkv")
    if not sources:
        print(f"[-] No source video found in {BROLL_DIR}")
        print("[!] Drop at least 1 video into /sdcard/Download/assets/raw_broll/")
        sys.exit(1)

    cadence = 2.0
    count = math.ceil(total_dur / cadence)
    clip_dur = total_dur / count
    slices = []

    for i in range(count):
        src = random.choice(sources)
        out_slice = f"{SCRATCH}/telugu_cut_{i:02d}.mp4"

        probe = subprocess.run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", src
        ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try: vid_dur = float(probe.stdout.strip())
        except: vid_dur = 30.0

        max_seek = max(2.0, vid_dur - clip_dur - 4.0)
        seek_pt = random.uniform(2.0, max_seek) if max_seek > 2.0 else 0.0

        hflip = ",hflip" if (i % 2 == 1) else ""
        vf = (
            f"scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920{hflip},"
            f"eq=contrast=1.12:saturation=1.18:brightness=-0.01,"
            f"unsharp=3:3:0.6:3:3:0.0,"
            f"format=yuv420p"
        )

        cmd = [
            "ffmpeg", "-y", "-ss", f"{seek_pt:.2f}", "-i", src,
            "-t", f"{clip_dur:.2f}", "-vf", vf,
            "-an",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "4", "-crf", "20",
            out_slice
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        slices.append(out_slice)

    manifest = f"{SCRATCH}/cuts_manifest.txt"
    with open(manifest, "w") as f:
        for s in slices:
            f.write(f"file '{s}'\n")
    return manifest

def assemble_telugu_master(manifest, vo_mp3, ass_path, total_dur):
    print("[4/5] Running FFmpeg Master Conformance Matrix...")
    export_file = f"{EXPORT_DIR}/telugu_recap_master_{int(time.time())}.mp4"

    sub_drop = f"{SFX_DIR}/sub_impact.wav"
    whoosh = f"{SFX_DIR}/whoosh_fast.wav"
    riser = f"{SFX_DIR}/riser.wav"

    bgm_local = "/sdcard/Download/assets/bgm/bgm.mp3"
    bgm_args = ["-stream_loop", "-1", "-i", bgm_local] if os.path.exists(bgm_local) else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"
    ]

    mid_point = int((total_dur / 2.0) * 1000)
    riser_point = int(max(0.5, total_dur - 2.8) * 1000)

    filter_matrix = (
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vo_mix][vo_sc];"
        f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.14,atrim=0:{total_dur},afade=t=out:st={total_dur-1.0}:d=1.0[bgm_bed];"
        f"[bgm_bed][vo_sc]sidechaincompress=threshold=0.025:ratio=8:attack=8:release=190[ducked_bgm];"
        f"[3:a]aformat=sample_rates=48000:channel_layouts=stereo[sub_in];"
        f"[4:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={mid_point}|{mid_point},volume=0.85[timed_whoosh];"
        f"[5:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={riser_point}|{riser_point},volume=0.75[timed_riser];"
        f"[vo_mix][ducked_bgm][sub_in][timed_whoosh][timed_riser]amix=inputs=5:duration=first:dropout_transition=0:normalize=0[a_master];"
        f"[0:v]subtitles={ass_path}:fontsdir={os.path.expanduser('~/.fonts')},"
        f"noise=alls=6:allf=t,"
        f"vignette=PI/4.6[v_master]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", manifest,
        "-i", vo_mp3,
        *bgm_args,
        "-i", sub_drop,
        "-i", whoosh,
        "-i", riser,
        "-filter_complex", filter_matrix,
        "-map", "[v_master]",
        "-map", "[a_master]",
        "-t", str(total_dur),
        "-shortest",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "fastdecode",
        "-crf", "18",
        "-c:a", "aac",
        "-b:a", "256k",
        "-threads", "8",
        export_file
    ]
    subprocess.run(cmd, check=True)
    print(f"\n[💎] TELUGU RECAP MASTER GENERATED: {export_file}")

def main():
    t0 = subprocess.check_output(["date", "+%s"]).decode().strip()
    init_workspace()
    vo_mp3, dur = synthesize_telugu_voice(TELUGU_SCRIPT)
    ass_path = compile_telugu_typography(dur)
    cuts_manifest = decouple_and_harvest_recap_cuts(dur)
    assemble_telugu_master(cuts_manifest, vo_mp3, ass_path, dur)
    init_workspace()
    t1 = subprocess.check_output(["date", "+%s"]).decode().strip()
    print(f"[⚡] Telugu Pipeline Finished in {int(t1)-int(t0)}s")

if __name__ == "__main__":
    main()
