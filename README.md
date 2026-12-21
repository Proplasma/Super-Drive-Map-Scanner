# Super Drive Map Scanner

Công cụ quét ổ `D:\` và `E:\` đến từng file, tạo bản đồ cây Markdown dễ duyệt trên GitHub và bảng chỉ mục CSV (UTF-8 BOM) tìm kiếm siêu nhanh, đồng bộ định kỳ lên **GitHub Private Repo** riêng biệt (`output_repo/`), kèm giao diện CMD tương tác (`rich`), thanh tiến trình và log hoạt động cục bộ (`logs/`).

## Lối tắt chạy nhanh
- **`SuperDriveMap.bat`** — Mở menu tương tác chính.
- **`QuickSync.bat`** — Quét & đồng bộ thẳng lên GitHub.
- **`QuickSearch.bat`** — Mở thẳng ô tìm kiếm nhanh trong CSV index.
- **`OpenExplorer.bat`** — Sinh & mở giao diện **HTML File Explorer** (giống Windows 11 File Explorer, kèm tab **History / Timeline** và **Logs & Diagnostics**).

## Cấu hình (`config.json`)
- `target_drives`: Danh sách ổ quét (mặc định `["D:\\", "E:\\"]`).
- `exclude_dirs`: Thư mục kỹ thuật/hệ thống bỏ qua (`.git`, `node_modules`, `.venv`, `__pycache__`, `$RECYCLE.BIN`, `System Volume Information`).
- `exclude_files`: File rác OS bỏ qua (`desktop.ini`, `Thumbs.db`, `.DS_Store`).
- `md_max_kb`: Ngưỡng dung lượng tách file Markdown xuống cấp 2 (mặc định `500` KB).
- `log_retention_days`: Số ngày giữ log cục bộ (mặc định `30`).
- `schedule_time`: Giờ chạy tự động hàng ngày trên Windows Task Scheduler (mặc định `21:00`).
- `remote_repo_url`: URL của **Private Repo riêng** chỉ chứa `maps/`, `index/`, `README.md`.

## Ghi chú kết nối 2 Repo tách rời
1. Repo này (`Super-Drive-Map-Scanner`): chỉ chứa mã nguồn công cụ (`.gitignore` đã loại `.venv/`, `logs/`, `output_repo/`).
2. Repo dữ liệu bản đồ (`output_repo/`): cấu hình URL trong `config.json` (hoặc chọn mục `6` trong menu `SuperDriveMap.bat`).
