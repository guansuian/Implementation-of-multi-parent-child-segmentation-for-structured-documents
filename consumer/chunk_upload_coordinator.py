from concurrent.futures import ThreadPoolExecutor, as_completed

from service.es_service import EsService
from service.muilvus_service import MilvusService
from service.mysql_service import MysqlService


class ChunkUploadCoordinator:
    """
    负责将切片内容并发上传到各个中间件。
    """

    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=3)

    def upload(self, file_id, chunks) -> dict:
        future_map = {
            self.executor.submit(self._upload_to_mysql, file_id, chunks): "mysql",
            self.executor.submit(self._upload_to_milvus, file_id, chunks): "milvus",
            self.executor.submit(self._upload_to_es, file_id, chunks): "es",
        }

        results = {}
        errors = {}

        for future in as_completed(future_map):
            task_name = future_map[future]
            try:
                results[task_name] = future.result()
            except Exception as exc:
                errors[task_name] = exc

        self._handle_upload_result(results, errors)
        return results

    def _upload_to_mysql(self, file_id, chunks):
        service = MysqlService(file_id=file_id)
        return service.upload_chunk(chunks)

    def _upload_to_milvus(self, file_id, chunks):
        service = MilvusService(file_id=file_id)
        return service.upload_chunk(chunks)

    def _upload_to_es(self, file_id, chunks):
        service = EsService(file_id=file_id)
        return service.upload_chunk(chunks)

    def _handle_upload_result(self, results: dict, errors: dict) -> None:
        if errors:
            raise RuntimeError(f"parallel tasks failed: {list(errors.keys())}")

    def shutdown(self) -> None:
        self.executor.shutdown(wait=True)
