# LeaBear Helpdesk Agent

---

## Doanh nghiệp hư cấu và 5 loại yêu cầu khách hàng thường gửi

**Tên doanh nghiệp:** **LeaBear**, chuyên bán lẻ giày chạy bộ, giày trail, và các phụ kiện chạy bộ; mã đơn hàng có dạng `LB` theo sau là 4 chữ số, ví dụ `LB1024`; mã vé có dạng `TK1001`.

| #   | Loại yêu cầu khách hay gửi                                 | Ví dụ câu hỏi                                              |
| --- | ---------------------------------------------------------- | ---------------------------------------------------------- |
| 1   | Tra cứu trạng thái đơn hàng, vận chuyển, ngày giao dự kiến | _Đơn LB1024 giao tới đâu rồi shop? SĐT 0901234567_         |
| 2   | Kiểm tra tồn kho theo mẫu giày, size, giá bán              | _Giày LeaBear Air Pro size EU 40 còn hàng không?_          |
| 3   | Yêu cầu đổi size, đổi mẫu hoặc hoàn trả sản phẩm           | _Mình mua đôi size EU 39 hơi chật, muốn đổi sang EU 40_    |
| 4   | Báo lỗi sản phẩm, giao thiếu, giao trễ và tạo phiếu hỗ trợ | _Đơn LB1025 bị bung keo đế, tạo ticket bảo hành giúp mình_ |
| 5   | Hỏi chính sách đổi trả, bảo hành, phí ship, giờ mở cửa     | _Shop hỗ trợ đổi size trong vòng bao nhiêu ngày?_          |

## Cấu trúc thư mục

```text
LeaBear-Helpdesk-Agent/
├── data/
│   ├── inventory.json      # Dữ liệu giả lập tồn kho sản phẩm theo mẫu và size
│   └── orders.json         # Dữ liệu giả lập đơn hàng (LB1024, LB1025, LB1026)
├── runs/
│   └── buoi1.txt           # Nhật ký (log/trace) và câu trả lời sau khi chạy thử nghiệm
├── src/
│   ├── __init__.py         # Khai báo package src
│   ├── llm_client.py       # Wrapper gọi FIT-AI API (Qwen-27B) và hỗ trợ chế độ offline
│   ├── schemas.py          # Schema Pydantic phân loại ý định (intent, order_id, phone, ...)
│   ├── tools.py            # 2 tool đọc dữ liệu giả JSON: get_order và check_inventory
│   ├── agent.py            # Vòng lặp Agent có ngân sách bước và bộ phát hiện lặp
│   └── run.py              # Script chạy 3 câu hỏi mẫu, kiểm thử Harness và lưu log
├── .env.example            # File mẫu biến môi trường (sao chép thành .env và điền FITAI_API_KEY)
├── .gitignore              # Bỏ qua __pycache__, *.pyc, .env và môi trường ảo
├── README.md               # Tài liệu mô tả dự án và hướng dẫn sử dụng
└── requirements.txt        # Các thư viện phụ thuộc (openai, pydantic)
```

## Cài đặt và chạy thử

1. Cài đặt các thư viện cần thiết:

```bash
pip install -r requirements.txt
```

2. Sao chép file cấu hình mẫu `.env.example` thành `.env` rồi điền `FITAI_API_KEY` của bạn vào file `.env`:

```bash
cp .env.example .env
```

3. Chạy chương trình:

```bash
python -m src.run                  # chạy với model thật Qwen-27B qua FIT-AI API
```

Bước trên đã thực hiện chạy với model thật Qwen-27B qua `FIT-AI API`; ngoài ra, ta có thể chạy với hai chế độ khác:

```bash
python -m src.run --offline        # chạy ngoại tuyến với model giả lập
```

hoặc

```bash
python -m src.run --budget 5       # chỉnh ngân sách bước tối đa
```

### 3 câu hỏi chạy thử nghiệm

Các câu hỏi được định nghĩa trong `src/run.py`, và ba câu hỏi mà tôi đã hỏi để thử nghiệm model:

- Câu hỏi 1 (Tra cứu đơn hàng có mã đơn + SĐT): _Chào shop, kiểm tra giúp mình đơn LB1024 giao tới đâu rồi nhé? SĐT mình là 0901234567._
- Câu hỏi 2 (Tra cứu tồn kho sản phẩm theo mẫu và size): _Giày LeaBear Air Pro size EU 40 còn hàng không shop? Giá bao nhiêu và nếu size EU 39 thì còn không?_
- Câu hỏi 3 (Đơn hàng không tồn tại (dừng đúng lúc, báo rõ không tìm thấy)): _Mình đặt đơn LB9999 hôm qua mà chưa thấy cập nhật, shop kiểm tra giúp mình với._

Log và trace của lần chạy sẽ được lưu tại `runs/buoi1.txt`.
