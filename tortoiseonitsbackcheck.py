"""
One-time setup (PowerShell):
    python -m pip install requests pillow azure-identity
    az login
    if you changed model or endpoint --> update the .env file
"""
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential

## To access the model
load_dotenv(Path(__file__).parent / ".env")
    # The decision API uses the resource endpoint, not the project endpoint
project_endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
resource_endpoint = project_endpoint.split("/api/projects")[0].rstrip("/")
deployment = os.environ["MODEL_DEPLOYMENT_NAME"]

## To access Azure
token = DefaultAzureCredential().get_token("https://cognitiveservices.azure.com/.default").token

## To access the photo
import base64
IMAGE_NAME = "tortoise1.png"  # the only place to change the photo name


## To make sure the photo fit into the model limits 
import io
from PIL import Image, ImageOps
MIN_SIDE, MAX_SIDE = 280, 1568
MAX_BYTES = 16 * 1024 * 1024  # 16 MiB


def main():
    image_path = Path(__file__).parent / IMAGE_NAME
    image_data, image_format = prepare_image(image_path)   # always ("...", "jpeg")
    asset_name = f"{image_path.stem}.jpg"                   # tortoise8.png -> tortoise8.jpg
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
                "instructions": "Is the tortoise in the photo lying on its back (upside down)?",
                "criteria": {
                    "true": "The flat belly shell faces up; legs or head point upward",
                    "false": "The domed top shell faces up, or no tortoise is visible",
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
    print("Upside down! 🐢" if p >= 0.5 else "All good, right side up.")



def prepare_image(path: Path) -> tuple[str, str]:
    """Return (base64_data, format) for an image that meets the model's limits."""
    img = Image.open(path)
    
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
        canvas = Image.new("RGB", (max(w, MIN_SIDE), max(h, MIN_SIDE)), "white")
        canvas.paste(img, ((canvas.width - w) // 2, (canvas.height - h) // 2))
        img = canvas

    # Save as JPEG, lowering quality only if the file is still over 16 MiB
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
