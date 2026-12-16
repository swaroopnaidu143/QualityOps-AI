"""Fixed QualityShop addresses for host and private Compose workers."""

import os

TARGET = "http://qualityshop:8200" if os.getenv("QUALITYOPS_PRIVATE_SHOP") == "1" else "http://127.0.0.1:8200"
