from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from popj.mysql_popj import MysqlFileChunk, engine


class MysqlService:
    def __init__(self, file_id=0):
        self.file_id = file_id

    def upload_chunk(self, chunks):
        rows = self.__formatting_chunks(chunks)
        if not rows:
            return 0

        with Session(engine) as session:
            stmt = insert(MysqlFileChunk).values(rows)
            upsert_stmt = stmt.on_duplicate_key_update(
                origin_chunk_id=stmt.inserted.origin_chunk_id,
                parent_id=stmt.inserted.parent_id,
                content=stmt.inserted.content,
                path=stmt.inserted.path,
                is_lowest_node=stmt.inserted.is_lowest_node,
            )
            session.execute(upsert_stmt)
            session.commit()
        print(f"mysql上传了{len(rows)}条数据\n")
        return len(rows)

    def __formatting_chunks(self, chunks):
        rows = []

        for chunk in chunks:
            metadata = getattr(chunk, "metadata", {}) or {}
            rows.append(
                {
                    "chunk_id": metadata["chunk_id"],
                    "origin_chunk_id": metadata["origin_chunk_id"],
                    "file_id": metadata.get("file_id", self.file_id),
                    "parent_id": metadata.get("parent_id"),
                    "content": getattr(chunk, "page_content", None),
                    "path": metadata["path"],
                    "is_lowest_node": metadata["is_lowest_node"],
                }
            )

        return rows
