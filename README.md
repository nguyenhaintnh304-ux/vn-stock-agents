# VN Stock Agents

VN Stock Agents là ứng dụng phân tích cổ phiếu Việt Nam và theo dõi danh mục cá nhân, được thiết kế cho người mới đầu tư. Giao diện Streamlit hiển thị giá, báo cáo tài chính, dòng tiền và tin tức. Agent chạy qua CrewAI và Ollama để giải thích dữ liệu và đề xuất cách ghép cột CSV/Excel.

| Luồng | Cách hoạt động |
| --- | --- |
| Phân tích cổ phiếu | FHSC/Finhay qua Vnstock cung cấp dữ liệu. Python chuẩn hóa và tính chỉ số trước khi agent viết giải thích. |
| Nhập CSV/Excel | Agent chỉ xem tên cột. Người dùng kiểm tra cột, ngày và đơn vị giá trước khi lưu. |
| Theo dõi danh mục | Python tính giá vốn và lãi/lỗ. SQLite lưu lịch sử giao dịch trên máy. |

## Chạy trên Windows

Cần Python 3.12, Ollama và tài khoản Vnstock có quyền dùng nguồn FHSC/Finhay để cập nhật dữ liệu trực tuyến. Trong thư mục dự án, chạy PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://vnstocks.com/api/packages -r requirements-lock.txt
ollama pull qwen3:1.7b
```

Mở Ollama trước khi chạy ứng dụng. Để bật dữ liệu trực tuyến, chạy hai script dưới đây và nhập khóa tương ứng ở lời nhắc CLI. Script FHSC dùng API Key dữ liệu thị trường.

```powershell
powershell.exe -NoProfile -File .\login-vnstock.ps1
powershell.exe -NoProfile -File .\setup-fhsc.ps1
```

```powershell
$env:VNSTOCK_SOURCES = (Resolve-Path .\vnstock-sources.json).Path
$env:OLLAMA_MODEL = 'qwen3:1.7b'
$env:CREWAI_TELEMETRY_DISABLED = 'true'
$env:CREWAI_TRACING_ENABLED = 'false'
$env:OTEL_SDK_DISABLED = 'true'
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Mở http://127.0.0.1:8501. Các script khởi động có sẵn dành cho máy phát triển đã được cấu hình thêm thư mục công cụ cục bộ.

## Thử nhập danh mục

Dùng [CSV mẫu](examples/giao-dich-gia-lap-11-2026.csv) trên danh mục kiểm thử trống. Chọn **Danh mục → Nhập file**, đặt định dạng số **Không dấu hàng nghìn** và đơn vị **Đồng/cổ phiếu**, rồi kiểm tra trước khi lưu. File gồm 9 giao dịch giả lập FPT, MBB và HPG. Giá là giá đóng cửa gốc đối chiếu từ iWinStock và Stockbiz. Số lượng, phí và thuế là đầu vào thử nghiệm.

Kết quả đã đối chiếu qua giao diện bản chính: còn 100 cổ phiếu mỗi mã, vốn còn lại 8.703.000 đồng và lỗ đã chốt 437.500 đồng.

Chạy bộ kiểm thử:

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

## Nguồn tham khảo

Dự án tham khảo [Financial Analyst DeepSeek](https://github.com/patchy631/ai-engineering-hub/tree/042aeb5067384981eeba6a07fa882f436bb1660d/financial-analyst-deepseek) của patchy631, sau đó phát triển luồng dữ liệu cổ phiếu Việt Nam, tính toán bằng Python và nhập danh mục có xác nhận. Xem [giấy phép MIT](LICENSE).
