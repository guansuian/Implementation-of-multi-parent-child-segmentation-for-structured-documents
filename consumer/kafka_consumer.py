import json

from confluent_kafka import Consumer, KafkaError, KafkaException

from config import KAFKA_CONFIG
from file_process_coordinator import FileProcessCoordinator


class KafkaConsumerRunner:
    """
    负责 Kafka 消费循环、消息解析和 offset 提交。
    """

    def __init__(self, topic_name: str = "process-minio-file"):
        self.topic_name = topic_name
        self.consumer = Consumer(KAFKA_CONFIG)
        self.processor = FileProcessCoordinator()

    def start(self) -> None:
        self.consumer.subscribe([self.topic_name])

        try:
            while True:
                msg = self.consumer.poll(timeout=1.0)
                if msg is None:
                    continue
                if msg.error():
                    self._handle_kafka_error(msg.error())
                    continue
                self._handle_message(msg)
        except KeyboardInterrupt:
            print("consumer interrupted, shutting down")
        finally:
            self._close()

    def _handle_kafka_error(self, error) -> None:
        if error.code() == KafkaError._PARTITION_EOF:
            return
        raise KafkaException(error)

    def _handle_message(self, msg) -> None:
        value = msg.value().decode("utf-8")

        try:
            file_info = self._parse_message(value)
            self.processor.process(file_info)
            self._commit_offset(msg)
        except json.JSONDecodeError:
            self._handle_bad_message(value)
        except Exception as exc:
            self._handle_process_error(msg, exc)

    def _parse_message(self, value: str) -> dict:
        return json.loads(value)

    def _commit_offset(self, msg) -> None:
        self.consumer.commit(msg)

    def _handle_bad_message(self, value: str) -> None:
        print(f"invalid message payload: {value}")

    def _handle_process_error(self, msg, exc: Exception) -> None:
        print(f"message process failed, offset={msg.offset()}, error={exc}")

    def _close(self) -> None:
        self.processor.shutdown()
        self.consumer.close()


def start_consumer() -> None:
    runner = KafkaConsumerRunner()
    runner.start()


if __name__ == "__main__":
    start_consumer()
