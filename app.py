from flask import Flask, jsonify, request

app = Flask(__name__)

# In-memory storage for items
items = [
    {"id": 1, "name": "Item 1", "description": "This is item 1"},
    {"id": 2, "name": "Item 2", "description": "This is item 2"},
]

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Welcome to the RESTful API",
        "endpoints": {
            "GET /api/items": "Retrieve all items",
            "GET /api/items/<id>": "Retrieve a specific item",
            "POST /api/items": "Create a new item"
        }
    }), 200

@app.route("/api/items", methods=["GET"])
def get_items():
    return jsonify(items), 200

@app.route("/api/items/<int:item_id>", methods=["GET"])
def get_item(item_id):
    item = next((item for item in items if item["id"] == item_id), None)
    if item is None:
        return jsonify({"error": f"Item with id {item_id} not found"}), 404
    return jsonify(item), 200

@app.route("/api/items", methods=["POST"])
def create_item():
    data = request.get_json(silent=True)
    if not data or "name" not in data:
        return jsonify({"error": "Missing required field: 'name'"}), 400

    new_id = (max(item["id"] for item in items) + 1) if items else 1
    new_item = {
        "id": new_id,
        "name": data["name"],
        "description": data.get("description", "")
    }
    items.append(new_item)
    return jsonify(new_item), 201

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
