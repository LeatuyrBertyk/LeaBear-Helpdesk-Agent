"""Chạy Lab - LeaBear Helpdesk Agent.

Cách chạy:
    cp .env.example .env               # sao chép và điền FITAI_API_KEY vào .env
    python -m src.run                  # chạy với model thật Qwen-27B qua FIT-AI API
    python -m src.run --offline        # chạy ngoại tuyến với model giả lập
    python -m src.run --budget 5       # chỉnh ngân sách bước tối đa

Toàn bộ kết quả và trace tiếng Việt được lưu vào runs/buoi1.txt.
"""

import argparse
from datetime import datetime
from pathlib import Path

from .agent import AgentResult, run_agent
from .llm_client import mode, set_real

RUNS_DIR = Path(__file__).resolve().parents[1] / "runs"

STATUS_LABELS = {
    "done": "HOÀN TẤT",
    "budget_exhausted": "DỪNG (HẾT NGÂN SÁCH)",
    "loop_detected": "DỪNG (PHÁT HIỆN LẶP)",
}

SAMPLE_QUERIES = [
    (
        "Câu hỏi 1 - Tra cứu đơn hàng có mã đơn + SĐT",
        "Chào shop, kiểm tra giúp mình đơn LB1024 giao tới đâu rồi nhé? SĐT mình là 0901234567.",
    ),
    (
        "Câu hỏi 2 - Tra cứu tồn kho sản phẩm theo mẫu và size",
        "Giày LeaBear Air Pro size EU 40 còn hàng không shop? Giá bao nhiêu và nếu size EU 39 thì còn không?",
    ),
    (
        "Câu hỏi 3 - Đơn hàng không tồn tại (dừng đúng lúc, báo rõ không tìm thấy)",
        "Mình đặt đơn LB9999 hôm qua mà chưa thấy cập nhật, shop kiểm tra giúp mình với.",
    ),
]


def format_result(title: str, res: AgentResult) -> str:
    label = STATUS_LABELS.get(res.status, res.status)
    lines = [
        "=" * 78,
        title,
        "=" * 78,
        f"Khách hàng : {res.goal}",
        f"Trạng thái : {label} ({res.steps}/{res.budget} bước)",
        "Nhật ký    :",
    ]
    for item in res.trace:
        lines.append(f"  - {item}")
    lines.append("Trả lời    :")
    lines.append(res.answer)
    lines.append("")
    return "\n".join(lines)


def run_stop_condition_demos() -> list[tuple[str, AgentResult]]:
    """Kiểm chứng xác định 2 điều kiện dừng của Harness:
    1) Không có bộ phát hiện lặp, ngân sách 2 bước -> dừng vì hết ngân sách.
    2) Có bộ phát hiện lặp (max_repeats=2), ngân sách 8 bước -> dừng ngay ở lần lặp thứ 3.
    """

    def stuck_fake(messages, tools):
        return {
            "content": None,
            "tool_calls": [
                {
                    "id": f"c{len(messages)}",
                    "name": "get_order",
                    "args": {"order_id": "LB9999"},
                }
            ],
        }

    res_budget = run_agent(
        goal="Kiểm tra đơn LB9999 (mô phỏng model gọi lặp liên tục, ngân sách=2, tắt bộ phát hiện lặp)",
        budget=2,
        max_repeats=None,
        fake=stuck_fake,
        use_fake=True,
        skip_intent=True,
    )
    res_loop = run_agent(
        goal="Kiểm tra đơn LB9999 (mô phỏng model gọi lặp liên tục, ngân sách=8, bật bộ phát hiện lặp tối đa 2 lần)",
        budget=8,
        max_repeats=2,
        fake=stuck_fake,
        use_fake=True,
        skip_intent=True,
    )
    return [
        ("Kiểm thử Harness A - Hết ngân sách bước (ngân sách=2, không có bộ phát hiện lặp)", res_budget),
        ("Kiểm thử Harness B - Bộ phát hiện lặp dừng sớm ở lần lặp thứ 3 (max_repeats=2)", res_loop),
    ]


def main():
    parser = argparse.ArgumentParser(description="Chạy Lab: LeaBear Helpdesk Agent")
    parser.add_argument(
        "--budget", type=int, default=5, help="Ngân sách bước tối đa cho mỗi câu hỏi"
    )
    parser.add_argument(
        "--max-repeats",
        type=int,
        default=2,
        help="Số lần lặp tối đa cho phép trước khi bộ phát hiện lặp dừng (mặc định: 2)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Chạy ngoại tuyến bằng model giả lập (không cần FITAI_API_KEY)",
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="Chạy bằng model thật Qwen-27B qua FIT-AI API (mặc định)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=RUNS_DIR / "buoi1.txt",
        help="Đường dẫn file lưu nhật ký chạy",
    )
    args = parser.parse_args()

    if args.offline:
        set_real(False)
    elif args.real:
        set_real(True)

    header = [
        "LEABEAR HELPDESK AGENT",
        f"Thời điểm chạy : {datetime.now().isoformat(timespec='seconds')}",
        f"Chế độ         : {mode()}",
        "",
    ]
    print("\n".join(header))
    sections = list(header)

    for title, query in SAMPLE_QUERIES:
        res = run_agent(goal=query, budget=args.budget, max_repeats=args.max_repeats)
        block = format_result(title, res)
        print(block)
        sections.append(block)

    for title, res in run_stop_condition_demos():
        block = format_result(title, res)
        print(block)
        sections.append(block)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(sections), encoding="utf-8")
    print(f"[HOÀN TẤT] Đã lưu toàn bộ nhật ký chạy vào: {args.output}")


if __name__ == "__main__":
    main()
