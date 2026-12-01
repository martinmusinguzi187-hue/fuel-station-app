import io
import os
import re
from urllib.parse import quote
from flask import Flask, render_template_string, request

try:
    import easyocr
    import numpy as np
    from PIL import Image
    reader = easyocr.Reader(["en"], gpu=False)
    OCR_AVAILABLE = True
except Exception:
    easyocr = None
    np = None
    Image = None
    reader = None
    OCR_AVAILABLE = False

app = Flask(__name__)


def extract_number_from_image(file_storage):
    if not OCR_AVAILABLE or reader is None:
        return ""
    if not file_storage or not file_storage.filename:
        return ""
    raw_bytes = file_storage.read()
    if not raw_bytes:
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

  candidates.sort(key=lambda x: (len(x.replace(".", "")), "." in x), reverse=True)
  return candidates[0]


HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Fuel Station Shift Calculator + OCR</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 500px; margin: 20px auto; padding: 14px; background: #f4f6f8; }
    .card { background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
    .box { background: #f9fafb; border: 1px solid #e2e8f0; padding: 12px; border-radius: 8px; margin-top: 14px; }
    label { display: block; margin-top: 10px; font-weight: bold; }
    input[type="text"], input[type="number"] { width: 100%; padding: 10px; margin-top: 4px; border: 1px solid #ccc; border-radius: 6px; box-sizing: border-box; }
    input[type="file"] { margin-top: 6px; width: 100%; }
    button { width: 100%; margin-top: 16px; padding: 12px; background: #0a7ea4; color: white; border: none; border-radius: 6px; font-size: 16px; cursor: pointer; }
    .hint { font-size: 12px; color: #555; margin-top: 4px; }
    .error { margin-top: 12px; padding: 10px; background: #fdecec; border-left: 4px solid #c62828; color: #8e1b1b; border-radius: 6px; }
    .result { margin-top: 20px; padding: 14px; background: #eef8f0; border-left: 4px solid #2e7d32; border-radius: 6px; }
    .wa-btn { display: block; text-align: center; margin-top: 12px; padding: 12px; background: #25d366; color: white; text-decoration: none; border-radius: 6px; font-weight: bold; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Pump Shift Calculator (Photo Reader)</h2>
    <form method="POST" enctype="multipart/form-data">
      <label>Pump Number</label>
      <input type="text" name="pump" value="{{ pump }}" required>

      <div class="box">
        <strong>Opening Shift</strong>
        <label>Take / Upload Opening Dispenser Photo</label>
        <input type="file" name="opening_photo" accept="image/*" capture="environment">
        <div class="hint">Leave blank if typing Opening Reading manually below.</div>

        <label>Opening Reading (Liters)</label>
        <input type="number" step="0.01" name="opening" value="{{ opening }}" required>
      </div>

      <div class="box">
        <strong>Closing Shift</strong>
        <label>Take / Upload Closing Dispenser Photo</label>
        <input type="file" name="closing_photo" accept="image/*" capture="environment">
        <div class="hint">Leave blank if typing Closing Reading manually below.</div>

        <label>Closing Reading (Liters)</label>
        <input type="number" step="0.01" name="closing" value="{{ closing }}" required>
      </div>

      <label>Price per Liter (UGX)</label>
      <input type="number" step="1" name="price" value="{{ price }}" required>

      <label>Manager WhatsApp Number (with country code, e.g. 256700000000)</label>
      <input type="text" name="manager_phone" value="{{ manager_phone }}" required>

      <button type="submit">Read Photos / Calculate & Create WhatsApp Report</button>
    </form>

    {% if error_msg %}
    <div class="error">{{ error_msg }}</div>
    {% endif %}

    {% if liters is not none %}
    <div class="result">
      <p><strong>{{ pump }}</strong></p>
      <p>Opening: <strong>{{ opening }} L</strong> | Closing: <strong>{{ closing }} L</strong></p>
      <p>Liters Sold: <strong>{{ liters }} L</strong></p>
      <p>Total Amount: <strong>UGX {{ "{:,.0f}".format(total_money) }}</strong></p>
      <a class="wa-btn" href="{{ wa_link }}" target="_blank">Send Report on WhatsApp</a>
    </div>
    {% endif %}
  </div>
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def index():
  liters = None
  total_money = None
  wa_link = "#"
  error_msg = None

  pump = "Pump 1"
  opening = ""
  closing = ""
  price = "5000"
  manager_phone = "256"

  if request.method == "POST":
    pump = request.form.get("pump", "Pump 1").strip() or "Pump 1"
    opening = request.form.get("opening", "").strip()
    closing = request.form.get("closing", "").strip()
    price = request.form.get("price", "5000").strip() or "5000"
    manager_phone = "".join(
        ch for ch in request.form.get("manager_phone", "") if ch.isdigit()
    )

    opening_file = request.files.get("opening_photo")
    closing_file = request.files.get("closing_photo")

    ocr_open = extract_number_from_image(opening_file)
    ocr_close = extract_number_from_image(closing_file)

    if ocr_open:
      opening = ocr_open
    if ocr_close:
      closing = ocr_close

    if not opening or not closing:
      error_msg = (
          "Could not get both Opening and Closing readings. Please upload clear"
          " digit photos or enter the numbers manually."
      )
    else:
      try:
        open_val = float(opening)
        close_val = float(closing)
        price_val = float(price)

        liters = round(close_val - open_val, 2)
        total_money = liters * price_val

        summary = (
            f"*Shift Report - {pump}*\n"
            f"Opening: {open_val} L\n"
            f"Closing: {close_val} L\n"
            f"Liters Sold: {liters} L\n"
            f"Total Cash Expected: UGX {total_money:,.0f}"
        )
        wa_link = f"https://wa.me/{manager_phone}?text={quote(summary)}"
      except ValueError:
        error_msg = (
            "Please check that Opening, Closing, and Price are valid numbers."
        )

  return render_template_string(
      HTML_PAGE,
      pump=pump,
      opening=opening,
      closing=closing,
      price=price,
      manager_phone=manager_phone,
      liters=liters,
      total_money=total_money,
      wa_link=wa_link,
      error_msg=error_msg,
  )


if __name__ == "__main__":
  port = int(os.environ.get("PORT", 5000))
  app.run(host="0.0.0.0", port=port)