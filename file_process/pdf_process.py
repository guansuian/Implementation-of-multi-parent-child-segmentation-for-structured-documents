"""
PDF 文档处理模块：加载 PDF → 文本切分

依赖安装：
    pip install pymupdf langchain langchain-community

使用方式：
    from file_process.pdf_process import load_pdf, split_documents, SplitConfig

    config = SplitConfig(chunk_size=500, chunk_overlap=100)
    pages = load_pdf("path/to/file.pdf")
    chunks = split_documents(pages, config)
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from zai import ZhipuAiClient

# 配置日志
logger = logging.getLogger(__name__)
embed_client = ZhipuAiClient(api_key="37fc2c181cec4931aec260d3f68a3506.Cwk7Bv3T3qCmraqI")
EMBEDDING_MODEL = "embedding-3"
EMBEDDING_BATCH_SIZE = 64
ES_VECTOR_DIMS = 2048

# 初始化你的 ES 客户端
es_client = Elasticsearch(
    ["http://localhost:9200"],  # 使用列表形式
    basic_auth=("elastic", "PaiSmart2025"),
    request_timeout=30,
    max_retries=3,
    retry_on_timeout=True,
    verify_certs=False,  # 如果是 HTTPS 且证书有问题
    ssl_show_warn=False,
)

"""
异常定义
"""
class PDFProcessError(Exception):
    """PDF 处理异常基类"""
    pass


class PDFLoadError(PDFProcessError):
    """PDF 加载失败"""
    pass


class PDFNotFoundError(PDFLoadError):
    """PDF 文件不存在"""
    pass


# ─────────────────────────────────────────────
# 配置类
# ─────────────────────────────────────────────

@dataclass
class SplitConfig:
    """文本切分配置"""
    chunk_size: int = 500
    chunk_overlap: int = 100
    separators: list[str] = field(default_factory=lambda: [
        "\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""
    ])



"""
加载pdf
@:return
    page{
        page_content:文件内容
        page:页码
    }
"""

def load_pdf(pdf_path: str | Path) -> list[Document]:
    """
    用 PyMuPDF (fitz) 解析 PDF，返回 LangChain Document 列表。

    Args:
        pdf_path: PDF 文件路径

    Returns:
        Document 列表，每页一个 Document

    Raises:
        PDFNotFoundError: 文件不存在
        PDFLoadError: 加载失败
    """
    try:
        import fitz  # PyMuPDF
    except ImportError as e:
        raise PDFLoadError("请先安装 PyMuPDF：pip install pymupdf") from e

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise PDFNotFoundError(f"文件不存在：{pdf_path}")

    if not pdf_path.suffix.lower() == ".pdf":
        raise PDFLoadError(f"非 PDF 文件：{pdf_path}")

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as e:
        raise PDFLoadError(f"PDF 解析失败：{e}") from e

    pages: list[Document] = []

    """
    在这里需要注意，这里还没有考虑到很多其他的东西，如图片（需要使用ocr）,还有一些排版的问题
    """
    for page_num, page in enumerate(doc, start=1):
        text = page.get_text("text")
        if text.strip():
            # 我需要pdf的内容 页码
            pages.append(Document(
                page_content=text,
                metadata={
                    "page": page_num,
                }
            ))

    doc.close()
    logger.info(f"PDF 解析完成：{len(pages)} 页有效内容")
    return pages



"""
文件切片
@return
    documents:{
        page_content:文件内容
        metadata:{
            chunk_id:切片顺序
            page:这个切片所在的页数
        }
    }
"""
def split_documents(
    documents: list[Document],
    config: SplitConfig | None = None
) -> list[Document]:
    """
    递归字符切分文档。

    Args:
        documents: Document 列表
        config: 切分配置，默认使用 chunk_size=500, chunk_overlap=100

    Returns:
        切分后的 Document 列表
    """
    if config is None:
        config = SplitConfig()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        separators=config.separators,
        length_function=len,
    )

    chunks = splitter.split_documents(documents)
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_id"] = i
    return chunks



"""
对
documents:{
    page_content:文件内容
    metadata:{
        chunk_id:切片顺序
        page:这个切片所在的页数
    }
}
中的page_content向量化
@:return
    documents:{
        page_content:文件内容
        metadata:{
            chunk_id:切片顺序
            page:这个切片所在的页数
            content_vector:向量化之后的数据
        }
    }
"""
def embed_chunks(documents: list[Document]) -> list[Document]:
    if not documents:
        return []

    pending_items: list[tuple[int, str]] = []
    for index, document in enumerate(documents):
        text = document.page_content.strip()
        if not text:
            document.metadata["content_vector"] = []
            continue
        pending_items.append((index, text))

    for start in range(0, len(pending_items), EMBEDDING_BATCH_SIZE):
        batch_items = pending_items[start:start + EMBEDDING_BATCH_SIZE]
        batch_texts = [text for _, text in batch_items]

        try:
            response = embed_client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=batch_texts,
            )
        except Exception as e:
            raise PDFProcessError(
                f"第 {start // EMBEDDING_BATCH_SIZE + 1} 批向量化失败: {e}"
            ) from e

        if len(response.data) != len(batch_items):
            raise PDFProcessError(
                f"第 {start // EMBEDDING_BATCH_SIZE + 1} 批返回数量异常: "
                f"期望 {len(batch_items)} 条, 实际 {len(response.data)} 条"
            )

        for item in response.data:
            if item.index is None:
                raise PDFProcessError(
                    f"第 {start // EMBEDDING_BATCH_SIZE + 1} 批返回缺少 index, 无法映射回原始文档"
                )
            if item.index < 0 or item.index >= len(batch_items):
                raise PDFProcessError(
                    f"第 {start // EMBEDDING_BATCH_SIZE + 1} 批返回非法 index: {item.index}"
                )

            document_index = batch_items[item.index][0]
            documents[document_index].metadata["content_vector"] = item.embedding

    logger.info("文档向量化完成, 共处理 %s 个切片", len(documents))
    return documents



"""
组装es实体
{
  "mappings": {
    "properties": {
      "file_id":   { "type": "keyword" },
      "chunk_id":  { "type": "keyword" },
      "content":   { "type": "text", "analyzer": "ik_max_word" },
      "content_vector": {
        "type":       "dense_vector",
        "dims":       2048,
        "index":      true,
        "similarity": "cosine"
      },
      "allowed_depts": { "type": "keyword" },
      "metadata": {
        "properties": {
          "upload_user_id": { "type": "keyword" },
          "page":           { "type": "integer" }
        }
      }
    }
  }
}
"""
def issue_es_entity(
        documents: list[Document],
        file_id: str,
        upload_user_id: str,
        allowed_depts: list[str],
) -> list[dict[str, Any]]:
    entities: list[dict[str, Any]] = []

    for document in documents:
        chunk_id = document.metadata.get("chunk_id")
        page = document.metadata.get("page")
        content_vector = document.metadata.get("content_vector", [])

        entities.append({
            "file_id": file_id,
            "chunk_id": str(chunk_id),
            "content": document.page_content,
            "content_vector": content_vector,
            "allowed_depts": allowed_depts,
            "metadata": {
                "upload_user_id": upload_user_id,
                "page": page,
            }
        })
    return entities


def bulk_insert_es_entities(
    entities: list[dict[str, Any]],
    index_name: str,
    batch_size: int = 500,
) -> dict[str, int]:
    if not entities:
        return {"success_count": 0, "failed_count": 0}

    actions = [
        {
            "_index": index_name,
            "_source": entity,
        }
        for entity in entities
    ]

    try:
        success_count, errors = bulk(
            client=es_client,
            actions=actions,
            chunk_size=batch_size,
            raise_on_error=False,
        )
    except Exception as e:
        raise PDFProcessError(f"ES 批量插入失败: {e}") from e

    failed_count = len(errors)
    logger.info(
        "ES 批量插入完成, index=%s, success=%s, failed=%s",
        index_name,
        success_count,
        failed_count,
    )
    return {
        "success_count": success_count,
        "failed_count": failed_count,
    }


def ensure_es_index(index_name: str, vector_dims: int = ES_VECTOR_DIMS) -> None:
    if es_client.indices.exists(index=index_name):
        return

    mappings = {
        "properties": {
            "file_id": {"type": "keyword"},
            "chunk_id": {"type": "keyword"},
            "content": {"type": "text", "analyzer": "ik_max_word"},
            "content_vector": {
                "type": "dense_vector",
                "dims": vector_dims,
                "index": True,
                "similarity": "cosine",
            },
            "allowed_depts": {"type": "keyword"},
            "metadata": {
                "properties": {
                    "upload_user_id": {"type": "keyword"},
                    "page": {"type": "integer"},
                }
            },
        }
    }

    try:
        es_client.indices.create(index=index_name, mappings=mappings)
    except Exception as e:
        raise PDFProcessError(f"ES 索引创建失败: {e}") from e

"""
启动方法
"""
def process_pdf(
    pdf_path: str | Path,
    file_id: str,
    upload_user_id: str,
    allowed_depts: list[str],
    config: SplitConfig | None = None
) -> list[dict[str, Any]]:
    """
    一站式处理：加载 + 切分

    Args:
        pdf_path: PDF 文件路径
        config: 切分配置

    Returns:
        切分后的 Document 列表
    """
    if config is None:
        config = SplitConfig()

    documents = load_pdf(pdf_path)
    has_split_documents = split_documents(documents, config)
    hsa_embed_chunks = embed_chunks(has_split_documents)
    has_issue_es_entity = issue_es_entity(
        hsa_embed_chunks,
        file_id=file_id,
        upload_user_id=upload_user_id,
        allowed_depts=allowed_depts,
    )

    for chunk in has_issue_es_entity:
        print(
            f"Chunk {chunk['chunk_id']} (页 {chunk['metadata']['page']}):\n"
            f"{chunk['content']}\n向量数据\n{chunk['content_vector']}"
        )
    return has_issue_es_entity


def process_pdf_to_es(
    pdf_path: str | Path,
    file_id: str,
    upload_user_id: str,
    allowed_depts: list[str],
    index_name: str,
    config: SplitConfig | None = None,
    batch_size: int = 500,
) -> dict[str, int]:
    entities = process_pdf(
        pdf_path=pdf_path,
        file_id=file_id,
        upload_user_id=upload_user_id,
        allowed_depts=allowed_depts,
        config=config,
    )
    ensure_es_index(index_name=index_name)
    insert_result = bulk_insert_es_entities(
        entities=entities,
        index_name=index_name,
        batch_size=batch_size,
    )
    return {
        "entity_count": len(entities),
        "success_count": insert_result["success_count"],
        "failed_count": insert_result["failed_count"],
    }



# ─────────────────────────────────────────────
# 测试入口
# ─────────────────────────────────────────────

if __name__ == "__main__":
    # 配置日志输出到控制台
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    # 文件路径
    test_pdf = "C://Users//关岁安//OneDrive//Desktop//简历2.pdf"
    # 允许的部门id
    arr:list[str] = ["1"]
    process_pdf_to_es(test_pdf,"1" ,"1",arr,"knowledge_base")


