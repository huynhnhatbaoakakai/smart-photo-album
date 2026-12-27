#!/bin/bash
# Tự chạy trên EC2 lần đầu bật máy: cài thư viện, tạo dịch vụ web.
set -euxo pipefail
BUCKET=$1 DB_HOST=$2 APP=/opt/smart-album
dnf install -y python3.13 nginx
id smartalbum || useradd --system --no-create-home smartalbum
cd $APP
python3.13 -m venv venv
venv/bin/pip install --no-cache-dir -r requirements.txt
curl -fsS -o global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem

cat > .env <<X
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
S3_BUCKET=$BUCKET
AWS_REGION=ap-south-1
DB_HOST=$DB_HOST
DB_USER=admin
DB_NAME=smartalbum
DB_SSL_CA=$APP/global-bundle.pem
X
chown root:smartalbum .env && chmod 640 .env

cat > /etc/systemd/system/smart-album.service <<X
[Unit]
Description=Smart Photo Album
After=network-online.target
Wants=network-online.target
[Service]
User=smartalbum
WorkingDirectory=$APP
ExecStart=$APP/venv/bin/gunicorn --workers 2 --timeout 60 --bind 127.0.0.1:8000 "app:create_app()"
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
X

cat > /etc/nginx/nginx.conf <<'X'
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log;
pid /run/nginx.pid;
events { worker_connections 512; }
http {
  include /etc/nginx/mime.types;
  access_log /var/log/nginx/access.log;
  server {
    listen 80 default_server;
    client_max_body_size 8m;
    location / {
      proxy_pass http://127.0.0.1:8000;
      proxy_set_header Host $host;
      proxy_read_timeout 60s;
    }
  }
}
X
nginx -t
systemctl daemon-reload
systemctl enable --now nginx
touch /opt/smart-album/.ready
echo XONG
