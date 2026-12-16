# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
"""Unit tests for ``scripts/cancel_github_workflows.py``."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, get_origin, get_type_hints
from unittest import mock

import pytest
import requests
from click.exceptions import ClickException
from click.testing import CliRunner

_SCRIPT_PATH = (
    Path(__file__).resolve().parents[3] / "scripts" / "cancel_github_workflows.py"
)
_spec = importlib.util.spec_from_file_location("cancel_github_workflows", _SCRIPT_PATH)
assert _spec is not None, f"Could not load {_SCRIPT_PATH}"
assert _spec.loader is not None, f"No loader on spec for {_SCRIPT_PATH}"
cancel_workflows = importlib.util.module_from_spec(_spec)
sys.modules["cancel_github_workflows"] = cancel_workflows
_spec.loader.exec_module(cancel_workflows)


def _make_response(
    status_code: int = 200,
    content: bytes = b"{}",
    reason: str = "OK",
) -> requests.Response:
    """Build a real ``requests.Response`` without making network calls."""
    resp = requests.Response()
    resp.status_code = status_code
    resp.reason = reason
    resp._content = content
    return resp


def _synthetic_token() -> str:
    return "-".join(("unit", "test", "token"))


class TestRequest:
    def test_default_timeout_applied(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(200, b'{"ok": true}')

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ) as mock_req:
            result = cancel_workflows.request("GET", "/repos/apache/superset/pulls/1")

        assert result == {"ok": True}
        _, kwargs = mock_req.call_args
        assert kwargs["timeout"] == 30

    def test_custom_timeout_preserved(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(200, b'{"ok": true}')

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ) as mock_req:
            cancel_workflows.request(
                "GET", "/repos/apache/superset/pulls/1", timeout=12
            )

        _, kwargs = mock_req.call_args
        assert kwargs["timeout"] == 12

    @pytest.mark.parametrize(
        ("status_code", "content", "reason"),
        [
            (202, b"", "Accepted"),
            (204, b"", "No Content"),
            (202, b"   \n", "Accepted"),
        ],
    )
    def test_empty_success_body_returns_empty_dict(
        self,
        monkeypatch: pytest.MonkeyPatch,
        status_code: int,
        content: bytes,
        reason: str,
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(status_code, content, reason=reason)

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            result = cancel_workflows.request(
                "POST", "/repos/apache/superset/actions/runs/42/cancel"
            )

        assert result == {}

    def test_http_error_with_json_message_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(
            404,
            b'{"message": "Not Found"}',
            reason="Not Found",
        )

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="Not Found"):
                cancel_workflows.request("GET", "/repos/apache/superset/pulls/999999")

    def test_http_error_with_json_without_message_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(
            403,
            b'{"error": "rate limit"}',
            reason="Forbidden",
        )

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="403: Forbidden"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")

    def test_http_error_with_non_json_body_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(
            502,
            b"<html><body>502 Bad Gateway</body></html>",
            reason="Bad Gateway",
        )

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="502"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")

    def test_http_error_with_empty_body_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(500, b"", reason="Internal Server Error")

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="500"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")

    def test_success_with_non_json_body_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(200, b"not-valid-json", reason="OK")

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="Invalid JSON"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")

    def test_success_with_non_dict_json_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(200, b"[1, 2]", reason="OK")

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="Unexpected JSON response type"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")

    def test_success_with_message_field_raises_click_exception(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        fake_resp = _make_response(200, b'{"message": "API warning"}', reason="OK")

        with mock.patch.object(
            cancel_workflows.requests, "request", return_value=fake_resp
        ):
            with pytest.raises(ClickException, match="API warning"):
                cancel_workflows.request("GET", "/repos/apache/superset/actions/runs")


class TestListRunsPagination:
    def test_fetches_trailing_page_when_total_count_exceeds_100(self) -> None:
        page1_runs = [{"id": i} for i in range(100)]
        page2_runs = [{"id": i} for i in range(100, 150)]
        pages = [
            {"total_count": 150, "workflow_runs": page1_runs},
            {"total_count": 150, "workflow_runs": page2_runs},
        ]

        with mock.patch.object(
            cancel_workflows, "request", side_effect=pages
        ) as mock_req:
            runs = list(cancel_workflows.list_runs("apache/superset"))

        assert len(runs) == 150
        assert runs[0]["id"] == 0
        assert runs[-1]["id"] == 149
        assert mock_req.call_count == 2
        assert mock_req.call_args_list[0].kwargs["params"]["page"] == 1
        assert mock_req.call_args_list[1].kwargs["params"]["page"] == 2

    def test_exact_page_boundary_stops_without_extra_request(self) -> None:
        page1_runs = [{"id": i} for i in range(100)]
        pages = [{"total_count": 100, "workflow_runs": page1_runs}]

        with mock.patch.object(
            cancel_workflows, "request", side_effect=pages
        ) as mock_req:
            runs = list(cancel_workflows.list_runs("apache/superset"))

        assert len(runs) == 100
        assert mock_req.call_count == 1

    def test_empty_first_page_stops_cleanly(self) -> None:
        pages = [{"total_count": 0, "workflow_runs": []}]

        with mock.patch.object(
            cancel_workflows, "request", side_effect=pages
        ) as mock_req:
            runs = list(cancel_workflows.list_runs("apache/superset"))

        assert runs == []
        assert mock_req.call_count == 1

    def test_empty_page_guard_stops_when_total_count_still_higher(self) -> None:
        page1_runs = [{"id": i} for i in range(100)]
        pages = [
            {"total_count": 500, "workflow_runs": page1_runs},
            {"total_count": 500, "workflow_runs": []},
        ]

        with mock.patch.object(
            cancel_workflows, "request", side_effect=pages
        ) as mock_req:
            runs = list(cancel_workflows.list_runs("apache/superset"))

        assert len(runs) == 100
        assert mock_req.call_count == 2

    def test_three_pages_pagination(self) -> None:
        pages = [
            {"total_count": 201, "workflow_runs": [{"id": i} for i in range(100)]},
            {"total_count": 201, "workflow_runs": [{"id": i} for i in range(100, 200)]},
            {"total_count": 201, "workflow_runs": [{"id": 200}]},
        ]

        with mock.patch.object(
            cancel_workflows, "request", side_effect=pages
        ) as mock_req:
            runs = list(cancel_workflows.list_runs("apache/superset"))

        assert len(runs) == 201
        assert mock_req.call_count == 3


class TestBranchParsingAndCliTypes:
    def test_branch_with_multiple_colons_splits_only_once(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        runner = CliRunner()

        with mock.patch.object(
            cancel_workflows, "get_runs", return_value=[]
        ) as mock_get_runs:
            result = runner.invoke(
                cancel_workflows.cancel_github_workflows,
                ["octocat:feat:1"],
            )

        assert result.exit_code == 0, result.output
        mock_get_runs.assert_called_once()
        kwargs = mock_get_runs.call_args.kwargs
        assert kwargs["user"] == "octocat"
        assert kwargs["branch"] == "feat:1"
        assert kwargs["events"] == ("pull_request", "push")

    def test_branch_with_single_colon_splits_user_and_branch(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cancel_workflows, "github_token", _synthetic_token())
        runner = CliRunner()

        with mock.patch.object(
            cancel_workflows, "get_runs", return_value=[]
        ) as mock_get_runs:
            result = runner.invoke(
                cancel_workflows.cancel_github_workflows,
                ["octocat:my-feature", "--event", "push"],
            )

        assert result.exit_code == 0, result.output
        kwargs = mock_get_runs.call_args.kwargs
        assert kwargs["user"] == "octocat"
        assert kwargs["branch"] == "my-feature"
        assert kwargs["events"] == ("push",)

    def test_event_parameter_annotation_accepts_click_tuple(self) -> None:
        callback: Any = cancel_workflows.cancel_github_workflows.callback
        hints = get_type_hints(callback)
        event_hint = hints["event"]
        assert get_origin(event_hint) in (tuple, Sequence)
