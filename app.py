"""Smart Photo Album - Nhóm 14. Chạy thử: python app.py"""
import functools
import os
import re
import uuid

from botocore.exceptions import BotoCoreError, ClientError
from flask import (Flask, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, session, url_for)
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from cloud import make_cloud
from config import Config
from models import Photo, Tag, User, db

csrf = CSRFProtect()  # chặn trang khác gửi form giả danh người dùng


def image_type(data):
    """Nhận dạng ảnh bằng các byte đầu file, không tin vào đuôi file."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    return None


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if app.config["S3_BUCKET"] and not (os.getenv("SECRET_KEY") or (overrides or {}).get("SECRET_KEY")):
        raise RuntimeError("Chưa đặt SECRET_KEY trong file .env")

    db.init_app(app)
    csrf.init_app(app)
    app.cloud = make_cloud(app.config)
    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            db.create_all()  # RDS đã có bảng nhờ schema.sql, chỉ SQLite cần tạo

    @app.before_request
    def load_user():
        user_id = session.get("user_id")
        g.user = db.session.get(User, user_id) if user_id else None

    @app.context_processor
    def for_templates():
        return {"user": g.get("user"), "photo_url": app.cloud.url, "is_demo": app.cloud.is_demo}

    register_routes(app)
    register_errors(app)
    return app


def register_routes(app):
    # ---------- F1: đăng ký, đăng nhập, đăng xuất ----------
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not re.fullmatch(r"[A-Za-z0-9_]{3,50}", username):
                flash("Tên đăng nhập dài 3-50 ký tự, chỉ gồm chữ không dấu, số và dấu _.")
            elif len(email) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                flash("Email không hợp lệ.")
            elif len(password) < 8:
                flash("Mật khẩu cần ít nhất 8 ký tự.")
            else:
                user = User(username=username, email=email,
                            password_hash=generate_password_hash(password))
                db.session.add(user)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash("Tên đăng nhập hoặc email đã được dùng.")
                else:
                    session.clear()
                    session["user_id"] = user.id
                    return redirect(url_for("gallery"))
        return render_template("auth.html", mode="register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and check_password_hash(user.password_hash, request.form.get("password", "")):
                session.clear()
                session["user_id"] = user.id
                return redirect(url_for("gallery"))
            flash("Sai tên đăng nhập hoặc mật khẩu.")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------- F4 + F5: xem ảnh của mình, tìm theo tag ----------
    @app.get("/")
    @login_required
    def gallery():
        word = request.args.get("tag", "").strip()
        # Luôn lọc theo người đang đăng nhập để không xem được ảnh người khác
        query = Photo.query.filter_by(user_id=g.user.id)
        if word:
            query = query.filter(Photo.tags.any(Tag.name.icontains(word, autoescape=True)))
        photos = query.order_by(Photo.id.desc()).all()
        return render_template("gallery.html", photos=photos, word=word)

    # ---------- F2 + F3: upload rồi tự gắn tag ----------
    @app.post("/upload")
    @login_required
    def upload():
        file = request.files.get("photo")
        data = file.read() if file else b""
        kind = image_type(data)
        if not data:
            flash("Bạn chưa chọn ảnh.")
        elif len(data) > current_app.config["MAX_IMAGE_BYTES"]:
            flash("Ảnh lớn hơn 5 MB.")
        elif kind is None:
            flash("Chỉ nhận ảnh JPG hoặc PNG.")
        else:
            extension, content_type = kind
            key = f"users/{g.user.id}/{uuid.uuid4().hex}.{extension}"
            cloud = current_app.cloud
            try:
                cloud.save(key, data, content_type)  # bước 1: lưu ảnh lên S3
                tags = cloud.detect_tags(key)        # bước 2: Rekognition gắn tag
                photo = Photo(user_id=g.user.id, s3_key=key, size_bytes=len(data),
                              original_name=(file.filename or "anh")[:255])
                photo.tags = [Tag(name=name, confidence=score) for name, score in tags]
                db.session.add(photo)
                db.session.commit()                  # bước 3: ghi vào RDS
            except Exception:
                # Lỗi giữa chừng thì dọn file, tránh ảnh mồ côi trên S3
                db.session.rollback()
                current_app.logger.exception("Upload lỗi")
                try:
                    cloud.delete(key)
                except (BotoCoreError, ClientError):
                    current_app.logger.warning("Chưa xóa được file %s", key)
                flash("Không xử lý được ảnh này. Thử lại hoặc chọn ảnh khác.")
            else:
                flash(f"Đã thêm ảnh với {len(tags)} tag.")
        return redirect(url_for("gallery"))

    # ---------- F6: xóa ảnh trên S3 và RDS ----------
    @app.post("/delete/<int:photo_id>")
    @login_required
    def delete(photo_id):
        photo = Photo.query.filter_by(id=photo_id, user_id=g.user.id).first_or_404()
        try:
            current_app.cloud.delete(photo.s3_key)
        except (BotoCoreError, ClientError):
            current_app.logger.exception("Xóa trên S3 lỗi")
            flash("Chưa xóa được ảnh, thử lại sau.")
        else:
            db.session.delete(photo)
            db.session.commit()
            flash("Đã xóa ảnh.")
        return redirect(url_for("gallery"))

    # Chỉ dùng khi chạy thử: chạy thật thì ảnh lấy bằng presigned URL của S3
    @app.get("/local/<path:key>")
    @login_required
    def local_file(key):
        if not current_app.cloud.is_demo:
            abort(404)
        photo = Photo.query.filter_by(s3_key=key, user_id=g.user.id).first_or_404()
        return send_from_directory(current_app.config["LOCAL_UPLOADS"], photo.s3_key)


def register_errors(app):
    @app.errorhandler(413)
    def too_large(_):
        flash("Ảnh lớn hơn 5 MB.")
        return redirect(url_for("gallery"))

    @app.errorhandler(CSRFError)
    def bad_csrf(_):
        flash("Phiên làm việc đã hết hạn, bạn thử lại nhé.")
        return redirect(url_for("gallery"))

    @app.errorhandler(404)
    def not_found(_):
        return render_template("404.html"), 404


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
