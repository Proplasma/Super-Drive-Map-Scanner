# Super Drive Map Scanner

Công cụ quét ổ đĩa Windows (`D:\`, `E:\` hoặc tùy chỉnh) đến từng file, tạo bản đồ cây Markdown dễ duyệt trên GitHub, bảng chỉ mục CSV (UTF-8 BOM) tìm kiếm siêu nhanh, giao diện **HTML kiểu Windows 11 File Explorer**, theo dõi **lịch sử thay đổi theo thời gian (Timeline / History)**, đồng bộ định kỳ lên **GitHub Private Repo** riêng biệt (`output_repo/`), và hệ thống log hoạt động cục bộ (`logs/`).

## Bắt đầu nhanh (Clone về là chạy ngay!)
**Yêu cầu:** Windows + Python 3.9+ (đã thêm vào `PATH`) + Git (nếu dùng đồng bộ GitHub).

```bat
git clone https://github.com/Proplasma/Super-Drive-Map-Scanner.git
cd Super-Drive-Map-Scanner
SuperDriveMap.bat
```

Ở **lần chạy đầu tiên**, tất cả file `.bat` sẽ tự động gọi `_ensure_env.bat` để tạo `.venv` và cài đặt thư viện (`rich`) — không cần cài thủ công!

## Lối tắt chạy nhanh
- **`SuperDriveMap.bat`** — Mở menu tương tác đầy đủ (Quét, Sync, Search, Logs, Lịch, HTML Explorer, History).
- **`QuickSync.bat`** — Quét & đồng bộ thẳng lên GitHub.
- **`QuickSearch.bat`** — Mở thẳng ô tìm kiếm nhanh trong CSV index.
- **`OpenExplorer.bat`** — Tự quét (nếu chưa có dữ liệu) rồi mở giao diện **HTML File Explorer** (kèm tab **History / Timeline** và **Logs & Diagnostics**).
- **`setup.bat`** — Chỉ cài đặt môi trường `.venv` + thư viện.

## Cấu hình (`config.json`)
- `target_drives`: Danh sách ổ quét (mặc định `["D:\\", "E:\\"]`).
- `exclude_dirs`: Thư mục kỹ thuật/hệ thống bỏ qua (`.git`, `node_modules`, `.venv`, `__pycache__`, `$RECYCLE.BIN`, `System Volume Information`).
- `exclude_files`: File rác OS bỏ qua (`desktop.ini`, `Thumbs.db`, `.DS_Store`).
- `md_max_kb`: Ngưỡng dung lượng tách file Markdown xuống cấp 2 (mặc định `500` KB).
- `log_retention_days`: Số ngày giữ log cục bộ (mặc định `30`).
- `schedule_time`: Giờ chạy tự động hàng ngày trên Windows Task Scheduler (mặc định `21:00`).
- `remote_repo_url`: URL của **Private Repo riêng** chỉ chứa `maps/`, `index/`, `README.md`.

## Ghi chú kết nối 2 Repo tách rời
1. Repo này (`Super-Drive-Map-Scanner`): chỉ chứa mã nguồn công cụ (`.gitignore` đã loại `.venv/`, `logs/`, `output_repo/`, `viewer/`).
2. Repo dữ liệu bản đồ (`output_repo/`): cấu hình URL trong `config.json` (hoặc chọn mục `6` trong menu `SuperDriveMap.bat`).
