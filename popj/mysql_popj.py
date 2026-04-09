
from sqlalchemy import func, Column, SmallInteger, String, Text, BigInteger, TIMESTAMP, UniqueConstraint
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy import select
from popj.base import Base
from sqlalchemy import text

engine = create_engine(
    "mysql+pymysql://root:123456@localhost:3306/paismart?charset=utf8mb4",
    pool_size=10,
    max_overflow=20
)

class MysqlFileChunk(Base):
    __tablename__ = 'sys_file_chunk'
    __table_args__ = (
        UniqueConstraint('file_id', 'chunk_id', name='uk_sys_file_chunk_file_id_chunk_id'),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    chunk_id = Column(BigInteger, nullable=False)
    origin_chunk_id = Column(BigInteger, nullable=False)
    file_id = Column(BigInteger, nullable=False)
    parent_id = Column(BigInteger, default=None)
    content = Column(Text, default=None)
    path = Column(String(100), nullable=False)
    is_lowest_node = Column(SmallInteger, default=0)
    created_at = Column(TIMESTAMP, default=func.now())


class SysPhysicalFile(Base):
    __tablename__ = 'sys_physical_file'

    file_id = Column(BigInteger, primary_key=True, autoincrement=True)
    file_md5 = Column(String(32), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    file_ext = Column(String(20), default=None)
    storage_provider = Column(String(20), nullable=False, default='MINIO')
    bucket_name = Column(String(64), nullable=False)
    object_key = Column(String(255), nullable=False)
    parse_status = Column(SmallInteger, default=0)
    parse_retry_count = Column(SmallInteger, default=0)
    created_at = Column(TIMESTAMP, default=func.now())
    updated_at = Column(TIMESTAMP, default=func.now(), onupdate=func.now())

