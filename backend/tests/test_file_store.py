from io import BytesIO
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from app.core.config import settings
from app.services import file_store


class Bucket:
    def __init__(self):
        self.objects = {}

    def upload_file(self, path, bucket, key):
        self.objects[bucket, key] = Path(path).read_bytes()

    def get_object(self, *, Bucket, Key):
        try:
            return {"Body": BytesIO(self.objects[Bucket, Key])}
        except KeyError as error:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject") from error

    def download_file(self, bucket, key, path):
        Path(path).write_bytes(self.get_object(Bucket=bucket, Key=key)["Body"].read())

    def delete_object(self, *, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_private_object_storage_upload_materialize_download_and_delete(monkeypatch, tmp_path):
    bucket = Bucket()
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "test-bucket")
    monkeypatch.setattr(settings, "s3_prefix", "sources")
    monkeypatch.setattr(file_store, "_client", lambda: bucket)

    staged = tmp_path / "lecture.webm"
    staged.write_bytes(b"sample lecture")
    file_store.publish(staged)
    file_store.drop_local_copy(staged)
    assert not staged.exists()
    assert set(bucket.objects) == {("test-bucket", "sources/lecture.webm")}
    with file_store.open_source(staged) as stream:
        assert stream.read() == b"sample lecture"
    with file_store.local_source(staged) as downloaded:
        assert downloaded != staged and downloaded.read_bytes() == b"sample lecture"
    assert not downloaded.exists()

    file_store.remove_source(staged)
    with pytest.raises(FileNotFoundError):
        file_store.open_source(staged)
    with file_store.local_source(staged, optional=True) as missing_captions:
        assert not missing_captions.exists()

