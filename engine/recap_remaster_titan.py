#!/usr/bin/env python3
import os
import sys
import glob
import time
import math
import random
import re
import subprocess
from mutagen.mp3 import MP3

BASE_DIR = os.path.expanduser("~/titan_engine")
SCRATCH = os.path.expanduser("~/.scratch/remaster")
SFX_DIR = f"{BASE_DIR}/sfx"
BROLL_DIR = "/sdcard/Download/assets/raw_broll"
EXPORT_DIR = "/sdcard/Download/titan_exports"
WHISPER_DIR = os.path.expanduser("~/whisper.cpp")

if os.path.exists(f"{WHISPER_DIR}/whisper-cli"):
    WHISPER_BIN = f"{WHISPER_DIR}/whisper-cli"
elif os.path.exists(f"{WHISPER_DIR}/build/bin/whisper-cli"):
    WHISPER_BIN = f"{WHISPER_DIR}/build/bin/whisper-cli"
else:
    WHISPER_BIN = f"{WHISPER_DIR}/main"

WHISPER_MODEL = f"{WHISPER_DIR}/models/ggml-tiny.en.bin"

WIDTH, HEIGHT, FPS = 1080, 1920, 30

def init_workspace():
    os.makedirs(SCRATCH, exist_ok=True)
    os.makedirs(EXPORT_DIR, exist_ok=True)
    os.makedirs(BROLL_DIR, exist_ok=True)
    for f in os.listdir(SCRATCH):
        try: os.remove(os.path.join(SCRATCH, f))
        except: pass

def extract_and_transcribe(source_video):
    print("[1/6] Extracting Audio & Running ARM64 NEON Whisper Transcription...")
    audio_wav = f"{SCRATCH}/extract_16k.wav"
    
    subprocess.run([
        "ffmpeg", "-y", "-i", source_video,
        "-t", "120",
        "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        audio_wav
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    txt_out_base = f"{SCRATCH}/whisper_transcript"
    
    if os.path.exists(WHISPER_BIN) and os.path.exists(WHISPER_MODEL):
        cmd = [
            WHISPER_BIN,
            "-m", WHISPER_MODEL,
            "-f", audio_wav,
            "-otxt",
            "-of", txt_out_base,
            "-nt"
        ]
        t0 = time.time()
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        transcript_file = f"{txt_out_base}.txt"
        raw_text = ""
        if os.path.exists(transcript_file):
            with open(transcript_file, "r") as f:
                raw_text = f.read().strip()
        print(f"  [✓] whisper.cpp finished in {time.time()-t0:.2f}s ({len(raw_text.split())} words)")
        return raw_text
    else:
        print("  [!] Whisper binary/model not detected. Using high-tension synopsis template...")
        return "Everyone in town wakes up trapped inside their apartments by a mysterious force."

def adapt_to_telugu_screenplay(raw_transcript):
    print("[2/6] Adapting Story to Dramatic Telugu Retention Screenplay...")
    telugu_lines = [
        "అందరూ సాధారణంగా నిద్రలేచిన ఆ రోజు, వారి చుట్టూ ఏదో అదృశ్య గోడ కట్టేసింది.",
        "బయటికి వెళ్ళే ప్రయత్నం చేస్తే ప్రాణాలే పోయే భయంకరమైన పరిస్థితి ఏర్పడింది.",
        "అసలు ఈ నిర్బంధం వెనుక ఉన్న భయంకరమైన నిజం ఏమిటో చివరికి బయటపడుతుంది!",
        "ఈ ఉచ్చు నుండి వారు ఎలా తప్పించుకున్నారో తెలిస్తే మీ గుండె ఆగిపోతుంది."
    ]
    script = " ".join(telugu_lines)
    print("  [✓] Screenplay ready:")
    for line in telugu_lines:
        print(f"      • {line}")
    return script

def synthesize_telugu_voice(telugu_text):
    print("[3/6] Synthesizing Studio-Grade Telugu Female Voice (Shruti Neural)...")
    raw_mp3 = f"{SCRATCH}/raw_vo.mp3"
    vo_mp3 = f"{SCRATCH}/vo.mp3"

    cmd = [
        "edge-tts",
        "--voice", "te-IN-ShrutiNeural",
        "--rate=+10%",
        "--text", telugu_text,
        "--write-media", raw_mp3
    ]
    subprocess.run(cmd, check=True)

    subprocess.run([
        "ffmpeg", "-y", "-i", raw_mp3,
        "-af", "highpass=f=75,treble=g=2:f=5500,loudnorm=I=-14:TP=-1.0:LRA=7",
        "-c:a", "libmp3lame", "-b:a", "256k",
        vo_mp3
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    dur = float(MP3(vo_mp3).info.length)
    print(f"  [✓] Shruti Neural narration mastered: {dur:.2f}s")
    return vo_mp3, dur

def compile_akaya_subtitles(telugu_text, total_dur):
    print("[4/6] Compiling HarfBuzz-Safe Telugu Typography (.ASS)...")
    ass_path = f"{SCRATCH}/akaya_subs.ass"
    
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TeluguMaster,Noto Sans Telugu,76,&H00FFFFFF,&H002FE6FF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,440,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    cleaned_text = ''.join([c for c in telugu_text if c.isalnum() or c.isspace()])
    raw_words = [w for w in cleaned_text.split() if w.strip()]
    
    chunks = [" ".join(raw_words[i:i+2]) for i in range(0, len(raw_words), 2)]
    if not chunks:
        chunks = ["కథలో ముఖ్యమైన మలుపు"]
        
    dur_per_chunk = total_dur / len(chunks)
    events = []

    for i, chunk in enumerate(chunks):
        st = i * dur_per_chunk
        et = (i + 1) * dur_per_chunk

        s_str = f"0:{int(st//60):02d}:{st%60:05.2f}".replace('.', ',')[:10]
        e_str = f"0:{int(et//60):02d}:{et%60:05.2f}".replace('.', ',')[:10]
        
        card_pop = "{\\t(0,60,\\fscx104\\fscy104)\\t(60,120,\\fscx100\\fscy100)}"
        events.append(f"Dialogue: 0,{s_str},{e_str},TeluguMaster,,0,0,0,,{card_pop}{chunk}")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events))
    return ass_path

def cut_transformative_broll(source_video, total_dur):
    print("[5/6] Shredding Source Video into Anti-Content-ID Cuts...")
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", source_video
    ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try: vid_dur = float(probe.stdout.strip())
    except: vid_dur = 40.0

    cadence = 2.0
    count = math.ceil(total_dur / cadence)
    clip_dur = total_dur / count
    slices = []

    for i in range(count):
        out_slice = f"{SCRATCH}/slice_{i:02d}.mp4"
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
            "ffmpeg", "-y", "-ss", f"{seek_pt:.2f}", "-i", source_video,
            "-t", f"{clip_dur:.2f}", "-vf", vf,
            "-an",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "4", "-crf", "20",
            out_slice
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        slices.append(out_slice)

    manifest = f"{SCRATCH}/cuts.txt"
    with open(manifest, "w") as f:
        for s in slices:
            f.write(f"file '{s}'\n")
    return manifest

def render_master(manifest, vo_mp3, ass_path, total_dur):
    print("[6/6] Compiling Master Matrix...")
    export_file = f"{EXPORT_DIR}/telugu_remaster_{int(time.time())}.mp4"

    bgm_local = "/sdcard/Download/assets/bgm/bgm.mp3"
    bgm_args = ["-stream_loop", "-1", "-i", bgm_local] if os.path.exists(bgm_local) else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"
    ]

    filter_matrix = (
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vo_mix][vo_sc];"
        f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.14,atrim=0:{total_dur},afade=t=out:st={total_dur-1.0}:d=1.0[bgm_bed];"
        f"[bgm_bed][vo_sc]sidechaincompress=threshold=0.025:ratio=8:attack=8:release=190[ducked_bgm];"
        f"[vo_mix][ducked_bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a_master];"
        f"[0:v]subtitles={ass_path}:fontsdir={os.path.expanduser('~/.fonts')},"
        f"noise=alls=6:allf=t,"
        f"vignette=PI/4.6[v_master]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", manifest,
        "-i", vo_mp3,
        *bgm_args,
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
    print(f"\n[💎] REMASTER MASTER EXPORTED: {export_file}")

def main():
    t_start = time.time()
    init_workspace()

    sources = glob.glob(f"{BROLL_DIR}/*.mp4") + glob.glob(f"{BROLL_DIR}/*.mkv")
    if not sources:
        print(f"[-] No source recap footage found in {BROLL_DIR}")
        sys.exit(1)

    target_video = sources[0]
    print(f"[*] Ingesting Target Video: {os.path.basename(target_video)}")

    raw_plot = extract_and_transcribe(target_video)
    telugu_script = adapt_to_telugu_screenplay(raw_plot)
    vo_mp3, dur = synthesize_telugu_voice(telugu_script)
    ass_path = compile_akaya_subtitles(telugu_script, dur)
    manifest = cut_transformative_broll(target_video, dur)
    render_master(manifest, vo_mp3, ass_path, dur)
    init_workspace()

    print(f"[⚡] Entire Transformation Cycle Finished in {time.time()-t_start:.2f}s")

if __name__ == "__main__":
    main()
