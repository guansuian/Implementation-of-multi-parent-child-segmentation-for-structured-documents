from minio import Minio
import pymupdf
import pymupdf4llm


class ProcessFile:
    def __init__(self):
        self.minio_client = Minio(
            "localhost:19000",
            access_key="admin",
            secret_key="PaiSmart2025",
            secure=False,
        )

    def process(self, bucket_name, object_key, file_ext):
        """
        接收文件定位信息，返回统一的文本内容。

        当前骨架约定：
        - md 文件：直接读取并解码为字符串
        - pdf 文件：先读取原始 bytes，再转换为 markdown 字符串
        """
        file_bytes = self.__read_file_bytes(bucket_name, object_key)
        normalized_ext = (file_ext or "").lower().lstrip(".")

        if normalized_ext == "md":
            return self.__decode_markdown(file_bytes)
        if normalized_ext == "pdf":
            return self.__pdf_to_markdown(file_bytes)

        raise ValueError(f"unsupported file type: {file_ext}")

    def __read_file_bytes(self, bucket_name, object_key):
        """
        从 MinIO 读取原始文件 bytes。
        """
        response = self.minio_client.get_object(bucket_name, object_key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def __decode_markdown(self, file_bytes):
        """
        将 markdown 文件 bytes 解码为字符串。
        """
        return file_bytes.decode("utf-8")

    def __pdf_to_markdown(self, file_bytes):
        """
        将 PDF bytes 转换为 markdown 字符串。
        """
        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            markdown_text = pymupdf4llm.to_markdown(
                doc,
                header=False,
                footer=False,
                page_separators=True,
                ignore_images=True,
                write_images=False,
                image_path=None,
            )
        return markdown_text.encode("utf-8", errors="surrogatepass").decode("utf-8", errors="ignore")
