from __future__ import annotations

import pytest

from atlas.realtime.client import (
    FakeRealtimeTransport,
    RealtimeTransportError,
    WebSocketRealtimeTransport,
)


def test_fake_transport_connect_send_receive_and_close() -> None:
    transport = FakeRealtimeTransport(
        incoming_events=[
            {"type": "session.created", "session": {"id": "sess_1"}},
            {"type": "session.updated", "session": {"id": "sess_1"}},
        ]
    )

    transport.connect()
    transport.send_event({"type": "session.update"})

    assert transport.is_connected
    assert transport.sent_events == [{"type": "session.update"}]
    assert transport.receive_event() == {"type": "session.created", "session": {"id": "sess_1"}}
    assert transport.receive_event() == {"type": "session.updated", "session": {"id": "sess_1"}}
    assert transport.receive_event() is None

    transport.close()
    transport.close()

    assert not transport.is_connected


def test_fake_transport_rejects_send_before_connect() -> None:
    transport = FakeRealtimeTransport()

    with pytest.raises(RealtimeTransportError):
        transport.send_event({"type": "session.update"})


def test_websocket_transport_uses_short_receive_timeout(monkeypatch) -> None:
    import websocket

    class WebSocketTimeoutException(Exception):
        pass

    class FakeSocket:
        def __init__(self) -> None:
            self.timeout: float | None = None

        def settimeout(self, timeout: float) -> None:
            self.timeout = timeout

        def recv(self) -> str:
            raise WebSocketTimeoutException()

        def close(self, timeout: float | None = None) -> None:
            self.close_timeout = timeout

    fake_socket = FakeSocket()

    def create_connection(url: str, *, header: list[str], timeout: float) -> FakeSocket:
        assert url == "wss://api.openai.com/v1/realtime?model=gpt-realtime-mini"
        assert header == ["Authorization: Bearer test-key"]
        assert timeout == 10.0
        return fake_socket

    monkeypatch.setattr(websocket, "create_connection", create_connection)
    transport = WebSocketRealtimeTransport(
        api_key="test-key",
        model="gpt-realtime-mini",
        base_url="wss://api.openai.com/v1/realtime",
        connect_timeout_seconds=10.0,
        receive_timeout_seconds=0.03,
        close_timeout_seconds=5.0,
    )

    transport.connect()

    assert fake_socket.timeout == 0.03
    assert transport.receive_event() is None
