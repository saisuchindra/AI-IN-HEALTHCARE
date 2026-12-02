"""Supabase Storage service and secure temporary file management."""

import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import get_settings
from app.core.exceptions import StorageError
from app.core.supabase import get_supabase_admin_client
from app.utils.logging import get_logger
from app.utils.validators import sanitize_filename

logger = get_logger(__name__)


class StorageService:
    """Manages dataset and model artifact storage in Supabase Storage."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.bucket = self.settings.SUPABASE_STORAGE_BUCKET

    def build_user_storage_path(self, user_id: str, category: str, filename: str) -> str:
        """
        Construct a safe, server-controlled storage path scoped to the user's UUID.
        Never uses user-provided directory paths.
        """
        safe_name = sanitize_filename(filename)
        unique_prefix = uuid.uuid4().hex
        return f"{user_id}/{category}/{unique_prefix}_{safe_name}"

    def upload_bytes(
        self,
        storage_path: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload raw bytes to Supabase Storage."""
        try:
            client = get_supabase_admin_client()
            client.storage.from_(self.bucket).upload(
                path=storage_path,
                file=content,
                file_options={"content-type": content_type, "upsert": "true"},
            )
            return storage_path
        except Exception as exc:
            logger.error("Storage upload failed for %s: %s", storage_path, type(exc).__name__)
            raise StorageError("Failed to upload file to storage.") from exc

    def upload_file(
        self,
        storage_path: str,
        local_path: Path,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload a local file to Supabase Storage."""
        with open(local_path, "rb") as f:
            return self.upload_bytes(storage_path, f.read(), content_type=content_type)

    def download_bytes(self, storage_path: str) -> bytes:
        """Download file bytes from Supabase Storage."""
        try:
            client = get_supabase_admin_client()
            data = client.storage.from_(self.bucket).download(storage_path)
            if data is None:
                raise StorageError("Downloaded file is empty.")
            return data
        except StorageError:
            raise
        except Exception as exc:
            logger.error("Storage download failed for %s: %s", storage_path, type(exc).__name__)
            raise StorageError("Failed to download file from storage.") from exc

    def delete_file(self, storage_path: str) -> None:
        """Delete a file from Supabase Storage."""
        try:
            client = get_supabase_admin_client()
            client.storage.from_(self.bucket).remove([storage_path])
        except Exception as exc:
            logger.warning("Storage delete failed for %s: %s", storage_path, type(exc).__name__)

    @contextmanager
    def temporary_file(self, suffix: str = ".csv", content: bytes | None = None) -> Iterator[Path]:
        """Create a secure temporary file that is always deleted on exit."""
        temp_dir = self.settings.temp_path
        fd, tmp_name = tempfile.mkstemp(suffix=suffix, dir=str(temp_dir))
        tmp_path = Path(tmp_name)
        try:
            os.close(fd)
            if content is not None:
                tmp_path.write_bytes(content)
            yield tmp_path
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                logger.warning("Failed to clean up temporary file: %s", tmp_path)
