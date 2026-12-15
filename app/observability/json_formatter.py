import json
import logging
from datetime import datetime, timezone
from .redaction import safe_fields

class JsonFormatter(logging.Formatter):
    def format(self, record):
        try:
            level = {10:'DEBUG',20:'INFO',30:'WARNING',40:'ERROR',50:'CRITICAL'}.get(record.levelno, 'OTHER')
            return json.dumps({'schema_version':'1.0', 'service':'itassist',
                'timestamp':datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                'level':level, **safe_fields(record)}, allow_nan=False)
        except Exception:
            return '{"schema_version":"1.0","service":"itassist","event":"logging.degraded"}'
