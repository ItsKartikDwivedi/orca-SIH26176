import os
import json
import math
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

import requests
import streamlit as st
import pandas as pd

st.set_page_config(page_title="ORCA – Marine Decision Copilot", page_icon="🌊", layout="wide")

# -----------------------------
# Basic configuration
# -----------------------------
DEFAULT_LAT = 19.0760
DEFAULT_LON = 72.8777
DEFAULT_LOCATION = "Mumbai"


def geocode_city(city: str):
    """Free Open-Meteo geocoding. Returns lat/lon/name/country."""
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": city, "count": 1, "language": "en", "format": "json"}
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    results = data.get("results") or []
    if not results:
        return None
    x = results[0]
    return {
        "name": x.get("name", city),
        "country": x.get("country", ""),
        "latitude": x["latitude"],
        "longitude": x["longitude"],
    }


def fetch_weather(lat: float, lon: float) -> Dict[str, Any]:
    """Free Open-Meteo weather forecast; no API key."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,wind_gusts_10m,weather_code",
        "forecast_days": 2,
        "timezone": "auto",
    }
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    d = r.json()
    h = d["hourly"]
    now = datetime.fromisoformat(h["time"][0])
    # Find the next 06:00 local-ish slot, otherwise use first available future hour.
    target_idx = 0
    for i, ts in enumerate(h["time"]):
        t = datetime.fromisoformat(ts)
        if t.hour >= 6:
            target_idx = i
            break
    return {
        "source": "Open-Meteo",
        "time": h["time"][target_idx],
        "temperature": float(h["temperature_2m"][target_idx]),
        "rain_probability": float(h["precipitation_probability"][target_idx]),
        "wind_speed": float(h["wind_speed_10m"][target_idx]),
        "wind_gust": float(h["wind_gusts_10m"][target_idx]),
        "weather_code": int(h["weather_code"][target_idx]),
    }


def fetch_marine(lat: float, lon: float) -> Dict[str, Any]:
    """Free Open-Meteo Marine forecast; used here as prototype ocean data."""
    url = "https://marine-api.open-meteo.com/v1/marine"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "wave_height,wave_direction,wave_period,sea_surface_temperature",
        "forecast_days": 2,
        "timezone": "auto",
    }
    r = requests.get(url, params=params, timeout=10)
    r.raise_for_status()
    d = r.json()
    h = d["hourly"]
    target_idx = 0
    for i, ts in enumerate(h["time"]):
        t = datetime.fromisoformat(ts)
        if t.hour >= 6:
            target_idx = i
            break

    def val(name, default=0.0):
        v = h.get(name, [default])[target_idx]
        return float(v) if v is not None else default

    return {
        "source": "Open-Meteo Marine",
        "time": h["time"][target_idx],
        "wave_height": val("wave_height"),
        "wave_direction": val("wave_direction"),
        "wave_period": val("wave_period"),
        "sst": val("sea_surface_temperature"),
    }


def prototype_fishing(lat: float, lon: float, sst: float, wave_height: float) -> Dict[str, Any]:
    """
    Prototype fishing suitability signal.
    This is intentionally labeled as a demo heuristic, NOT an official PFZ advisory.
    """
    # A simple, explainable score around a broad demo-optimum SST and calmer sea.
    sst_score = max(0.0, 1.0 - abs(sst - 27.5) / 5.0)
    wave_score = max(0.0, 1.0 - wave_height / 3.0)
    spatial_signal = 0.08 * (math.sin(math.radians(lat * 4.0)) + math.cos(math.radians(lon * 3.0)))
    score = max(0.0, min(1.0, 0.55 * sst_score + 0.37 * wave_score + spatial_signal))
    # Demo-only chlorophyll proxy. Do not present as remotely sensed chlorophyll.
    chlorophyll_proxy = round(0.6 + 2.2 * score, 2)
    return {
        "source": "ORCA prototype heuristic",
        "suitability": round(score, 3),
        "sst": round(sst, 2),
        "chlorophyll_proxy": chlorophyll_proxy,
        "official_pfz": False,
    }


def risk_label(wind: float, gust: float, wave: float, rain: float, storm_warning: bool = False) -> str:
    points = 0
    points += 2 if wind >= 25 else 1 if wind >= 18 else 0
    points += 2 if gust >= 40 else 1 if gust >= 30 else 0
    points += 2 if wave >= 2.5 else 1 if wave >= 1.5 else 0
    points += 1 if rain >= 60 else 0
    points += 4 if storm_warning else 0
    return "HIGH" if points >= 5 else "MODERATE" if points >= 2 else "LOW"


def deterministic_reasoning(weather: Dict[str, Any], marine: Dict[str, Any], fishing: Dict[str, Any], what_if_wind: Optional[float] = None) -> Dict[str, Any]:
    wind = what_if_wind if what_if_wind is not None else weather["wind_speed"]
    gust = weather["wind_gust"]
    wave = marine["wave_height"]
    rain = weather["rain_probability"]
    risk = risk_label(wind, gust, wave, rain)
    suitability = fishing["suitability"]

    if risk == "HIGH":
        recommendation = "NOT RECOMMENDED"
        color = "🔴"
    elif suitability >= 0.68 and risk == "LOW":
        recommendation = "RECOMMENDED"
        color = "🟢"
    else:
        recommendation = "CONDITIONALLY SAFE"
        color = "🟡"

    # Conservative confidence: reward source completeness, but cap it because the fishing layer is a demo heuristic.
    base = 0.62
    if risk != "HIGH":
        base += 0.08
    if suitability >= 0.65:
        base += 0.07
    if wave < 1.5:
        base += 0.05
    confidence = min(0.82, base)

    evidence = [
        {"source": weather["source"], "finding": f"Wind {wind:.0f} km/h; rain probability {rain:.0f}%", "impact": "positive" if risk == "LOW" else "caution"},
        {"source": marine["source"], "finding": f"Wave height {wave:.1f} m; SST {marine['sst']:.1f}°C", "impact": "positive" if wave < 1.5 else "caution"},
        {"source": fishing["source"], "finding": f"Prototype suitability {suitability*100:.0f}%", "impact": "positive" if suitability >= 0.65 else "caution"},
    ]

    reasons = []
    if wind < 18:
        reasons.append("Wind remains below the prototype caution threshold.")
    else:
        reasons.append("Wind is elevated and increases operational risk.")
    if wave < 1.5:
        reasons.append("Wave height is relatively low for this demo scenario.")
    else:
        reasons.append("Wave height is above the preferred demo range.")
    if suitability >= 0.65:
        reasons.append("The prototype fishing-suitability signal is favourable.")
    else:
        reasons.append("The prototype fishing-suitability signal is only moderate.")

    return {
        "recommendation": recommendation,
        "icon": color,
        "risk": risk,
        "confidence": round(confidence, 2),
        "best_window": "06:00–09:00 (prototype recommendation)",
        "reasons": reasons,
        "evidence": evidence,
        "warning": "This is a prototype decision aid, not an official marine safety or fisheries advisory.",
    }


def get_gemini_key() -> str:
    """Read Gemini key safely from Streamlit secrets or environment variables."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key
    try:
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        return ""


def gemini_reasoning(weather: Dict[str, Any], marine: Dict[str, Any], fishing: Dict[str, Any], question: str, what_if_wind: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Optional Gemini reasoning. Falls back cleanly when no key is configured."""
    key = get_gemini_key() or st.session_state.get("gemini_key", "").strip()
    if not key:
        return None

    try:
        from google import genai
        from google.genai import types
    except Exception:
        return None

    wind = what_if_wind if what_if_wind is not None else weather["wind_speed"]
    payload = {
        "question": question,
        "weather": {**weather, "wind_speed": wind},
        "marine": marine,
        "fishing": fishing,
    }

    prompt = f"""
You are ORCA, a marine decision-support assistant prototype.
Use ONLY the supplied data. Do not invent official advisories.
The fishing suitability field is a prototype heuristic, not official PFZ data.

Return JSON with exactly these keys:
recommendation, risk, confidence, best_window, reasons, warning

recommendation must be one of: RECOMMENDED, CONDITIONALLY SAFE, NOT RECOMMENDED.
confidence must be a number between 0 and 1.
reasons must be a list of short strings.

User question: {question}
Data: {json.dumps(payload)}
"""

    try:
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json"
            ),
        )
        data = json.loads(response.text)
        data["icon"] = (
            "🟢" if data.get("recommendation") == "RECOMMENDED"
            else "🔴" if data.get("recommendation") == "NOT RECOMMENDED"
            else "🟡"
        )
        data["evidence"] = deterministic_reasoning(weather, marine, fishing, what_if_wind)["evidence"]
        return data
    except Exception:
        return None


# -----------------------------
# UI
# -----------------------------

st.markdown("# 🌊 ORCA")
st.markdown("### Ocean Reasoning & Decision Copilot")
st.caption("Prototype for internal SIH work • combines weather + marine + fishing-suitability signals into one explainable recommendation")

with st.sidebar:
    st.header("⚙️ Prototype Controls")
    city = st.text_input("Location", value=DEFAULT_LOCATION)
    use_live = st.checkbox("Use live weather/marine data", value=True)
    gemini_key = st.text_input("Optional Gemini API key", type="password", help="For deployment, prefer Streamlit Secrets instead of entering it here.")
    if gemini_key:
        st.session_state["gemini_key"] = gemini_key
    st.divider()
    st.write("**Demo scenarios**")
    scenario = st.selectbox("Scenario", ["Normal morning", "High wind", "High waves", "Favourable fishing"])

if "history" not in st.session_state:
    st.session_state.history = []

# Location
try:
    loc = geocode_city(city.strip()) if city.strip() else None
except Exception:
    loc = None
if not loc:
    loc = {"name": DEFAULT_LOCATION, "country": "India", "latitude": DEFAULT_LAT, "longitude": DEFAULT_LON}

with st.spinner("Loading marine conditions…"):
    try:
        weather = fetch_weather(loc["latitude"], loc["longitude"]) if use_live else {
            "source": "Demo weather dataset", "time": datetime.now().isoformat(), "temperature": 28,
            "rain_probability": 20, "wind_speed": 14, "wind_gust": 20, "weather_code": 0,
        }
        marine = fetch_marine(loc["latitude"], loc["longitude"]) if use_live else {
            "source": "Demo marine dataset", "time": datetime.now().isoformat(), "wave_height": 1.2,
            "wave_direction": 210, "wave_period": 7, "sst": 27.4,
        }
    except Exception as e:
        st.warning(f"Live data could not be loaded, so ORCA switched to demo data. ({e})")
        weather = {"source": "Demo weather dataset", "time": datetime.now().isoformat(), "temperature": 28, "rain_probability": 20, "wind_speed": 14, "wind_gust": 20, "weather_code": 0}
        marine = {"source": "Demo marine dataset", "time": datetime.now().isoformat(), "wave_height": 1.2, "wave_direction": 210, "wave_period": 7, "sst": 27.4}

# Apply demo scenario modifiers
if scenario == "High wind":
    weather["wind_speed"] = max(weather["wind_speed"], 28)
    weather["wind_gust"] = max(weather["wind_gust"], 42)
elif scenario == "High waves":
    marine["wave_height"] = max(marine["wave_height"], 2.7)
elif scenario == "Favourable fishing":
    marine["sst"] = 27.5
    marine["wave_height"] = min(marine["wave_height"], 1.1)

fishing = prototype_fishing(loc["latitude"], loc["longitude"], marine["sst"], marine["wave_height"])

# Top metric cards
c1, c2, c3, c4 = st.columns(4)
c1.metric("Wind", f"{weather['wind_speed']:.0f} km/h")
c2.metric("Waves", f"{marine['wave_height']:.1f} m")
c3.metric("Sea Surface Temp.", f"{marine['sst']:.1f} °C")
c4.metric("Fishing signal", f"{fishing['suitability']*100:.0f}%")

st.info("ℹ️ Prototype note: the fishing-suitability signal is a demo heuristic. It is **not** an official INCOIS/ISRO Potential Fishing Zone advisory.")

left, right = st.columns([1.35, 1])

with left:
    st.subheader("💬 Ask ORCA")
    question = st.text_input("Marine question", value=f"Is it safe to go fishing near {loc['name']} tomorrow morning?")
    ask = st.button("🚀 Ask ORCA", type="primary", use_container_width=True)
    if ask:
        ai_result = gemini_reasoning(weather, marine, fishing, question)
        result = ai_result or deterministic_reasoning(weather, marine, fishing)
        st.session_state.last_result = result
        st.session_state.history.append({"question": question, "result": result})

    result = st.session_state.get("last_result")
    if result:
        st.markdown(f"## {result.get('icon','🟡')} {result.get('recommendation','CONDITIONALLY SAFE')}")
        rc1, rc2, rc3 = st.columns(3)
        rc1.metric("Risk", result.get("risk", "MODERATE"))
        rc2.metric("Confidence", f"{float(result.get('confidence', 0.7))*100:.0f}%")
        rc3.metric("Best window", result.get("best_window", "06:00–09:00"))
        st.progress(float(result.get("confidence", 0.7)), text=f"ORCA confidence: {float(result.get('confidence', 0.7))*100:.0f}%")
        st.write("**Why?**")
        for reason in result.get("reasons", []):
            st.write("• " + reason)
        st.warning(result.get("warning", "Prototype decision aid; verify official advisories before real-world use."))

with right:
    st.subheader("🗺️ Location")
    st.map(pd.DataFrame({"lat": [loc["latitude"]], "lon": [loc["longitude"]]}), zoom=7)
    st.caption(f"{loc['name']}, {loc['country']} • {loc['latitude']:.3f}, {loc['longitude']:.3f}")

st.divider()

# Evidence panel
st.subheader("🔎 Evidence used by ORCA")
base_result = deterministic_reasoning(weather, marine, fishing)
evidence_df = pd.DataFrame(base_result["evidence"])
st.dataframe(evidence_df, use_container_width=True, hide_index=True)

# Agents / data source panels
a1, a2, a3 = st.columns(3)
with a1:
    st.markdown("### 🌤 Weather Agent")
    st.write(f"Wind: **{weather['wind_speed']:.0f} km/h**")
    st.write(f"Gust: **{weather['wind_gust']:.0f} km/h**")
    st.write(f"Rain probability: **{weather['rain_probability']:.0f}%**")
    st.caption(weather["source"])
with a2:
    st.markdown("### 🌊 Ocean Agent")
    st.write(f"Wave height: **{marine['wave_height']:.1f} m**")
    st.write(f"Wave period: **{marine['wave_period']:.1f} s**")
    st.write(f"SST: **{marine['sst']:.1f} °C**")
    st.caption(marine["source"])
with a3:
    st.markdown("### 🎣 Fishing Agent")
    st.write(f"Suitability: **{fishing['suitability']*100:.0f}%**")
    st.write(f"SST signal: **{fishing['sst']:.1f} °C**")
    st.write(f"Chlorophyll proxy: **{fishing['chlorophyll_proxy']:.2f}**")
    st.caption("Demo heuristic — replace with official EO/PFZ feed later")

st.divider()

# Scenario simulator
st.subheader("🧪 What-if Scenario Simulator")
st.caption("Change one factor and watch ORCA recompute its recommendation. This is a prototype reasoning feature.")
what_if = st.slider("What if wind speed changes to…", min_value=5, max_value=50, value=int(round(weather["wind_speed"])), step=1, format="%d km/h")
what_if_result = deterministic_reasoning(weather, marine, fishing, what_if_wind=float(what_if))
wc1, wc2, wc3 = st.columns(3)
wc1.metric("Recommendation", what_if_result["recommendation"])
wc2.metric("Risk", what_if_result["risk"])
wc3.metric("Confidence", f"{what_if_result['confidence']*100:.0f}%")

st.divider()

# Execution trace
st.subheader("🧠 ORCA Execution Trace")
trace = [
    "User query received",
    "Location resolved",
    "Weather Agent retrieved conditions",
    "Ocean Agent retrieved wave/SST conditions",
    "Fishing Agent produced prototype suitability signal",
    "Decision layer fused evidence",
    "Recommendation + confidence generated",
]
for item in trace:
    st.write("✅ " + item)

with st.expander("📦 Raw data"):
    st.json({"location": loc, "weather": weather, "marine": marine, "fishing": fishing})

st.caption("ORCA prototype • Internal SIH 2026 build • Do not use as a real-world safety advisory")
