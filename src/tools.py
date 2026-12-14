"""Các tool đọc dữ liệu giả JSON cho LeaBear Helpdesk Agent."""

import json
import re
from pathlib import Path

from .llm_client import tool_schema

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

_LETTER_SIZES = {"XS", "S", "M", "L", "XL", "XXL", "FREE SIZE", "FREESIZE"}
_STOP_WORDS = {"giày", "giay", "đôi", "doi", "mẫu", "mau", "sản", "phẩm", "size", "cỡ"}


def _load_json(filename: str):
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


def _normalize_order_id(order_id) -> str:
    raw = str(order_id or "").strip().upper()
    cleaned = re.sub(r"[\s#-]+", "", raw)
    return f"LB{cleaned}" if cleaned.isdigit() else cleaned


def _normalize_size(size) -> str:
    raw = str(size or "").strip().upper()
    if not raw or raw in _LETTER_SIZES:
        return raw
    match = re.fullmatch(r"(?:SIZE\s*)?(?:EU\s*)?(\d+(?:\.\d+)?)", raw)
    return f"EU {match.group(1)}" if match else raw


def get_order(order_id: str) -> dict:
    """Tra cứu thông tin đơn hàng từ data/orders.json theo mã đơn (vd: LB1024)."""
    orders = _load_json("orders.json")
    key = _normalize_order_id(order_id)
    if not key or key not in orders:
        return {
            "found": False,
            "order_id": key,
            "message": f"Không tìm thấy đơn hàng '{key}' trong hệ thống.",
        }
    return {"found": True, "order": orders[key]}


def check_inventory(product_name: str, size: str | None = None) -> dict:
    """Tra cứu tồn kho sản phẩm từ data/inventory.json theo tên sản phẩm và size (tuỳ chọn)."""
    inventory = _load_json("inventory.json")
    query = str(product_name or "").strip().lower()
    if not query:
        return {
            "found": False,
            "query": product_name,
            "message": "Vui lòng cung cấp tên sản phẩm hoặc mã SKU cần kiểm tra.",
        }

    size_query = _normalize_size(size)
    matches = [
        item
        for item in inventory
        if query in item["name"].lower()
        or query in item["sku"].lower()
        or item["name"].lower() in query
    ]
    if not matches:
        tokens = [
            tok
            for tok in re.split(r"[\s,/-]+", query)
            if tok and tok not in _STOP_WORDS
        ]
        if tokens:
            matches = [
                item
                for item in inventory
                if all(tok in f"{item['name']} {item['sku']}".lower() for tok in tokens)
            ]

    if not matches:
        return {
            "found": False,
            "query": product_name,
            "message": f"Không tìm thấy sản phẩm khớp với '{product_name}'.",
        }

    results = []
    for item in matches:
        entry = {
            "sku": item["sku"],
            "name": item["name"],
            "color": item["color"],
            "price_vnd": item["price_vnd"],
            "warehouse": item["warehouse"],
        }
        if size_query:
            qty = item["stock_by_size"].get(size_query, 0)
            entry["requested_size"] = size_query
            entry["stock"] = qty
            entry["available"] = qty > 0
        else:
            entry["stock_by_size"] = item["stock_by_size"]
        results.append(entry)

    return {"found": True, "results": results}


TOOLS = {
    "get_order": get_order,
    "check_inventory": check_inventory,
}

SCHEMAS = [
    tool_schema(
        "get_order",
        "Tra cứu trạng thái, sản phẩm và lịch giao của một đơn hàng theo mã đơn, ví dụ order_id='LB1024'.",
        {"order_id": {"type": "string", "description": "Mã đơn hàng, ví dụ 'LB1024'"}},
        required=["order_id"],
    ),
    tool_schema(
        "check_inventory",
        "Kiểm tra tồn kho và giá bán của một sản phẩm theo tên hoặc mã SKU, có thể lọc theo size.",
        {
            "product_name": {
                "type": "string",
                "description": "Tên sản phẩm hoặc mã SKU, ví dụ 'LeaBear Air Pro'",
            },
            "size": {
                "type": "string",
                "description": "Kích cỡ muốn kiểm tra (tuỳ chọn), ví dụ 'EU 40' hoặc 'M'. Bỏ trống để xem tất cả các size.",
            },
        },
        required=["product_name"],
    ),
]
