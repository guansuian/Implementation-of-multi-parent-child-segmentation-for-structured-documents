from collections import deque
from pathlib import Path

import tiktoken
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

import config


class DocumentChunker:
    CHILD_CHUNK_ID_BASE = 100000
    ROOT_HEADER_LEVEL = "H0"
    ROOT_PARENT_ID = -1

    def __init__(self):
        self.__parent_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=config.HEADERS_TO_SPLIT_ON,
            strip_headers=False,
        )
        self.__max_parent_size = config.MAX_PARENT_SIZE
        self.__child_chunk_overlap = config.CHUNK_OVERLAP
        self.__tokenizer = tiktoken.get_encoding("cl100k_base")

    def create_chunks_single(self, md_path):
        doc_path = Path(md_path)
        with open(doc_path, "r", encoding="utf-8") as f:
            return self.create_chunks_from_text(f.read())

    def create_chunks_from_text(self, markdown_text):
        parent_chunks = self.__parent_splitter.split_text(markdown_text)
        self.__attach_hierarchy_metadata(parent_chunks)
        self.__attach_path_metadata(parent_chunks)
        self.__attach_lowest_node_flag(parent_chunks)
        return self.__split_oversized_chunks(parent_chunks)

    def __attach_hierarchy_metadata(self, chunks):
        stack = deque()
        header_levels = self.__get_header_levels()

        for index, chunk in enumerate(chunks, start=1):
            current_header = self.__get_current_header_level(chunk.metadata, header_levels)
            current_level = header_levels.index(current_header)

            while stack and stack[-1][0] >= current_level:
                stack.pop()

            parent_id = stack[-1][1].metadata["origin_chunk_id"] if stack else self.ROOT_PARENT_ID
            chunk.metadata["origin_chunk_id"] = index
            chunk.metadata["chunk_id"] = index
            chunk.metadata["parent_id"] = parent_id
            stack.append((current_level, chunk))

    def __attach_path_metadata(self, chunks):
        path_by_origin_chunk_id = {}

        for chunk in chunks:
            origin_chunk_id = chunk.metadata["origin_chunk_id"]
            parent_id = chunk.metadata["parent_id"]

            if parent_id == self.ROOT_PARENT_ID:
                path = f"/{origin_chunk_id}"
            else:
                parent_path = path_by_origin_chunk_id[parent_id]
                path = f"{parent_path}/{origin_chunk_id}"

            chunk.metadata["path"] = path
            path_by_origin_chunk_id[origin_chunk_id] = path

    def __attach_lowest_node_flag(self, chunks):
        header_levels = self.__get_header_levels()
        total_chunks = len(chunks)

        for index, chunk in enumerate(chunks):
            current_header = self.__get_current_header_level(chunk.metadata, header_levels)
            current_level = header_levels.index(current_header) + 1
            next_level = None

            if index + 1 < total_chunks:
                next_header = self.__get_current_header_level(chunks[index + 1].metadata, header_levels)
                next_level = header_levels.index(next_header) + 1

            chunk.metadata["is_lowest_node"] = 0 if next_level is not None and next_level > current_level else 1

    def __split_oversized_chunks(self, chunks):
        flattened_chunks = []

        for chunk in chunks:
            if self.__count_tokens(chunk.page_content) <= self.__max_parent_size:
                flattened_chunks.append(chunk)
                continue

            split_chunks = self.__split_single_chunk(chunk)
            origin_chunk_id = chunk.metadata["origin_chunk_id"]
            max_child_chunks = self.CHILD_CHUNK_ID_BASE - 1
            if len(split_chunks) > max_child_chunks:
                raise ValueError(
                    f"origin_chunk_id={origin_chunk_id} child chunk count exceeds limit {max_child_chunks}"
                )

            for index, split_chunk in enumerate(split_chunks, start=1):
                split_chunk.metadata["origin_chunk_id"] = origin_chunk_id
                split_chunk.metadata["parent_id"] = chunk.metadata["parent_id"]
                split_chunk.metadata["path"] = chunk.metadata["path"]
                split_chunk.metadata["is_lowest_node"] = chunk.metadata["is_lowest_node"]
                split_chunk.metadata["chunk_id"] = self.__build_child_chunk_id(origin_chunk_id, index)
            flattened_chunks.extend(split_chunks)
        return flattened_chunks

    def __split_single_chunk(self, chunk):
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.__max_parent_size,
            chunk_overlap=self.__child_chunk_overlap,
            length_function=self.__count_tokens,
            separators=[
                "\n\n",
                "\n",
                "。",
                "！",
                "？",
                "；",
                "，",
                ",",
                ".",
                " ",
                "",
            ],
        )
        return splitter.split_documents([chunk])

    def __count_tokens(self, text):
        return len(self.__tokenizer.encode(text))

    def __build_child_chunk_id(self, origin_chunk_id, sequence):
        return origin_chunk_id * self.CHILD_CHUNK_ID_BASE + sequence

    def __get_header_levels(self):
        return [self.ROOT_HEADER_LEVEL, *[header_name for _, header_name in config.HEADERS_TO_SPLIT_ON]]

    def __get_current_header_level(self, metadata, header_levels):
        for header_name in reversed(header_levels):
            if header_name == self.ROOT_HEADER_LEVEL:
                continue
            if header_name in metadata:
                return header_name
        return self.ROOT_HEADER_LEVEL
