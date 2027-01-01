import json
import os

from flask import Blueprint, jsonify, request

finq_bp = Blueprint("finq", __name__, url_prefix="/api/finq")
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(config_data):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2)


@finq_bp.route("/status", methods=["GET"])
def status():
    config = load_config()
    return jsonify(
        {
            "status": "online",
            "service": config.get("service_name", "FinQ"),
            "version": config.get("version", "unknown"),
        }
    ), 200


@finq_bp.route("/config", methods=["GET"])
def get_config():
    return jsonify(load_config()), 200


@finq_bp.route("/config", methods=["POST"])
def update_config():
    data = request.get_json(silent=True)
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON configuration payload"}), 400

    config = load_config()
    config.update(data)
    save_config(config)
    return jsonify({"message": "FinQ configuration updated successfully", "config": config}), 200


@finq_bp.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(silent=True) or {}
    asset = data.get("asset")
    amount = data.get("amount")
    if not asset or amount is None:
        return jsonify({"error": "Fields 'asset' and 'amount' are required"}), 400

    config = load_config()
    supported = config.get("supported_assets", [])
    if asset.upper() not in supported:
        return jsonify(
            {"error": f"Asset '{asset}' is not supported. Supported assets: {supported}"}
        ), 400

    risk_threshold = config.get("risk_tolerance_threshold", 0.1)
    recommendation = "PROCEED" if 0.08 <= risk_threshold else "REVIEW"

    # Record observability business metric
    try:
        from observability.metrics import FINQ_ANALYSES_TOTAL

        FINQ_ANALYSES_TOTAL.labels(asset=asset.upper(), recommendation=recommendation).inc()
    except Exception:
        pass

    analysis = {
        "service": "FinQ",
        "asset": asset.upper(),
        "amount": amount,
        "currency": config.get("default_currency", "USD"),
        "estimated_risk_score": 0.08,
        "risk_acceptable": 0.08 <= risk_threshold,
        "recommendation": recommendation,
    }
    return jsonify(analysis), 200
