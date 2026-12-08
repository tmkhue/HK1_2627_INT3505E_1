# BTVN Week 6

## Bài 2 Tuần 10 · Bảo vệ Flask API

### Phần 1 · Bảo vệ HTTP và giới hạn request

1. **Flask-Talisman** thêm CSP `default-src 'none'; frame-ancestors 'none'`, `X-Frame-Options: DENY` và `X-Content-Type-Options: nosniff`, kể cả trên phản hồi lỗi. Bản chạy local dùng HTTP loopback. Khi triển khai sau proxy TLS, có thể đặt `FORCE_HTTPS=1` nếu proxy ghi đè `X-Forwarded-Proto` bằng giá trị đáng tin cậy. [Flask-Talisman](https://github.com/GoogleCloudPlatform/flask-talisman)
2. **Flask-Limiter** áp dụng theo IP và endpoint. Login cho phép 10 request/phút, refresh 30 request/phút và mặc định các endpoint còn lại là 60 request/phút. Khi vượt hạn mức, API trả `429` và `Retry-After`. Lab dùng `memory://` cho một tiến trình. Có thể cấu hình backend dùng chung bằng `RATELIMIT_STORAGE_URI` khi chạy nhiều worker và cài thư viện tương ứng của backend. [Flask-Limiter](https://flask-limiter.readthedocs.io/en/stable/)

### Phần 2 · Xác thực, phân quyền và kiểm tra đầu vào

3. **JWT và phân quyền** yêu cầu access token với `posts:read` để đọc, hoặc `posts:write` để tạo, sửa và xóa. Chỉ tác giả được sửa và xóa bài viết. Thiếu token trả `401`. Thiếu scope hoặc sai chủ sở hữu trả `403`.
4. **Kiểm tra đầu vào** yêu cầu JSON object và kiểm tra email, mật khẩu ở login. Tạo và sửa bài chỉ nhận trường `content` là chuỗi có nội dung, tối đa 1.000 ký tự. JSON sai trả `400`, thân request lớn hơn 16 KiB trả `413`, trường sai giá trị hoặc trường thừa ở bài viết trả `422`.

| Endpoint | Kết quả hợp lệ |
| --- | --- |
| `POST /v1/auth/login` | `200` và access token, refresh token |
| `POST /v1/auth/refresh` | `200` và access token mới |
| `POST /v1/posts` | `201` và header `Location` |
| `GET /v1/posts/{id}` | `200` và nội dung bài viết |
| `PATCH /v1/posts/{id}` | `200` và bài viết đã cập nhật |
| `DELETE /v1/posts/{id}` | `204` |

### Tự kiểm thử bằng curl

Từ thư mục gốc repo, chạy PowerShell. Script tự mở API trên một cổng localhost trống, dùng SQLite tạm, gọi `curl.exe` và kiểm tra cả HTTP status lẫn headers. Các ngưỡng login được tính lại trong mỗi lần chạy.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\api_session_06\requirements.txt
.\.venv\Scripts\python.exe .\api_session_06\check_protections.py
```

Để thử từng request, khởi động API trong một cửa sổ PowerShell.

```powershell
$env:FLASK_SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
$env:JWT_SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
$env:DATABASE_PATH = Join-Path $env:TEMP ("api06-" + [guid]::NewGuid() + ".db")
.\.venv\Scripts\python.exe .\api_session_06\app.py
```

Trong cửa sổ PowerShell khác, request đầu tiên trả `401` kèm security headers. Request cuối trả `422` vì nội dung chỉ gồm khoảng trắng.

```powershell
$api = 'http://127.0.0.1:5000/v1'
curl.exe -i "$api/posts/post_99a8b7c6"
$login = '{"email":"admin@example.com","password":"admin123"}' |
    curl.exe -sS "$api/auth/login" -H 'Content-Type: application/json' --data-binary '@-' |
    ConvertFrom-Json
'{"content":" "}' |
    curl.exe -i "$api/posts" -H "Authorization: Bearer $($login.access_token)" -H 'Content-Type: application/json' --data-binary '@-'
```

## Bài tuần 6

## API social-network
Chạy thử endpoint đăng nhập
Đăng nhập và lấy token
![alt text](image.png)
Lấy post bằng access token vừa nhận
![alt text](image-1.png)
Gửi JSON sai cú pháp
![alt text](image-2.png)
Gọi bài viết mà không gửi token
![alt text](image-3.png)
Bài viết không tồn tại
![alt text](image-4.png)
## Các scope, lỗi, status code trong endpoint
| Endpoint | Scope | Lỗi có thể xảy ra | Status Code |
| --- | --- | --- | --- |
| POST /auth/login | Không cần Scope (security: [] - Public Endpoint) | - Cú pháp JSON hỏng - Sai thông tin đăng nhập - Đăng nhập quá nhiều lần | - 200 OK: Thành công - 400 Bad Request: Lỗi cú pháp JSON - 401 Unauthorized: Sai thông tin - 422 Unprocessable: Lỗi validation dữ liệu - 429 Too Many Requests: Bị chặn do rate limit - 500 Internal Error: Lỗi hệ thống |
| POST /auth/refresh | Cần Refresh Token hợp lệ | - Thiếu hoặc gửi Token sai định dạng - Refresh Token đã hết hạn hoặc bị thu hồi (đã logout) | - 200 OK: Cấp Access Token mới thành công - 401 Unauthorized: Token hết hạn/sai chữ ký - 403 Forbidden: Token bị thu hồi - 500 Internal Error: Lỗi máy chủ |
| GET /posts/{id} | Yêu cầu Scope: posts:read trong Access Token | - Thiếu Header Authorization hoặc Access Token hết hạn - Token không chứa scope posts:read - Bài viết chế độ riêng tư và người dùng không có quyền xem (BOLA / API1) - Bài viết không tồn tại | - 200 OK: Trả về chi tiết bài viết - 401 Unauthorized: Chưa xác thực / token hết hạn - 403 Forbidden: Thiếu scope hoặc bị từ chối do vi phạm BOLA - 404 Not Found: Bài viết không tồn tại - 500 Internal Error: Lỗi máy chủ |
