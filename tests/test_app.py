"""Chạy: python -m unittest discover -s tests -v   (cần: pip install "moto[s3,rekognition]")"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.update(S3_BUCKET="", DB_HOST="", AWS_ACCESS_KEY_ID="test",
                  AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="ap-south-1")

import boto3
from moto import mock_aws

from app import create_app
from models import Photo, Tag, User, db

JPG = b"\xff\xd8\xff" + b"0" * 50
BUCKET = "smart-album-test"


class AppTests(unittest.TestCase):
    def setUp(self):
        self.aws = mock_aws()
        self.aws.start()
        self.addCleanup(self.aws.stop)
        self.s3 = boto3.client("s3", region_name="ap-south-1")
        self.s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = self.make(S3_BUCKET=BUCKET)
        self.labels = patch.object(self.app.cloud.rekognition, "detect_labels",
                                   return_value={"Labels": [{"Name": "Cat", "Confidence": 98.8}]}).start()
        self.addCleanup(patch.stopall)

    def make(self, **extra):
        uri = os.getenv("TEST_DB_URI") or f"sqlite:///{self.tmp.name}/t.db"
        app = create_app({"TESTING": True, "SECRET_KEY": "test", "WTF_CSRF_ENABLED": False,
                          "SQLALCHEMY_DATABASE_URI": uri, "LOCAL_UPLOADS": self.tmp.name, **extra})
        with app.app_context():
            for model in (Tag, Photo, User):
                db.session.query(model).delete()
            db.session.commit()
        self.addCleanup(self.dispose, app)
        return app

    @staticmethod
    def dispose(app):
        with app.app_context():
            db.session.remove()
            db.engine.dispose()

    def user(self, name, app=None):
        client = (app or self.app).test_client()
        r = client.post("/register", data={"username": name, "email": f"{name}@x.vn", "password": "matkhau123"})
        self.assertEqual(r.location, "/")
        return client

    def upload(self, client, data=JPG, name="meo.jpg"):
        return client.post("/upload", data={"photo": (io.BytesIO(data), name)}, follow_redirects=True).text

    def keys(self):
        return [o["Key"] for o in self.s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])]

    def photo_id(self):
        with self.app.app_context():
            return Photo.query.one().id

    def test_login(self):
        self.user("annn")
        client = self.app.test_client()
        self.assertEqual(client.get("/").location, "/login")
        self.assertIn("Sai tên", client.post("/login", data={"username": "annn", "password": "sai"}).text)
        self.assertEqual(client.post("/login", data={"username": "annn", "password": "matkhau123"}).location, "/")
        client.post("/logout")
        self.assertEqual(client.get("/").location, "/login")

    def test_register_rejects_bad_input(self):
        self.user("annn")
        for form in ({"username": "annn", "email": "b@x.vn", "password": "matkhau123"},
                     {"username": "a b", "email": "b@x.vn", "password": "matkhau123"},
                     {"username": "binh", "email": "sai", "password": "matkhau123"},
                     {"username": "binh", "email": "b@x.vn", "password": "ngan"}):
            self.assertEqual(self.app.test_client().post("/register", data=form).status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)
            self.assertNotIn("matkhau123", User.query.one().password_hash)

    def test_upload_search_delete(self):
        client = self.user("annn")
        page = self.upload(client)
        self.assertIn("Cat 99%", page)
        self.assertIn("X-Amz-Signature", page)
        self.assertEqual(len(self.keys()), 1)
        self.assertIn("meo.jpg", client.get("/?tag=cat").text)
        self.assertNotIn("meo.jpg", client.get("/?tag=dog").text)
        self.assertNotIn("meo.jpg", client.get("/?tag=%25").text)
        client.post(f"/delete/{self.photo_id()}")
        self.assertEqual(self.keys(), [])
        with self.app.app_context():
            self.assertEqual((Photo.query.count(), Tag.query.count()), (0, 0))

    def test_other_user_cannot_see_or_delete(self):
        self.upload(self.user("annn"))
        other = self.user("binh")
        self.assertNotIn("meo.jpg", other.get("/").text)
        self.assertEqual(other.post(f"/delete/{self.photo_id()}").status_code, 404)
        self.assertEqual(len(self.keys()), 1)

    def test_rejects_bad_files(self):
        client = self.user("annn")
        self.assertIn("Chỉ nhận ảnh", self.upload(client, b"<script>", "gia.jpg"))
        self.assertIn("lớn hơn 5 MB", self.upload(client, JPG + b"0" * 5 * 1024 * 1024))
        self.assertIn("lớn hơn 5 MB", self.upload(client, JPG + b"0" * 6 * 1024 * 1024))
        self.assertIn("chưa chọn", client.post("/upload", follow_redirects=True).text)
        self.assertEqual(self.keys(), [])

    def test_ai_error_leaves_nothing_behind(self):
        client = self.user("annn")
        self.labels.side_effect = RuntimeError("hỏng")
        with self.assertLogs(self.app.logger):
            self.assertIn("Không xử lý được", self.upload(client))
        self.assertEqual(self.keys(), [])
        with self.app.app_context():
            self.assertEqual(Photo.query.count(), 0)

    def test_csrf_blocks_forged_form(self):
        app = self.make(S3_BUCKET=BUCKET, WTF_CSRF_ENABLED=True)
        app.test_client().post("/register", data={"username": "annn", "email": "a@x.vn", "password": "matkhau123"})
        with app.app_context():
            self.assertEqual(User.query.count(), 0)

    def test_local_mode(self):
        app = self.make(S3_BUCKET="")
        client = self.user("annn", app)
        page = self.upload(client)
        self.assertIn("Chế độ chạy thử", page)
        with app.app_context():
            key = Photo.query.one().s3_key
        with client.get(f"/local/{key}") as r:
            self.assertEqual(r.data, JPG)
        self.assertEqual(self.user("binh", app).get(f"/local/{key}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
