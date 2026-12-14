"""Vòng lặp Agent viết tay kèm kiểm soát điều kiện dừng.

Luồng xử lý:
  Bước 0: Phân loại ý định bằng Pydantic schema
  Vòng lặp Harness:
    1) Dựng ngữ cảnh
    2) Model chọn tool hoặc trả lời cuối
    3) Harness kiểm tra allowlist & điều kiện lặp, thực thi tool
    4) Nối kết quả (observation) vào lịch sử hội thoại
    5) Xét điều kiện dừng: trả lời xong / hết ngân sách bước / phát hiện lặp
"""

import json
import re
from dataclasses import dataclass, field

from .llm_client import assistant_msg, chat, last_user, tool_msg, tool_results
from .schemas import IntentClassification, classify_intent
from .tools import SCHEMAS, TOOLS

SYSTEM = (
    "Bạn là trợ lý chăm sóc khách hàng (Helpdesk Agent) của cửa hàng giày chạy bộ LeaBear.\n"
    "Nguyên tắc bắt buộc:\n"
    "1. Luôn dùng tool để tra cứu dữ liệu đơn hàng và tồn kho; tuyệt đối không tự bịa trạng thái đơn, giá bán hay số lượng tồn kho.\n"
    "2. Nếu tool báo không tìm thấy đơn hàng hoặc sản phẩm, hãy thông báo rõ ràng cho khách và nhờ khách kiểm tra lại thông tin - không gọi lặp lại cùng một tool.\n"
    "3. Nếu yêu cầu vượt ngoài phạm vi các tool hiện có (ví dụ hoàn tiền, tạo phiếu bảo hành, khiếu nại), hãy nói rõ giới hạn và hướng dẫn chuyển nhân viên hỗ trợ.\n"
    "4. Luôn trả lời hoàn toàn bằng tiếng Việt ngắn gọn, lịch sự, chính xác theo đúng dữ liệu từ tool."
)


@dataclass
class AgentResult:
    status: str  # done | budget_exhausted | loop_detected
    goal: str
    intent: IntentClassification | None
    answer: str
    steps: int
    budget: int
    trace: list[str] = field(default_factory=list)


def fake_agent(messages, tools):
    """Model giả lập offline cho LeaBear Helpdesk Agent."""
    seen = tool_results(messages)
    user_text = last_user(messages)

    if not seen:
        order_match = re.search(r"\bLB\d{4}\b", user_text, re.IGNORECASE)
        if order_match:
            return {
                "content": None,
                "tool_calls": [
                    {
                        "id": "c0",
                        "name": "get_order",
                        "args": {"order_id": order_match.group(0).upper()},
                    }
                ],
            }
        if any(k in user_text.lower() for k in ("air pro", "trail grip", "carbon pace", "vớ", "tồn kho", "size")):
            product = "LeaBear Air Pro"
            for name in ("LeaBear Air Pro", "LeaBear Trail Grip", "LeaBear Carbon Pace", "Vớ chạy bộ LeaBear Pro"):
                if name.lower() in user_text.lower():
                    product = name
                    break
            return {
                "content": None,
                "tool_calls": [
                    {
                        "id": "c0",
                        "name": "check_inventory",
                        "args": {"product_name": product},
                    }
                ],
            }
        return {
            "content": "Xin chào! Hiện tại tôi chỉ hỗ trợ tra cứu trạng thái đơn hàng và kiểm tra tồn kho sản phẩm LeaBear. Với yêu cầu khác, tôi xin phép chuyển cho nhân viên hỗ trợ.",
            "tool_calls": [],
        }

    obs = seen[-1]
    if "order" in obs:
        o = obs["order"]
        eta = o.get("estimated_delivery") or o.get("delivered_date") or "chưa có"
        return {
            "content": (
                f"Đơn hàng {o['order_id']} của anh/chị {o['customer_name']} hiện đang ở trạng thái "
                f"\"{o['status']}\" qua {o['carrier']} (mã vận đơn {o['tracking_code']}), "
                f"vị trí hiện tại: {o['current_location']}. Thời gian giao dự kiến/đã giao: {eta}."
            ),
            "tool_calls": [],
        }
    if "results" in obs:
        item = obs["results"][0]
        price = f"{item['price_vnd']:,}".replace(",", ".")
        stock = item.get("stock_by_size", {})
        eu40 = stock.get("EU 40", 0)
        eu39 = stock.get("EU 39", 0)
        return {
            "content": (
                f"Mẫu {item['name']} ({item['color']}) có giá {price} VNĐ tại {item['warehouse']}. "
                f"Hiện tại size EU 40 còn {eu40} đôi và size EU 39 hiện còn {eu39} đôi (hết hàng)."
            ),
            "tool_calls": [],
        }
    return {
        "content": obs.get("message", "Không tìm thấy thông tin phù hợp. Anh/chị vui lòng kiểm tra lại giúp shop nhé!"),
        "tool_calls": [],
    }


def run_agent(
    goal: str,
    budget: int = 5,
    max_repeats: int | None = 2,
    tools: dict | None = None,
    schemas: list | None = None,
    fake=fake_agent,
    use_fake: bool = False,
    skip_intent: bool = False,
) -> AgentResult:
    """Chạy Helpdesk Agent với ngân sách bước và bộ phát hiện lặp do Harness kiểm soát."""
    active_tools = tools if tools is not None else TOOLS
    active_schemas = schemas if schemas is not None else SCHEMAS
    trace: list[str] = []

    intent: IntentClassification | None = None
    intent_json: str | None = None
    if not skip_intent:
        intent = classify_intent(goal, use_fake=use_fake)
        intent_json = json.dumps(intent.model_dump(), ensure_ascii=False)
        trace.append(f"bước 0 (phân loại ý định): {intent_json}")

    user_content = goal
    if intent_json is not None:
        user_content = (
            f"[Kết quả phân loại ý định]\n{intent_json}\n\n"
            f"[Tin nhắn khách hàng]\n{goal}"
        )

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_content},
    ]
    seen: dict[str, int] = {}

    for step in range(1, budget + 1):  # điều kiện dừng #2: ngân sách bước
        reply = chat(messages, active_schemas, fake=fake, use_fake=use_fake)
        messages.append(assistant_msg(reply))

        if not reply["tool_calls"]:  # điều kiện dừng #1: model trả lời cuối
            answer = (reply["content"] or "").strip()
            if not answer and step < budget:
                trace.append(f"bước {step}: Model trả lời rỗng, nhắc trả lời lại ngắn gọn.")
                messages.append(
                    {
                        "role": "user",
                        "content": "Hãy trả lời trực tiếp và ngắn gọn bằng tiếng Việt cho khách hàng dựa trên dữ liệu đã tra cứu.",
                    }
                )
                continue
            if not answer:
                answer = (
                    "Xin lỗi, hệ thống chưa thể tạo câu trả lời hoàn chỉnh lúc này. "
                    "Vui lòng liên hệ nhân viên hỗ trợ LeaBear."
                )
            trace.append(f"bước {step}: Model đưa ra câu trả lời cuối cùng.")
            return AgentResult(
                status="done",
                goal=goal,
                intent=intent,
                answer=answer,
                steps=step,
                budget=budget,
                trace=trace,
            )

        for call in reply["tool_calls"]:  # Harness kiểm tra lặp, allowlist và thực thi tool
            key = call["name"] + json.dumps(call["args"], sort_keys=True, ensure_ascii=False)
            seen[key] = seen.get(key, 0) + 1
            if max_repeats and seen[key] > max_repeats:  # điều kiện dừng #3: phát hiện lặp
                reason = (
                    f"Phát hiện vòng lặp ({call['name']} lặp {seen[key]} lần) "
                    "-> dừng và chuyển yêu cầu cho nhân viên hỗ trợ."
                )
                trace.append(f"bước {step}: DỪNG (PHÁT HIỆN LẶP) - {reason}")
                return AgentResult(
                    status="loop_detected",
                    goal=goal,
                    intent=intent,
                    answer=reason,
                    steps=step,
                    budget=budget,
                    trace=trace,
                )

            fn = active_tools.get(call["name"])
            if fn:
                try:
                    result = fn(**call["args"])
                except Exception as exc:
                    result = {"error": f"Lỗi khi chạy tool '{call['name']}': {exc}"}
            else:
                result = {"error": f"Tool không tồn tại: {call['name']}"}

            trace.append(
                f"bước {step}: {call['name']}({call['args']}) -> {json.dumps(result, ensure_ascii=False)}"
            )
            messages.append(tool_msg(call["id"], result))

    reason = (
        f"Đã dùng hết ngân sách {budget} bước nhưng chưa có câu trả lời cuối "
        "(báo rõ và chuyển nhân viên hỗ trợ, không tự bịa)."
    )
    trace.append(f"bước {budget}: DỪNG (HẾT NGÂN SÁCH) - {reason}")
    return AgentResult(
        status="budget_exhausted",
        goal=goal,
        intent=intent,
        answer=reason,
        steps=budget,
        budget=budget,
        trace=trace,
    )
