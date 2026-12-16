import os

QUEUE = "repair_shop.order_notifications"


def rabbitmq_url():
    return os.getenv("RABBITMQ_URL", "amqp://repair_app:repair_lab_password@localhost/")
