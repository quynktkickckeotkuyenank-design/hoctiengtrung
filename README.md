# Gia sư HSK 3.0 (Flask + SQLite)
Chạy thử: pip install -r requirements.txt && python app.py  → http://127.0.0.1:5000
PythonAnywhere: upload thư mục, tạo Web app Flask, trỏ WSGI tới `app`, đặt biến SECRET_KEY.
Chấm câu viết bằng AI: đặt ANTHROPIC_API_KEY (tùy chọn CLAUDE_MODEL). Không có key thì nút báo rõ là chưa cấu hình.
Dữ liệu mẫu trong app.py (SEED_WORDS/SEED_EX) chỉ là mẫu nhỏ, KHÔNG phải danh sách chính thức HSK 3.0.
Nhập từ vựng chính thức: Exam Lab > CSV (hanzi,pinyin,vi,pos,level).
Chưa làm: kiểm tra đầu vào, nghe, đọc, thi thử, chấm phát âm, OCR/STT cho file upload, lộ trình tự điều chỉnh.
