#!/usr/bin/env python3
import os
import sys
import subprocess
import numpy as np
from sarvam_subs import extract_audio, get_tinglish_transcript, generate_srt
from auto_director import detect_regions_of_interest, build_edit_decision_list, generate_ffmpeg_filter

def download_youtube(url, quality_choice):
    print(f"🚀 Downloading video stream (Quality Profile: {quality_choice})...")
    os.makedirs(os.path.expanduser("~/titan_engine/downloads"), exist_ok=True)
    output_template = os.path.expanduser("~/titan_engine/downloads/source_video.mp4")
    
    if quality_choice == "1":
        fmt = "best[height<=720]/bestvideo[height<=720]+bestaudio/best[height<=720]"
    elif quality_choice == "2":
        fmt = "best[height<=1080]/bestvideo[height<=1080]+bestaudio/best[height<=1080]"
    else:
        fmt = "bestvideo[height<=2160]+bestaudio/best[height<=2160]/best"

    cmd = ["yt-dlp", "-f", fmt, "--merge-output-format", "mp4", "-o", output_template, url]
    res = subprocess.run(cmd)
    if res.returncode != 0:
        subprocess.run(["yt-dlp", "-o", output_template, url], check=True)
    return output_template

def get_video_duration(video_path):
    cmd = ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    try: return float(res.stdout.strip())
    except: return 60.0

def score_scenes(video_path):
    print("🧠 Scanning video for high-tension viral moments...")
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vn", "-af", "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
        "-f", "null", "-"
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    rms_vals = []
    for line in res.stdout.split("\n"):
        if "RMS_level" in line:
            try: rms_vals.append(max(float(line.split("=")[-1]), -60.0))
            except ValueError: pass

    dur = get_video_duration(video_path)
    step = 30.0
    clips = []
    for start in np.arange(0.0, max(0.0, dur - step), step):
        end = start + step
        idx_s, idx_e = int(start * 25), int(end * 25)
        energy = float(np.mean(rms_vals[idx_s:idx_e])) if idx_s < len(rms_vals) else -60.0
        clips.append((energy, start, end))

    clips.sort(key=lambda x: x[0], reverse=True)
    return clips

def main():
    if len(sys.argv) < 2:
        print("Usage: titan \"<YOUTUBE_URL>\"")
        sys.exit(1)

    url = sys.argv[1]
    quality = input("Select Quality [1: 720p, 2: 1080p, 3: 4K] (Default 2): ").strip() or "2"
    try: num_clips = int(input("🔥 How many clips? [Default: 3]: ").strip() or 3)
    except: num_clips = 3

    src_video = download_youtube(url, quality)
    os.makedirs("/sdcard/Download/telugify_clips", exist_ok=True)

    # 1. Discover visual topology (Speakers + Screens)
    print("🔍 AutoDirector: Mapping visual topology (Speakers & Reaction Screens)...")
    rois = detect_regions_of_interest(src_video)
    print(f"✓ Detected {len(rois)} distinct visual regions (Faces & Content Screens).")

    # 2. Select top viral hooks
    viral_hooks = score_scenes(src_video)[:num_clips]

    # 3. Process each clip autonomously
    for idx, (score, start_s, end_s) in enumerate(viral_hooks):
        print(f"\n🎬 Processing Clip #{idx+1} ({start_s:.1f}s - {end_s:.1f}s)...")
        raw_clip = f"/sdcard/Download/telugify_clips/raw_cut_{idx+1}.mp4"
        final_clip = f"/sdcard/Download/telugify_clips/titan_viral_{idx+1}.mp4"

        # Slice highlight segment
        subprocess.run([
            "ffmpeg", "-y", "-ss", str(start_s), "-to", str(end_s),
            "-i", src_video, "-c", "copy", raw_clip
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Diarize audio with Sarvam
        audio_clip = extract_audio(raw_clip)
        sarvam_data = get_tinglish_transcript(audio_clip)
        segments = sarvam_data.get('segments', []) if sarvam_data else []

        # Build dynamic camera edits
        edl = build_edit_decision_list(rois, segments, end_s - start_s)
        filter_str = generate_ffmpeg_filter(edl)

        # Render AI Director layout
        directed_path = f"/sdcard/Download/telugify_clips/directed_{idx+1}.mp4"
        render_cmd = [
            "ffmpeg", "-y", "-i", raw_clip,
            "-filter_complex", filter_str,
            "-map", "[outv]", "-map", "0:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            directed_path
        ]
        subprocess.run(render_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Burn subtitles if transcript exists
        if segments:
            srt_path = raw_clip.replace(".mp4", ".srt")
            generate_srt(sarvam_data, srt_path)
            burn_cmd = [
                "ffmpeg", "-y", "-i", directed_path,
                "-vf", f"subtitles={srt_path}:force_style='FontName=Arial,FontSize=22,PrimaryColour=&H00FFFF,BorderStyle=1,Outline=2,Alignment=2,MarginV=25'",
                "-c:a", "copy", final_clip
            ]
            subprocess.run(burn_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(srt_path): os.remove(srt_path)
        else:
            os.rename(directed_path, final_clip)

        # Cleanup temp assets
        for f in [raw_clip, audio_clip, directed_path]:
            if os.path.exists(f): os.remove(f)

    if os.path.exists(src_video):
        os.remove(src_video)

    print(f"\n🎉 Done! All dynamic multi-speaker clips saved to /sdcard/Download/telugify_clips/")

if __name__ == "__main__":
    main()
