# End2EndAutomation - Simple RESTful API

A lightweight RESTful API built in Python using Flask, with full support for GET and POST operations.

## Features
- **GET `/`**: Welcome message and list of available endpoints.
- **GET `/api/items`**: Retrieve all items.
- **GET `/api/items/<id>`**: Retrieve a specific item by its ID.
- **POST `/api/items`**: Create a new item (requires JSON payload with at least `name`).

---

## How to Run

Run the application directly using Python 3 (no virtual environment required):

```bash
python3 app.py
```

The server will start on `http://127.0.0.1:5000`.

---

## Testing the API

### 1. Run Automated Unit Tests

```bash
python3 test_app.py
```

### 2. Using `curl`

- **Get all items**:
  ```bash
  curl -X GET http://127.0.0.1:5000/api/items
  ```

- **Get a single item**:
  ```bash
  curl -X GET http://127.0.0.1:5000/api/items/1
  ```

- **Create a new item (POST)**:
  ```bash
  curl -X POST http://127.0.0.1:5000/api/items \
       -H "Content-Type: application/json" \
       -d '{"name": "Item 3", "description": "This is item 3"}'
  ```
