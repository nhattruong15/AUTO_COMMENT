HƯỚNG DẪN ĐÓNG GÓI & CHẠY TRÊN macOS

1. Cấp quyền chạy cho 2 file .command (chỉ làm 1 lần):
   Mở Terminal tại thư mục fb_job_hunter và chạy:
   chmod +x build/mac/*.command

2. Bước 1 - Kiểm tra & tạo môi trường (tự bỏ qua nếu đã cài sẵn):
   - Nhấp đúp trực tiếp file: build/mac/1_setup_env.command
   (Lưu ý: nếu Homebrew Python thiếu tkinter, cài thêm: brew install python-tk)

3. Bước 2 - Đóng gói ra file .app:
   - Nhấp đúp trực tiếp file: build/mac/2_build_app.command
   - Kết quả nằm tại: dist/mac/FB_Job_Hunter.app

4. Mang sang máy Mac khác (cùng kiến trúc Apple Silicon M1/M2/M3 hoặc Intel):
   - Nén FB_Job_Hunter.app thành .zip rồi giải nén trên máy Mac mới.
   - Nếu macOS báo không mở được app do chưa ký (Gatekeeper), mở Terminal chạy:
     xattr -cr /duong/dan/tới/FB_Job_Hunter.app
   - Máy Mac mới nên có sẵn Google Chrome (hoặc chạy playwright install chromium) để mở trình duyệt.
