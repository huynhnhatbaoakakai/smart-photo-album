# Smart Photo Album – Nhóm 14

Web app lưu ảnh trên S3, dùng Rekognition tự gắn tag, lưu dữ liệu trên RDS MySQL.

## Chạy thử trên Windows

Cần Python 3.11 trở lên. Mở PowerShell trong thư mục này:

```powershell
py -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python app.py
```

Mở http://127.0.0.1:5000. Khi không có file `.env`, app ở **chế độ chạy thử**: ảnh lưu trong `uploads/`, dữ liệu trong `local.db`, tag là giả.

Hướng dẫn đầy đủ, gồm cách chạy trên AWS: [HUONG_DAN.md](HUONG_DAN.md).

## Các file

| File | Nhiệm vụ |
|---|---|
| `app.py` | Các trang: đăng ký, đăng nhập, upload, tìm, xóa |
| `cloud.py` | Mọi lời gọi tới S3 và Rekognition |
| `models.py` | 3 bảng `users`, `photos`, `tags` |
| `config.py` | Đọc cấu hình từ `.env` |
| `schema.sql` | Lệnh tạo bảng đã chạy trên RDS |
| `templates/`, `static/` | Giao diện |
| `tests/` | Kiểm thử tự động |
| `deploy/` | Script dựng AWS và cài app lên EC2 |

## Chạy test

```powershell
venv\Scripts\python -m pip install "moto[s3,rekognition]"
venv\Scripts\python -m unittest discover -s tests -v
```

## Chạy thật trên EC2

Xem phần 2–5 trong [HUONG_DAN.md](HUONG_DAN.md). Không đưa `.env` lên GitHub.
