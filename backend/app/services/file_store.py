from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import settings


@lru_cache(maxsize=1)
def _client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url or None, region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value() or None,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value() or None,
        config=Config(connect_timeout=7, read_timeout=55, retries={"max_attempts": 2}),
    )


def _key(path: Path) -> str:
    prefix = settings.s3_prefix.strip("/")
    return f"{prefix}/{path.name}" if prefix else path.name


def _storage_call(method, *args, **kwargs):
    from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

    if not settings.s3_bucket:
        raise OSError("The storage bucket must be configured.")
    try:
        return getattr(_client(), method)(*args, **kwargs)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "NotFound", "404"}:
            raise FileNotFoundError("Stored source not found.") from error
        raise OSError("Object storage request failed.") from error
    except (BotoCoreError, NoCredentialsError) as error:
        raise OSError("Object storage request failed.") from error


def publish(path: Path) -> None:
    if settings.storage_backend == "s3":
        _storage_call("upload_file", str(path), settings.s3_bucket, _key(path))


def drop_local_copy(path: Path) -> None:
    if settings.storage_backend == "s3":
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def remove_source(path: Path) -> None:
    if settings.storage_backend == "s3":
        _storage_call("delete_object", Bucket=settings.s3_bucket, Key=_key(path))
    path.unlink(missing_ok=True)


def open_source(path: Path, bounds: tuple[int, int] | None = None):
    if settings.storage_backend == "s3":
        headers = {"Range": f"bytes={bounds[0]}-{bounds[1]}"} if bounds else {}
        return _storage_call("get_object", Bucket=settings.s3_bucket, Key=_key(path), **headers)["Body"]
    stream = path.open("rb")
    try:
        if bounds:
            stream.seek(bounds[0])
        return stream
    except OSError:
        stream.close()
        raise


@contextmanager
def local_source(path: Path, *, optional: bool = False):
    if settings.storage_backend != "s3":
        yield path
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="source-", dir=path.parent) as directory:
        materialized = Path(directory) / path.name
        try:
            _storage_call("download_file", settings.s3_bucket, _key(path), str(materialized))
        except FileNotFoundError:
            if not optional:
                raise
        yield materialized
