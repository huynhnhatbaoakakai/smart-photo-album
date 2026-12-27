#!/bin/bash
# Bạn tự nhập mật khẩu database ở đây. Chạy: sudo bash /opt/smart-album/deploy/set-password.sh
set -euo pipefail
cd /opt/smart-album
[ -f .ready ] || { echo "Máy đang cài đặt, chờ 1-2 phút rồi chạy lại."; exit 1; }
read -rsp "Mật khẩu database (gõ không hiện gì): " DB_PASSWORD; echo
export DB_PASSWORD
venv/bin/python - <<'P'
import os
from pathlib import Path
env = Path(".env")
lines = [l for l in env.read_text().splitlines() if not l.startswith("DB_PASSWORD=")]
value = os.environ["DB_PASSWORD"].replace("\\", "\\\\").replace("'", "\\'")
env.write_text("\n".join(lines + [f"DB_PASSWORD='{value}'"]) + "\n")
P
unset DB_PASSWORD
if sudo -u smartalbum venv/bin/python -c "
from app import create_app
from models import User
with create_app().app_context(): print('Kết nối RDS OK, số tài khoản:', User.query.count())"; then
  systemctl enable smart-album >/dev/null 2>&1; systemctl restart smart-album; sleep 3
  curl -s -o /dev/null -w "Web trả về mã %{http_code} (200 là đúng)\n" http://localhost/login
else
  echo "Không kết nối được database. Kiểm tra lại mật khẩu rồi chạy lại lệnh này."
fi
