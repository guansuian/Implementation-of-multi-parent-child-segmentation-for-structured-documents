from datetime import datetime, timezone

from elasticsearch import Elasticsearch, helpers


class EsService:
    INDEX_NAME = "sys_file_chunk"
    es_client = Elasticsearch(
        ["http://localhost:9200"],
        basic_auth=("elastic", "PaiSmart2025"),
        request_timeout=30,
        max_retries=3,
        retry_on_timeout=True,
        verify_certs=False,
        ssl_show_warn=False,
    )

    def __init__(self, file_id=0):
        self.file_id = file_id

    def upload_chunk(self, chunks):
        actions = self.__formatting_chunks(chunks)
        if not actions:
            return 0

        helpers.bulk(self.es_client, actions)
        return len(actions)

    def __formatting_chunks(self, chunks):
        actions = []
        created_at = datetime.now(timezone.utc).isoformat()

        for chunk in chunks:
            metadata = getattr(chunk, "metadata", {}) or {}
            file_id = metadata.get("file_id", self.file_id)
            chunk_id = metadata["chunk_id"]
            doc_id = self.__build_doc_id(file_id, chunk_id)

            actions.append(
                {
                    "_op_type": "index",
                    "_index": self.INDEX_NAME,
                    "_id": doc_id,
                    "_source": {
                        "doc_id": doc_id,
                        "chunk_id": chunk_id,
                        "origin_chunk_id": metadata["origin_chunk_id"],
                        "file_id": file_id,
                        "parent_id": metadata.get("parent_id"),
                        "content": getattr(chunk, "page_content", None),
                        "path": metadata["path"],
                        "is_lowest_node": bool(metadata["is_lowest_node"]),
                        "created_at": created_at,
                    },
                }
            )
        print(f"es上传了条数据")
        return actions

    def __build_doc_id(self, file_id, chunk_id):
        return f"{file_id}_{chunk_id}"
