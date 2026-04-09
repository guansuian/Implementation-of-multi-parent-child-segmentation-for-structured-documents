from typing import Any

from pydantic import BaseModel, Field


class ApiResponse(BaseModel):
    """
    通用接口响应模型。
    """

    success: bool = Field(..., description="接口是否处理成功")
    code: str = Field(..., description="业务状态码")
    message: str = Field(..., description="业务提示信息")
    retryable: bool = Field(False, description="当前失败是否适合由调用方重试")
    data: Any | None = Field(None, description="响应数据")


class ProcessFileRequest(BaseModel):
    """
    文件处理请求模型。
    """

    file_id: int = Field(..., description="文件唯一标识")
    bucket_name: str = Field(..., min_length=1, description="MinIO bucket 名称")
    object_key: str = Field(..., min_length=1, description="MinIO 对象路径")
    file_ext: str | None = Field(None, description="文件扩展名，例如 pdf、md")
    trace_id: str | None = Field(None, description="调用链追踪 ID")


class ProcessFileResultData(BaseModel):
    """
    文件处理成功后的结果数据。
    """

    file_id: int = Field(..., description="文件唯一标识")
    file_ext: str = Field(..., description="最终识别到的文件扩展名")
    chunk_count: int = Field(..., ge=0, description="生成的切片数量")
    mysql_count: int = Field(..., ge=0, description="写入 MySQL 的切片数量")
    milvus_count: int = Field(..., ge=0, description="写入 Milvus 的切片数量")
    es_count: int = Field(..., ge=0, description="写入 Elasticsearch 的切片数量")


class ProcessFileResponse(ApiResponse):
    """
    文件处理接口响应模型。
    """

    data: ProcessFileResultData | None = Field(None, description="文件处理结果")
