"""Shared application configuration."""

HEADERS_TO_SPLIT_ON = [
    ("#", "H1"),
    ("##", "H2"),
    ("###", "H3"),
]

MIN_PARENT_SIZE = 1000
MAX_PARENT_SIZE = 1024
CHUNK_OVERLAP = 50

KAFKA_CONFIG = {
    "bootstrap.servers": "localhost:9094",
    "group.id": "smartpai-python-process-group",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
}

RABBITMQ_CONFIG = {
    "host": "localhost",
    "port": 5672,
    "username": "admin",
    "password": "PaiSmart2025",
    "virtual_host": "/",
    "heartbeat": 60,
}

RABBITMQ_QUEUE_CONFIG = {
    "main_exchange": "file-chunk-exchange",
    "main_queue": "file-chunk-queue",
    "main_routing_key": "file-chunk-routing",
    "retry_exchange": "retry-exchange",
    "retry_queue": "retry-queue",
    "retry_routing_key": "retry-routing",
    "dead_letter_exchange": "dlq-exchange",
    "dead_letter_queue": "dlq-queue",
    "dead_letter_routing_key": "dlq-routing",
    "retry_delay_ms": 5000,
    "max_retry_count": 3,
    "retry_count_header": "x-retry-count",
    "prefetch_count": 1,
}
