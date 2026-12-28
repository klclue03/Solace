<p align="center">
  <img src="docs/logo.png" alt="Solace wellbeing tracker" width="320">
</p>

<p align="center">
  <strong>A calm place to check in on your wellbeing.</strong><br>
  Answer a few questions or write about your week, and Solace scores six dimensions of
  wellbeing and suggests small, research-based activities to try.
</p>

<p align="center">
  <img alt="React" src="https://img.shields.io/badge/React-19-61dafb?logo=react&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white">
  <img alt="Capacitor" src="https://img.shields.io/badge/Capacitor-iOS%20%26%20Android-119eff?logo=capacitor&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/license-Apache--2.0-561de2">
</p>

<table>
  <tr>
    <th>Light</th>
    <th>Dark</th>
    <th>Phone</th>
  </tr>
  <tr>
    <td><img src="docs/screenshot-light.jpg" alt="Progress page in light mode, with the wellbeing score and six dimension bars"></td>
    <td><img src="docs/screenshot-dark.jpg" alt="The Calm dimension page in dark mode"></td>
    <td width="22%"><img src="docs/screenshot-phone.jpg" alt="The home screen in the phone app"></td>
  </tr>
</table>

## ✨ Features

| | |
|---|---|
| 📝 **Check-ins**<br>18 quick questions, about 3 minutes, scored out of 100. | 📓 **Journal reading**<br>Write in your own words; Solace picks out the answers and you confirm each one. |
| 🧭 **Six dimensions**<br>Engagement, Calm, Giving, Active, Social and Rest, each with its own page. | 💡 **Ideas to try**<br>Small steps from a research-based library, optionally personalised by AI. |
| 📈 **Progress**<br>Your score over time, with every check-in and what changed. | 🛟 **Safety check**<br>Looks for signs someone may need help and points them to support. |
| 🐾 **Pet photos**<br>A gallery from Unsplash, or upload your own. | 📻 **Radio and a daily quote**<br>Lo-fi, piano, jazz, ambient and more while you write. |
| 🌗 **Light and dark**<br>A sunny park by day, a city at night. | 🔒 **Your data**<br>AI features are opt-in, and you can export or delete everything. |

> Solace offers small, everyday steps. It isn't medical advice or a crisis service.

## 🚀 Quick start

You'll need Python 3 and Node.js (developed with Python 3.13 and Node 26).

**1. The server** (from the project folder)

```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python3 model/encoder.py --csv data/Wellbeing_and_lifestyle_data_Kaggle.csv   # trains the scoring model, once
uvicorn api.main:app --reload --port 8000
```

**2. The app** (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173 and create an account.

### Optional extras

| What | How |
|---|---|
| **AI journal reading and personalised ideas** | Install [Ollama](https://ollama.com) and run `ollama pull qwen3.5:9b`. The server starts it for you. Without it, journals are read by the rules alone. |
| **Daily quote** | Put `API_NINJAS_KEY=your-key` in a `.env` file in the project folder ([get a key](https://api-ninjas.com)). |
| **Radio music** | Run `music/download.sh` (needs `yt-dlp`). See [music/README.md](music/README.md). |
| **Pet gallery** | Already included. To refresh it, run `UNSPLASH_ACCESS_KEY=... python3 pets/fetch_photos.py`. |

## 📱 Phone app

The same app runs on iOS and Android through [Capacitor](https://capacitorjs.com).

```bash
cd frontend
npm run dev:phone                                            # Vite, reachable on your Wi-Fi
npx cap run ios --url http://$(ipconfig getifaddr en0):5173  # live reload in the Simulator
```

For a standalone build, point it at a hosted server: `VITE_API_URL=https://your-server npm run app:build`, then `npm run app:ios` or `npm run app:android` to open it in Xcode or Android Studio.

## 🛠️ How it's built

| Part | Folder | Made with |
|---|---|---|
| App | [`frontend/`](frontend) | React, Vite, Capacitor |
| Server | [`api/`](api) | FastAPI, SQLite |
| Scoring and journal reading | [`model/`](model) | A trained wellbeing model, spaCy rules, Ollama, a sentence-embedding safety check |
| Tests | [`test_cases/`](test_cases) | Plain Python scripts |

## 🧪 Tests

```bash
python3 test_cases/run_api_tests.py      # the API, end to end
python3 test_cases/run_journal_tests.py  # journal reading
python3 test_cases/run_safety_tests.py   # the safety check
```

## 🙏 Credits

Pet photos are from [Unsplash](https://unsplash.com) and credited to each photographer in the app. Daily quotes come from [API Ninjas](https://api-ninjas.com/api/quotes). Radio music is public domain or Creative Commons; sources are listed in [music/README.md](music/README.md).

## 📄 License

[Apache 2.0](LICENSE)
