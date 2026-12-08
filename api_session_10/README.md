# Bài 1 · CI/CD Flask API trên Ubuntu
chạy thử `/readyz`
![alt text](image.png)

chạy thử curl
![alt text](image-1.png)

## Kiểm tra kết nối SSH khi deploy

Trong **Settings → Secrets and variables → Actions**, đặt `VM_HOST` thành địa chỉ mà GitHub-hosted runner có thể truy cập và `VM_USER` thành tài khoản Ubuntu dùng để deploy. `VM_SSH_PORT` là biến tùy chọn, mặc định là `22`. Nếu VM dùng NAT, hãy đặt cổng bên ngoài vào biến này. `VM_KNOWN_HOSTS` phải chứa khóa máy chủ đã xác minh cho địa chỉ tương ứng, với định dạng `[host]:port` khi dùng cổng khác `22`.

Nếu log báo `Connection timed out`, kiểm tra `sudo systemctl status ssh` và `sudo ss -ltnp` trên Ubuntu. Sau đó kiểm tra firewall và chuyển tiếp cổng nếu có. Từ một máy ngoài mạng của VM, thử `ssh -o ConnectTimeout=15 -p PORT USER@HOST` với đúng địa chỉ và cổng mà workflow sử dụng.

Sau khi SSH hoạt động, vào **Actions → API Session 10 CI/CD → Run workflow**, chọn `main` và bật `deploy` để kiểm tra triển khai.

# Bài 2 thêm 4 lớp bảo vệ vào Flask API và endpoint hoàn chỉnh và tự kiểm thử bằng curl
Đăng nhập và lấy token
![alt text](image-2.png)
dùng refresh token để lấy access token mới
![alt text](image-3.png)
Tạo bài viết và lấy đường dẫn từ location
![alt text](image-4.png)
đọc bài viết
![alt text](image-5.png)
sửa bài viết
![alt text](image-6.png)
xóa bài viết
![alt text](image-7.png)

# Bài 3 · Giám sát RED với Prometheus và Grafana

## Bước 1 · Instrument và scrape
kiểm tra metrics trên port 8001/metrics
![alt text](image-8.png)
\\
Kiểm tra Prometheus tại `http://localhost:9090/targets`
![alt text](image-9.png)
\\
Dashboard Grafana
![alt text](image-10.png)
đặt username và pass là admin
![alt text](image-11.png)
\\
Kiểm tra alert rules
![alt text](image-12.png)
