# PHÂN TÍCH GITHUB REST API VÀ CÁC API DESIGN PATTERNS

## 1. Giới thiệu

GitHub REST API cho phép ứng dụng bên ngoài tương tác với GitHub qua HTTP để quản lý repository, issue, pull request, người dùng và tự động hóa CI/CD.

| Thuộc tính | Mô tả |
|---|---|
| Base URL | `https://api.github.com` |
| Giao thức | HTTPS |
| Kiến trúc | REST |
| Định dạng phổ biến | JSON |
| Xác thực | Personal Access Token, OAuth, GitHub App |
| Tài liệu | [GitHub REST API](https://docs.github.com/en/rest) |


## 2. Các Design Patterns

### 2.1. Standard Methods — Phương thức chuẩn

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | `/repos/{owner}/{repo}/issues` | Liệt kê issue |
| GET | `/repos/{owner}/{repo}/issues/{number}` | Đọc một issue |
| POST | `/repos/{owner}/{repo}/issues` | Tạo issue |
| PATCH | `/repos/{owner}/{repo}/issues/{number}` | Sửa issue |
| DELETE | `/repos/{owner}/{repo}/labels/{name}` | Xóa nhãn |
| PUT | `/repos/{owner}/{repo}/pulls/{number}/merge` | Hợp nhất pull request (hành động nghiệp vụ) |

**Ưu điểm:** Ngữ nghĩa nhất quán, dễ tích hợp và dự đoán hành vi.

**Chú thích:** GET có tính safe; GET, PUT, DELETE có ngữ nghĩa idempotent theo HTTP. POST và PATCH không mặc nhiên idempotent. Idempotent không có nghĩa mọi lần gọi trả về cùng response. Endpoint merge là hành động nghiệp vụ, không phải ví dụ PUT thay thế toàn bộ tài nguyên.


### 2.2. Partial Update — Cập nhật một phần

```http
PATCH /repos/octocat/Hello-World/issues/10
```

```json
{
  "title": "Fix authentication error"
}
```

**Chú thích:** Chỉ sửa tiêu đề issue số 10, không cần gửi lại nội dung và trạng thái. Với thuộc tính dạng danh sách, cần đọc hợp đồng cập nhật cụ thể.

**Ưu điểm:** Payload nhỏ, hạn chế ghi đè dữ liệu không liên quan.

**Hạn chế:** Client cần hiểu ngữ nghĩa của từng trường.


### 2.3. Custom Methods — Phương thức tùy chỉnh

```http
POST /repos/{owner}/{repo}/actions/runs/{run_id}/rerun
POST /repos/{owner}/{repo}/actions/runs/{run_id}/cancel
```

**Chú thích:** Chạy lại hoặc hủy một workflow run. GitHub sử dụng đoạn đường dẫn hành động thay vì cú pháp `:run` trong bài giảng.

**Ưu điểm:** Biểu diễn rõ hành động không phù hợp CRUD.  
**Hạn chế:** Tăng số lượng endpoint và quy ước cần ghi nhớ.


### 2.4. Pagination — Phân trang

```http
GET /repos/octocat/Hello-World/issues?page=2&per_page=30
```

- `page=2`: trang thứ hai.
- `per_page=30`: tối đa 30 phần tử mỗi trang.
- Header `Link`: cung cấp URL điều hướng; client nên theo liên kết `rel="next"` nếu có.

**Ưu điểm:** Giảm kích thước response và bộ nhớ sử dụng.  
**Hạn chế:** Phải gọi nhiều request; phân trang theo số trang có thể lệch khi dữ liệu thay đổi. Không phải mọi endpoint GitHub đều sử dụng cùng loại phân trang.


### 2.5. Filtering — Lọc dữ liệu

```http
GET /repos/octocat/Hello-World/issues?state=open&labels=bug&sort=created&direction=desc
```

| Tham số | Ý nghĩa |
|---|---|
| state | Trạng thái issue |
| labels | Nhãn cần lọc |
| sort | Thuộc tính sắp xếp |
| direction | Chiều sắp xếp |

**Ưu điểm:** Giảm dữ liệu thừa, giảm xử lý phía client; kết hợp được với pagination.  
**Hạn chế:** Chỉ lọc được theo các trường API hỗ trợ.

**Chú thích:** Endpoint Issues có thể trả về cả pull request; phân biệt bằng trường `pull_request`.


### 2.6. Cross References — Tham chiếu tài nguyên

Response minh họa rút gọn:

```json
{
  "id": 101,
  "number": 10,
  "title": "Fix login error",
  "user": {
    "id": 123,
    "login": "octocat",
    "url": "https://api.github.com/users/octocat"
  }
}
```

**Chú thích:** Issue chứa thông tin rút gọn của người tạo và URL để truy vấn thêm chi tiết.

**Ưu điểm:** Thể hiện quan hệ rõ ràng, không cần nhúng toàn bộ profile.  
**Hạn chế:** Có thể phát sinh request bổ sung; dữ liệu nhúng có thể cũ.


### 2.7. Nested Resources — Tài nguyên lồng nhau

```http
GET /repos/{owner}/{repo}/issues/{issue_number}/comments
```

```mermaid
flowchart TD
    A[Repository] --> B[Issues]
    A --> C[Pull Requests]
    B --> D[Comments]
```

**Chú thích:** Comment được truy vấn trong ngữ cảnh issue thuộc repository.

**Ưu điểm:** Đường dẫn diễn đạt rõ quan hệ và ngữ cảnh.  
**Hạn chế:** Nếu lồng quá sâu sẽ tăng sự phụ thuộc vào cấu trúc phân cấp.


### 2.8. Batch Operations — Thao tác hàng loạt

```http
POST /repos/{owner}/{repo}/issues/10/labels
```

```json
{
  "labels": ["bug", "high-priority", "backend"]
}
```

**Chú thích:** Thêm nhiều nhãn cho một issue bằng một request. Đây là batch chuyên biệt, không phải hệ thống batch tổng quát. Không mặc định có tính atomic nếu tài liệu không cam kết.

**Ưu điểm:** Giảm network round-trip và số request.  
**Hạn chế:** Payload lớn hơn; không phải mọi thao tác đều hỗ trợ batch.


### 2.9. Long-running Operations — Thao tác dài

GitHub Actions chạy các tác vụ build, test và deploy bất đồng bộ. Workflow run đóng vai trò tương tự tài nguyên operation.

```http
GET /repos/{owner}/{repo}/actions/runs/{run_id}
```

```json
{
  "id": 123456,
  "status": "in_progress",
  "conclusion": null
}
```

```mermaid
sequenceDiagram
    participant C as Client
    participant G as GitHub
    participant R as Runner
    C->>G: Kích hoạt workflow
    G-->>C: Phản hồi HTTP
    G->>R: Thực thi workflow
    C->>G: GET workflow run
    G-->>C: in_progress
    R-->>G: Hoàn thành
    C->>G: GET workflow run
    G-->>C: completed, success
```

**Chú thích:** Client xác định run ID để theo dõi. Không khẳng định mọi endpoint kích hoạt workflow trả về HTTP 202 cùng operation ID như mẫu LRO chuẩn.

**Ưu điểm:** Không giữ kết nối HTTP trong thời gian chạy; theo dõi kết quả sau.  
**Hạn chế:** Cần quản lý vòng đời run; polling hoặc webhook để nhận kết quả.


### 2.10. Rerunnable Jobs — Công việc có thể chạy lại

Workflow được định nghĩa bằng YAML, có thể kích hoạt nhiều lần theo sự kiện, lịch hoặc yêu cầu.

```http
POST /repos/{owner}/{repo}/actions/runs/{run_id}/rerun
```

- **Workflow:** Cấu hình công việc.
- **Workflow run:** Lần thực thi.
- **Job:** Đơn vị công việc bên trong workflow.
- **Rerun:** Chạy lại workflow hoặc job.

**Ưu điểm:** Tái sử dụng cấu hình, hỗ trợ CI/CD và theo dõi lịch sử.  
**Hạn chế:** Cần quản lý cấu hình, quyền, chi phí và trạng thái thực thi.


### 2.11. Webhook — Thông báo hướng sự kiện

GitHub chủ động gửi HTTP POST đến endpoint đã đăng ký khi xuất hiện sự kiện như push, issue, pull request hoặc workflow hoàn thành.

```http
POST /webhooks/github
X-GitHub-Event: push
X-GitHub-Delivery: unique-delivery-id
X-Hub-Signature-256: sha256=...
```

**Chú thích:**
- `X-GitHub-Event`: Loại sự kiện.
- `X-GitHub-Delivery`: Định danh lần gửi, giữ nguyên khi yêu cầu gửi lại.
- `X-Hub-Signature-256`: Chữ ký HMAC để xác thực nếu đã cấu hình secret.

**Ưu điểm:** Giảm polling, hỗ trợ tự động hóa theo sự kiện.  
**Hạn chế:** Có thể nhận trùng, sai thứ tự hoặc bỏ lỡ thông báo. GitHub không tự động gửi lại webhook thất bại.


### 2.12. Request Deduplication — Chống xử lý trùng

Receiver có thể sử dụng `X-GitHub-Delivery` để tránh xử lý nghiệp vụ nhiều lần khi webhook được gửi lại.

```mermaid
flowchart TD
    A[Nhận và xác thực webhook] --> B{Delivery ID đã xử lý?}
    B -->|Có| C[Bỏ qua nghiệp vụ]
    B -->|Chưa| D[Xử lý và lưu ID nhất quán]
    C --> E[Trả 2xx]
    D --> E
```

**Ưu điểm:** Hạn chế tác dụng phụ trùng lặp.  
**Hạn chế:** Phải lưu và kiểm tra ID, bảo đảm tính nhất quán khi xử lý đồng thời.

**Chú thích:** Đây là cơ chế deduplication phía webhook receiver, không đồng nghĩa mọi POST của GitHub hỗ trợ `Idempotency-Key`.


### 2.13. Retry và Exponential Backoff — Khả năng chịu lỗi

GitHub cung cấp thông tin rate limit để client điều tiết request.

| Header | Ý nghĩa |
|---|---|
| X-RateLimit-Limit | Giới hạn request |
| X-RateLimit-Remaining | Số request còn lại |
| X-RateLimit-Reset | Thời điểm reset (Unix timestamp) |
| Retry-After | Số giây cần chờ, nếu có |

Khi bị rate limit, GitHub có thể trả 403 hoặc 429. Client cần ưu tiên Retry-After hoặc thời điểm reset theo loại giới hạn; nếu không có chỉ dẫn phù hợp với secondary rate limit, chờ ít nhất một phút. Nếu vẫn bị giới hạn, tăng dần thời gian chờ và giới hạn số lần thử.

**Ưu điểm:** Bảo vệ server, giảm quá tải.  
**Hạn chế:** Tăng thời gian chờ; cần logic retry phía client.

**Chú thích:** Không retry mọi lỗi 403; chỉ retry khi xác định nguyên nhân là rate limit hoặc lỗi có thể khôi phục. Cần xem xét idempotency trước khi retry thao tác ghi. Jitter là cải tiến bổ sung để tránh retry đồng thời.


## 3. Phân tích Anti-patterns và đề xuất cải thiện

### 3.1. Page-based Pagination trên dữ liệu thay đổi liên tục

**Vấn đề:** Endpoint Issues sử dụng số trang và kích thước trang. Vị trí phần tử có thể dịch chuyển giữa hai lần gọi.

Giả sử client đọc danh sách theo thứ tự mới nhất trước, mỗi trang ba issue:

| Thời điểm | Trang 1 | Trang 2 |
|---|---|---|
| Ban đầu | #6, #5, #4 | #3, #2, #1 |
| Sau khi thêm #7 | #7, #6, #5 | #4, #3, #2 |

Nếu client đã đọc trang 1 ở thời điểm đầu rồi đọc trang 2 ở thời điểm sau, issue #4 xuất hiện hai lần. Khi có phần tử bị xóa, dữ liệu cũng có thể bị bỏ sót.

**Hậu quả:** Trùng lặp, thiếu dữ liệu, khó đồng bộ chính xác.

**Đề xuất:** Dùng cursor dựa trên khóa sắp xếp ổn định, chẳng hạn thời gian tạo và ID duy nhất.

```http
GET /repos/{owner}/{repo}/issues?cursor=encoded_cursor&per_page=30
```

> Đây là endpoint **đề xuất**, không phải cú pháp cursor được công bố cho endpoint Issue đang phân tích. Cursor hạn chế lệch trang nhưng không mặc nhiên bảo đảm snapshot nhất quán.

**Đánh giá:** Phân trang theo số trang không luôn sai; đây là anti-pattern trong trường hợp dữ liệu thay đổi thường xuyên và yêu cầu đồng bộ chính xác.


### 3.2. Over-fetching — Trả dữ liệu dư thừa

**Vấn đề:** Client chỉ cần số issue, tiêu đề và trạng thái nhưng endpoint có thể trả thêm người dùng, nhãn, assignee, timestamp và các URL.

**Hậu quả:** Tăng băng thông, payload, thời gian phân tích JSON và bộ nhớ.

**Đề xuất:** Hỗ trợ Field Mask.

```http
GET /repos/octocat/Hello-World/issues?fields=number,title,state
```


**Giải pháp hiện có:** Có thể cân nhắc GraphQL để chọn các trường cần thiết. REST cũng hỗ trợ các biểu diễn media type cho một số endpoint nhưng không tương đương Field Mask tổng quát.


### 3.3. Hạn chế về khả năng khôi phục webhook

**Vấn đề:** GitHub không tự động gửi lại webhook thất bại. Nếu receiver bị gián đoạn, thông báo có thể bị bỏ lỡ.

**Hậu quả:** Tăng chi phí vận hành và nguy cơ mất đồng bộ.

**Đề xuất:** Tự động retry có giới hạn với backoff và jitter; lưu delivery ID, xác thực và chống xử lý trùng.

GitHub cung cấp cơ chế gửi lại chủ động:

```http
POST /repos/{owner}/{repo}/hooks/{hook_id}/deliveries/{delivery_id}/attempts
```

**Chú thích:** Đây là hạn chế về khả năng chịu lỗi mặc định, không phải thiếu hoàn toàn cơ chế khôi phục.


## 4. Tổng hợp

| Pattern | Mức độ áp dụng | Lợi ích / đánh đổi |
|---|---|---|
| Standard Methods | Có | Nhất quán / cần hiểu ngữ nghĩa |
| Partial Update | Có | Payload nhỏ / kiểm tra trường |
| Partial Retrieval | Hạn chế | Giảm payload / thiếu Field Mask tổng quát |
| Custom Methods | Có | Rõ nghiệp vụ / nhiều endpoint |
| Pagination | Có | Giảm response / nhiều request |
| Filtering | Có | Giảm dữ liệu thừa / giới hạn trường |
| Cross References | Có | Liên kết gọn / request bổ sung |
| Nested Resources | Có | Rõ quan hệ / đường dẫn dài |
| Batch Operations | Chuyên biệt | Giảm round-trip / payload lớn |
| Long-running Operations | Cơ chế tương đương | Không giữ kết nối / quản lý run |
| Rerunnable Jobs | Có | Tái sử dụng / quản lý lịch sử |
| Webhook | Có | Giảm polling / quản lý delivery |
| Deduplication | Phía receiver | Chống trùng / lưu ID |
| Retry và Backoff | Phía client | Chịu lỗi / tăng thời gian chờ |

Các chỉ số nên đo khi đánh giá hiệu năng thực tế: latency, throughput, server load, kích thước payload, số request và chi phí lưu trữ. Bài phân tích chưa thực hiện benchmark nên không đưa ra kết luận định lượng.

## 5. Kết luận

GitHub REST API kết hợp nhiều mẫu thiết kế phù hợp với bài giảng, từ các phương thức HTTP chuẩn, truy vấn dữ liệu, quan hệ tài nguyên đến xử lý bất đồng bộ và khả năng chịu lỗi. Tuy nhiên, các hạn chế về page-based pagination, over-fetching và khôi phục webhook cho thấy không có mẫu thiết kế nào tối ưu cho mọi tình huống.

Việc lựa chọn pattern cần cân bằng tính đơn giản, hiệu năng, khả năng mở rộng, độ tin cậy và tương thích với client hiện có.

## 6. Tài liệu tham khảo

1. [GitHub — REST API endpoints for issues](https://docs.github.com/en/rest/issues/issues)
2. [GitHub — REST API endpoints for pull requests](https://docs.github.com/en/rest/pulls/pulls)
3. [GitHub — REST API endpoints for labels](https://docs.github.com/en/rest/issues/labels)
4. [GitHub — REST API endpoints for workflow runs](https://docs.github.com/en/rest/actions/workflow-runs)
5. [GitHub — Using pagination in the REST API](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api)
6. [GitHub — REST API endpoints for issue comments](https://docs.github.com/en/rest/issues/comments)
7. [GitHub — Best practices for using webhooks](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks)
8. [GitHub — Handling failed webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries)
9. [GitHub — Troubleshooting webhooks](https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/troubleshooting-webhooks)
10. [GitHub — Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
11. [GitHub — Best practices for using the REST API](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)
12. [GitHub — GraphQL API](https://docs.github.com/en/graphql)
13. [GitHub — REST API endpoints for repository webhooks](https://docs.github.com/en/rest/repos/webhooks)