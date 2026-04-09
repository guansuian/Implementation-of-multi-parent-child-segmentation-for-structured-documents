import os

from zai import ZhipuAiClient
from pymilvus import MilvusClient

client = ZhipuAiClient(
    api_key=os.getenv("ZHIPU_API_KEY", "37fc2c181cec4931aec260d3f68a3506.Cwk7Bv3T3qCmraqI")
)


class MilvusService:
    def __init__(self, file_id=0, embedding_model="embedding-3", embedding_dimensions=1024, batch_size=32):
        self.file_id = file_id
        self.embedding_model = embedding_model
        self.embedding_dimensions = embedding_dimensions
        self.batch_size = batch_size

    def upload_chunk(self, chunks):
        vector_docs = self.__formatting_chunks(chunks)
        if not vector_docs:
            return 0


        milvus_client = MilvusClient(uri="http://localhost:19530")
        milvus_client.upsert(
            collection_name="sys_file_chunk",
            data=vector_docs,
        )
        print(f"milvus上传了{len(vector_docs)}条数据")
        return len(vector_docs)

    def __formatting_chunks(self, chunks):
        texts = [getattr(chunk, "page_content", "") for chunk in chunks]
        embeddings = self.__embedding_texts(texts)

        vector_docs = []
        for chunk, embedding in zip(chunks, embeddings):
            metadata = getattr(chunk, "metadata", {}) or {}
            file_id = metadata.get("file_id", self.file_id)
            chunk_id = metadata["chunk_id"]
            parent_id = metadata.get("parent_id")
            vector_docs.append(
                {
                    "id": self.__build_primary_key(file_id, chunk_id),
                    "chunk_id": chunk_id,
                    "origin_chunk_id": metadata["origin_chunk_id"],
                    "file_id": file_id,
                    "parent_id": -1 if parent_id is None else parent_id,
                    "path": metadata["path"],
                    "is_lowest_node": metadata["is_lowest_node"],
                    "content": getattr(chunk, "page_content", None),
                    "vector": embedding,
                }
            )

        return vector_docs

    def __embedding_texts(self, texts):
        all_embeddings = []

        for start in range(0, len(texts), self.batch_size):
            batch_texts = texts[start:start + self.batch_size]
            response = client.embeddings.create(
                input=batch_texts,
                model=self.embedding_model,
                dimensions=self.embedding_dimensions,
            )

            batch_embeddings = [item.embedding for item in sorted(response.data, key=lambda item: item.index or 0)]
            all_embeddings.extend(batch_embeddings)

        return all_embeddings

    def __build_primary_key(self, file_id, chunk_id):
        return f"{file_id}_{chunk_id}"
