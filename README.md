# Giáo vụ sau đại học · TEST

Ứng dụng minh họa bằng lịch giả cố định và 32 nhiệm vụ. Không có kết nối hộp thư, dữ liệu trường hay gửi thư. Thời gian chỉ tiến khi người dùng thao tác. Dữ liệu tạo mới và bản sao chỉ nằm trong phiên. Chỉ nhập phản hồi giả.

Dùng Python 3.12, cài requirements.txt và chọn tkb_test/site_test.py khi tạo ứng dụng Streamlit. Trong phần Secrets riêng của ứng dụng đặt TEST_ADMIN_PASSWORD và TEST_VIEWER_PASSWORD thành hai mật khẩu thử khác nhau, ít nhất 12 ký tự. Không đưa mật khẩu vào mã.

Chạy thử bằng `python -m streamlit run tkb_test/site_test.py`. Chạy kiểm thử bằng `python -m unittest discover -s tkb_test`.

Với quyền Giáo vụ, duyệt TEST-01, chuyển hai ngày và kiểm tra lượt nhắc. Chọn phản hồi đủ tài liệu và chuyển thêm một ngày để kiểm tra dừng nhắc. Quyền Chỉ xem lịch chỉ mở lịch mô phỏng.
