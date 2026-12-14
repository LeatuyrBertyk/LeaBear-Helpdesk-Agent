"""Wrapper gọn nhẹ gọi LLM dùng chung cho Helpdesk Agent.

Mặc định dùng model thật Qwen-27B qua FIT-AI API.
Sao chép file mẫu `.env.example` thành `.env` rồi điền `FITAI_API_KEY` của bạn:
    cp .env.example .env

Có thể chạy ngoại tuyến (offline) với model giả lập bằng cờ `--offline` hoặc `DEMO_OFFLINE=1`.
Mỗi lần gọi `chat()` đều trả về cùng một cấu trúc:
    {"content": str | None, "tool_calls": [{"id": str, "name": str, "args": dict}]}
"""

import json
import os
import re
from pathlib import Path

BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
MODEL = "Qwen-27B"

_THINK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


def _load_env(path=Path(__file__).resolve().parents[1] / ".env"):
    """Đọc file .env đơn giản (mỗi dòng KEY=VALUE), không cần cài thêm thư viện."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()
REAL = os.environ.get("DEMO_OFFLINE") != "1"


def set_real(enabled: bool):
    """Bật/tắt chế độ gọi model thật."""
    global REAL
    REAL = enabled


def _client():
    from openai import OpenAI

    key = os.environ.get("FITAI_API_KEY", "").strip()
    if not key or key == "your-fitai-api-key-here":
        raise RuntimeError(
            "Chưa cấu hình FITAI_API_KEY. Hãy chạy `cp .env.example .env` rồi điền API key của bạn vào file `.env`."
        )

    return OpenAI(
        base_url=BASE_URL,
        api_key=os.environ["FITAI_API_KEY"],
    )


def mode():
    return f"Model thật: {MODEL} ({BASE_URL})" if REAL else "Model giả lập (offline)"


def tool_schema(name, description, properties, required=None):
    """Tạo định nghĩa tool theo chuẩn OpenAI function calling."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required if required is not None else list(properties),
            },
        },
    }


def _clean_content(text):
    if text is None:
        return None
    return _THINK_RE.sub("", text).strip()


def _parse_args(raw_arguments):
    try:
        parsed = json.loads(raw_arguments or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def chat(messages, tools=None, fake=None, json_schema=None, use_fake=False):
    """Gửi danh sách messages tới model (hoặc hàm fake khi offline) và trả về kết quả chuẩn hoá."""
    if use_fake or not REAL:
        if fake is None:
            raise ValueError("Cần truyền hàm `fake` khi chạy ở chế độ offline.")
        return fake(messages, tools)

    kw = {"model": MODEL, "messages": messages, "temperature": 0}
    if tools:
        kw["tools"] = tools
    if json_schema:
        kw["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "out", "schema": json_schema},
        }

    client = _client()
    try:
        resp = client.chat.completions.create(**kw)
    except Exception as exc:
        # Dự phòng nếu server không hỗ trợ response_format json_schema
        if "response_format" in kw and "400" in str(exc):
            kw.pop("response_format", None)
            resp = client.chat.completions.create(**kw)
        else:
            raise

    msg = resp.choices[0].message
    calls = [
        {
            "id": c.id,
            "name": c.function.name,
            "args": _parse_args(c.function.arguments),
        }
        for c in (msg.tool_calls or [])
    ]
    return {"content": _clean_content(msg.content), "tool_calls": calls}


def assistant_msg(reply):
    """Chuyển kết quả trả về từ model thành assistant message để nối vào lịch sử hội thoại."""
    m = {"role": "assistant", "content": reply["content"]}
    if reply["tool_calls"]:
        m["tool_calls"] = [
            {
                "id": c["id"],
                "type": "function",
                "function": {
                    "name": c["name"],
                    "arguments": json.dumps(c["args"], ensure_ascii=False),
                },
            }
            for c in reply["tool_calls"]
        ]
    return m


def tool_msg(call_id, result):
    """Tạo tool message chứa kết quả thực thi tool gắn với đúng tool_call_id."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "content": json.dumps(result, ensure_ascii=False),
    }


def last_user(messages):
    """Lấy nội dung tin nhắn gần nhất của người dùng."""
    return next(m["content"] for m in reversed(messages) if m["role"] == "user")


def tool_results(messages):
    """Lấy toàn bộ kết quả tool đã ghi nhận tới hiện tại (dạng dict/list đã parse JSON)."""
    return [json.loads(m["content"]) for m in messages if m["role"] == "tool"]


def tokens(text):
    """Ước lượng thô số token (khoảng 4 ký tự mỗi token)."""
    return max(1, len(text) // 4)
