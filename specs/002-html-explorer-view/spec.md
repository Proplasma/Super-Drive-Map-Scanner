# Feature Specification: Windows File Explorer HTML Viewer & Log Inspector

**Feature Branch**: `002-html-explorer-view`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Chế độ xem bản đồ/log file bằng giao diện HTML giống hệt Windows File Explorer, kèm tự dò tìm các lỗi liên quan đến upload hoặc scan."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Duyệt bản đồ ổ đĩa bằng giao diện HTML kiểu Windows File Explorer (Priority: P1)

Người dùng mở file HTML cục bộ (không cần bật server, không cần mạng) và duyệt toàn bộ ổ `D:\` và `E:\` giống hệt trải nghiệm Windows 11 File Explorer: thanh địa chỉ breadcrumb, cây thư mục bên trái, khung danh sách bên phải có cột Tên / Ngày sửa / Loại / Dung lượng, icon phân loại theo đuôi file, sắp xếp cột, Back/Forward/Up, chế độ Details / Icons và nút sao chép đường dẫn.

**Why this priority**: Giúp tra cứu bản đồ >100.000 file trực quan, thân thiện hơn nhiều so với đọc file CSV hoặc Markdown thô.

**Independent Test**: Chạy tạo giao diện HTML từ dữ liệu chỉ mục hiện tại, mở bằng trình duyệt qua giao thức file cục bộ và điều hướng qua nhiều thư mục trên `D:\` và `E:\`.

**Acceptance Scenarios**:

1. **Given** chỉ mục CSV của `D:\` và `E:\` đã tồn tại, **When** người dùng mở giao diện HTML File Explorer, **Then** màn hình hiển thị `This PC` với hai ổ `D:\` và `E:\` kèm tổng dung lượng, số file/thư mục và thanh trạng thái.
2. **Given** một thư mục chứa hàng trăm hoặc hàng nghìn file, **When** người dùng bấm vào thư mục đó, **Then** giao diện chỉ render các mục con trực tiếp của thư mục hiện tại (lazy rendering), đảm bảo phản hồi tức thì không giật lag.
3. **Given** người dùng nhấp vào thanh địa chỉ breadcrumb, nút Back/Forward/Up, hoặc tiêu đề cột để sắp xếp, **When** thao tác hoàn tất, **Then** danh sách cập nhật đúng thứ tự/vị trí và trạng thái được giữ chuẩn xác.

---

### User Story 2 - Tìm kiếm toàn bộ ổ đĩa ngay trong giao diện HTML (Priority: P1)

Người dùng gõ từ khóa hoặc phần mở rộng vào ô Search góc phải giống Windows Explorer để tìm kiếm trên toàn bộ >100.000 file của cả `D:\` và `E:\` và nhảy thẳng đến thư mục chứa file hoặc sao chép đường dẫn đầy đủ.

**Why this priority**: Tối ưu trải nghiệm tìm kiếm trực quan ngay trong trình duyệt.

**Independent Test**: Gõ từ khóa `ZFold3` hoặc `.pdf` trong ô tìm kiếm của trang HTML và xác nhận kết quả hiển thị đầy đủ đường dẫn, dung lượng, ngày sửa trong dưới 1 giây.

**Acceptance Scenarios**:

1. **Given** giao diện HTML đã tải dữ liệu chỉ mục, **When** người dùng nhập từ khóa (không phân biệt hoa/thường), **Then** khung chính chuyển sang danh sách kết quả khớp kèm nút mở thư mục cha và sao chép đường dẫn.

---

### User Story 3 - Xem Log hệ thống & chẩn đoán lỗi Scan/Upload trong HTML (Priority: P2)

Người dùng bấm nút **Logs & Diagnostics** ngay trên thanh công cụ để xem trạng thái lần chạy gần nhất, nhật ký ngày hôm nay và danh sách cảnh báo/lỗi (nếu có) liên quan đến quét ổ đĩa hoặc đồng bộ lên kho lưu trữ từ xa.

**Why this priority**: Đáp ứng nhu cầu kiểm tra, lưu trữ và phát hiện sớm lỗi scan/upload ngay trên cùng một giao diện trực quan.

**Independent Test**: Mở tab/ngăn Logs & Diagnostics trong HTML Explorer và đối chiếu nội dung hiển thị khớp với `logs/last_status.json`, log ngày hiện tại và `logs/errors.log`.

**Acceptance Scenarios**:

1. **Given** hệ thống đã ghi nhận lần chạy gần nhất và file log, **When** người dùng mở ngăn Logs & Diagnostics, **Then** màn hình hiển thị rõ trạng thái từng ổ đĩa, trạng thái upload/sync, cảnh báo kích thước file CSV (nếu tiệm cận giới hạn GitHub) và nội dung `errors.log` gần đây.

---

### Edge Cases

- Mở trực tiếp bằng `file://` trên Windows: phải không bị lỗi CORS hay yêu cầu server cục bộ.
- Tên file tiếng Việt, dấu ngoặc, ký tự đặc biệt (`#`, `'`, `&`, `<`, `>`): được escape an toàn khi render HTML (chống lỗi hiển thị và XSS).
- Số lượng file lớn (`>100.000` file): dùng cấu trúc cây nén và lazy rendering để file nhẹ, mở nhanh.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống MUST sinh bộ giao diện HTML ngoại tuyến (chạy trực tiếp qua `file://`, không cần server) lưu tại thư mục cục bộ `viewer/` (loại khỏi Git qua `.gitignore` để không làm phình kho lưu trữ).
- **FR-002**: Giao diện HTML MUST mô phỏng đầy đủ bố cục Windows File Explorer: Title/Tab bar, Command bar (Back/Forward/Up/Refresh/Copy Path/View toggle/Theme toggle/Logs), Breadcrumb Address bar, Search bar, Left Navigation Tree (`This PC`, `D:\`, `E:\`), Main Pane (Details & Icons view, sortable columns), và Status bar.
- **FR-003**: Giao diện HTML MUST hỗ trợ tìm kiếm toàn cục tức thì trên tất cả ổ đĩa đã quét, kèm sao chép đường dẫn Windows và nhảy về thư mục chứa file.
- **FR-004**: Giao diện HTML MUST tích hợp ngăn **Logs & Diagnostics** hiển thị trạng thái lần chạy gần nhất, log trong ngày, `errors.log` và cảnh báo sức khỏe (lỗi scan, lỗi upload, kích thước chỉ mục CSV).
- **FR-005**: Hệ thống MUST tự động cập nhật dữ liệu cho HTML Explorer sau mỗi lần chạy quét (chế độ tương tác & chạy ngầm), cung cấp lối tắt `OpenExplorer.bat`, cờ dòng lệnh `--html` / `--html-only`, và mục chọn trong menu chính `SuperDriveMap.bat`.

### Success Criteria *(mandatory)*

- **SC-001**: Mở `viewer/index.html` trực tiếp trên trình duyệt mất dưới 2 giây với >100.000 file.
- **SC-002**: Điều hướng giữa các thư mục phản hồi mượt mà (<50 ms mỗi lần mở thư mục).
- **SC-003**: Tìm kiếm từ khóa bất kỳ trả về kết quả trong dưới 500 ms.
- **SC-004**: Hiển thị chính xác 100% tên file tiếng Việt và ký tự đặc biệt mà không vỡ layout.
