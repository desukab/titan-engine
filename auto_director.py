#!/usr/bin/env python3
"""
Titan AutoDirector: Generalized Layout Discovery & Intelligent Framing Engine.
Handles N-speakers + arbitrary reaction/media screens dynamically.
"""
import os
import cv2
import numpy as np

def detect_regions_of_interest(video_path, sample_sec=2.0):
    """
    Analyzes video layout to discover:
      1. Human speaker bounding boxes (via face detection/clustering)
      2. Dynamic Media/Reaction screens (large active rectangular contours without faces)
    """
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_MSEC, sample_sec * 1000)
    ret, frame = cap.read()
    if not ret:
        cap.release()
        return []

    h, w, _ = frame.shape
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # 1. Detect faces using OpenCV Haar/Cascade or YuNet coordinates
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))

    speaker_rois = []
    for (fx, fy, fw, fh) in faces:
        # Expand face box into a portrait torso/speaking frame
        pad_x = int(fw * 0.5)
        pad_y = int(fh * 0.7)
        x1 = max(0, fx - pad_x)
        y1 = max(0, fy - int(pad_y * 0.5))
        x2 = min(w, fx + fw + pad_x)
        y2 = min(h, fy + fh + int(pad_y * 1.5))
        speaker_rois.append({'type': 'speaker', 'box': (x1, y1, x2 - x1, y2 - y1)})

    # 2. Detect Media Screens (Reaction Windows / Shared Screens)
    # Find high-contrast rectangular contours
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    screen_rois = []
    min_screen_area = (w * h) * 0.08  # Must occupy at least 8% of frame
    for cnt in contours:
        approx = cv2.approxPolyDP(cnt, 0.02 * cv2.arcLength(cnt, True), True)
        if len(approx) == 4:
            sx, sy, sw, sh = cv2.boundingRect(approx)
            area = sw * sh
            if area >= min_screen_area and area < (w * h * 0.90):
                # Ensure it doesn't heavily overlap an existing speaker face
                is_speaker = False
                for spk in speaker_rois:
                    bx, by, bw, bh = spk['box']
                    if abs(sx - bx) < 50 and abs(sy - by) < 50:
                        is_speaker = True
                        break
                if not is_speaker:
                    screen_rois.append({'type': 'media_screen', 'box': (sx, sy, sw, sh)})

    cap.release()

    # Fallback: If no distinct layout was found, split frame horizontally/vertically
    if not speaker_rois and not screen_rois:
        speaker_rois = [
            {'type': 'speaker', 'box': (0, 0, w // 2, h)},
            {'type': 'speaker', 'box': (w // 2, 0, w // 2, h)}
        ]

    return speaker_rois + screen_rois

def build_edit_decision_list(rois, sarvam_segments, clip_duration):
    """
    Constructs an intelligent Edit Decision List (EDL):
    - Cuts to active speaker
    - Falls back to Split-Screen (Media Top + Speaker Bottom) when media or multi-talk occurs
    """
    speakers = [r for r in rois if r['type'] == 'speaker']
    screens = [r for r in rois if r['type'] == 'media_screen']

    edl = []
    current_t = 0.0

    if not sarvam_segments:
        # Fallback interval switching if no transcript provided
        step = 3.0
        while current_t < clip_duration:
            target_roi = rois[int((current_t // step) % len(rois))]
            next_t = min(current_t + step, clip_duration)
            edl.append((current_t, next_t, 'solo', target_roi['box']))
            current_t = next_t
        return edl

    for seg in sarvam_segments:
        start_t = float(seg.get('start', current_t))
        end_t = float(seg.get('end', start_t + 2.5))
        speaker_id = seg.get('speaker_id', 'SPEAKER_00')

        # Map speaker_id numerically to detected speaker ROIs
        try:
            spk_idx = int(speaker_id.split('_')[-1]) % max(1, len(speakers))
        except:
            spk_idx = 0

        active_speaker = speakers[spk_idx] if speakers else rois[0]

        # Decision: If a reaction/media screen exists, use Split Layout
        if screens:
            edl.append((start_t, end_t, 'reaction_split', {
                'top': screens[0]['box'],
                'bottom': active_speaker['box']
            }))
        else:
            edl.append((start_t, end_t, 'solo', active_speaker['box']))

        current_t = end_t

    return edl

def generate_ffmpeg_filter(edl, video_w=1080, video_h=1920):
    """
    Compiles the EDL into a native FFmpeg -filter_complex script.
    Renders 9:16 vertical video with smooth transitions.
    """
    filter_chains = []
    concat_inputs = []

    for i, (t_start, t_end, mode, data) in enumerate(edl):
        dur = max(0.5, t_end - t_start)
        v_label = f"v{i}"

        if mode == 'solo':
            bx, by, bw, bh = data
            # Crop ROI and center-fill to 1080x1920
            f = (
                f"[0:v]trim=start={t_start}:end={t_end},setpts=PTS-STARTPTS,"
                f"crop={bw}:{bh}:{bx}:{by},"
                f"scale={video_w}:{video_h}:force_original_aspect_ratio=increase,"
                f"crop={video_w}:{video_h}[{v_label}]"
            )
        elif mode == 'reaction_split':
            # Top: Media Screen (1080x960), Bottom: Speaker (1080x960)
            tbx, tby, tbw, tbh = data['top']
            bbx, bby, bbw, bbh = data['bottom']
            half_h = video_h // 2
            f = (
                f"[0:v]trim=start={t_start}:end={t_end},setpts=PTS-STARTPTS,split=2[t_raw{i}][b_raw{i}];"
                f"[t_raw{i}]crop={tbw}:{tbh}:{tbx}:{tby},scale={video_w}:{half_h}:force_original_aspect_ratio=increase,crop={video_w}:{half_h}[top{i}];"
                f"[b_raw{i}]crop={bbw}:{bbh}:{bbx}:{bby},scale={video_w}:{half_h}:force_original_aspect_ratio=increase,crop={video_w}:{half_h}[bot{i}];"
                f"[top{i}][bot{i}]vstack=inputs=2[{v_label}]"
            )

        filter_chains.append(f)
        concat_inputs.append(f"[{v_label}]")

    full_filter = ";".join(filter_chains)
    full_filter += f";{''.join(concat_inputs)}concat=n={len(concat_inputs)}:v=1:a=0[outv]"
    return full_filter
