import atexit
import os
import threading
import time

import cv2
from flask import Flask, Response, jsonify, render_template, request

from camera import Camera
from lane_detect import LaneDetector
from motor import MecanumDrive, make_backend

FPS = 15
WATCHDOG_S = 0.5    # 超過這段時間沒收到手動指令就停車（防止網頁斷線失控）
AUTO_SPEED = 0.3    # 自動模式前進速度
STEER_GAIN = 0.8    # 自動模式轉向增益，越大轉越猛

app = Flask(__name__)
camera = Camera()
detector = LaneDetector()
drive = MecanumDrive(make_backend())
lock = threading.Lock()
state = {
    "mode": "manual",
    "speed": 0.4,
    "cmd": (0.0, 0.0, 0.0),
    "cmd_time": 0.0,
    "found": False,
    "offset": None,
    "jpeg": None,
}


def clamp(v, lo=-1.0, hi=1.0):
    return max(lo, min(hi, v))


def control_loop():
    while True:
        t0 = time.time()
        frame = camera.read()
        if frame is None:
            time.sleep(0.01)
            continue

        overlay, info = detector.process(frame)

        with lock:
            mode = state["mode"]
            speed = state["speed"]
            cmd = state["cmd"]
            cmd_time = state["cmd_time"]

        if mode == "auto":
            if info["found"]:
                vx, vy, omega = AUTO_SPEED, 0.0, -STEER_GAIN * info["offset"]
            else:
                vx = vy = omega = 0.0
        elif time.time() - cmd_time < WATCHDOG_S:
            vx, vy, omega = (c * speed for c in cmd)
        else:
            vx = vy = omega = 0.0

        drive.drive(vx, vy, omega)

        ok, buf = cv2.imencode(".jpg", overlay, [cv2.IMWRITE_JPEG_QUALITY, 70])
        with lock:
            state["found"] = info["found"]
            state["offset"] = info["offset"]
            state["jpeg"] = buf.tobytes() if ok else None

        time.sleep(max(0.0, 1.0 / FPS - (time.time() - t0)))


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/video")
def video():
    def gen():
        while True:
            with lock:
                jpeg = state["jpeg"]
            if jpeg is None:
                time.sleep(0.05)
                continue
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            time.sleep(1.0 / FPS)

    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.post("/api/drive")
def api_drive():
    data = request.get_json(silent=True) or {}
    try:
        cmd = tuple(clamp(float(data.get(k, 0))) for k in ("vx", "vy", "omega"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="數值格式錯誤"), 400
    with lock:
        state["cmd"] = cmd
        state["cmd_time"] = time.time()
    return jsonify(ok=True)


@app.post("/api/mode")
def api_mode():
    mode = (request.get_json(silent=True) or {}).get("mode")
    if mode not in ("manual", "auto"):
        return jsonify(ok=False, error="mode 必須是 manual 或 auto"), 400
    with lock:
        state["mode"] = mode
        state["cmd"] = (0.0, 0.0, 0.0)
    return jsonify(ok=True, mode=mode)


@app.post("/api/speed")
def api_speed():
    try:
        speed = clamp(float((request.get_json(silent=True) or {}).get("speed")), 0.1, 1.0)
    except (TypeError, ValueError):
        return jsonify(ok=False, error="數值格式錯誤"), 400
    with lock:
        state["speed"] = speed
    return jsonify(ok=True, speed=speed)


@app.post("/api/stop")
def api_stop():
    with lock:
        state["mode"] = "manual"
        state["cmd"] = (0.0, 0.0, 0.0)
        state["cmd_time"] = time.time()
    drive.drive(0.0, 0.0, 0.0)
    return jsonify(ok=True)


@app.get("/api/status")
def api_status():
    with lock:
        return jsonify(
            mode=state["mode"],
            speed=state["speed"],
            found=state["found"],
            offset=state["offset"],
        )


atexit.register(lambda: drive.drive(0.0, 0.0, 0.0))

if __name__ == "__main__":
    threading.Thread(target=control_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), threaded=True)
