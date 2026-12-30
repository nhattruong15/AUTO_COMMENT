HƯỚNG DẪN ĐÓNG GÓI & CHẠY TRÊN WINDOWS

1. Chuẩn bị môi trường (chỉ chạy 1 lần; nếu đã có môi trường sẽ tự bỏ qua):
   - Chạy file: build\windows\1_setup_env.bat

2. Đóng gói ra app desktop (.exe):
   - Chạy file: build\windows\2_build_exe.bat
   - Kết quả nằm trong thư mục: dist\windows\FB_Job_Hunter\

3. Mang sang máy Windows khác:
   - Nén toàn bộ thư mục dist\windows\FB_Job_Hunter thành file .zip rồi giải nén ở máy mới.
   - Chạy trực tiếp file FB_Job_Hunter.exe (không cần cài Python).
   - Tool tự động dùng Google Chrome hoặc Microsoft Edge có sẵn trên máy Windows.
   - Dữ liệu đăng nhập (data\fb_profile) và cấu hình (data\config.json) sẽ tự tạo ngay cạnh file FB_Job_Hunter.exe.
