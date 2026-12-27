"""Starts the dashboard for hosting: streamlit run hosted_app.py

No other website may show the dashboard in a frame. Streamlit has no setting for that, so this file
adds the two headers that tell a browser. The dashboard itself is in streamlit_app.py.
"""

import streamlit as st
from starlette.middleware import Middleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 'self' and not 'none': Streamlit Community Cloud shows an app in a frame of its own address.
HEADERS = [
    (b"content-security-policy", b"frame-ancestors 'self'"),
    (b"x-frame-options", b"SAMEORIGIN"),
]


class NoForeignFrames:
    """Adds the headers to every answer. The data connection passes unchanged."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *HEADERS]}
            await send(message)

        await self.app(scope, receive, send_with_headers)


app = st.App("streamlit_app.py", middleware=[Middleware(NoForeignFrames)])
