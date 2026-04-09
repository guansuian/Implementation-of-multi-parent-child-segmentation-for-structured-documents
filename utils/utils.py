from __future__ import annotations

from pathlib import Path

import pymupdf
import pymupdf4llm

from document_chuncker import DocumentChunker



def pdf_to_markdown(pdf_path: str | Path) -> str:
    """
    将 PDF 中的文字提取为 Markdown，并保存到项目根目录下的 markdown 目录。
    """
    pdf_file = Path(pdf_path).expanduser().resolve()
    if not pdf_file.exists():
        raise FileNotFoundError(f"PDF 文件不存在: {pdf_file}")
    if pdf_file.suffix.lower() != ".pdf":
        raise ValueError(f"传入的文件不是 PDF: {pdf_file}")

    output_dir = Path(__file__).resolve().parent.parent / "markdown"
    output_dir.mkdir(parents=True, exist_ok=True)

    with pymupdf.open(pdf_file) as doc:
        md = pymupdf4llm.to_markdown(
            doc,
            header=False,
            footer=False,
            page_separators=True,
            ignore_images=True,
            write_images=False,
            image_path=None,
        )

    md_cleaned = md.encode("utf-8", errors="surrogatepass").decode("utf-8", errors="ignore")
    md_path = output_dir / f"{pdf_file.stem}.md"
    md_path.write_text(md_cleaned, encoding="utf-8")
    return str(md_path)

"""
对md文件进行切片
"""
def create_chunks_single(md_path: str):
    document_chunker = DocumentChunker()
    chunk_list = document_chunker.create_chunks_single(md_path)
    for i , chunk in enumerate(chunk_list):
        print(f"第{i + 1}个分片\n内容为：{chunk.page_content}\n元数据为：{chunk.metadata}\n\n")
        # print(f"第{i + 1}个分片\n内容为：{chunk}\n\n")


if __name__ == "__main__":
    # test_pdf = "C://Users//关岁安//OneDrive//Desktop//简历2.pdf"
    # create_chunks_single(pdf_to_markdown(test_pdf))

    test_md = "D://pythoncunfangchu1//FastAPIProject//markdown//java八股知识.md"
    create_chunks_single(test_md)