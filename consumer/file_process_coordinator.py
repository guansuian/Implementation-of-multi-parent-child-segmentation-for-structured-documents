from document_chuncker import DocumentChunker
from sqlalchemy import update
from sqlalchemy.orm import Session

from consumer.chunk_upload_coordinator import ChunkUploadCoordinator
from file_process.process_file import ProcessFile
from popj.mysql_popj import SysPhysicalFile, engine


class FileProcessCoordinator:
    """Coordinate end-to-end processing for one file message."""

    def __init__(self):
        self.file_processor = ProcessFile()
        self.chunker = DocumentChunker()
        self.upload_coordinator = ChunkUploadCoordinator()

    def process(self, file_info: dict) -> dict:
        context = self._build_context(file_info)
        self._before_process(context)
        print(f"开始消费")
        markdown_text = self.file_processor.process(
            bucket_name=context["bucket_name"],
            object_key=context["object_key"],
            file_ext=context["file_ext"],
        )
        chunks = self.chunker.create_chunks_from_text(markdown_text)
        upload_result = self.upload_coordinator.upload(context["file_id"], chunks)

        self._after_process(context, upload_result)
        return upload_result

    def _build_context(self, file_info: dict) -> dict:
        object_key = file_info.get("object_key") or file_info.get("objectKey")
        return {
            "raw_message": file_info,
            "file_id": file_info.get("file_id") or file_info.get("fileId"),
            "bucket_name": file_info.get("bucket_name") or file_info.get("bucketName"),
            "object_key": object_key,
            "file_ext": self._detect_file_ext(file_info.get("file_ext") or file_info.get("fileExt"), object_key),
        }

    def _detect_file_ext(self, file_ext, object_key):
        if file_ext:
            return str(file_ext).lower().lstrip(".")
        if not object_key or "." not in object_key:
            raise ValueError("file extension is missing")
        return object_key.rsplit(".", 1)[-1].lower()

    def _before_process(self, context: dict) -> None:
        """Update parse status before processing starts."""
        self._update_parse_status(context["file_id"], 1)

    def _after_process(self, context: dict, upload_result: dict) -> None:
        """Update parse status after processing succeeds."""
        self._update_parse_status(context["file_id"], 2)

    def mark_retry(self, file_id: int) -> None:
        # 修改数据库状态 将状态修改为1（解析中）
        with Session(engine) as session:
            stmt = (
                update(SysPhysicalFile)
                .where(SysPhysicalFile.file_id == file_id)
                .values(parse_retry_count=1)
            )
            session.execute(stmt)
            session.commit()

    def mark_failed(self, file_id: int) -> None:
        self._update_parse_status(file_id, 3)

    def _update_parse_status(self, file_id: int, status: int) -> None:
        with Session(engine) as session:
            stmt = (
                update(SysPhysicalFile)
                .where(SysPhysicalFile.file_id == file_id)
                .values(parse_status=status)
            )
            session.execute(stmt)
            session.commit()

    def shutdown(self) -> None:
        self.upload_coordinator.shutdown()
