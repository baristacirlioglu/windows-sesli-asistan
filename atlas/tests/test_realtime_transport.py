from __future__ import annotations

import pytest

from atlas.realtime.client import FakeRealtimeTransport, RealtimeTransportError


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
