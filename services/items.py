# In-memory storage for items
items = [
    {"id": 1, "name": "Item 1", "description": "This is item 1"},
    {"id": 2, "name": "Item 2", "description": "This is item 2"},
]


def find_item(item_id):
    return next((item for item in items if item["id"] == item_id), None)
