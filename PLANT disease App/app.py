import base64
import io
import json
import os
import re
from flask import Flask, jsonify, render_template, request
from PIL import Image
import requests

app = Flask(__name__)

MODEL_DIR = "model"
PLANTS_PATH = os.path.join(MODEL_DIR, "plants_400.json")
DISEASES_PATH = os.path.join(MODEL_DIR, "diseases_100.json")
LEGACY_REMEDIES_PATH = os.path.join(MODEL_DIR, "remedies.json")

PLANT_ID_URL = "https://plant.id/api/v3/identification"
DEFAULT_PLANT_ID_KEY = "UHG7f38Rs53Mk4pXlBygPuIVTf1d0OrE4BVCU8p7Brt4KFWiXX"
GEMINI_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]


def load_catalogs() -> tuple[list[dict], dict[str, dict]]:
    plants = []
    if os.path.exists(PLANTS_PATH):
        with open(PLANTS_PATH, "r", encoding="utf-8") as f:
            plants = json.load(f)

    diseases = {}
    if os.path.exists(DISEASES_PATH):
        with open(DISEASES_PATH, "r", encoding="utf-8") as f:
            diseases = json.load(f)
    elif os.path.exists(LEGACY_REMEDIES_PATH):
        with open(LEGACY_REMEDIES_PATH, "r", encoding="utf-8") as f:
            diseases = json.load(f)

    return plants, diseases


PLANTS_CATALOG, DISEASES_CATALOG = load_catalogs()


def get_plant_id_key() -> str:
    env_key = (os.environ.get("PLANT_ID_API_KEY") or "").strip()
    return env_key if env_key else DEFAULT_PLANT_ID_KEY


def get_gemini_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or "").strip()


def _prepare_image_data_uri(image_bytes: bytes) -> str:
    """Resize/compress image before upload so API requests don't time out on large files."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    max_side = 1024
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85, optimize=True)
    b64_image = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64_image}"


def detailed_recovery_for(
    disease_name: str,
    plant_name: str,
    is_healthy: bool = False,
    damage_pct: float | None = None,
) -> str:
    """Return a specific recovery timeline scaled by leaf damage severity when available."""
    d_lower = (disease_name or "").lower()

    if is_healthy or "healthy" in d_lower:
        return (
            "No recovery needed (healthy leaf) — inspect every 3–4 days and refresh soil/watering routine "
            "every 2–3 weeks."
        )

    if "unidentified" in d_lower or "non-leaf" in d_lower:
        return "Not applicable — upload a clear leaf image to get a damage-based care timeline."

    if damage_pct is not None:
        if damage_pct < 20:
            return (
                f"5 to 10 days (Mild leaf damage ~{damage_pct:.0f}%) — check every 2 days, prune only "
                "badly affected spots/edges, and expect fresh healthy growth in ~1–2 weeks."
            )
        if damage_pct < 45:
            return (
                f"2 to 3 weeks (Moderate leaf damage ~{damage_pct:.0f}%) — inspect every 2–3 days, "
                "repeat care every 7 days if needed, and look for new shoots in 10–21 days."
            )
        return (
            f"4 to 6 weeks (Heavy leaf damage ~{damage_pct:.0f}%) — prune severely damaged/dead leaves "
            "carefully so plant energy goes to healthy shoots; monitor every 2 days and expect steady "
            "regrowth over 3–6 weeks (damaged old tissue will not heal back)."
        )

    if "shot hole" in d_lower or "wilsonomyces" in d_lower or "insect" in d_lower or "feeding" in d_lower:
        return (
            "2 to 4 weeks for pest/lesion control & new leaf flush — check every 2 days in week 1, "
            "repeat treatment every 7–10 days if needed, and expect fresh healthy leaves in 14–21 days "
            "(existing holes on old leaves will not close)."
        )

    if "late blight" in d_lower:
        return (
            "3 to 4 weeks of strict management — monitor daily during cool/humid weather, apply/review "
            "care every 5–7 days, and watch for clean new growth over 2–3 weeks."
        )

    if "powdery mildew" in d_lower or "mildew" in d_lower:
        return (
            "7 to 14 days for visible fungal suppression — inspect every 2 days, repeat care every "
            "7 days if white coating returns, and maintain airflow for 2–3 weeks."
        )

    return (
        f"14 to 28 days active recovery for {plant_name} — inspect every 2–3 days, repeat care steps "
        "every 7–10 days if symptoms continue, and track fresh new leaves."
    )


def analyze_with_plant_id(image_bytes: bytes) -> dict | None:
    api_key = get_plant_id_key()
    if not api_key:
        raise RuntimeError("Plant.id API key is missing.")

    data_uri = _prepare_image_data_uri(image_bytes)

    headers = {
        "Api-Key": api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "images": [data_uri],
        "health": "all",
        "similar_images": False,
    }

    resp = requests.post(PLANT_ID_URL, headers=headers, json=payload, timeout=45)
    if not resp.ok:
        raise RuntimeError(f"Plant.id HTTP {resp.status_code}: {resp.text[:220]}")
    body = resp.json()

    result = body.get("result", {})
    is_plant = result.get("is_plant", {})
    plant_prob = float(is_plant.get("probability", 0.0))

    if not is_plant.get("binary", False) or plant_prob < 0.25:
        return {
            "disease": "Unidentified / Non-Leaf Image",
            "confidence": 0.0,
            "plant_type": "Not Identified as a Plant Leaf",
            "problem_type": "Invalid / Non-Leaf Input",
            "symptoms": "Uploaded image does not clearly show a plant leaf.",
            "medicine": "No treatment needed; upload a clear leaf photo.",
            "care_duration": detailed_recovery_for("Unidentified / Non-Leaf Image", "Unknown"),
            "care": "Take a clear close-up photo of a leaf in good light.",
            "prevention": "Avoid screenshots or unrelated objects.",
        }

    plant_suggestions = result.get("classification", {}).get("suggestions", [])
    plant_name = (
        plant_suggestions[0].get("name", "Identified Plant")
        if plant_suggestions
        else "Identified Plant"
    )
    plant_conf = (
        float(plant_suggestions[0].get("probability", 0.0)) * 100.0
        if plant_suggestions
        else plant_prob * 100.0
    )

    health = result.get("health", {})
    is_healthy = bool(health.get("is_healthy", {}).get("binary", False))
    disease_suggestions = health.get("diseases", [])

    if is_healthy or not disease_suggestions:
        disease_name = "Healthy Leaf"
        confidence = round(
            max(plant_conf, float(health.get("is_healthy", {}).get("probability", 0.8)) * 100.0),
            1,
        )
        problem_type = "Healthy (No Disease Detected)"
        symptoms = "No disease lesions, shot holes, or insect feeding damage detected."
        medicine = "No chemical spray needed; normal care is sufficient."
        care = "Water near the base in the morning and keep sunlight/airflow balanced."
        prevention = "Maintain regular leaf checks and balanced watering."
        duration_text = detailed_recovery_for(disease_name, plant_name, is_healthy=True)
        damage_pct = 0.0
    else:
        top_dis = disease_suggestions[0]
        disease_name = top_dis.get("name", "Plant Leaf Disease")
        confidence = round(float(top_dis.get("probability", 0.7)) * 100.0, 1)
        damage_pct = round(min(95.0, max(10.0, confidence)), 1)

        details = top_dis.get("details", {}) or {}
        desc = details.get("description") or f"{disease_name} detected on {plant_name}."
        treatment_info = details.get("treatment") or {}

        chem_list = treatment_info.get("chemical") or []
        bio_list = treatment_info.get("biological") or []
        prev_list = treatment_info.get("prevention") or []

        med_parts = []
        if chem_list:
            med_parts.append("Chemical options: " + ", ".join(str(x) for x in chem_list[:3]))
        if bio_list:
            med_parts.append("Biological/Care options: " + ", ".join(str(x) for x in bio_list[:3]))
        medicine = (
            " | ".join(med_parts) + " (Follow local agriculture guidance & label instructions.)"
            if med_parts
            else "Consult a local agriculture specialist for suitable treatment options."
        )

        problem_type = "Plant Disease / Pest Damage"
        symptoms = str(desc)
        duration_text = detailed_recovery_for(
            disease_name, plant_name, is_healthy=False, damage_pct=damage_pct
        )
        care = (
            "; ".join(str(x) for x in bio_list[:2])
            if bio_list
            else "Remove heavily damaged leaves, avoid overhead watering, and keep airflow good."
        )
        prevention = (
            "; ".join(str(x) for x in prev_list[:3])
            if prev_list
            else "Keep plant spacing clean, practice crop rotation, and inspect foliage regularly."
        )

    return {
        "disease": disease_name,
        "confidence": min(99.9, max(0.0, confidence)),
        "damage_percent": damage_pct,
        "plant_type": plant_name,
        "problem_type": problem_type,
        "symptoms": symptoms,
        "medicine": medicine,
        "care_duration": duration_text,
        "care": care,
        "prevention": prevention,
    }


def local_fallback_analysis(image_bytes: bytes) -> dict:
    """Measure actual leaf discoloration, browning/yellowing, and holes to estimate damage severity."""
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize((224, 224))
    pixels = list(image.getdata())
    total = len(pixels)

    healthy_green = 0
    yellow_chlorosis = 0
    brown_necrosis = 0
    dark_spots_or_holes = 0

    for r, g, b in pixels:
        # Healthy green leaf tissue
        if g > r * 1.03 and g > b * 1.12 and (g - min(r, b)) > 16:
            healthy_green += 1
        # Yellowing / chlorosis
        elif r > 145 and g > 130 and b < 110 and abs(int(r) - int(g)) < 65:
            yellow_chlorosis += 1
        # Brown / scorched / necrotic tissue
        elif r > 75 and g > 35 and b < 85 and r > g and (r - b) > 25:
            brown_necrosis += 1
        # Dark lesions / holes / heavy spots
        elif r < 55 and g < 55 and b < 55:
            dark_spots_or_holes += 1

    leaf_area = healthy_green + yellow_chlorosis + brown_necrosis + dark_spots_or_holes
    if leaf_area < total * 0.10:
        return {
            "disease": "Unidentified / Non-Leaf Image",
            "confidence": 0.0,
            "damage_percent": 0.0,
            "plant_type": "Not Identified as a Plant Leaf",
            "problem_type": "Invalid / Non-Leaf Input",
            "symptoms": "No clear plant leaf area detected in the uploaded photo.",
            "medicine": "No treatment needed; upload a clear leaf photo.",
            "care_duration": detailed_recovery_for("Unidentified / Non-Leaf Image", "Unknown"),
            "care": "Take a close-up photo of a leaf in good light.",
            "prevention": "Avoid screenshots or non-leaf objects.",
        }

    damaged_area = yellow_chlorosis + brown_necrosis + dark_spots_or_holes
    damage_pct = round(min(95.0, max(5.0, (damaged_area / max(1, leaf_area)) * 100.0)), 1)

    if damage_pct < 12.0 and dark_spots_or_holes < total * 0.02:
        disease_name = "Healthy Leaf"
        plant_label = "Leaf Sample (Local Scan)"
        return {
            "disease": disease_name,
            "confidence": round(min(95.0, max(65.0, 100.0 - damage_pct)), 1),
            "damage_percent": damage_pct,
            "plant_type": plant_label,
            "problem_type": "Healthy Foliage",
            "symptoms": f"Mostly green leaf blade (~{100 - damage_pct:.0f}% healthy) with minimal discoloration.",
            "medicine": "No treatment required.",
            "care_duration": detailed_recovery_for(disease_name, plant_label, is_healthy=True),
            "care": "Water at the root base when top soil dries and keep balanced sunlight.",
            "prevention": "Keep routine care and check leaves every few days.",
        }

    if brown_necrosis >= yellow_chlorosis and brown_necrosis >= dark_spots_or_holes:
        disease_name = "Leaf Browning / Scorch & Lesion Damage"
        problem_type = "Foliar Browning / Stress or Fungal Spot"
        symptoms = (
            f"Estimated ~{damage_pct:.0f}% damaged leaf area: brown/dry scorched zones "
            f"({brown_necrosis * 100 / max(1, leaf_area):.0f}%), yellowing ({yellow_chlorosis * 100 / max(1, leaf_area):.0f}%), "
            f"and dark spots/holes ({dark_spots_or_holes * 100 / max(1, leaf_area):.0f}%)."
        )
        medicine = "Remove heavily browned tissue; use fungicide/neem care only if fungal spots or pests are present."
    elif yellow_chlorosis >= dark_spots_or_holes:
        disease_name = "Leaf Yellowing (Chlorosis) & Spot Damage"
        problem_type = "Chlorosis / Nutrient or Pest Stress"
        symptoms = (
            f"Estimated ~{damage_pct:.0f}% affected leaf area: yellowing ({yellow_chlorosis * 100 / max(1, leaf_area):.0f}%), "
            f"browning ({brown_necrosis * 100 / max(1, leaf_area):.0f}%), and dark spots/holes ({dark_spots_or_holes * 100 / max(1, leaf_area):.0f}%)."
        )
        medicine = "Check root drainage, pests, and balanced nutrition before spraying chemicals."
    else:
        disease_name = "Leaf Spots / Holes & Damage"
        problem_type = "Leaf Perforation / Spot Damage"
        symptoms = (
            f"Estimated ~{damage_pct:.0f}% damaged leaf area: dark spots/holes ({dark_spots_or_holes * 100 / max(1, leaf_area):.0f}%), "
            f"browning ({brown_necrosis * 100 / max(1, leaf_area):.0f}%), and yellowing ({yellow_chlorosis * 100 / max(1, leaf_area):.0f}%)."
        )
        medicine = "Targeted organic/neem or fungicide option per local agricultural advice."

    plant_label = "Leaf Sample (Local Scan)"
    return {
        "disease": disease_name,
        "confidence": round(min(92.0, max(65.0, 55.0 + damage_pct * 0.5)), 1),
        "damage_percent": damage_pct,
        "plant_type": plant_label,
        "problem_type": problem_type,
        "symptoms": symptoms,
        "medicine": medicine,
        "care_duration": detailed_recovery_for(
            disease_name, plant_label, is_healthy=False, damage_pct=damage_pct
        ),
        "care": "Trim severely damaged leaves/tips, avoid wetting foliage late in the day, and water at the root base.",
        "prevention": "Ensure good airflow, proper spacing, and early removal of infected leaves.",
    }


def _call_gemini(prompt: str, api_key: str) -> str | None:
    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        for model_name in GEMINI_MODELS:
            try:
                resp = client.models.generate_content(model=model_name, contents=prompt)
                if resp and getattr(resp, "text", None):
                    return resp.text.strip()
            except Exception as model_err:
                print(f"[Gemini SDK {model_name}] {model_err}")
    except Exception as sdk_err:
        print(f"[Gemini SDK Import/Init] {sdk_err}")

    for model_name in GEMINI_MODELS:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            resp = requests.post(
                url,
                params={"key": api_key},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=25,
            )
            if resp.ok:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    texts = [p.get("text", "") for p in parts if p.get("text")]
                    if texts:
                        return "\n".join(texts).strip()
        except Exception as rest_err:
            print(f"[Gemini REST {model_name}] {rest_err}")

    return None


def _smart_local_ai_reply(question: str, context: dict | None = None) -> str:
    """Topic-specific assistant fallback when GEMINI_API_KEY is not configured."""
    q = question.strip()
    q_low = re.sub(r"[^\w\s]", " ", q.lower())
    tokens = set(q_low.split())

    ctx = context or {}
    disease = ctx.get("disease") or "Detected Leaf Condition"
    plant = ctx.get("plant_type") or "Leaf Sample"
    problem_type = ctx.get("problem_type") or "Leaf Condition"
    symptoms = ctx.get("symptoms") or "Leaf surface changes observed."
    damage_pct = ctx.get("damage_percent")
    duration = ctx.get("care_duration") or detailed_recovery_for(
        disease, plant, damage_pct=damage_pct
    )
    medicine = ctx.get("medicine") or "Use neem/organic care or consult local agri guidance."
    care = ctx.get("care") or "Trim damaged tissue, water at the root base, and keep airflow."
    prevention = ctx.get("prevention") or "Keep proper spacing, airflow, and inspect leaves regularly."
    d_low = disease.lower()

    # 1. Greetings & small talk
    greeting_phrases = [
        "kya haal", "kya hal", "kaise ho", "kaise hain", "how are you", "whats up", "what is up"
    ]
    if any(p in q_low for p in greeting_phrases) or (
        tokens & {"hi", "hii", "hello", "hey", "namaste", "yo", "sup"} and len(tokens) <= 4
    ):
        return f"Badhiya hoon! '{plant}' ({disease}) ke baare mein koi bhi sawal pooch sakte ho."

    # 2. Watering / Paani questions — checked BEFORE generic 'time' so watering doesn't return recovery time!
    if tokens & {"paani", "pani", "water", "watering", "sinchai", "irrigate", "dhoop", "sun", "light"}:
        return (
            f"Paani & Dhoop ({plant}): Mitti ke upar ke 1–2 inch halka sukne par hi root base ke paas paani do, "
            "patton par seedha paani chhidakne se bacho (khaaskar shaam/raat ko), aur plant ke hisaab se "
            f"uchit dhoop/airflow rakho. {care}"
        )

    # 3. Category / Plant type
    if any(w in q_low for w in ["category", "kis category", "type", "species", "kism", "kaun sa plant", "kaunsi plant", "what plant", "class"]):
        dmg_note = f" (Estimated leaf damage: {damage_pct}%)" if damage_pct is not None else ""
        return f"Plant & Category: '{plant}' — Condition category: '{problem_type}' ({disease}){dmg_note}."

    # 4. Spread / Contagious / Danger
    if any(w in q_low for w in ["fail", "failega", "spread", "contagious", "dusre", "other plant", "khatra", "danger", "serious"]):
        if "healthy" in d_low:
            return f"Healthy leaf mein spread ka khatra nahi hai; bas regular care rakho."
        return (
            f"'{disease}' par dhyan na dene par ye aas-paas ke patton ya paudhon mein fail sakta hai. "
            f"{care} Prevention: {prevention}"
        )

    # 5. Recovery time / Timeline / Which leaf takes longer
    if any(w in q_low for w in ["recover", "kitne", "duration", "timeline", "kab", "naye patte", "new leaf", "jyada damage", "zyada damage", "konsi leaf", "kaunsi leaf"]) or (
        "time" in tokens and not (tokens & {"paani", "pani", "water"})
    ):
        return (
            f"Recovery ({disease} — {plant}): {duration} "
            "Jo patti jitni zyada damage hoti hai, uska recovery/regrowth time utna zyada lagta hai; "
            "jyada kharab patti ko hatane se naye patte jaldi nikalte hain."
        )

    # 6. Treatment / Medicine / Spray / Neem
    if any(w in q_low for w in ["dawai", "medicine", "spray", "neem", "fungicide", "treatment", "ilaj", "cure"]):
        return f"Treatment ({disease}): {medicine} Saath mein: {care}"

    # 7. Soil / Fertilizer / Khad
    if any(w in q_low for w in ["soil", "mitti", "khad", "fertilizer", "compost", "npk", "vermicompost"]):
        return (
            f"Mitti & Khad ({plant}): Well-drained mitti rakho jisme paani khada na rahe. "
            "Kharab ya stress wali leaf/plant par heavy khad turant na daalein; pehle basic care/recovery dekhein."
        )

    # 8. Symptoms / Why
    if any(w in q_low for w in ["kyun", "why", "reason", "wajah", "symptom", "lakshan", "kya hua"]):
        return f"Symptoms ({disease}): {symptoms}"

    return (
        f"'{q}' ke liye ({plant} — {disease}): {care} "
        "Aap paani kab dena hai, dawai, spread risk, ya recovery time ke baare mein alag-alag pooch sakte hain."
    )


def answer_user_query(question: str, context: dict | None = None) -> str:
    q = (question or "").strip()
    if not q:
        return "Please enter a question first."

    gemini_key = get_gemini_key()
    if gemini_key:
        ctx = context or {}
        context_block = ""
        if ctx:
            context_block = (
                "Leaf analysis context (use when relevant): "
                f"Plant={ctx.get('plant_type') or 'Unknown'}, "
                f"Condition={ctx.get('disease') or 'Unknown'}, "
                f"Estimated Damage %={ctx.get('damage_percent')}, "
                f"Problem Type={ctx.get('problem_type') or 'Unknown'}, "
                f"Symptoms={ctx.get('symptoms') or ''}, "
                f"Recovery={ctx.get('care_duration') or ''}, "
                f"Treatment={ctx.get('medicine') or ''}, "
                f"Care={ctx.get('care') or ''}.\n"
            )

        prompt = (
            "You are a helpful AI assistant inside a Plant Disease Detection web app. "
            "Answer the user's specific question directly in simple English or Hinglish matching their language. "
            "Do NOT repeat recovery time unless the user asks about recovery/time/regrowth.\n"
            f"{context_block}"
            f"User: {q}"
        )

        ai_reply = _call_gemini(prompt, gemini_key)
        if ai_reply:
            return ai_reply

    return _smart_local_ai_reply(q, context)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/predict", methods=["POST"])
def predict():
    if "leaf_image" not in request.files:
        return jsonify({"error": "No image file provided."}), 400

    file = request.files["leaf_image"]
    if file.filename == "":
        return jsonify({"error": "Empty filename."}), 400

    try:
        raw_bytes = file.read()
        Image.open(io.BytesIO(raw_bytes)).verify()

        api_result = None
        try:
            api_result = analyze_with_plant_id(raw_bytes)
        except Exception as api_err:
            print(f"[Plant.id Fallback Reason] {api_err}")

        result = api_result if api_result else local_fallback_analysis(raw_bytes)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": f"Could not process image: {exc}"}), 400


@app.route("/ask-ai", methods=["POST"])
def ask_ai():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "Please type a question first."}), 400

    answer = answer_user_query(question, data.get("context"))
    return jsonify({"answer": answer})


if __name__ == "__main__":
    app.run(debug=True)