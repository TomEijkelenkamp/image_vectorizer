import os
import uuid
import time
from typing import Tuple

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

import numpy as np
import cv2
import svgwrite

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, 'static')
OUTPUT_DIR = os.path.join(APP_DIR, 'output')

os.makedirs(OUTPUT_DIR, exist_ok=True)

app = FastAPI(title="PNG→SVG Vectorizer (OpenCV)")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Static
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/output", StaticFiles(directory=OUTPUT_DIR), name="output")

# Progress store
PROGRESS = {}

@app.get("/", response_class=HTMLResponse)
async def root():
    return FileResponse(os.path.join(STATIC_DIR, 'index.html'))

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    if not file.content_type or not any(file.content_type.startswith(ct) for ct in ["image/png", "image/jpeg", "image/jpg"]):
        raise HTTPException(status_code=400, detail="Please upload a PNG or JPEG image.")

    img_id = str(uuid.uuid4())
    ext = ".png" if file.content_type.startswith("image/png") else ".jpg"
    tmp_path = os.path.join(OUTPUT_DIR, f"{img_id}{ext}")

    with open(tmp_path, 'wb') as f:
        f.write(await file.read())

    return {"image_id": img_id, "path": f"/output/{img_id}{ext}"}


def _composite_on_white(img: np.ndarray) -> np.ndarray:
    """If RGBA, composite on white. Ensure BGR 3‑channel output."""
    if img is None:
        raise RuntimeError("Failed to read image.")
    if img.ndim == 3 and img.shape[2] == 4:
        bgr, alpha = img[:, :, :3], img[:, :, 3]
        alpha_f = alpha[:, None] / 255.0
        white = np.ones_like(bgr) * 255
        return (bgr * alpha_f + white * (1 - alpha_f)).astype(np.uint8)
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return img


def _preprocess(in_path: str, blur: int, adaptive_threshold: bool, threshold: int) -> np.ndarray:
    img = cv2.imread(in_path, cv2.IMREAD_UNCHANGED)
    img = _composite_on_white(img)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if blur > 0:
        k = max(1, blur | 1)
        gray = cv2.medianBlur(gray, k)

    if adaptive_threshold:
        mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY, 35, 5)
        return cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
    elif threshold > -1:
        _, mask = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
        return cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
    else:
        return img


def _kmeans_quantize(bgr: np.ndarray, k: int):
    """Quantize colors to k clusters using OpenCV kmeans. Returns (labels, centers)."""
    h, w = bgr.shape[:2]
    Z = bgr.reshape((-1, 3)).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    K = int(max(1, k))
    _, labels, centers = cv2.kmeans(Z, K, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.reshape((h, w))
    centers = centers.astype(np.uint8)
    return labels, centers


def _approx_epsilon(diagonal: float, ltres: float, qtres: float) -> float:
    base = 0.002 * diagonal  # baseline tolerance by image size
    return float(max(0.5, base * ((ltres + qtres) / 2.0)))


def _trace_to_svg(bgr: np.ndarray, k_colors: int, pathomit: int, ltres: float, qtres: float,
                  stroke_width: float, out_svg_path: str):
    h, w = bgr.shape[:2]
    diag = (h**2 + w**2) ** 0.5

    if k_colors <= 1:
        labels = np.zeros((h, w), dtype=np.int32)
        centers = np.array([[0, 0, 0]], dtype=np.uint8)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        _, bw = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
        bgr = cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR)
    else:
        labels, centers = _kmeans_quantize(bgr, k_colors)

    dwg = svgwrite.Drawing(out_svg_path, size=(w, h))

    unique_labels = np.unique(labels)
    eps = _approx_epsilon(diag, ltres, qtres)

    for lab in unique_labels:
        if k_colors <= 1:
            mask = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            mask = (mask < 128).astype(np.uint8) * 255
            fill_rgb = (0, 0, 0)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        else:
            mask = (labels == lab).astype(np.uint8) * 255
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            b, g, r = map(int, centers[lab])  # OpenCV BGR → RGB below
            fill_rgb = (r, g, b)

        for c in contours:
            area = cv2.contourArea(c)
            if area < max(1, pathomit):
                continue
            approx = cv2.approxPolyDP(c, eps, True)
            pts = approx.squeeze()
            if pts.ndim != 2 or pts.shape[0] < 3:
                continue
            d_cmd = f"M {pts[0][0]},{pts[0][1]} " + " ".join(f"L {x},{y}" for x, y in pts[1:]) + " Z"
            dwg.add(dwg.path(
                d=d_cmd,
                fill=svgwrite.utils.rgb(*fill_rgb, mode='RGB'),
                stroke=svgwrite.utils.rgb(*fill_rgb, mode='RGB') if stroke_width > 0 else 'none',
                stroke_width=stroke_width
            ))
        if k_colors <= 1:
            break

    dwg.save()


@app.post("/api/vectorize")
async def vectorize(
    image_id: str = Form(...),
    numberofcolors: int = Form(8),
    pathomit: int = Form(8),
    ltres: float = Form(1.0),
    qtres: float = Form(1.0),
    strokewidth: float = Form(0.0),
    blur: int = Form(1),
    adaptive_threshold: bool = Form(False),
    threshold: int = Form(-1)
):
    start = time.time()
    job_id = str(uuid.uuid4())
    PROGRESS[job_id] = {"percent": 1, "message": "Queued", "elapsed": 0.0}

    # Locate uploaded file
    src_path_png = os.path.join(OUTPUT_DIR, f"{image_id}.png")
    src_path_jpg = os.path.join(OUTPUT_DIR, f"{image_id}.jpg")
    if os.path.exists(src_path_png):
        src_path = src_path_png
    elif os.path.exists(src_path_jpg):
        src_path = src_path_jpg
    else:
        raise HTTPException(status_code=404, detail="Source image not found. Upload again.")

    try:
        PROGRESS[job_id] = {"percent": 5, "message": "Preprocessing…", "elapsed": time.time() - start}
        img = _preprocess(src_path, blur=blur, adaptive_threshold=adaptive_threshold, threshold=threshold)

        PROGRESS[job_id] = {"percent": 55, "message": "Tracing contours…", "elapsed": time.time() - start}
        out_name = f"{image_id}_{int(time.time())}.svg"
        out_path = os.path.join(OUTPUT_DIR, out_name)
        _trace_to_svg(img,
                      k_colors=int(max(1, numberofcolors)),
                      pathomit=int(max(0, pathomit)),
                      ltres=float(max(0.01, ltres)),
                      qtres=float(max(0.01, qtres)),
                      stroke_width=float(max(0.0, strokewidth)),
                      out_svg_path=out_path)

        PROGRESS[job_id] = {"percent": 100, "message": "Done", "elapsed": time.time() - start}
        return {
            "job_id": job_id,
            "status": "ok",
            "svg_url": f"/output/{out_name}",
            "elapsed": round(time.time() - start, 3)
        }
    except Exception as e:
        PROGRESS[job_id] = {"percent": 100, "message": f"Error: {e}", "elapsed": time.time() - start}
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/progress/{job_id}")
async def progress(job_id: str):
    return PROGRESS.get(job_id, {"percent": 0, "message": "Unknown job", "elapsed": 0.0})