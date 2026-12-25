import os

from flask import Flask, jsonify, request, send_from_directory

from observability import setup_observability
from services.ai_agent import ai_agent_bp
from services.finq import finq_bp
from services.items import find_item, items
from services.newt_ai import newt_ai_bp

app = Flask(__name__)

# Initialize full Operations & Observability stack
setup_observability(app)

# Register blueprints for micro-services
app.register_blueprint(newt_ai_bp)
app.register_blueprint(finq_bp)
app.register_blueprint(ai_agent_bp)


@app.get("/ai/")
@app.get("/ai/assets/<filename>")
def ai_workspace(filename=None):
    path = f"assets/{filename}" if filename else "index.html"
    response = send_from_directory("web/dist", path)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'none'; img-src 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.route("/", methods=["GET"])
def home():
    return jsonify(
        {
            "message": "Welcome to the End-to-End Automation API Platform",
            "services": {
                "ai_agent": {
                    "base_url": "/api/ai-agent",
                    "endpoints": [
                        "GET /status",
                        "POST /infer",
                        "POST /sessions",
                        "GET /sessions",
                        "GET /sessions/<id>",
                        "DELETE /sessions/<id>",
                        "POST /chat",
                        "POST /documents",
                        "GET /documents",
                        "GET /documents/<id>",
                        "POST /documents/<id>/reindex",
                        "DELETE /documents/<id>",
                        "POST /search",
                    ],
                },
                "newt_ai": {
                    "base_url": "/api/newt-ai",
                    "endpoints": ["GET /status", "GET /config", "POST /config", "POST /infer"],
                },
                "finq": {
                    "base_url": "/api/finq",
                    "endpoints": ["GET /status", "GET /config", "POST /config", "POST /analyze"],
                },
                "items": {
                    "base_url": "/api/items",
                    "endpoints": ["GET /api/items", "GET /api/items/<id>", "POST /api/items"],
                },
                "observability": {
                    "base_url": "/",
                    "endpoints": [
                        "GET /metrics",
                        "GET /health",
                        "GET /healthz",
                        "GET /livez",
                        "GET /readyz",
                    ],
                },
            },
        }
    ), 200


@app.route("/api/items", methods=["GET"])
def get_items():
    return jsonify(items), 200


@app.route("/api/items/<int:item_id>", methods=["GET"])
def get_item(item_id):
    item = find_item(item_id)
    if item is None:
        return jsonify({"error": f"Item with id {item_id} not found"}), 404
    return jsonify(item), 200


@app.route("/api/items", methods=["POST"])
def create_item():
    data = request.get_json(silent=True)
    if not data or "name" not in data:
        return jsonify({"error": "Missing required field: 'name'"}), 400

    new_id = (max(item["id"] for item in items) + 1) if items else 1
    new_item = {"id": new_id, "name": data["name"], "description": data.get("description", "")}
    items.append(new_item)
    return jsonify(new_item), 201


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
