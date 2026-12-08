import os
from pathlib import Path
from collections import Counter

import cv2
from dotenv import load_dotenv
from ultralytics import YOLO

# Load personal paths from the .env next to this script
load_dotenv(Path(__file__).parent / ".env")

MODEL_PATH = Path(os.environ["MODEL_PATH"])
TEST_DIR = Path(os.environ["TEST_DIR"])
OUT_DIR = Path(os.environ["OUT_DIR"])
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Load the model
model = YOLO(str(MODEL_PATH))
print(model.names)


def check_tortoises(image_path, conf=0.5):
    r = model.predict(str(image_path), conf=conf, verbose=False)[0]

    # Count detections per label (every label, even if 0)
    found = Counter(r.boxes.cls.int().tolist())
    counts = {name: found.get(i, 0) for i, name in model.names.items()}
    total = sum(counts.values())

    # Draw boxes, then write the per-label counts in the top-left corner
    img = r.plot()
    lines = [f"{name}: {n}" for name, n in counts.items()] + [f"total: {total}"]
    for k, text in enumerate(lines):
        y = 40 + k * 40
        cv2.putText(img, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 5)        # outline
        cv2.putText(img, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)  # text
    cv2.imwrite(str(OUT_DIR / image_path.name), img)

    return counts, total


images = [p for p in TEST_DIR.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
if not images:
    raise SystemExit(f"No images found in {TEST_DIR}")

for img in images:
    counts, total = check_tortoises(img)
    flag = "⚠️" if counts.get("upside_down", 0) else "  "
    detail = ", ".join(f"{name}={n}" for name, n in counts.items())
    print(f"{flag} {img.name}: {total} tortoise(s) -> {detail}")