import cv2
import numpy as np
import os
import time

from pptx import Presentation
from pptx.util import Inches

# --------------------------------------------------
# CONFIG
# --------------------------------------------------

LIGHTNESS_WEIGHT = 0.6
HUE_WEIGHT       = 0.2
SATURATION_WEIGHT= 0.2

THRESHOLD           = 25   # daha hassas algılama
STEP_SIZE           = 1    # her saniyeyi tara
STABILIZATION_WAIT  = 2    # kaç frame stabil kalmalı
STABILIZATION_DELTA = 3    # stabil sayılmak için max delta

STATIC_FOLDER = "static"
FRAMES_FOLDER = os.path.join(STATIC_FOLDER, "frames")
UPLOAD_FOLDER = "uploads"

os.makedirs(FRAMES_FOLDER, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# --------------------------------------------------

def calculateFrameDifference(frame1, frame2):
    diff_h, diff_l, diff_s = cv2.split(
        cv2.absdiff(frame1, frame2)
    )
    return (
        np.mean(diff_l) * LIGHTNESS_WEIGHT +
        np.mean(diff_h) * HUE_WEIGHT +
        np.mean(diff_s) * SATURATION_WEIGHT
    )

# --------------------------------------------------

def extractFrames(video_path):
    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise Exception("Video açılamadı.")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        raise Exception("FPS okunamadı.")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = int(total_frames / fps)

    if duration == 0:
        raise Exception("Video süresi okunamadı.")

    frames = []
    for sec in range(0, duration, STEP_SIZE):
        frame_id = int(sec * fps)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_id)
        ret, frame = cap.read()
        if not ret:
            continue
        hls = cv2.cvtColor(frame, cv2.COLOR_BGR2HLS)
        frames.append({"frame_id": frame_id, "frame": hls})

    cap.release()

    if len(frames) == 0:
        raise Exception("Videodan frame okunamadı.")

    # Her zaman ilk frame'i al
    selected_frames = [frames[0]["frame_id"]]
    reference_frame = frames[0]["frame"]

    waiting_for_stable = False
    stable_count       = 0
    prev_diff          = None

    for i in range(1, len(frames)):
        current_frame = frames[i]["frame"]
        diff_score = calculateFrameDifference(reference_frame, current_frame)

        if not waiting_for_stable:
            if diff_score >= THRESHOLD:
                waiting_for_stable = True
                stable_count       = 0
                prev_diff          = diff_score
        else:
            if prev_diff is not None and abs(diff_score - prev_diff) < STABILIZATION_DELTA:
                stable_count += 1
                if stable_count >= STABILIZATION_WAIT:
                    selected_frames.append(frames[i]["frame_id"])
                    reference_frame    = current_frame
                    waiting_for_stable = False
                    stable_count       = 0
                    prev_diff          = None
            else:
                stable_count = 0

        prev_diff = diff_score

    return selected_frames

# --------------------------------------------------

def createPreviewImages(video_path, frame_ids, base_name):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise Exception("Video açılamadı.")

    previews = []
    for slide_index, frame_id in enumerate(frame_ids, start=1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_id))
        ret, frame = cap.read()
        if not ret:
            continue

        filename = f"{base_name}_slide_{slide_index}.jpg"
        filepath = os.path.join(FRAMES_FOLDER, filename)
        cv2.imwrite(filepath, frame)

        previews.append({
            "slide_id": slide_index,
            "frame_id": int(frame_id),
            "url": f"/static/frames/{filename}"
        })

    cap.release()
    return previews

# --------------------------------------------------

def create_pptx(video_path, frame_ids):
    timestamp  = int(time.time())
    pptx_name  = f"presentation_{timestamp}.pptx"
    pptx_path  = os.path.join(UPLOAD_FOLDER, pptx_name)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise Exception("Video açılamadı.")

    prs = Presentation()
    prs.slide_width  = Inches(13.33)
    prs.slide_height = Inches(7.5)

    temp_files = []
    try:
        for frame_id in frame_ids:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_id))
            ret, frame = cap.read()
            if not ret:
                continue

            temp_file = os.path.join(UPLOAD_FOLDER, f"tmp_{frame_id}.jpg")
            cv2.imwrite(temp_file, frame)
            temp_files.append(temp_file)

            slide = prs.slides.add_slide(prs.slide_layouts[6])
            slide.shapes.add_picture(
                temp_file, 0, 0,
                width=prs.slide_width,
                height=prs.slide_height
            )

        prs.save(pptx_path)

    finally:
        cap.release()
        for f in temp_files:
            try:
                os.remove(f)
            except:
                pass

    return pptx_path

# --------------------------------------------------

def process_video(video_path):
    yield {"type": "log", "msg": "Video analiz ediliyor..."}

    frame_ids = extractFrames(video_path)

    yield {"type": "log", "msg": f"{len(frame_ids)} slayt adayı bulundu."}

    timestamp = int(time.time())
    base_name = (
        os.path.splitext(os.path.basename(video_path))[0]
        + f"_{timestamp}"
    )

    yield {"type": "log", "msg": "Önizlemeler hazırlanıyor..."}

    previews = createPreviewImages(video_path, frame_ids, base_name)

    yield {"type": "done", "data": {"previews": previews}}