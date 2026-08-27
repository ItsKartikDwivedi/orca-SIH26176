# ORCA – Marine Decision Copilot (Internal Prototype)

This is a beginner-friendly SIH 2026 prototype for **SIH26176 – ORCA Marine EcOsystem Reasoning with Collaborative Agents**.

## What this prototype demonstrates

- Natural-language marine question
- Location search
- Live weather data (Open-Meteo, no key)
- Live marine forecast data (Open-Meteo Marine, no key)
- Prototype fishing-suitability agent (demo heuristic, not official PFZ)
- Evidence table
- Risk + confidence
- Map
- What-if wind simulation
- Execution trace
- Optional Gemini-powered natural-language reasoning

## 1. Install Python

Install Python 3.11 or newer.

Check it:

```bash
python --version
```

## 2. Open this folder in VS Code

Open the `orca_prototype` folder.

## 3. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
```

If PowerShell blocks activation, use Command Prompt:

```bat
.venv\\Scripts\\activate.bat
```

## 4. Install the packages

```bash
pip install -r requirements.txt
```

## 5. Run ORCA

```bash
streamlit run app.py
```

Your browser should open automatically. If not, copy the URL shown in the terminal, usually:

`http://localhost:8501`

## 6. Optional: add Gemini

The app works without Gemini. If you want AI-generated wording, set a Gemini API key as an environment variable.

PowerShell:

```powershell
$env:GEMINI_API_KEY="YOUR_KEY_HERE"
streamlit run app.py
```

The prototype uses Gemini only for the final reasoning wording. The data/evidence calculation remains deterministic so the demo does not depend on a model inventing numbers.

## 7. 3-minute demo

1. Set location to `Mumbai`.
2. Leave `Use live weather/marine data` enabled.
3. Ask: `Is it safe to go fishing near Mumbai tomorrow morning?`
4. Click **Ask ORCA**.
5. Show the recommendation, confidence and evidence.
6. Open **What-if Scenario Simulator**.
7. Increase wind to 30–40 km/h and show the recommendation becoming more cautious.
8. Show the execution trace.

## Important honesty rule

Do **not** claim the current prototype is an official INCOIS/ISRO fishing advisory system. The fishing-suitability component is a clearly labeled demo heuristic. For the next version, replace it with official/public EO/PFZ datasets and add source timestamps and validation.

## Suggested next upgrades

- Replace the fishing heuristic with official INCOIS PFZ / suitable EO data.
- Add chlorophyll and SST map layers.
- Add real tide data.
- Add a source freshness indicator.
- Add multi-agent query routing.
- Add Hindi/Marathi voice input.
- Add a downloadable decision report.
- Add scenario comparison: 06:00 vs 09:00 vs 12:00.
