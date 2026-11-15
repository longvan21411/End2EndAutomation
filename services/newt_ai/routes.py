import json
import os

from flask import Blueprint, jsonify, request

newt_ai_bp = Blueprint("newt_ai", __name__, url_prefix="/api/newt-ai")
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(config_data):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2)


@newt_ai_bp.route("/status", methods=["GET"])
def status():
    config = load_config()
    return jsonify(
        {
            "status": "online",
            "service": config.get("service_name", "Newt AI"),
            "version": config.get("version", "unknown"),
        }
    ), 200


@newt_ai_bp.route("/config", methods=["GET"])
def get_config():
    return jsonify(load_config()), 200


@newt_ai_bp.route("/config", methods=["POST"])
def update_config():
    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON configuration payload"}), 400

    config = load_config()
    config.update(data)
    save_config(config)
    return jsonify({"message": "Configuration updated successfully", "config": config}), 200


@newt_ai_bp.route("/infer", methods=["POST"])
def infer():
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt")
    if not prompt:
        return jsonify({"error": "Field 'prompt' is required"}), 400

    config = load_config()
    model_used = config.get("model", "default")

    # Record observability business metric
    try:
        from observability.metrics import NEWT_AI_INFERENCES_TOTAL

        NEWT_AI_INFERENCES_TOTAL.labels(model=model_used).inc()
    except Exception:
        pass

    result = {
        "service": "Newt AI",
        "model_used": model_used,
        "temperature": config.get("temperature", 0.7),
        "prompt": prompt,
        "response": f"[Newt AI Response for: '{prompt}']",
    }
    return jsonify(result), 200
