import json
import logging
from datetime import datetime, timezone


class StructuredJsonFormatter(logging.Formatter):
    def format(self, record):
        event = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            event["exception"] = self.formatException(record.exc_info)
        if hasattr(record, "request_id"):
            event["request_id"] = record.request_id
        return json.dumps(event, ensure_ascii=False, separators=(",", ":"))
