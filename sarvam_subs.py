import os
import requests
import json
import subprocess

# Replace with your actual Sarvam API key
SARVAM_API_KEY = "sk_y4qr2wf0_5PzCTXbWCJLdBTT9zLegn3NW"
SARVAM_URL = "https://api.sarvam.ai/speech-to-text" # Standard endpoint structure

def extract_audio(video_path):
    """Strips audio from the viral clip to send to the API."""
    audio_path = video_path.replace(".mp4", ".wav")
    cmd = ["ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", audio_path]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return audio_path

def get_tinglish_transcript(audio_path):
    """Sends audio to Sarvam AI and requests Diarized Tinglish text."""
    print("🎙️ Sending audio to Sarvam AI for Tinglish processing...")
    
    headers = {
        "api-subscription-key": SARVAM_API_KEY
    }
    
    with open(audio_path, 'rb') as f:
        files = {'file': (os.path.basename(audio_path), f, 'audio/wav')}
        # Prompting for Telugu-English mix and enabling speaker diarization
        data = {
            'language_code': 'te-IN', 
            'model': 'saaras:v1', # Or their latest mixed-language model
            'with_diarization': 'true'
        }
        
        response = requests.post(SARVAM_URL, headers=headers, files=files, data=data)
    
    if response.status_code == 200:
        return response.json()
    else:
        print(f"❌ Sarvam API Error: {response.text}")
        return None

def generate_srt(sarvam_json, output_srt):
    """Converts Sarvam's JSON into a standard subtitle file."""
    print("✍️ Generating timestamped subtitles...")
    
    # Assuming Sarvam returns a list of words/segments with timestamps
    segments = sarvam_json.get('segments', [])
    
    with open(output_srt, 'w', encoding='utf-8') as f:
        for i, seg in enumerate(segments):
            start_time = format_timestamp(seg['start'])
            end_time = format_timestamp(seg['end'])
            text = seg['text'].strip()
            speaker = seg.get('speaker_id', 'SPEAKER_00')
            
            # SRT Format:
            # 1
            # 00:00:01,000 --> 00:00:02,500
            # Text
            f.write(f"{i+1}\n")
            f.write(f"{start_time} --> {end_time}\n")
            # We can use the speaker ID later in FFmpeg to change font colors!
            f.write(f"{text}\n\n")
            
    return output_srt

def format_timestamp(seconds):
    """Converts seconds float to HH:MM:SS,mmm format for SRT."""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    msecs = int((seconds - int(seconds)) * 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{msecs:03d}"
