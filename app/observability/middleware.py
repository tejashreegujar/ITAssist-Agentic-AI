from .tracing import span
from .contracts import Event

class TraceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        with span(Event.HTTP, fresh=True) as outcome:
            async def traced_send(message):
                if message['type'] == 'http.response.start':
                    outcome.http_status = message['status']
                    if outcome.http_status >= 400: outcome.status = 'failed'
                await send(message)
            await self.app(scope, receive, traced_send)
