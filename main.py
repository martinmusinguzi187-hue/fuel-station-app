import io
import os
import re

from flask import Flask, request
import numpy as np
from PIL import Image

try:
    import easyocr
    reader = easyocr.Reader(["en"], gpu=False)
except Exception:
    reader = None

app = Flask(__name__)


def extract_fuel_reading(file_storage) -> str:
    if not file_storage or not file_storage.filename:
        return ""

    raw_bytes = file_storage.read()
    if not raw_bytes:
        return ""

    if reader is None:
        return ""

    image = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    w, h = image.size
    if max(w, h) < 1200:
        image = image.resize((w * 2, h * 2))

    img_np = np.array(image)
    results = reader.readtext(img_np, detail=0, allowlist="0123456789.,")

    candidates = []
    for text in results:
        cleaned = text.replace(",", "").strip()
        matches = re.findall(r"\d+(?:\.\d+)?", cleaned)
        for m in matches:
            candidates.append(m)

    if not candidates:
        return ""

    candidates.sort(
        key=lambda x: (len(x.replace(".", "")), "." in x),
        reverse=True,
    )
    return candidates[0]


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Fuel Station Meter Reader</title>
  <style>
    body {
      font-family: Arial, sans-serif;
      max-width: 520px;
      margin: 40px auto;
      padding: 0 16px;
      background: #f7f8fa;
      color: #1f2937;
    }
    .card {
      background: #ffffff;
      border-radius: 10px;
      padding: 24px;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.06);
    }
    h1 {
      margin-top: 0;
      font-size: 1.4rem;
    }
    input[type="file"] {
      display: block;
      margin: 16px 0;
      width: 100%;
    }
    button {
      background: #111827;
      color: #ffffff;
      border: none;
      padding: 10px 18px;
      border-radius: 6px;
      font-size: 1rem;
      cursor: pointer;
    }
    .result {
      margin-top: 20px;
      padding: 14px;
      background: #eef6ff;
      border-left: 4px solid #2563eb;
      border-radius: 4px;
      font-size: 1.1rem;
    }
  </style>
</head>
<body>
  <div class="card">
    <h1>Fuel Station Meter Reader</h1>
    <form method="post" enctype="multipart/form-data">
      <label for="meter_image">Upload or take a photo of the fuel dispenser:</label>
      <input id="meter_image" name="meter_image" type="file" accept="image/*" required />
      <button type="submit">Read Meter</button>
    </form>
    {{RESULT_BLOCK}}
  </div>
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def index():
    result_html = ""
    if request.method == "POST":
        uploaded = request.files.get("meter_image")
        reading = extract_fuel_reading(uploaded)
        if reading:
            result_html = f'<div class="result">Detected Reading: <strong>{reading}</strong></div>'
        elif reader is None:
            result_html = '<div class="result">OCR reader is not available on this server.</div>'
        else:
            result_html = '<div class="result">No reading detected. Try a clearer photo.</div>'

    return HTML_PAGE.replace("{{RESULT_BLOCK}}", result_html)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
