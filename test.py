import copy

from document_chuncker import DocumentChunker
from service.es_service import EsService
from service.mysql_service import MysqlService
from service.muilvus_service import MilvusService



test_md = "D://pythoncunfangchu1//FastAPIProject//markdown//java八股知识.md"
doc_chunker = DocumentChunker()
es_service = EsService()
milvus_service = MilvusService()
mysql_service = MysqlService()
# 进行切片
chunks = doc_chunker.create_chunks_single(test_md)
# 切片完的数据交给各个service
# mysql_service.upload_chunk(copy.deepcopy(chunks))

milvus_service.upload_chunk(copy.deepcopy(chunks))

# es_service.upload_chunk(copy.deepcopy(chunks))