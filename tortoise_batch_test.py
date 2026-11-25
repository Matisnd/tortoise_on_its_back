"""Test Decision-1.1 on a whole folder of tortoise photos, several at a time.

Folder layout:   test_photos/on_back/   photos where the tortoise IS on its back
                 test_photos/upright/   photos where it is not (any other folder name counts as "not")

How to run (PowerShell):
    pip install requests pillow azure-identity
    $env:AZURE_ENDPOINT  = "<endpoint from the Details tab>"
    $env:DEPLOYMENT_NAME = "<deployment name from the Details tab>"
    $env:AZURE_API_KEY   = "<key from the Details tab>"     # or skip this line and run: az login
    python tortoise_batch_test.py test_photos

Output: a summary in the window, plus results.csv with one row per photo.
"""
import base64, csv, io, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image, ImageOps

ENDPOINT = os.environ["AZURE_ENDPOINT"].rstrip("/") + "/providers/microsoft/v1/systemone"
DEPLOYMENT = os.environ["DEPLOYMENT_NAME"]
API_KEY = os.environ.get("AZURE_API_KEY")        # key from the Details tab; leave unset to use az login
PARALLEL = int(os.environ.get("PARALLEL", "8"))  # photos sent at the same time

QUESTION = {  # paste the wording that worked best in the playground
    "type": "noul",
    "instructions": "Is the tortoise in the photo lying on its back (upside down)?",
    "criteria": {
        "true": "The flat belly shell faces up; legs or head point upward",
        "false": "The domed top shell faces up, or no tortoise is visible",
    },
}

_cred, _token, _lock = None, None, threading.Lock()


def auth_header() -> dict:
    global _cred, _token
    if API_KEY:
        return {"api-key": API_KEY}
    with _lock:  # one sign-in token shared by all threads, renewed before it expires
        if _token is None or _token.expires_on - time.time() < 300:
            if _cred is None:
                from azure.identity import DefaultAzureCredential
                _cred = DefaultAzureCredential()
            _token = _cred.get_token("https://cognitiveservices.azure.com/.default")
        return {"Authorization": f"Bearer {_token.token}"}


def to_png_b64(path: Path) -> str:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")  # respect phone rotation
    img.thumbnail((1568, 1568))  # fit the 1568 px limit, keep proportions
    if min(img.size) < 280:
        raise ValueError(f"photo too small: {img.size[0]}x{img.size[1]} (needs 280+ px per side)")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def check(path: Path) -> dict:
    row = {"file": str(path), "expected_on_back": "on_back" in path.parts, "p_on_back": "", "error": ""}
    try:
        body = {
            "model": DEPLOYMENT,
            "state": "Photo from the tortoise enclosure: image:photo.png",
            "assets": {"photo.png": {"type": "image", "format": "png", "data_base64": to_png_b64(path)}},
            "questions": {"on_its_back": QUESTION},
        }
        for attempt in range(8):
            r = requests.post(ENDPOINT, json=body, headers=auth_header(), timeout=120)
            if r.status_code == 429 or r.status_code >= 500:  # busy: wait, then retry
                try:
                    wait = float(r.headers["Retry-After"])
                except (KeyError, ValueError):
                    wait = min(60, 2 ** attempt)
                time.sleep(wait)
                continue
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            row["p_on_back"] = round(float(r.json()["answers"]["on_its_back"]["noul"]), 4)
            break
        else:
            raise RuntimeError("still too many requests after 8 tries")
    except Exception as exc:
        row["error"] = str(exc)
    return row


def main(folder: str) -> None:
    photos = sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    if not photos:
        sys.exit(f"No .jpg, .png or .webp photos found under {folder}")
    print(f"Testing {len(photos)} photos, {PARALLEL} at a time...")
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        rows = list(pool.map(check, photos))

    with open("results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    ok = [r for r in rows if not r["error"]]
    failed = [r for r in rows if r["error"]]
    print(f"\n{len(ok)} scored, {len(failed)} failed (reasons in the error column of results.csv)")
    if failed:
        print(f"First failure: {failed[0]['file']} -> {failed[0]['error']}")
    if not ok:
        return
    flipped = [r for r in ok if r["expected_on_back"]]
    others = [r for r in ok if not r["expected_on_back"]]
    print()
    print("threshold | flipped caught | false alarms")
    for t in (0.3, 0.5, 0.7, 0.9):
        caught = sum(r["p_on_back"] >= t for r in flipped)
        alarms = sum(r["p_on_back"] >= t for r in others)
        print(f"{t:>9} | {caught:>6} of {len(flipped):<4} | {alarms:>4} of {len(others)}")
    wrong = [r for r in ok if (r["p_on_back"] >= 0.5) != r["expected_on_back"]]
    if wrong:
        print("\nWrong at threshold 0.5:")
        for r in sorted(wrong, key=lambda r: r["p_on_back"]):
            print(f"  {r['p_on_back']:.2f}  {r['file']}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test_photos")
