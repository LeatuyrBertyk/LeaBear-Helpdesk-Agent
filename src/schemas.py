"""Phân loại ý định khách hàng ra JSON có cấu trúc.

Dùng Pydantic schema + kiểm tra tính hợp lệ (validation) + thử lại kèm thông báo lỗi.
"""

import json
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .llm_client import chat, last_user

IntentType = Literal[
    "order_status",
    "inventory_check",
    "return_exchange",
    "support_ticket",
    "policy_faq",
    "out_of_scope",
]


class IntentClassification(BaseModel):
    """Schema JSON bắt buộc khi phân loại yêu cầu khách hàng LeaBear."""

    intent: IntentType = Field(
        description=(
            "Loại yêu cầu của khách hàng: "
            "order_status (tra cứu đơn hàng/vận chuyển), "
            "inventory_check (kiểm tra tồn kho/size/giá), "
            "return_exchange (đổi size/đổi mẫu/hoàn trả), "
            "support_ticket (báo lỗi sản phẩm, giao thiếu/trễ, tạo phiếu hỗ trợ), "
            "policy_faq (hỏi chính sách đổi trả, bảo hành, phí ship), "
            "out_of_scope (ngoài phạm vi cửa hàng LeaBear)."
        )
    )
    order_id: str | None = Field(
        default=None,
        description="Mã đơn hàng khách đề cập (vd: 'LB1024'), để null nếu không có.",
    )
    phone: str | None = Field(
        default=None,
        description="Số điện thoại khách hàng (vd: '0901234567'), để null nếu không có.",
    )
    product_query: str | None = Field(
        default=None,
        description="Tên sản phẩm và/hoặc size khách hỏi (vd: 'LeaBear Air Pro EU 40'), để null nếu không có.",
    )
    reason: str = Field(
        max_length=160,
        description="Giải thích ngắn gọn 1 câu bằng tiếng Việt dựa trên tin nhắn khách hàng.",
    )


INTENT_SYSTEM_PROMPT = """Bạn là bộ phân loại ý định (Intent Triage) cho cửa hàng giày chạy bộ LeaBear.
Hãy đọc tin nhắn khách hàng và CHỈ trả về một JSON hợp lệ đúng theo schema (giải thích `reason` bằng tiếng Việt).

Các loại intent:
- order_status: hỏi đơn hàng giao tới đâu, trạng thái đơn, ngày giao dự kiến.
- inventory_check: hỏi mẫu giày/phụ kiện, size còn hàng không, giá bao nhiêu.
- return_exchange: muốn đổi size, đổi mẫu hoặc hoàn trả sản phẩm.
- support_ticket: báo lỗi sản phẩm (bung keo, rách, giao thiếu/trễ) hoặc yêu cầu tạo phiếu hỗ trợ.
- policy_faq: hỏi chính sách đổi trả, bảo hành, phí vận chuyển, giờ mở cửa.
- out_of_scope: câu hỏi không liên quan đến cửa hàng LeaBear.

Chỉ trả về JSON, không thêm chữ giải thích bên ngoài và không bịa thông tin không có trong tin nhắn."""


def parse(text: str) -> IntentClassification:
    """Tách khối JSON từ phản hồi của model và validate bằng Pydantic."""
    start, end = text.find("{"), text.rfind("}")  # bỏ phần chữ thừa quanh JSON
    if start == -1 or end == -1 or end < start:
        raise ValueError("Không tìm thấy JSON object trong phản hồi")
    return IntentClassification.model_validate(json.loads(text[start : end + 1]))


def check(raw: str) -> tuple[IntentClassification | None, str | None]:
    """Trả về (kết quả, None) nếu hợp lệ, ngược lại (None, thông báo lỗi ngắn)."""
    try:
        return parse(raw), None
    except (ValidationError, ValueError) as e:
        if isinstance(e, ValidationError):
            errs = "; ".join(
                f"{x['loc'][0] if x['loc'] else 'json'}: {x['msg']}"
                for x in e.errors()
            )
            return None, errs
        return None, f"không phải JSON: {e}"


def fake_intent(messages, tools):
    """Model giả lập offline cho bước phân loại ý định."""
    text = last_user(messages)
    order_match = re.search(r"\bLB\d{4}\b", text, re.IGNORECASE)
    phone_match = re.search(r"\b0\d{9}\b", text)
    order_id = order_match.group(0).upper() if order_match else None
    phone = phone_match.group(0) if phone_match else None
    low = text.lower()

    if any(k in low for k in ("bung keo", "lỗi", "ticket", "bảo hành", "phiếu hỗ trợ")):
        data = {
            "intent": "support_ticket",
            "order_id": order_id,
            "phone": phone,
            "product_query": None,
            "reason": "Khách báo lỗi sản phẩm hoặc yêu cầu tạo phiếu hỗ trợ.",
        }
    elif any(k in low for k in ("đổi size", "đổi sang", "hoàn trả", "trả hàng")):
        data = {
            "intent": "return_exchange",
            "order_id": order_id,
            "phone": phone,
            "product_query": None,
            "reason": "Khách muốn đổi size, đổi mẫu hoặc hoàn trả sản phẩm.",
        }
    elif any(k in low for k in ("chính sách", "phí ship", "bao nhiêu ngày", "giờ mở cửa")):
        data = {
            "intent": "policy_faq",
            "order_id": order_id,
            "phone": phone,
            "product_query": None,
            "reason": "Khách hỏi thông tin chính sách của cửa hàng LeaBear.",
        }
    elif order_id or any(k in low for k in ("đơn", "giao tới đâu", "vận chuyển")):
        data = {
            "intent": "order_status",
            "order_id": order_id,
            "phone": phone,
            "product_query": None,
            "reason": f"Khách hỏi tình trạng vận chuyển của đơn {order_id or 'chưa rõ mã'}.",
        }
    elif any(k in low for k in ("còn hàng", "tồn kho", "giá", "size", "leabear")):
        data = {
            "intent": "inventory_check",
            "order_id": None,
            "phone": phone,
            "product_query": "LeaBear Air Pro" if "air pro" in low else text[:60],
            "reason": "Khách kiểm tra tồn kho và giá bán sản phẩm.",
        }
    else:
        data = {
            "intent": "out_of_scope",
            "order_id": None,
            "phone": phone,
            "product_query": None,
            "reason": "Nội dung nằm ngoài phạm vi hỗ trợ của cửa hàng LeaBear.",
        }

    return {"content": json.dumps(data, ensure_ascii=False), "tool_calls": []}


def classify_intent(
    user_message: str,
    fake=fake_intent,
    use_fake: bool = False,
) -> IntentClassification:
    """Phân loại ý định bằng schema + validation + thử lại tối đa 2 lần."""
    messages = [
        {"role": "system", "content": INTENT_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    schema = IntentClassification.model_json_schema()
    triage = None
    errors = None

    for attempt in range(1, 3):  # tối đa 2 lần thử, nếu vẫn lỗi thì dừng báo rõ
        raw = (
            chat(messages, fake=fake, json_schema=schema, use_fake=use_fake)["content"]
            or ""
        )
        triage, errors = check(raw)
        if triage:
            return triage
        messages += [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": (
                    f"Lỗi kiểm tra schema (lần {attempt}): {errors}. "
                    "Hãy sửa lại và chỉ trả về đúng một JSON hợp lệ."
                ),
            },
        ]

    raise ValueError(
        f"Không thể phân loại ý định sau 2 lần thử (cần chuyển nhân viên): {errors}"
    )
