from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from consumer.file_process_coordinator import FileProcessCoordinator
from model.api_models import ProcessFileRequest, ProcessFileResponse
from model.api_models import ProcessFileResultData

router = APIRouter(
    prefix="/files",
    tags=["files"],
)

file_process_coordinator = FileProcessCoordinator()


@router.post("/process", response_model=ProcessFileResponse)
async def process_file(request: ProcessFileRequest) -> ProcessFileResponse:
    """
    文件处理接口骨架。

    后续可在这里补充：
    - 调用文件处理编排服务
    - 返回真实的切片与上传结果
    - 区分可重试和不可重试异常
    """

    try:
        upload_result = await run_in_threadpool(
            file_process_coordinator.process,
            request.model_dump(),
        )

        return ProcessFileResponse(
            success=True,
            code="SUCCESS",
            message="file processed successfully",
            retryable=False,
            data=ProcessFileResultData(
                file_id=request.file_id,
                file_ext=(request.file_ext or request.object_key.rsplit(".", 1)[-1]).lower().lstrip("."),
                chunk_count=max(upload_result.values()) if upload_result else 0,
                mysql_count=upload_result.get("mysql", 0),
                milvus_count=upload_result.get("milvus", 0),
                es_count=upload_result.get("es", 0),
            ),
        )
    except Exception as exc:
        return ProcessFileResponse(
            success=False,
            code="PROCESS_FILE_ERROR",
            message=str(exc),
            retryable=True,
            data=None,
        )
