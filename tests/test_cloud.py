"""Tolkning av enhetslista fra Adax-skyen (formen er hentet fra et ekte svar)."""

from __future__ import annotations

import logging

import pytest

from custom_components.adax_local_client import cloud


def _device(dev_id: int, name: str, **extra) -> dict:
    return {
        "id": dev_id,
        "name": name,
        "ip": f"192.0.2.{dev_id}",
        "localPassword": f"pw{dev_id}",
        "type": 1,
        "plugTargetState": False,
        "plugManualControl": False,
        **extra,
    }


class _FakeCloud(cloud.AdaxCloud):
    def __init__(self, response) -> None:
        super().__init__(session=None)
        self._response = response

    async def _post(self, path, data):
        return self._response


@pytest.fixture(autouse=True)
def _no_signing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cloud, "_sign_heaters_list", lambda *a: "sig")


async def test_all_local_devices_returned() -> None:
    """Ekte svar: plugTargetState=false på alle, plugScheduleId satt på en ovn. Ingen forkastes."""
    response = [
        {"errorTypeId": 0},
        [
            _device(1, "Kjøkken"),
            _device(2, "Stue", plugScheduleId=3403926, scheduleName="Morgen"),
            _device(3, "Uten passord", localPassword=None),
        ],
    ]
    result = await _FakeCloud(response).heaters(1, "k")
    assert [d["name"] for d in result] == ["Kjøkken", "Stue"]
    assert result[0] == {
        "host": "192.0.2.1",
        "password": "pw1",
        "name": "Kjøkken",
        "id": 1,
        "type": 1,
    }


async def test_no_usable_devices_logs_shape_without_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    item = _device(9, "X", localPassword="hemmelig")
    del item["ip"]
    with caplog.at_level(logging.WARNING):
        result = await _FakeCloud([{"errorTypeId": 0}, [item]]).heaters(1, "k")
    assert result == []
    assert "ingen ovner kunne brukes lokalt" in caplog.text
    assert "'has_ip': False" in caplog.text
    assert "hemmelig" not in caplog.text
