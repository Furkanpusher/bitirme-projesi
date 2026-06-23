from flask import (
    Flask,
    request,
    jsonify,
    send_file,
    send_from_directory,
    Response,
    stream_with_context
)
from flask_cors import CORS

import json
import os
import uuid

import algo

app = Flask(__name__, static_folder="static")
CORS(app)

UPLOAD_FOLDER = "uploads"
STATIC_FOLDER = "static"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(STATIC_FOLDER, exist_ok=True)
os.makedirs(os.path.join(STATIC_FOLDER, "frames"), exist_ok=True)


# ----------------------------------------------------
# ANA SAYFA — index.html'i serve et
# ----------------------------------------------------

@app.route('/')
def home():
    return send_file("index.html")


# ----------------------------------------------------
# STATIC FILES
# ----------------------------------------------------

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory(STATIC_FOLDER, filename)


# ----------------------------------------------------
# GENERATE PREVIEWS
# ----------------------------------------------------

@app.route('/generate', methods=['POST'])
def generate():
    if 'video' not in request.files:
        return jsonify({"error": "Video bulunamadı"}), 400

    file       = request.files['video']
    session_id = str(uuid.uuid4())
    ext        = os.path.splitext(file.filename)[1] or ".mp4"

    video_path = os.path.join(UPLOAD_FOLDER, f"{session_id}{ext}")
    file.save(video_path)

    def generate_stream():
        try:
            for update in algo.process_video(video_path):
                if update["type"] == "done":
                    # Frontend'in beklediği yapı: payload.session_id, payload.video_path, payload.previews
                    payload = {
                        "session_id": session_id,
                        "video_path": video_path,
                        "previews":   update["data"]["previews"]
                    }
                    yield f"data: {json.dumps({'type': 'done', 'payload': payload})}\n\n"
                else:
                    yield f"data: {json.dumps(update)}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'msg': str(e)})}\n\n"

    return Response(
        stream_with_context(generate_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


# ----------------------------------------------------
# EXPORT PPTX
# ----------------------------------------------------

@app.route('/export', methods=['POST'])
def export_pptx():
    try:
        data       = request.get_json()
        video_path = data["video_path"]
        frame_ids  = data["frame_ids"]

        if not frame_ids:
            return jsonify({"error": "Hiç slayt seçilmedi"}), 400

        pptx_path = algo.create_pptx(
            video_path=video_path,
            frame_ids=frame_ids
        )

        filename = os.path.basename(pptx_path)
        return jsonify({
            "success":      True,
            "download_url": f"/download/{filename}"   # artık relative path
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ----------------------------------------------------
# DOWNLOAD
# ----------------------------------------------------

@app.route('/download/<filename>')
def download(filename):
    file_path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(file_path):
        return jsonify({"error": "Dosya bulunamadı"}), 404
    return send_file(file_path, as_attachment=True)


# ----------------------------------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)