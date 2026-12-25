import math
import operator
import re
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from observability.metrics import HTTP_ACTIVE_REQUESTS, HTTP_REQUESTS_TOTAL
from services.items import find_item, items


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Calculation(Arguments):
    operation: Literal["add", "subtract", "multiply", "divide"]
    a: float
    b: float


class Clock(Arguments):
    timezone: str = Field(default="UTC", max_length=64, pattern=r"^[a-zA-Z0-9_+/-]+$")


class Lookup(Arguments):
    item_id: int = Field(gt=0, le=2**63 - 1)


class Listing(Arguments):
    limit: int = Field(default=10, ge=1, le=20)


def calculator(operation, a, b):
    operations = {
        "add": operator.add,
        "subtract": operator.sub,
        "multiply": operator.mul,
        "divide": operator.truediv,
    }
    if operation == "divide" and not b:
        raise ValueError
    value = operations[operation](a, b)
    if not math.isfinite(value):
        raise ValueError
    return {"value": value}


def current_datetime(timezone):
    try:
        now = datetime.now(ZoneInfo(timezone))
    except (ZoneInfoNotFoundError, OSError) as exc:
        raise ValueError from exc
    return {"timezone": timezone, "datetime": now.isoformat(timespec="seconds")}


def public_text(value):
    if not isinstance(value, str):
        return ""
    text = "".join(c for c in value[:200] if c.isprintable())
    if re.search(r"(?i)bearer\s|password|secret|api[ _-]?key|token|https?://", text):
        return "[redacted]"
    return text


def public_item(item):
    return {
        "id": item["id"],
        "name": public_text(item["name"]),
        "description": public_text(item["description"]),
    }


def get_item(item_id):
    item = find_item(item_id)
    if item is None:
        raise LookupError
    return public_item(item)


def list_items(limit):
    return {"items": [public_item(item) for item in items[:limit]], "total": len(items)}


def selected_metrics():
    total = sum(
        sample.value
        for family in HTTP_REQUESTS_TOTAL.collect()
        for sample in family.samples
        if sample.name == "http_requests_total"
    )
    active = HTTP_ACTIVE_REQUESTS.collect()[0].samples[0].value
    return {"http_requests_total": total, "http_requests_in_progress": active}
