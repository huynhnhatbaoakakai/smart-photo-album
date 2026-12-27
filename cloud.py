"""Mọi lời gọi tới AWS nằm ở đây: S3 lưu ảnh, Rekognition gắn tag.

- AwsCloud:   chạy thật. Trên EC2, quyền lấy từ IAM Role nên không cần access key.
- LocalCloud: chạy thử trên laptop, lưu ảnh vào thư mục uploads/ và trả TAG GIẢ.
"""
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from flask import url_for


class AwsCloud:
    is_demo = False

    def __init__(self, config):
        self.bucket = config["S3_BUCKET"]
        self.min_confidence = config["MIN_CONFIDENCE"]
        self.max_labels = config["MAX_LABELS"]
        region = config["AWS_REGION"]
        self.s3 = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.amazonaws.com",
            config=BotoConfig(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )
        self.rekognition = boto3.client("rekognition", region_name=region)

    def save(self, key, data, content_type):
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def detect_tags(self, key):
        """Rekognition tự đọc ảnh từ S3, trả về [(tên tag, độ tin cậy), ...]."""
        result = self.rekognition.detect_labels(
            Image={"S3Object": {"Bucket": self.bucket, "Name": key}},
            MaxLabels=self.max_labels,
            MinConfidence=self.min_confidence,
        )
        return [(label["Name"], label["Confidence"]) for label in result["Labels"]]

    def url(self, key):
        """Link xem ảnh có hạn 1 giờ, vì bucket không mở công khai."""
        return self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=3600
        )

    def delete(self, key):
        self.s3.delete_object(Bucket=self.bucket, Key=key)


class LocalCloud:
    is_demo = True

    def __init__(self, config):
        self.folder = Path(config["LOCAL_UPLOADS"])

    def save(self, key, data, content_type):
        path = self.folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def detect_tags(self, key):
        return [("Demo", 100.0), ("Sample", 90.0)]  # tag giả, không phải AI

    def url(self, key):
        return url_for("local_file", key=key)

    def delete(self, key):
        (self.folder / key).unlink(missing_ok=True)


def make_cloud(config):
    return AwsCloud(config) if config["S3_BUCKET"] else LocalCloud(config)
