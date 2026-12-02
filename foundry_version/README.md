# 🐢 Tortoise Flip Alert

Get an email when your tortoise is stuck on its back.

A tortoise that flips over can't always right itself, and staying upside down for a long time is dangerous for it. This project checks a photo of the tortoise with an Azure AI vision model. If the model thinks the tortoise is on its back, Power Automate sends me an email with the photo attached.


<img width="1779" height="1199" alt="tortoise-alert-architecture-azure-style" src="https://github.com/user-attachments/assets/17060ade-e63c-4974-97d8-4de0df100b87" />

---

## How it works

| Step | What happens | Where |
|---|---|---|
| 1 | The script reads the tortoise photo and its settings from the `.env` file | Local PC |
| 2 | It gets an Azure access token at startup | Microsoft Entra ID |
| 3 | It sends the photo with a yes/no question: *"Is the tortoise flipped over (on its back or tipped onto its side) and unable to walk?"* | Microsoft Foundry |
| 4 | The model returns the probability that the tortoise is on its back | Microsoft Foundry |
| 5 | If the probability is **≥ 0.5**, the script copies the photo to the `TortoiseAlerts` folder in OneDrive | Local PC → OneDrive |
| 6 | The new file triggers a Power Automate flow | Power Automate |
| 7 | The flow emails me, with the photo attached | Outlook |

To avoid spamming my inbox, the script sends **at most one alert every 15 minutes**. It stores the time of the last alert in a `.last_alert` file.

---

## How I built it

### 1. Asking the model a clear question

The model doesn't simply describe the picture. The script asks it one precise question, with criteria for "true" and "false":

- **True:** the legs point up or sideways into the air, the belly shell is visible, or the tortoise is tipped over.
- **False:** the tortoise stands on its legs with its feet on the ground and the domed shell on top.

The model answers with a **probability** (0 to 1) instead of a plain yes/no, so I can choose how cautious the alert should be with `ALERT_THRESHOLD`.

### 2. Preparing the photo

Before sending the photo, `prepare_image()` makes sure it meets the model's limits:

- **Rotation:** applies the phone's rotation (EXIF), so the tortoise isn't sideways by mistake. This matters a lot when the question is "is it upside down?"
- **Size:** shrinks or enlarges the image so each side is between **280 and 1568 px**, keeping proportions. Very long or thin photos get white margins.
- **Weight:** PNG stays PNG; otherwise the image is saved as JPEG, and the quality is lowered only if the file is still over **16 MiB**.
- **Encoding:** the image is sent as Base64 in the request.

### 3. Sending the alert without an email server

The script doesn't send email itself. It just **copies the photo into a OneDrive folder**, named like:

```
ON_ITS_BACK_87pct_2026-12-01_14-32-05.jpg
```

OneDrive syncs the file to the cloud, and a **Power Automate** flow watching that folder sends the email. This keeps passwords and mail settings out of the script.

### 4. The Power Automate flow

<!-- Adjust these steps to match your flow exactly -->

1. **Trigger:** *When a file is created* (OneDrive for Business), folder `/TortoiseAlerts`
2. **Condition:** file name starts with `ON_ITS_BACK_` (this ignores the `.last_alert` file)
3. **Get file content** of the new file
4. **Send an email (V2)** to myself, with the photo as an attachment

---

## Project structure

```
.
├── tortoise_check.py      # The script
├── .env                   # Your settings (not committed)
├── .env.example           # Template for .env
├── tortoise-alert-architecture-azure-style.png
└── README.md
```

---

## Setup

### Prerequisites

- Python 3.9+
- An Azure subscription with a **Microsoft Foundry** project and a deployed vision model
- The OneDrive sync client on the PC
- A Power Automate flow (see above)
- To be signed in to Azure on the PC, for example with `az login`. The script uses `DefaultAzureCredential`, so no key is stored in the code

### 1. Install the packages

```bash
pip install requests pillow azure-identity python-dotenv
```

(The script also installs them automatically if they are missing.)

### 2. Create the `.env` file

Next to the script, create a `.env` file:

```env
FOUNDRY_PROJECT_ENDPOINT=https://<your-resource>.services.ai.azure.com/api/projects/<your-project>
MODEL_DEPLOYMENT_NAME=<your-model-deployment>
IMAGE_NAME=tortoise.jpg
# Usually set automatically by Windows when OneDrive is installed:
ONEDRIVE=C:\Users\<you>\OneDrive - <Company>
```

> ⚠️ Add `.env` to your `.gitignore`, so your settings are never pushed to GitHub.

### 3. Run it

```bash
python tortoise_check.py
```

Example output:

```
Probability the tortoise is on its back: 87.0%
Upside down! 🐢
🚨 Alert sent → ON_ITS_BACK_87pct_2026-12-01_14-32-05.jpg
```

### 4. Run it automatically (optional)

The script checks **one photo per run**. To monitor the tortoise, update the photo regularly, for example from a camera, and run the script on a schedule with Windows **Task Scheduler** (for example every 5 minutes).

---

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `ALERT_THRESHOLD` | `0.5` | Minimum probability that triggers an alert |
| `COOLDOWN_SECONDS` | `900` (15 min) | Minimum time between two alerts |
| `MIN_SIDE` / `MAX_SIDE` | `280` / `1568` px | Image size limits for the model |
| `MAX_BYTES` | 16 MiB | Maximum image weight |

---

## Limitations and ideas

- **Delay:** OneDrive sync and the flow trigger can add a few minutes before the email arrives.
- **Silent failures:** if the Azure call fails, no email is sent. A future version could send a "check failed" alert.
- **Old photo:** if the photo stops being updated, the script keeps checking the same picture. A check on the file's age would catch this.
- **Threshold:** a missed flip is worse than a false alarm, so a lower threshold (for example `0.3`) may be safer.
- **iPhone photos:** `.heic` files need the extra `pillow-heif` package.

---

## Built with

- [Python](https://www.python.org/) · Pillow · Requests · azure-identity · python-dotenv
- Microsoft Foundry
- Microsoft Entra ID
- OneDrive
- Power Automate
- Outlook
