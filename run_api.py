import os
import uvicorn
from app.observability.logging_config import configure_logging
from app.observability.contracts import Component
if __name__ == '__main__':
    configure_logging(Component.API)
    uvicorn.run('app.api.main:app',host=os.getenv('ITASSIST_BIND_HOST', '127.0.0.1'),port=8000,workers=1,log_config=None,access_log=False)
