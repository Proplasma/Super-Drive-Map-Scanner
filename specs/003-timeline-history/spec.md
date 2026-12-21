# Feature Specification: Timeline & Change History

**Feature Branch**: `003-timeline-history`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "Tính năng xem theo thời gian, tìm kiếm thay đổi các thư mục/file theo thời gian kiểu lịch sử thay đổi."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Xem dòng thời gian các mốc đồng bộ và thay đổi (Priority: P1)

Người dùng mở chế độ **History / Timeline** (trên HTML File Explorer hoặc trên cửa sổ dòng lệnh) để xem danh sách các mốc đồng bộ theo thời gian cùng thống kê số lượng file/thư mục **Mới thêm (Added)**, **Đã xóa (Deleted)**, **Sửa đổi (Modified)** và **Di chuyển (Moved)** giữa mỗi mốc liên tiếp.

**Why this priority**: Giúp theo dõi trực quan sự biến động dữ liệu trên `D:\` và `E:\` theo ngày mà không phải tự đọc `git diff` thô.

**Independent Test**: So sánh 2 mốc lịch sử có thêm, xóa, sửa và di chuyển file; xác nhận hệ thống liệt kê đúng cả 4 nhóm kèm số lượng và đường dẫn chính xác.

**Acceptance Scenarios**:

1. **Given** kho dữ liệu bản đồ có ít nhất 2 mốc đồng bộ, **When** người dùng mở mục History / Timeline, **Then** hệ thống hiển thị danh sách mốc thời gian mới nhất trước kèm số lượng `+Added`, `-Deleted`, `~Modified`, `⇄Moved`.
2. **Given** kho dữ liệu bản đồ mới chỉ có 1 mốc đồng bộ đầu tiên, **When** người dùng mở History / Timeline, **Then** hệ thống hiển thị mốc gốc ban đầu với thông báo rõ ràng rằng lịch sử thay đổi sẽ tự xuất hiện từ lần đồng bộ thứ 2 trở đi.

---

### User Story 2 - Lọc và tìm kiếm thay đổi theo từ khóa & loại sự kiện (Priority: P1)

Người dùng có thể gõ từ khóa tên file/thư mục và chọn loại thay đổi (`Added`, `Deleted`, `Modified`, `Moved`) để tra cứu nhanh khi nào một file hoặc thư mục cụ thể được thêm, xóa, sửa hay chuyển chỗ.

**Why this priority**: Đáp ứng nhu cầu tìm lại vị trí cũ/mới của file hoặc kiểm tra lịch sử một thư mục theo thời gian.

**Independent Test**: Tìm theo từ khóa và bộ lọc loại thay đổi trên dữ liệu nhiều mốc; xác nhận kết quả chỉ chứa đúng các sự kiện khớp.

**Acceptance Scenarios**:

1. **Given** người dùng đang xem lịch sử trong HTML Explorer, **When** chọn một mốc thời gian (hoặc chọn `Tất cả mốc`), bấm chip lọc `Moved` và nhập từ khóa, **Then** bảng chỉ hiển thị các mục khớp từ khóa và thuộc nhóm `Moved` kèm cả đường dẫn cũ và mới.
2. **Given** người dùng chạy lệnh tìm lịch sử trên dòng lệnh, **When** nhập từ khóa, **Then** màn hình in ra bảng các sự kiện thay đổi khớp kèm thời gian, loại thay đổi và đường dẫn.

---

### Edge Cases

- Đọc dữ liệu từ các mốc cũ không được thay đổi trạng thái thư mục làm việc hiện tại của kho dữ liệu.
- Một file có `size_bytes == 0` không nên ghép nhầm thành `Moved` chỉ vì trùng tên rỗng/kích thước 0.
- Khi số lượng thay đổi trong một lần đồng bộ rất lớn (ví dụ tổ chức lại hàng chục nghìn file), giới hạn số sự kiện lưu vào bản tóm tắt HTML nhưng vẫn giữ nguyên **tổng số đếm chính xác** cho từng loại để trình duyệt luôn mượt.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống MUST đọc danh sách các mốc đồng bộ từ lịch sử Git của kho dữ liệu bản đồ (`output_repo/`) mà không làm thay đổi thư mục làm việc hiện tại.
- **FR-002**: Hệ thống MUST phân loại thay đổi giữa 2 mốc bất kỳ thành 4 nhóm: `added`, `deleted`, `modified` (khác dung lượng hoặc ngày sửa), và `moved` (cùng tên file không phân biệt hoa/thường và cùng dung lượng `> 0`, khác đường dẫn).
- **FR-003**: Hệ thống MUST tích hợp ngăn **`🕒 History`** ngay trên thanh công cụ của HTML File Explorer, hỗ trợ chọn mốc thời gian, lọc theo loại thay đổi (`All`, `Added`, `Deleted`, `Modified`, `Moved`), tìm kiếm theo từ khóa và sao chép đường dẫn.
- **FR-004**: Hệ thống MUST hỗ trợ xem và tìm kiếm lịch sử trên dòng lệnh thông qua menu chính (`SuperDriveMap.bat`) và cờ `--history` / `--history-search <từ_khóa>`.

### Success Criteria *(mandatory)*

- **SC-001**: Hiển thị đúng 100% cả 4 loại thay đổi (`added`, `deleted`, `modified`, `moved`) khi kiểm thử trên kho Git giả lập 2 mốc.
- **SC-002**: Chuyển đổi giữa các mốc và lọc/tìm kiếm lịch sử trong HTML Explorer phản hồi trong dưới 100 ms.
