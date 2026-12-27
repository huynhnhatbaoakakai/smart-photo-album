# Hướng dẫn cài đặt và chạy – Smart Photo Album (Nhóm 14)

| Bạn muốn | Xem phần |
|---|---|
| Chạy thử trên máy, không cần AWS | 1 |
| Bật web thật để demo | 2 |
| Tắt web để đỡ tốn credit | 3 |
| Đưa code mới lên EC2 | 4 |
| Dựng lại AWS từ đầu | 5 |
| Gặp lỗi | 6 |

## 1. Chạy thử trên Windows

1. Cài [Python](https://www.python.org/downloads/) 3.11 trở lên.
2. Tải code về, mở thư mục có file `app.py` bằng VS Code, chọn **Terminal → New Terminal**.
3. Chạy lần lượt:

```powershell
py -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python app.py
```

4. Mở http://127.0.0.1:5000, tạo tài khoản rồi upload ảnh JPG hoặc PNG (tối đa 5 MB).

Dải màu vàng báo đang ở **chế độ chạy thử**: ảnh lưu trong `uploads/`, dữ liệu trong `local.db`, ảnh nào cũng ra tag giả `Demo` và `Sample`. Bấm `Ctrl + C` để tắt. Lần sau chỉ cần chạy lại lệnh cuối.

Chạy kiểm thử tự động:

```powershell
venv\Scripts\python -m pip install "moto[s3,rekognition]"
venv\Scripts\python -m unittest discover -s tests -v
```

## 2. Bật web thật trên AWS

Làm trước giờ báo cáo khoảng 30 phút, region **Mumbai (ap-south-1)**:

1. **RDS → Databases → `smartalbum-db` → Actions → Start**. Chờ trạng thái **Available**.
2. **EC2 → Instances → `smart-album` → Instance state → Start**. Chờ **Running**.
3. Bấm vào máy, copy **Public DNS**, mở `http://<Public DNS>` (gõ `http`, không phải `https`).

Địa chỉ web đổi sau mỗi lần Stop rồi Start.

## 3. Tắt để đỡ tốn credit

1. **EC2 → `smart-album` → Instance state → Stop**. Không bấm **Terminate**, vì sẽ xóa máy.
2. **RDS → `smartalbum-db` → Actions → Stop temporarily**. Sau 7 ngày AWS tự bật lại, nhớ vào Stop lần nữa.

Khi đã Stop, ổ đĩa và dung lượng lưu trữ vẫn tính một khoản nhỏ.

## 4. Đưa code mới lên EC2

EC2 và RDS phải đang chạy.

1. Nén thư mục `smart-album` thành `smart-album.zip`. Mở file zip ra phải thấy thư mục `smart-album` ở ngoài cùng. **Không** nén kèm `.env`, `venv/`, `uploads/`, `local.db`.
2. Tải lên bucket `smart-album-nhom14-6969`, thư mục `deploy/`, ghi đè file cũ.
3. Mở CloudShell bằng nút **`>_`**. Trên trang `smartalbum-db`, chọn **CloudShell → Launch CloudShell** để có thêm một tab nằm cùng mạng với EC2, gọi là tab **album**.
4. Ở tab **album**, bấm `Ctrl + C` nếu đang hỏi mật khẩu, rồi tạo khóa mới:

```bash
ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/album
cat ~/.ssh/album.pub
```

5. Ở tab **ap-south-1**, dán dòng vừa hiện vào chỗ `DAN_KHOA`. Lệnh này cũng in ra địa chỉ nội bộ của máy:

```bash
KEY='DAN_KHOA'
ID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=smart-album Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws ec2 describe-instances --instance-ids $ID --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text
aws ec2-instance-connect send-ssh-public-key --instance-id $ID --instance-os-user ec2-user --ssh-public-key "$KEY"
```

6. Khóa chỉ có hiệu lực 60 giây, nên quay lại tab **album** và chạy ngay, thay `IP_NOI_BO`:

```bash
ssh -i ~/.ssh/album ec2-user@IP_NOI_BO
```

7. Khi đã vào máy, chạy:

```bash
aws s3 cp s3://smart-album-nhom14-6969/deploy/smart-album.zip /tmp/app.zip --region ap-south-1
sudo python3 -m zipfile -e /tmp/app.zip /opt
sudo /opt/smart-album/venv/bin/pip install -r /opt/smart-album/requirements.txt
sudo systemctl restart smart-album
```

File `.env` trên máy chủ được giữ nguyên. Nếu vừa đổi mật khẩu database, chạy thêm:

```bash
sudo bash /opt/smart-album/deploy/set-password.sh
```

## 5. Dựng lại AWS từ đầu

Dùng khi chuyển sang tài khoản AWS khác. Các bước này có trừ credit.

1. Tạo bucket S3, giữ **Block all public access**. Tên bucket không được trùng với người khác, nên phải đổi tên trong `deploy/infra.sh` (dòng `BUCKET=`) cho khớp.
2. Tạo database RDS MySQL tên `smartalbum-db`: Free tier, `db.t4g.micro`, 20 GB, tài khoản `admin`, Public access **No**, security group `default`, không kết nối EC2.
3. Từ trang database, mở **CloudShell → Launch CloudShell** (tab **album**), nhập mật khẩu, rồi dán toàn bộ nội dung `schema.sql`. Gõ `exit` để thoát.
4. Tải `smart-album.zip` và `infra.sh` lên thư mục `deploy/` của bucket.
5. Ở tab **album**, tạo khóa như phần 4 bước 4.
6. Ở tab CloudShell chính, chạy (thay tên bucket và khóa):

```bash
aws s3 cp s3://TEN_BUCKET/deploy/infra.sh .
bash infra.sh 'DAN_KHOA'
```

7. Chờ khoảng 5 phút, rồi ở tab **album** nhập mật khẩu database khi được hỏi:

```bash
ssh -t -i ~/.ssh/album ec2-user@IP_NOI_BO sudo bash /opt/smart-album/deploy/set-password.sh
```

Đúng khi hiện `Kết nối RDS OK` và `Web trả về mã 200`.

Script `infra.sh` tạo máy EC2 mới mỗi lần chạy, nên chỉ chạy một lần.

## 6. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `py` không được nhận | Cài lại Python, tick **Add python.exe to PATH**, mở lại VS Code |
| `No module named flask` | Chạy lại lệnh `pip install` ở phần 1 |
| Web không mở được | Kiểm tra EC2 đang Running, dùng `http://`, lấy lại Public DNS mới |
| Lỗi 502 hoặc 500 | RDS chưa Available. Chờ xong thì Stop rồi Start lại EC2 |
| "Không xử lý được ảnh này" | Thử ảnh khác. Nếu vẫn lỗi, xem log: `sudo journalctl -u smart-album -n 50` |
| Upload vẫn ra tag `Demo` | Đang mở bản chạy thử trên máy, không phải web trên EC2 |

## 7. Bảo mật

- Không gửi mật khẩu, file `.env` hay access key qua chat, GitHub hoặc ảnh chụp màn hình.
- Web chưa có HTTPS, nên khi demo không dùng mật khẩu thật.
