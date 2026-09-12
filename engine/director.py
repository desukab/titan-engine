#!/usr/bin/env python3
import glob
import os
import sys
import json
import math
import random
import re
import subprocess
import sherpa_onnx
from mutagen.mp3 import MP3

SCRATCH = os.path.expanduser("~/.scratch/titan")
BASE_DIR = os.path.expanduser("~/titan_engine")
SFX_DIR = f"{BASE_DIR}/sfx"
BROLL_DIR = "/sdcard/Download/assets/raw_broll"
EXPORT_PATH = "/sdcard/Download/titan_exports/titan_master.mp4"
MODEL_DIR = os.path.expanduser("~/tts_models/kokoro-en-v0_19")

WIDTH, HEIGHT, FPS = 1080, 1920, 30

SCRIPT = (
    "A massive corporate conspiracy was just blown wide open. "
    "Classified audio recordings leaked directly from the server vault. "
    "Trillion dollar defense contracts were traded under an anonymous shell company. "
    "And the names on that registry are about to trigger a global investigation."
)

def init_workspace():
    os.makedirs(SCRATCH, exist_ok=True)
    os.makedirs(os.path.dirname(EXPORT_PATH), exist_ok=True)
    for f in os.listdir(SCRATCH):
        try: os.remove(os.path.join(SCRATCH, f))
        except: pass

def synthesize_audio():
    print("[1/5] Neural TTS Synthesis (Kokoro - 4x A78 Cores)...")
    vo_wav = f"{SCRATCH}/vo.wav"
    vo_mp3 = f"{SCRATCH}/vo.mp3"

    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                model=f"{MODEL_DIR}/model.onnx",
                voices=f"{MODEL_DIR}/voices.bin",
                tokens=f"{MODEL_DIR}/tokens.txt",
                data_dir=f"{MODEL_DIR}/espeak-ng-data",
            ),
            num_threads=4,
            debug=False,
            provider="cpu"
        )
    )
    tts = sherpa_onnx.OfflineTts(cfg)
    audio = tts.generate(text=SCRIPT, sid=6, speed=1.12)
    sherpa_onnx.write_wave(vo_wav, audio.samples, audio.sample_rate)

    subprocess.run([
        "ffmpeg", "-y", "-i", vo_wav,
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=7",
        "-c:a", "libmp3lame", "-b:a", "256k",
        vo_mp3
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    dur = float(MP3(vo_mp3).info.length)
    print(f"  [✓] Audio duration: {dur:.2f}s")
    return vo_mp3, dur

def compile_minimal_subtitles(total_dur):
    print("[2/5] Compiling 2-Word Minimalist Kinetic Subtitles...")
    ass_path = f"{SCRATCH}/subtitles.ass"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Minimal,sans-serif,68,&H00FFFFFF,&H00C5C5C5,&H00000000,&HA0000000,-1,0,0,0,100,100,1,0,1,4,2,2,70,70,420,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    words = SCRIPT.replace('.', '').replace(',', '').split()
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
            k_line += f"{{\\k{cs}}}{w.upper()} "

        s_str = f"0:{int(st//60):02d}:{st%60:05.2f}".replace('.', ',')[:10]
        e_str = f"0:{int(et//60):02d}:{et%60:05.2f}".replace('.', ',')[:10]
        micro_pop = "{\\t(0,40,\\fscx104\\fscy104)\\t(40,80,\\fscx100\\fscy100)}"
        events.append(f"Dialogue: 0,{s_str},{e_str},Minimal,,0,0,0,,{micro_pop}{k_line.strip()}")

    with open(ass_path, "w") as f:
        f.write(header + "\n".join(events))
    return ass_path

def get_scene_cut(video_path, clip_dur=2.0):
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", video_path
    ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try: total_dur = float(probe.stdout.strip())
    except: return 0.0

    if total_dur <= clip_dur + 4.0: return 0.0
    seek_window = min(40.0, total_dur - 10.0)
    start_pos = random.uniform(2.0, total_dur - seek_window - 2.0)

    cmd = [
        "ffmpeg", "-ss", str(start_pos), "-t", str(seek_window),
        "-i", video_path,
        "-vf", "select='gt(scene,0.35)',metadata=print:file=-",
        "-f", "null", "-"
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    matches = re.findall(r"pts_time:([0-9.]+)", p.stdout)
    if matches:
        return min(start_pos + float(random.choice(matches)), total_dur - clip_dur - 1.0)
    return random.uniform(2.0, total_dur - clip_dur - 2.0)

def harvest_broll(total_dur):
    print("[3/5] Dynamic Saliency B-Roll Harvesting...")
    sources = glob.glob(f"{BROLL_DIR}/*.mp4") + glob.glob(f"{BROLL_DIR}/*.mkv")
    if not sources:
        print(f"[-] No footage found in {BROLL_DIR}")
        sys.exit(1)

    cadence = 2.0
    count = math.ceil(total_dur / cadence)
    clip_dur = total_dur / count
    slices = []

    for i in range(count):
        src = random.choice(sources)
        seek_pt = get_scene_cut(src, clip_dur=clip_dur)
        out = f"{SCRATCH}/slice_{i:02d}.mp4"
        hflip = ",hflip" if (i % 2 == 1) else ""

        vf = (
            f"scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920{hflip},"
            f"eq=contrast=1.08:saturation=1.14,"
            f"unsharp=3:3:0.6:3:3:0.0,"
            f"format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-ss", f"{seek_pt:.2f}", "-i", src,
            "-t", f"{clip_dur:.2f}", "-vf", vf, "-an",
            "-r", "30",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "8", "-crf", "20",
            out
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        slices.append(out)
        print(f"  [>] Cut {i+1}/{count} processed.")
    return slices

def build_sfx_director_graph(total_dur):
    """
    Deterministic SFX Layout:
    - 0.0s: Sub impact (hook accent)
    - Cut midpoint: High-velocity transition whoosh
    - Pre-drop (total_dur - 2.5s): Tension riser building into final resolution
    """
    print("[4/5] Constructing Precise Sound Design Timeline...")
    manifest = f"{SCRATCH}/cuts.txt"
    with open(manifest, "w") as f:
        for s in glob.glob(f"{SCRATCH}/slice_*.mp4"):
            f.write(f"file '{s}'\n")

    sub_drop = f"{SFX_DIR}/sub_impact.wav"
    whoosh = f"{SFX_DIR}/whoosh_fast.wav"
    riser = f"{SFX_DIR}/riser.wav"

    mid_point = int((total_dur / 2.0) * 1000)
    riser_point = int(max(0.5, total_dur - 2.8) * 1000)

    return sub_drop, whoosh, riser, mid_point, riser_point, manifest

def _build_audio_graph(total_dur, mid_point, riser_point, i_vo, i_bgm,
                       i_sub, i_whoosh, i_riser):
    """
    Stereo 48k sound-design graph. All branches are normalized to a uniform
    sample rate and channel layout BEFORE amix so the mixer can never reject
    a stream (VO arrives as 24k mono, BGM as 44.1k mono).
    """
    return (
        f"[{i_vo}:a]aformat=sample_rates=48000:channel_layouts=stereo"
        f",asplit=2[vo_mix][vo_sc];"
        f"[{i_bgm}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"volume=0.14,atrim=0:{total_dur},afade=t=out:st={total_dur-1.0}:d=1.0[bgm_bed];"
        f"[bgm_bed][vo_sc]sidechaincompress=threshold=0.025:ratio=8:attack=8:release=190[ducked_bgm];"
        f"[{i_sub}:a]aformat=sample_rates=48000:channel_layouts=stereo[sub_hit];"
        f"[{i_whoosh}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"adelay={mid_point}|{mid_point},volume=0.9[timed_whoosh];"
        f"[{i_riser}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"adelay={riser_point}|{riser_point},volume=0.75[timed_riser];"
        f"[vo_mix][ducked_bgm][sub_hit][timed_whoosh][timed_riser]"
        f"amix=inputs=5:duration=first:dropout_transition=0:normalize=0,"
        f"aresample=48000"
    )

def _measure_loudness(vo_mp3, bgm_in, sub_drop, whoosh, riser, audio_graph):
    """
    Pass 1: measure the pre-normalized mix with loudnorm so pass 2 can apply
    an exact linear gain to land at -14 LUFS (single-pass loudnorm is only
    approximate and measured -12.0 LUFS on the pinned target).
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", vo_mp3,
        *bgm_in,
        "-i", sub_drop,
        "-i", whoosh,
        "-i", riser,
        "-filter_complex", f"{audio_graph},loudnorm=print_format=json[mea]",
        "-map", "[mea]",
        "-f", "null", "-"
    ]
    p = subprocess.run(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        check=True
    )
    def grab(key):
        m = re.search(rf'"{key}"\s*:\s*"([-0-9.]+)"', p.stderr)
        return m.group(1) if m else "0.0"
    return {
        "keys": {
            "input_i": grab("input_i"),
            "input_tp": grab("input_tp"),
            "input_lra": grab("input_lra"),
            "input_thresh": grab("input_thresh"),
            "target_offset": grab("target_offset"),
        }
    }

def execute_master_assembly(vo_mp3, ass_path, total_dur, sfx_data):
    print("[5/5] Executing Titan Broadcast Matrix (2-pass loudnorm)...")
    sub_drop, whoosh, riser, mid_point, riser_point, manifest = sfx_data

    bgm_legacy = "/sdcard/Download/assets/bgm/bgm.mp3"
    bgm = "/sdcard/Download/assets/bgm.mp3"
    if not os.path.exists(bgm) and os.path.exists(bgm_legacy):
        bgm = bgm_legacy
    bgm_in = ["-stream_loop", "-1", "-i", bgm] if os.path.exists(bgm) else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"
    ]

    # Audio Signal Routing:
    # 1. Voice split (audible mix + sidechain duck trigger)
    # 2. BGM compressed by -18dB on vocal presence
    # 3. Sub at 0ms, Whoosh at mid-cut, Riser before the climax
    # 4. Every branch normalized to 48k stereo before amix
    # 5. Two-pass loudnorm: exact linear gain to -14 LUFS, true peak limited
    #    at -1.0 dBTP, final output resampled to 48 kHz
    # 6. Video conformed with minimal subtitles, 35mm grain, and subtle vignette

    meas = _measure_loudness(
        vo_mp3, bgm_in, sub_drop, whoosh, riser,
        _build_audio_graph(total_dur, mid_point, riser_point, 0, 1, 2, 3, 4)
    )
    k = meas["keys"]
    print(f"  [✓] Measured mix I={k['input_i']} LUFS, TP={k['input_tp']} dBTP")

    audio_graph = _build_audio_graph(
        total_dur, mid_point, riser_point, 1, 2, 3, 4, 5
    )
    a_master = (
        f"{audio_graph},"
        f"loudnorm=I=-14:TP=-1.0:LRA=7:linear=true"
        f":measured_I={k['input_i']}:measured_TP={k['input_tp']}"
        f":measured_LRA={k['input_lra']}:measured_thresh={k['input_thresh']}"
        f":offset={k['target_offset']},"
        f"alimiter=limit=0.891:level=false:attack=5:release=50,"
        f"aresample=48000[a_master]"
    )
    filter_matrix = (
        a_master + ";"
        f"[0:v]subtitles={ass_path},"
        f"noise=alls=6:allf=t,"
        f"vignette=PI/4.6[v_master]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", manifest,
        "-i", vo_mp3,
        *bgm_in,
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
        EXPORT_PATH
    ]
    subprocess.run(cmd, check=True)
    print(f"\n[🚀] TITAN PRO MASTER EXPORTED: {EXPORT_PATH}")

def main():
    t0 = subprocess.check_output(["date", "+%s"]).decode().strip()
    init_workspace()
    vo_mp3, dur = synthesize_audio()
    ass_path = compile_minimal_subtitles(dur)
    harvest_broll(dur)
    sfx_data = build_sfx_director_graph(dur)
    execute_master_assembly(vo_mp3, ass_path, dur, sfx_data)
    t1 = subprocess.check_output(["date", "+%s"]).decode().strip()
    print(f"[⚡] Execution finished in {int(t1)-int(t0)}s")

if __name__ == "__main__":
    main()
