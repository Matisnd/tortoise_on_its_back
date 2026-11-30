## Install required packages if not already installed
import subprocess, sys
try:
    import requests, PIL, dotenv, azure.identity
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install",
                           "requests", "pillow", "azure-identity", "python-dotenv"])


#Import all necessary modules
import os
from pathlib import Path

import base64
import io
from PIL import Image, ImageOps

import requests
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential

import shutil
import time
from datetime import datetime

## To access the model
load_dotenv(Path(__file__).parent / ".env")
project_endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
resource_endpoint = project_endpoint.split("/api/projects")[0].rstrip("/")
deployment = os.environ["MODEL_DEPLOYMENT_NAME"]


## To access Azure
token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token

## To access the photo
image_name = os.environ["IMAGE_NAME"]  


## VAriables to make sure the photo fit into the model limits 
MIN_SIDE, MAX_SIDE = 280, 1568
MAX_BYTES = 16 * 1024 * 1024  # 16 MiB

## Variables to send the alert (via a OneDrive folder watched by Power Automate)
ALERT_THRESHOLD = 0.5            # same threshold you use today
COOLDOWN_SECONDS = 15 * 60       # at most one alert every 15 minutes
ONEDRIVE = ONEDRIVE = Path(os.environ["ONEDRIVE"])
ALERT_DIR = ONEDRIVE / "TortoiseAlerts"
LAST_ALERT_FILE = ALERT_DIR / ".last_alert"

def send_alert(image_path: Path, p: float):
    """Copy the photo into OneDrive/TortoiseAlerts -> Power Automate sends email + phone notification."""
    try:
        if time.time() - float(LAST_ALERT_FILE.read_text()) < COOLDOWN_SECONDS:
            print("🔕 Alert already sent recently, skipping.")
            return
    except (FileNotFoundError, ValueError):
        pass  # no previous alert

    ALERT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    dest = ALERT_DIR / f"ON_ITS_BACK_{round(p * 100)}pct_{stamp}{image_path.suffix}"
    shutil.copy2(image_path, dest)
    LAST_ALERT_FILE.write_text(str(time.time()))
    print(f"🚨 Alert sent → {dest.name}")


def main():
    image_path = Path(__file__).parent / image_name
    image_data, image_format = prepare_image(image_path)
    extension = "png" if image_format == "png" else "jpg"
    asset_name = f"{image_path.stem}.{extension}"                  # tortoise8.png -> tortoise8.jpg
    body = {
        "model": deployment,
        "state": f"Photo of the tortoise: image:{asset_name}",
        "assets": {
            asset_name: {
                "type": "image",
                "format": image_format,
                "data_base64": image_data,
            }
        },
        "questions": {
            "on_its_back": {
                "type": "noul",
                "instructions": "Is the tortoise flipped over (on its back or tipped onto its side) and unable to walk?",
                "criteria": {
                    "true": "Legs point up or sideways into the air, the belly shell is visible, or the tortoise is tipped over",
                    "false": "The tortoise stands on its legs with its feet on the ground and the domed shell on top",
                },
            }
        },
    }

    response = requests.post(
        f"{resource_endpoint}/providers/microsoft/v1/systemone",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=body,
        timeout=60,
    )
    if not response.ok:
        print(response.status_code, response.text)
    response.raise_for_status()

    p = response.json()["answers"]["on_its_back"]["noul"]
    print(f"Probability the tortoise is on its back: {p:.1%}")
    if p >= ALERT_THRESHOLD:
        print("Upside down! 🐢")
        send_alert(image_path, p)
    else:
        print("All good, right side up.")



def prepare_image(path: Path) -> tuple[str, str]:
    """Return (base64_data, format) for an image that meets the model's limits."""
    img = Image.open(path)
    keep_png = img.format == "PNG"          
    img = ImageOps.exif_transpose(img)      # Apply the phone's rotation)
    if keep_png:                            
        img = img.convert("RGBA")           
    else:                                   
        img = img.convert("RGB")            
    
    # Shrink if too big, enlarge if too small, keeping proportions
    w, h = img.size
    scale = min(1.0, MAX_SIDE / max(w, h))
    if min(w, h) * scale < MIN_SIDE:
        scale = min(MIN_SIDE / min(w, h), MAX_SIDE / max(w, h))
    if scale != 1.0:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)

    # Very long or very thin photos: add white margins to reach 280 px
    w, h = img.size
    if w < MIN_SIDE or h < MIN_SIDE:
        canvas = Image.new(img.mode, (max(w, MIN_SIDE), max(h, MIN_SIDE)), "white")
        canvas.paste(img, ((canvas.width - w) // 2, (canvas.height - h) // 2))
        img = canvas

    # PNG stays PNG
    if keep_png:
        buffer = io.BytesIO()
        img.save(buffer, format="PNG", optimize=True)
        data = buffer.getvalue()
        if len(data) <= MAX_BYTES:
            return base64.b64encode(data).decode("ascii"), "png"

    # Save as JPEG, lowering quality only if the file is still over 16 MiB
    img = img.convert("RGB")
    quality = 90
    while True:
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality)
        data = buffer.getvalue()
        if len(data) <= MAX_BYTES or quality <= 30:
            break
        quality -= 10
    if len(data) > MAX_BYTES:
        raise ValueError(f"{path.name} is still over 16 MiB after compression.")
    
    return base64.b64encode(data).decode("ascii"), "jpeg"


if __name__ == "__main__":
    main()  # by now, every def above has been run
