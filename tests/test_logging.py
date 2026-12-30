"""Structured logging configuration."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.logging import configure_logging


class TestConfiguredLogging:
    def test_the_actor_and_level_reach_every_line(self) -> None:
        stream = io.StringIO()
        logger = configure_logging("info", stream=stream, actor="tester")
        logger.info("command.started", request_id="abc123")
        line = stream.getvalue()
        assert "command.started" in line
        assert "abc123" in line
        assert "tester" in line

    def test_json_output_is_one_object_per_line(self) -> None:

        stream = io.StringIO()
        logger = configure_logging("info", json_output=True, stream=stream)
        logger.info("command.finished", status=0)
        payload: dict[str, Any] = json.loads(stream.getvalue().strip().splitlines()[-1])
        assert payload["event"] == "command.finished"
        assert payload["status"] == 0

    def test_an_unknown_level_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            configure_logging("loud", stream=io.StringIO())
        assert caught.value.code is ErrorCode.CONFIG_INVALID
