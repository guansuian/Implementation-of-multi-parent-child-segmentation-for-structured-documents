import json

import pika

from config import RABBITMQ_CONFIG, RABBITMQ_QUEUE_CONFIG
from consumer.file_process_coordinator import FileProcessCoordinator


class RabbitMQConsumerRunner:
    def __init__(self):
        self.processor = FileProcessCoordinator()
        self.queue_config = RABBITMQ_QUEUE_CONFIG
        self.connection = pika.BlockingConnection(self._build_connection_parameters())
        self.channel = self.connection.channel()
        self._declare_topology()
        self.channel.basic_qos(prefetch_count=self.queue_config["prefetch_count"])

    def _build_connection_parameters(self) -> pika.ConnectionParameters:
        """
        建立连接
        :return:
        """
        credentials = pika.PlainCredentials(
            RABBITMQ_CONFIG["username"],
            RABBITMQ_CONFIG["password"],
        )
        return pika.ConnectionParameters(
            host=RABBITMQ_CONFIG["host"],
            port=RABBITMQ_CONFIG["port"],
            virtual_host=RABBITMQ_CONFIG["virtual_host"],
            credentials=credentials,
            heartbeat=RABBITMQ_CONFIG["heartbeat"],
        )

    def _declare_topology(self) -> None:
        # 主消息队列的交换机
        main_exchange = self.queue_config["main_exchange"]
        # 主消息队列
        main_queue = self.queue_config["main_queue"]
        # 交换通过这个key路由到主消息队列
        main_routing_key = self.queue_config["main_routing_key"]
        # 重试消息队列的交换机
        retry_exchange = self.queue_config["retry_exchange"]
        # 重试消息队列
        retry_queue = self.queue_config["retry_queue"]
        # 重试消息队列的key
        retry_routing_key = self.queue_config["retry_routing_key"]
        # 死信消息队列的交换机
        dead_letter_exchange = self.queue_config["dead_letter_exchange"]
        # 死信消息队列
        dead_letter_queue = self.queue_config["dead_letter_queue"]
        # 死信消息队列的key
        dead_letter_routing_key = self.queue_config["dead_letter_routing_key"]
        # 声明交换机
        self.channel.exchange_declare(exchange=main_exchange, exchange_type="direct", durable=True)
        self.channel.exchange_declare(exchange=retry_exchange, exchange_type="direct", durable=True)
        self.channel.exchange_declare(exchange=dead_letter_exchange, exchange_type="direct", durable=True)
        # 声明主队列 当遇到basic_reject(requeue=False)和basic_nack会将消息推入到死信队列
        self.channel.queue_declare(
            queue=main_queue,
            durable=True,
            arguments={
                "x-dead-letter-exchange": dead_letter_exchange,
                "x-dead-letter-routing-key": dead_letter_routing_key,
            },
        )
        # 主交换机绑定主队列
        self.channel.queue_bind(queue=main_queue, exchange=main_exchange, routing_key=main_routing_key)

        # 声明重试消息队列 当消息超过存活时间的时候 会将消息推入到主队列
        self.channel.queue_declare(
            queue=retry_queue,
            durable=True,
            arguments={
                "x-message-ttl": self.queue_config["retry_delay_ms"],
                "x-dead-letter-exchange": main_exchange,
                "x-dead-letter-routing-key": main_routing_key,
            },
        )
        # 重试消息队列绑定重试交换机
        self.channel.queue_bind(queue=retry_queue, exchange=retry_exchange, routing_key=retry_routing_key)

        # 声明死信交换机
        self.channel.queue_declare(queue=dead_letter_queue, durable=True)
        # 绑定死信交换机和死信队列
        self.channel.queue_bind(
            queue=dead_letter_queue,
            exchange=dead_letter_exchange,
            routing_key=dead_letter_routing_key,
        )

    def start(self) -> None:
        self.channel.basic_consume(
            queue=self.queue_config["main_queue"],
            on_message_callback=self._handle_message,
        )

        try:
            self.channel.start_consuming()
        except KeyboardInterrupt:
            print("rabbitmq consumer interrupted, shutting down")
        finally:
            self._close()

    def _handle_message(self, ch, method, properties, body) -> None:
        file_info = None

        try:
            # 解析java产生的消息
            file_info = self._parse_message(body)
            # 开始处理
            self.processor.process(file_info)
            # 成功返回basic_ack 消息队列删除消息
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except json.JSONDecodeError:
            # 如果是json消息解析出问题，那么就是毒消息，放入死信队列
            self._publish_to_dead_letter(body, properties, 0, "invalid_json")
            # 返回basic_ack
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as exc:
            # 如果是其他异常
            # 从头信息中取出重试次数
            retry_count = self._get_retry_count(properties, file_info)
            # 取出文件id
            file_id = self._extract_file_id(file_info)
            if file_id is not None:
                # 如果file_id不为空 先修改数据库状态 修改为（解析中）
                self.processor.mark_retry(file_id)

            # 如果小于重试次数 推入重试消息队列
            if retry_count < self.queue_config["max_retry_count"]:
                self._publish_to_retry(body, properties, retry_count + 1, str(exc))
            else:
                # 如果大于重试次数
                if file_id is not None:
                    # 数据库修改状态 修改为（失败）
                    self.processor.mark_failed(file_id)
                    # 推入死信队列
                self._publish_to_dead_letter(body, properties, retry_count, str(exc))
            # 返回basic_ack 删除消息
            ch.basic_ack(delivery_tag=method.delivery_tag)

    def _parse_message(self, body: bytes) -> dict:
        return json.loads(body.decode("utf-8"))

    def _get_retry_count(self, properties, file_info: dict | None) -> int:
        headers = getattr(properties, "headers", None) or {}
        retry_count = headers.get(self.queue_config["retry_count_header"])
        if retry_count is None and isinstance(file_info, dict):
            retry_count = file_info.get("retry_count", 0)
        return int(retry_count or 0)

    def _extract_file_id(self, file_info: dict | None) -> int | None:
        if not isinstance(file_info, dict):
            return None
        return file_info.get("file_id") or file_info.get("fileId")

    def _publish_to_retry(self, body: bytes, properties, retry_count: int, error_message: str) -> None:
        headers = dict(getattr(properties, "headers", None) or {})
        headers[self.queue_config["retry_count_header"]] = retry_count
        headers["x-last-error"] = error_message[:256]

        self.channel.basic_publish(
            exchange=self.queue_config["retry_exchange"],
            routing_key=self.queue_config["retry_routing_key"],
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                headers=headers,
            ),
        )

    def _publish_to_dead_letter(self, body: bytes, properties, retry_count: int, error_message: str) -> None:
        headers = dict(getattr(properties, "headers", None) or {})
        headers[self.queue_config["retry_count_header"]] = retry_count
        headers["x-last-error"] = error_message[:256]

        self.channel.basic_publish(
            exchange=self.queue_config["dead_letter_exchange"],
            routing_key=self.queue_config["dead_letter_routing_key"],
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                headers=headers,
            ),
        )

    def _close(self) -> None:
        self.processor.shutdown()
        if self.channel.is_open:
            self.channel.close()
        if self.connection.is_open:
            self.connection.close()


def start_consumer() -> None:
    runner = RabbitMQConsumerRunner()
    runner.start()


if __name__ == "__main__":
    start_consumer()
