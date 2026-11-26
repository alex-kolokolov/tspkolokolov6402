import os

REQUEST_ID_METADATA = "x-request-id"


def grpc_address() -> str:
    return os.getenv("PRICING_GRPC_ADDRESS", "127.0.0.1:50051")
