# Webhook demo

## Cài dependencies và khởi động hai service
***Terminal 1 — Merchant Service, cổng 5001\
Terminal 2 — Payment Service, cổng 5002***
![alt text](image.png)

## Chạy các kịch bản
***Chạy lần đầu hiện lỗi nhưng thử lại thành công***\
Chạy lỗi lần thứ nhất trả về http `500` và sender tự động gửi lại cùng event id
![alt text](image-1.png)
Kiểm tra /stats
![alt text](image-2.png)

***Chạy kịch bản gửi lại sự kiện đã xử lý***
Receiver ghi log Duplicate event ignored và trả `200`. duplicate_events tăng lên 1, doanh thu vẫn là 300000 và số sự kiện đã xử lý vẫn giữ nguyên.
![alt text](image-3.png)

***Chữ ký không hợp lệ***\
Webhook trả `401`.\
/stats giữ nguyên các giá trị
![alt text](image-4.png)

/events chỉ có sựu kiện ở kịch bản 2
![alt text](image-5.png)