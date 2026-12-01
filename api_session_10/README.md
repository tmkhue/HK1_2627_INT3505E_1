# Bài 1 · CI/CD Flask API trên Ubuntu
chạy thử `/readyz`
![alt text](image.png)

chạy thử curl
![alt text](image-1.png)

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
