#!/usr/bin/env python3
"""Automatic video metadata probe using ffprobe."""
import subprocess
import json
from . import config

def get_video_info(video_path):
    cmd = [
        config.FFPROBE, "-v", "quiet",
        "-print_format", "json",
        "-show_streams", video_path
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        data = json.loads(res.stdout)
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video":
                return {
                    "width": int(stream.get("width", 1920)),
                    "height": int(stream.get("height", 1080)),
                    "fps": eval(stream.get("r_frame_rate", "25/1"))
                }
    except Exception as e:
        print(f"  [PROBE WARNING] Failed to probe video: {e}")
    
    return {"width": 1920, "height": 1080, "fps": 25}
