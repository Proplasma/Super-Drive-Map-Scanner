# Feature Specification: Super Drive Map Scanner

**Feature Branch**: `001-drive-map-scanner`

**Created**: 2026-12-21

**Status**: Clarified

**Input**: User description: "Hệ thống quét ổ D: và E: đến từng file, tạo bản đồ thư mục dạng cây dễ duyệt và chỉ mục phẳng dễ tìm kiếm, đồng bộ định kỳ lên kho lưu trữ riêng tư có lịch sử thay đổi, kèm giao diện tương tác trên cửa sổ dòng lệnh có thanh tiến trình, công cụ tìm kiếm nhanh, các lối tắt chạy tay và hệ thống ghi log hoạt động cục bộ để lưu trữ/chẩn đoán."

## Clarifications

### Session 2026-12-21

- Q: Khi một thư mục gốc quá lớn khiến file Markdown vượt ngưỡng hiển thị tốt của GitHub (~500 KB), xử lý thế nào? → A: Tự động chia theo thư mục cấp 2 (ví dụ `maps/D/01_Projects/AntiGravity.md`), chỉ cắt phần (`_partN.md`) khi bản thân một thư mục cấp 2 vẫn vượt ~500 KB.
- Q: Đẩy mã nguồn công cụ chung với dữ liệu bản đồ lên cùng 1 repo hay tách 2 repo riêng? → A: Tách riêng 2 Private Repo — 1 repo chứa mã nguồn công cụ (`Super-Drive-Map-Scanner`), 1 repo riêng chỉ chứa dữ liệu bản đồ (`maps/`, `index/`, `README.md`) để lịch sử commit của bản đồ sạch sẽ.
- Q: Lịch chạy tự động hàng ngày chạy lúc mấy giờ và chế độ hiển thị ra sao? → A: Chạy lúc **21:00 mỗi ngày** (tự chạy bù nếu máy tắt lúc đó), chạy ngầm hoàn toàn không bật cửa sổ CMD và ghi log đầy đủ vào `logs/`.
- Q: Xử lý symlink/junction, file rác hệ điều hành và mã hóa CSV thế nào? → A: Bỏ qua symlink/junction (tránh lặp vô hạn) và file rác hệ điều hành (`desktop.ini`, `Thumbs.db`, `.DS_Store`); xuất CSV chuẩn **UTF-8 with BOM** để mở trực tiếp bằng Excel không lỗi tiếng Việt.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Quét ổ đĩa và xuất bản đồ tìm kiếm được (Priority: P1)

Người dùng có thể quét toàn bộ nội dung ổ `D:\` và `E:\` đến tận từng file (bỏ qua các thư mục kỹ thuật/hệ thống gây nhiễu) để tạo ra bản đồ cây thư mục trực quan chia theo từng thư mục gốc cùng bảng chỉ mục phẳng chứa đường dẫn, tên file, phần mở rộng, dung lượng và thời điểm sửa đổi gần nhất.

**Why this priority**: Đây là giá trị cốt lõi (MVP) của toàn hệ thống — nếu chỉ hoàn thành câu chuyện này, người dùng đã có bản đồ đầy đủ để duyệt và tra cứu file trên máy.

**Independent Test**: Chạy tác vụ quét cục bộ trên hai ổ `D:\` và `E:\`, sau đó kiểm tra bản đồ tổng quan, bản đồ cây theo từng thư mục gốc và bảng chỉ mục phẳng đều được tạo đầy đủ, không chứa dữ liệu từ các thư mục bị loại trừ.

**Acceptance Scenarios**:

1. **Given** ổ `D:\` và `E:\` có nhiều thư mục và file ở nhiều cấp, **When** người dùng chạy tác vụ quét, **Then** hệ thống tạo bản đồ tổng quan ghi nhận tổng số thư mục, tổng số file, tổng dung lượng và thời gian cập nhật, cùng bản đồ chi tiết theo từng thư mục gốc và bảng chỉ mục cho từng ổ.
2. **Given** trong ổ đĩa có các thư mục kỹ thuật hoặc hệ thống (`.git`, `node_modules`, `.venv`, `__pycache__`, `$RECYCLE.BIN`, `System Volume Information`), **When** tác vụ quét chạy qua các đường dẫn này, **Then** hệ thống bỏ qua chúng hoàn toàn và không đưa nội dung bên trong vào bản đồ hay chỉ mục.
3. **Given** trong quá trình quét có file/thư mục bị khóa hoặc thiếu quyền truy cập, **When** hệ thống gặp lỗi đọc, **Then** hệ thống bỏ qua mục lỗi, ghi nhận cảnh báo vào nhật ký hoạt động và tiếp tục quét hết các mục còn lại mà không bị dừng đột ngột.

---

### User Story 2 - Tìm kiếm file tức thì từ chỉ mục (Priority: P1)

Người dùng có thể nhập từ khóa tên file hoặc phần mở rộng để tìm nhanh vị trí lưu trữ thực tế của file trên ổ `D:\` và `E:\` mà không phải chờ quét lại ổ đĩa.

**Why this priority**: Mục tiêu chính của việc tạo bản đồ là giúp tìm kiếm file nhanh và chính xác hơn sau khi sắp xếp lại ổ đĩa.

**Independent Test**: Khi đã có file chỉ mục hợp lệ, mở chế độ tìm kiếm và nhập từ khóa/đuôi file; hệ thống trả về danh sách kết quả khớp kèm đường dẫn đầy đủ, dung lượng và ngày sửa đổi.

**Acceptance Scenarios**:

1. **Given** chỉ mục của ổ `D:\` và `E:\` đã tồn tại, **When** người dùng nhập từ khóa (không phân biệt hoa/thường), **Then** hệ thống hiển thị các mục khớp gồm đường dẫn đầy đủ, dung lượng dễ đọc và ngày sửa đổi gần nhất.
2. **Given** người dùng lọc theo phần mở rộng hoặc tìm một từ khóa không có kết quả, **When** hệ thống hoàn tất tra cứu, **Then** nếu có kết quả sẽ hiển thị giới hạn gọn gàng kèm tổng số mục tìm thấy; nếu không có kết quả sẽ thông báo rõ ràng và cho phép tìm tiếp.

---

### User Story 3 - Đồng bộ định kỳ lên kho lưu trữ riêng tư với lịch sử thay đổi (Priority: P2)

Người dùng có thể đồng bộ bản đồ mới nhất lên một kho lưu trữ riêng tư trực tuyến (giữ nguyên toàn bộ tên file/thư mục, không ẩn) với lịch sử các thay đổi theo thời gian, đồng thời đặt lịch tự động chạy ngầm mỗi ngày 1 lần và tự chạy bù nếu máy tắt vào thời điểm đến lịch.

**Why this priority**: Giúp người dùng tra cứu bản đồ từ bất kỳ thiết bị nào và theo dõi được lịch sử thêm/xóa/di chuyển file theo ngày.

**Independent Test**: Chạy tác vụ quét & đồng bộ khi có thay đổi mới trên ổ đĩa và kiểm tra có bản lưu mới trên kho từ xa; chạy lại lần nữa khi không có thay đổi để xác nhận không tạo bản lưu rỗng.

**Acceptance Scenarios**:

1. **Given** bản đồ mới có sự khác biệt so với bản lưu trước đó, **When** tác vụ đồng bộ chạy khi có kết nối mạng, **Then** hệ thống lưu lại bản thay đổi với mốc thời gian rõ ràng và đẩy lên kho riêng tư từ xa.
2. **Given** không có bất kỳ thay đổi nào trên ổ đĩa kể từ lần đồng bộ trước, **When** tác vụ đồng bộ chạy lại, **Then** hệ thống không tạo bản lưu rỗng và ghi nhận trạng thái không có thay đổi.
3. **Given** máy tính mất kết nối mạng hoặc đẩy dữ liệu thất bại trong lúc chạy ngầm, **When** tác vụ kết thúc, **Then** bản đồ cục bộ vẫn được giữ nguyên, lỗi được ghi chi tiết vào nhật ký lỗi để lần chạy kế tiếp có thể đồng bộ bù.

---

### User Story 4 - Giao diện tương tác dòng lệnh, thanh tiến trình và lối tắt chạy nhanh (Priority: P2)

Người dùng có thể mở ứng dụng qua lối tắt chạy nhanh để điều khiển toàn bộ chức năng bằng menu tương tác trên màn hình dòng lệnh, theo dõi tiến trình quét/đồng bộ trực quan theo thời gian thực và kích hoạt trực tiếp tác vụ quét-đồng bộ hoặc tìm kiếm chỉ bằng một thao tác bấm.

**Why this priority**: Giúp trải nghiệm sử dụng hàng ngày đơn giản, rõ ràng và biết chính xác hệ thống đang làm tới đâu thay vì màn hình trống.

**Independent Test**: Khởi chạy lối tắt menu chính, thực hiện lần lượt các mục (quét cục bộ, tìm kiếm, xem trạng thái/nhật ký, kiểm tra lịch tự động) và xác nhận hiển thị rõ thanh tiến trình, trạng thái hoàn thành và phản hồi lỗi thân thiện.

**Acceptance Scenarios**:

1. **Given** người dùng mở menu tương tác chính, **When** ứng dụng khởi động, **Then** màn hình hiển thị rõ các lựa chọn: (1) Quét & Đồng bộ, (2) Chỉ Quét cục bộ, (3) Tìm kiếm nhanh, (4) Xem nhật ký & trạng thái hệ thống, (5) Quản lý lịch tự động, (6) Thoát.
2. **Given** người dùng kích hoạt tác vụ quét hoặc đồng bộ ở chế độ tương tác, **When** tác vụ đang chạy, **Then** màn hình hiển thị thanh tiến trình cập nhật liên tục kèm tên ổ đĩa/giai đoạn hiện tại, số file đã quét và tóm tắt kết quả sau khi xong.
3. **Given** người dùng muốn chạy nhanh mà không vào menu, **When** người dùng mở lối tắt quét-đồng bộ nhanh hoặc lối tắt tìm kiếm nhanh, **Then** tác vụ tương ứng chạy thẳng và giữ kết quả trên màn hình để người dùng xem trước khi đóng.

---

### User Story 5 - Nhật ký hoạt động hệ thống và tự động dọn dẹp (Priority: P3)

Mọi lần chạy (cả chạy tay tương tác lẫn chạy ngầm theo lịch) đều được ghi nhật ký chi tiết phục vụ theo dõi, lưu trữ và chẩn đoán sự cố, đồng thời hệ thống tự động xoay vòng để không tích tụ quá nhiều file nhật ký cũ.

**Why this priority**: Rất cần thiết cho việc vận hành ổn định lâu dài và sửa lỗi khi có sự cố quyền truy cập hoặc mất mạng lúc chạy ngầm.

**Independent Test**: Chạy thử một lượt quét thành công và một lượt mô phỏng lỗi đẩy dữ liệu, sau đó kiểm tra file nhật ký ngày hiện tại, file tổng hợp lỗi và xem lại trong mục xem trạng thái của menu; xác minh nhật ký cũ quá thời hạn bị dọn và không được đưa lên kho lưu trữ trực tuyến.

**Acceptance Scenarios**:

1. **Given** bất kỳ tác vụ quét, đồng bộ hoặc cập nhật lịch nào được thực thi, **When** tác vụ bắt đầu, diễn ra và kết thúc, **Then** hệ thống ghi đầy đủ mốc thời gian, loại tác vụ, mức độ (thông tin/cảnh báo/lỗi), thời lượng chạy và kết quả vào file nhật ký theo ngày.
2. **Given** xảy ra lỗi hoặc cảnh báo trong khi quét/đồng bộ, **When** hệ thống ghi nhận sự kiện, **Then** sự kiện đó đồng thời được ghi vào file tổng hợp lỗi để người dùng dễ kiểm tra nhanh.
3. **Given** trong thư mục nhật ký có các file cũ hơn 30 ngày, **When** tác vụ mới khởi chạy, **Then** hệ thống tự động xóa các file nhật ký quá 30 ngày và đảm bảo toàn bộ thư mục nhật ký luôn chỉ lưu cục bộ (không đồng bộ lên kho trực tuyến).

---

### Edge Cases

- Ổ `D:\` hoặc `E:\` tạm thời không gắn vào máy hoặc không truy cập được: hệ thống ghi lỗi rõ ràng, vẫn xử lý ổ còn lại nếu có thể và không làm hỏng bản đồ trước đó của ổ bị thiếu.
- Tên file hoặc thư mục chứa ký tự Unicode/tiếng Việt có dấu, emoji hoặc đường dẫn rất dài: hệ thống xử lý và hiển thị chính xác, không bị lỗi mã hóa ký tự.
- Thư mục có số lượng file rất lớn hoặc file cây bản đồ vượt ngưỡng hiển thị thoải mái trên giao diện web: việc tách theo từng thư mục gốc (và chia phần nếu một thư mục gốc quá lớn) giúp bản đồ luôn dễ mở và dễ tìm.
- Hai tác vụ quét/đồng bộ vô tình chạy chồng lấn (ví dụ chạy tay đúng lúc lịch tự động kích hoạt): hệ thống phát hiện đang có phiên chạy khác và ngăn ghi đè dữ liệu đồng thời.
- Kho lưu trữ trực tuyến chưa được kết nối hoặc người dùng mất mạng khi đồng bộ: bản đồ cục bộ vẫn hoàn tất và lưu an toàn; hệ thống thông báo rõ bước đồng bộ thất bại để người dùng xử lý sau.
- Đường dẫn mang tính cá nhân/nhạy cảm: theo yêu cầu người dùng, không ẩn tên file/thư mục trong bản đồ, nhưng toàn bộ bản đồ chỉ được phép đồng bộ lên kho lưu trữ **riêng tư**.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống MUST quét đệ quy toàn bộ ổ `D:\` và `E:\` đến tận từng file và ghi nhận tối thiểu: ổ đĩa, đường dẫn đầy đủ, tên file, phần mở rộng, dung lượng và thời gian sửa đổi gần nhất.
- **FR-002**: Hệ thống MUST tự động loại trừ các thư mục kỹ thuật/hệ thống đã định nghĩa (`.git`, `node_modules`, `.venv`, `__pycache__`, `$RECYCLE.BIN`, `System Volume Information`), bỏ qua các file rác hệ điều hành (`desktop.ini`, `Thumbs.db`, `.DS_Store`) và các liên kết mềm/điểm nối thư mục (symlink/junction) để tránh lặp vô hạn hoặc đếm trùng. Danh sách loại trừ phải cấu hình được mà không cần sửa mã nguồn.
- **FR-003**: Hệ thống MUST xuất bản đồ ở hai dạng song song: (a) bản đồ tổng quan kèm cây thư mục phân tách theo từng thư mục gốc của mỗi ổ — tự động tách xuống cấp 2 nếu file vượt ngưỡng ~500 KB (và chia phần nếu một nhánh cấp 2 vẫn vượt ngưỡng) để luôn dễ duyệt và tìm kiếm, và (b) bảng chỉ mục phẳng cho từng ổ mã hóa UTF-8 có BOM để mở chính xác tiếng Việt trên phần mềm bảng tính.
- **FR-004**: Hệ thống MUST cung cấp chức năng tìm kiếm nhanh trên dữ liệu chỉ mục cục bộ theo từ khóa tên file/đường dẫn (không phân biệt hoa/thường) và/hoặc phần mở rộng, trả về đường dẫn, dung lượng dễ đọc và ngày sửa đổi.
- **FR-005**: Hệ thống MUST đồng bộ dữ liệu bản đồ (`maps/`, `index/`, `README.md`) lên một kho lưu trữ riêng tư chuyên biệt tách rời khỏi kho mã nguồn công cụ, giữ nguyên lịch sử thay đổi theo từng lần có cập nhật và không tạo bản lưu rỗng khi dữ liệu không thay đổi.
- **FR-006**: Hệ thống MUST cung cấp cấu hình lịch tự động chạy ngầm lúc 21:00 mỗi ngày (tự chạy bù khi máy hoạt động lại nếu bỏ lỡ lịch, không bật cửa sổ dòng lệnh), kèm khả năng cài đặt, kiểm tra trạng thái và gỡ bỏ lịch ngay trong ứng dụng.
- **FR-007**: Hệ thống MUST cung cấp giao diện tương tác trên cửa sổ dòng lệnh gồm menu chọn chức năng, thanh tiến trình cập nhật trực tiếp theo từng giai đoạn/ổ đĩa và bảng tóm tắt kết quả sau mỗi tác vụ.
- **FR-008**: Hệ thống MUST đi kèm các lối tắt chạy nhanh cho phép: (a) mở menu tương tác chính, (b) chạy thẳng tác vụ quét & đồng bộ, và (c) mở thẳng chế độ tìm kiếm nhanh.
- **FR-009**: Hệ thống MUST ghi nhật ký hoạt động chi tiết vào file theo ngày (`YYYY-MM-DD`) và ghi riêng các lỗi/cảnh báo vào file tổng hợp lỗi cho cả chế độ chạy tay lẫn chế độ chạy ngầm.
- **FR-010**: Hệ thống MUST tự động xoay vòng/xóa các file nhật ký cũ hơn 30 ngày và MUST giữ toàn bộ nhật ký hoạt động ở cục bộ (không đồng bộ lên kho lưu trữ trực tuyến).
- **FR-011**: Hệ thống MUST xử lý an toàn các lỗi đọc file, thiếu quyền truy cập, mất mạng hoặc trùng lặp phiên chạy mà không làm sập toàn bộ tác vụ hay làm hỏng bản đồ hợp lệ trước đó.
- **FR-012**: Hệ thống MUST hiển thị đầy đủ bản trạng thái vận hành gần nhất (thời điểm chạy gần nhất, kết quả quét/đồng bộ, số lượng file/dung lượng mỗi ổ, các lỗi gần đây) trong giao diện người dùng.

### Key Entities

- **Mục Tệp (`FileEntry`)**: Đại diện cho một file trên ổ đĩa với các thuộc tính ổ đĩa, đường dẫn đầy đủ, tên, phần mở rộng, dung lượng và thời gian sửa đổi gần nhất.
- **Bản Đồ Nhánh (`BranchMap`)**: Đại diện cho bản đồ cây thư mục của một thư mục gốc cụ thể trên ổ `D:\` hoặc `E:\`, kèm thống kê số lượng file, thư mục và tổng dung lượng của nhánh đó.
- **Bản Chụp Quét (`ScanSnapshot`)**: Đại diện cho một lần quét hoàn chỉnh gồm thời gian bắt đầu/kết thúc, danh sách ổ đã quét, tổng số file/thư mục/dung lượng, số mục bị bỏ qua do lỗi và trạng thái thay đổi so với lần trước.
- **Sự Kiện Nhật Ký (`LogEntry`)**: Đại diện cho một bản ghi hoạt động hoặc lỗi gồm mốc thời gian, nguồn chạy (tương tác/tự động), mức độ, nội dung tác vụ và chi tiết lỗi (nếu có).
- **Cấu Hình Hệ Thống (`ScannerConfig`)**: Đại diện cho thiết lập ổ đĩa mục tiêu, danh sách thư mục loại trừ, giới hạn dung lượng file bản đồ, số ngày lưu nhật ký và lịch tự động hàng ngày.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Hệ thống quét xong toàn bộ ổ `D:\` và `E:\` (sau khi loại trừ thư mục kỹ thuật) và xuất đầy đủ bản đồ + chỉ mục trong dưới 2 phút trên máy làm việc thông thường.
- **SC-002**: 95% truy vấn tìm kiếm nhanh từ chỉ mục cục bộ trả về kết quả trong dưới 1 giây.
- **SC-003**: 100% thư mục nằm trong danh sách loại trừ mặc định không xuất hiện bất kỳ file nào trong bản đồ hoặc bảng chỉ mục.
- **SC-004**: 100% lần chạy khi không có thay đổi dữ liệu đều không tạo ra bản lưu lịch sử rỗng trên kho lưu trữ từ xa.
- **SC-005**: 100% lần chạy tay và chạy ngầm đều tạo hoặc cập nhật bản ghi tương ứng trong file nhật ký ngày hiện tại, và không có file nhật ký nào bị đưa lên kho lưu trữ trực tuyến.
- **SC-006**: 0% trường hợp lỗi quyền truy cập đơn lẻ trên một file/thư mục làm dừng toàn bộ quá trình quét.
- **SC-007**: Người dùng có thể mở lối tắt, chọn quét & đồng bộ hoặc tìm kiếm và đọc hiểu kết quả chỉ với 1–2 thao tác mà không cần nhớ tham số dòng lệnh phức tạp.

## Assumptions

- Hệ thống được đặt và vận hành tại `D:\01_Projects\Bots_Automation\Window-Local-Tools\Super-Drive-Map-Scanner` trên máy Windows của người dùng.
- Kho lưu trữ trực tuyến đích là một kho riêng tư (private) thuộc tài khoản cá nhân của người dùng; người dùng sẽ tạo sẵn hoặc cung cấp địa chỉ kho này khi kết nối đồng bộ lần đầu.
- Công cụ chỉ thực hiện thao tác đọc đối với dữ liệu trên ổ `D:\` và `E:\` (không bao giờ sửa đổi, di chuyển hay xóa file gốc của người dùng ngoài việc ghi dữ liệu đầu ra và nhật ký trong chính thư mục dự án).
- Khi lưu bản đồ, tên file và thư mục được giữ nguyên đầy đủ (không che/ẩn) vì kho lưu trữ đích ở chế độ riêng tư.
- Nhật ký hoạt động chỉ cần lưu giữ 30 ngày gần nhất tại máy cục bộ là đủ cho nhu cầu theo dõi và sửa lỗi.
