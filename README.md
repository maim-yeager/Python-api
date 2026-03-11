# NovaFetch — Render.com Deploy Guide

## ফাইলগুলো কী কী?
| ফাইল | কাজ |
|------|-----|
| `server.py` | Python API (yt-dlp backend) |
| `requirements.txt` | Python packages |
| `render.yaml` | Render config |
| `index.html` | Frontend (browser এ খুলবেন) |

---

## STEP 1 — GitHub এ upload করুন

1. **github.com** এ যান → Sign up/Login
2. **New Repository** বানান → নাম: `novafetch-api`
3. এই ৩টা ফাইল upload করুন:
   - `server.py`
   - `requirements.txt`
   - `render.yaml`
4. **Commit changes** চাপুন

---

## STEP 2 — Render.com এ deploy করুন

1. **render.com** এ যান → Sign up (GitHub দিয়ে)
2. Dashboard → **New +** → **Web Service**
3. আপনার GitHub repo সিলেক্ট করুন (`novafetch-api`)
4. এই settings দিন:
   - **Name:** `novafetch-api`
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn server:app --workers 2 --timeout 120 --bind 0.0.0.0:$PORT`
5. **Create Web Service** চাপুন
6. Deploy হতে ৩-৫ মিনিট লাগবে
7. Deploy শেষে একটা URL পাবেন, যেমন:
   ```
   https://novafetch-api.onrender.com
   ```

---

## STEP 3 — index.html এ URL বসান

`index.html` ফাইলটা Notepad / যেকোনো text editor এ খুলুন।

এই লাইনটা খুঁজুন:
```
const API='YOUR_RENDER_URL'
```

Replace করুন আপনার Render URL দিয়ে:
```
const API='https://novafetch-api.onrender.com'
```

Save করুন।

---

## STEP 4 — ব্যবহার করুন!

- `index.html` ফাইলটা iPhone এ Safari দিয়ে খুলুন
- অথবা যেকোনো browser এ double-click করুন
- YouTube / TikTok / Facebook লিঙ্ক paste করুন → Fetch!

---

## ⚠️ Important Notes

- **Free plan এ server "sleep" করে** যদি ১৫ মিনিট কেউ use না করে
- প্রথমবার open করলে ৩০-৬০ সেকেন্ড লাগতে পারে (wake up time)
- এরপর থেকে fast হবে
- **Free plan এ মাসে ৭৫০ ঘণ্টা free** — personal use এর জন্য যথেষ্ট

## Upgrade করতে চাইলে
Render Starter plan ($7/month) এ server সবসময় on থাকে।
