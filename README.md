A lightweight web app to drag-and-drop a raster image and produce an SVG using **OpenCV** (k-means color quantization + contours) and **svgwrite**. Adjust color count, simplification, and preprocessing options, then export/download. The SVG files are saved under `output/` and are previewed inline.

## Features
- Drag & drop upload (PNG/JPG)
- Tunable vectorization: colors, path omit, line/curve tolerance, stroke width
- Optional preprocessing: median blur, adaptive threshold, manual threshold
- Live progress bar + elapsed time
- Saved SVG accessible at `/output/...` and downloadable

## Run locally
```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
# open http://127.0.0.1:8000
````

## Tips

* For logos/flat art: reduce `Colors` (e.g., 4–12) and increase `pathomit` to remove specks.
* For line art: try enabling `Adaptive Threshold` and set `Colors` low.
* If results are too detailed/heavy, raise `ltres`/`qtres` and `pathomit`.

## Notes

* The pipeline is pure Python and portable. For advanced monochrome tracing you can optionally add Potrace (CLI) later; the current version does not require it.
* The progress bar reflects staged pipeline steps rather than byte-level progress.