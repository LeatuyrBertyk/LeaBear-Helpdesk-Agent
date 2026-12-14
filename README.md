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

## Cài đặt và chạy thử

```bash
pip install -r requirements.txt
export FITAI_API_KEY="<your-api-key>"
python -m src.run
```

3 câu hỏi chạy thử nghiệm:

- Câu hỏi 1 (Tra cứu đơn hàng có mã đơn + SĐT): _Chào shop, kiểm tra giúp mình đơn LB1024 giao tới đâu rồi nhé? SĐT mình là 0901234567._
- Câu hỏi 2 (Tra cứu tồn kho sản phẩm theo mẫu và size): _Giày LeaBear Air Pro size EU 40 còn hàng không shop? Giá bao nhiêu và nếu size EU 39 thì còn không?_
- Câu hỏi 3 (Đơn hàng không tồn tại (dừng đúng lúc, báo rõ không tìm thấy)): _Mình đặt đơn LB9999 hôm qua mà chưa thấy cập nhật, shop kiểm tra giúp mình với._

Log và trace của lần chạy sẽ được lưu tại `runs/buoi1.txt`.
