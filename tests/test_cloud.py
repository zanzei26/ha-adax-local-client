"""Tolkning av ovnlista fra Adax-skyen."""

from __future__ import annotations

import logging

import pytest

from custom_components.adax_local_client import cloud


class _FakeCloud(cloud.AdaxCloud):
    def __init__(self, response) -> None:
        super().__init__(session=None)
        self._response = response

    async def _post(self, path, data):
        return self._response


@pytest.fixture(autouse=True)
def _no_signing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cloud, "_sign_heaters_list", lambda *a: "sig")


async def test_null_plug_fields_are_heaters() -> None:
    """Ovner der skyen sender plugg-feltene som null skal ikke forkastes som plugger."""
    heater = {
        "id": 42,
        "name": "Stue",
        "ip": "192.0.2.10",
        "localPassword": "pw",
        "plugTargetState": None,
        "plugScheduleId": None,
    }
    plug = {
        "id": 7,
        "name": "Kaffe",
        "ip": "192.0.2.11",
        "localPassword": "pw2",
        "plugTargetState": True,
        "plugScheduleId": 3,
    }
    result = await _FakeCloud([{"errorTypeId": 0}, [heater, plug]]).heaters(1, "k")
    assert result == [{"host": "192.0.2.10", "password": "pw", "name": "Stue", "id": 42}]


async def test_no_usable_heaters_logs_shape_without_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    item = {"id": 1, "name": "X", "ip": "192.0.2.99", "localPassword": "hemmelig"}
    del item["ip"]
    with caplog.at_level(logging.WARNING):
        result = await _FakeCloud([{"errorTypeId": 0}, [item]]).heaters(1, "k")
    assert result == []
    assert "ingen ovner kunne brukes lokalt" in caplog.text
    assert "'has_ip': False" in caplog.text
    assert "hemmelig" not in caplog.text
