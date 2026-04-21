import hashlib
import json
from unittest.mock import patch

import pytest

import src.app as app

# ---------------------------------------------------------------------------
# Sample vacancy data
# ---------------------------------------------------------------------------

LINK_A = {"url": "https://example.com/vacancies/job-a.pdf", "text": "Job A"}
LINK_B = {"url": "https://example.com/vacancies/job-b.pdf", "text": "Job B"}
LINK_C = {"url": "https://example.com/vacancies/job-c.pdf", "text": "Job C"}
LINK_A_RETITLED = {"url": LINK_A["url"], "text": "Job A (Revised)"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _seed_snapshot(links: list[dict]):
    """Pre-populate DynamoDB so the handler sees a previous run."""
    j = json.dumps(links, ensure_ascii=False, sort_keys=True)
    h = hashlib.sha256(j.encode()).hexdigest()
    app.table.put_item(Item={
        "pk": f"site#{app.SITE_KEY}",
        "snapshotHash": h,
        "snapshotJson": j,
    })


def _email_subject_body(mock_send_email) -> tuple[str, str]:
    """Extract (subject, body) from a send_email mock call regardless of call style."""
    args, kwargs = mock_send_email.call_args
    subject = args[0] if args else kwargs["subject"]
    body = args[1] if len(args) > 1 else kwargs["body"]
    return subject, body


# ---------------------------------------------------------------------------
# test_email action
# ---------------------------------------------------------------------------

class TestTestEmailAction:

    @pytest.mark.parametrize("action", ["test", "test_email", "send_test_email"])
    def test_sends_email_for_all_action_variants(self, aws_env, action):
        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({"action": action}, None)

        assert result["status"] == "test_email_sent"
        mock_send.assert_called_once()
        subject, body = _email_subject_body(mock_send)
        assert "TEST" in subject
        assert "No state was modified" in body

    def test_action_matching_is_case_insensitive(self, aws_env):
        with patch.object(app, "fetch_vacancy_links", return_value=[]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({"action": "TEST_EMAIL"}, None)

        assert result["status"] == "test_email_sent"
        mock_send.assert_called_once()

    def test_does_not_write_to_dynamodb(self, aws_env):
        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email"):
            app.lambda_handler({"action": "test_email"}, None)

        item = app.table.get_item(Key={"pk": f"site#{app.SITE_KEY}"}).get("Item")
        assert item is None

    def test_email_body_includes_current_vacancy_list(self, aws_env):
        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A, LINK_B]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({"action": "test_email"}, None)

        assert result["count"] == 2
        _, body = _email_subject_body(mock_send)
        assert LINK_A["url"] in body
        assert LINK_B["url"] in body


# ---------------------------------------------------------------------------
# First run (no previous snapshot in DynamoDB)
# ---------------------------------------------------------------------------

class TestFirstRun:

    def test_saves_baseline_snapshot(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "EMAIL_ON_FIRST_RUN", False)
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email"):
            app.lambda_handler({}, None)

        item = app.table.get_item(Key={"pk": f"site#{app.SITE_KEY}"}).get("Item")
        assert item is not None
        assert json.loads(item["snapshotJson"]) == [LINK_A]

    def test_returns_baseline_saved_status(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "EMAIL_ON_FIRST_RUN", False)
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email"):
            result = app.lambda_handler({}, None)

        assert result == {"status": "baseline_saved", "count": 1}

    def test_no_email_by_default(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "EMAIL_ON_FIRST_RUN", False)
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            app.lambda_handler({}, None)

        mock_send.assert_not_called()

    def test_sends_email_when_email_on_first_run_is_true(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "EMAIL_ON_FIRST_RUN", True)
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            app.lambda_handler({}, None)

        mock_send.assert_called_once()

    def test_sends_email_when_daily_status_is_true(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "EMAIL_ON_FIRST_RUN", False)
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", True)

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            app.lambda_handler({}, None)

        mock_send.assert_called_once()


# ---------------------------------------------------------------------------
# No change detected
# ---------------------------------------------------------------------------

class TestNoChange:

    def test_returns_no_change_status(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)
        _seed_snapshot([LINK_A])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email"):
            result = app.lambda_handler({}, None)

        assert result == {"status": "no_change", "count": 1}

    def test_no_email_when_daily_status_disabled(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", False)
        _seed_snapshot([LINK_A])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            app.lambda_handler({}, None)

        mock_send.assert_not_called()

    def test_sends_status_email_when_daily_status_enabled(self, aws_env, monkeypatch):
        monkeypatch.setattr(app, "SEND_DAILY_STATUS_EMAIL", True)
        _seed_snapshot([LINK_A])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            app.lambda_handler({}, None)

        mock_send.assert_called_once()
        subject, _ = _email_subject_body(mock_send)
        assert "No new jobs" in subject


# ---------------------------------------------------------------------------
# Changes detected
# ---------------------------------------------------------------------------

class TestChanges:

    def test_new_link_triggers_diff_email(self, aws_env):
        _seed_snapshot([LINK_A])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A, LINK_B]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({}, None)

        assert result == {"status": "changed", "found": 2, "new": 1, "removed": 0, "text_changed": 0}
        mock_send.assert_called_once()
        _, body = _email_subject_body(mock_send)
        assert "New vacancy links" in body
        assert LINK_B["url"] in body

    def test_removed_link_triggers_diff_email(self, aws_env):
        _seed_snapshot([LINK_A, LINK_B])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({}, None)

        assert result == {"status": "changed", "found": 1, "new": 0, "removed": 1, "text_changed": 0}
        _, body = _email_subject_body(mock_send)
        assert "Removed vacancy links" in body
        assert LINK_B["url"] in body

    def test_changed_link_text_triggers_diff_email(self, aws_env):
        _seed_snapshot([LINK_A])

        with patch.object(app, "fetch_vacancy_links", return_value=[LINK_A_RETITLED]), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({}, None)

        assert result == {"status": "changed", "found": 1, "new": 0, "removed": 0, "text_changed": 1}
        _, body = _email_subject_body(mock_send)
        assert "Changed link text" in body
        assert LINK_A["text"] in body          # before
        assert LINK_A_RETITLED["text"] in body  # after

    def test_mixed_changes_include_all_diff_sections(self, aws_env):
        # Initial: A, B, C
        _seed_snapshot([LINK_A, LINK_B, LINK_C])
        # Current: A removed, B unchanged, C retitled, D added
        LINK_D = {"url": "https://example.com/vacancies/job-d.pdf", "text": "Job D"}
        new_state = [LINK_B, LINK_C, LINK_D]
        # Patch LINK_C with retitled version
        LINK_C_RETITLED = {"url": LINK_C["url"], "text": "Job C (Updated)"}
        new_state = [LINK_B, LINK_C_RETITLED, LINK_D]

        with patch.object(app, "fetch_vacancy_links", return_value=new_state), \
             patch.object(app, "send_email") as mock_send:
            result = app.lambda_handler({}, None)

        assert result["status"] == "changed"
        assert result["new"] == 1       # D
        assert result["removed"] == 1   # A
        assert result["text_changed"] == 1  # C
        _, body = _email_subject_body(mock_send)
        assert "New vacancy links" in body
        assert "Removed vacancy links" in body
        assert "Changed link text" in body

    def test_snapshot_is_updated_after_change(self, aws_env):
        _seed_snapshot([LINK_A])
        new_links = [LINK_A, LINK_B]

        with patch.object(app, "fetch_vacancy_links", return_value=new_links), \
             patch.object(app, "send_email"):
            app.lambda_handler({}, None)

        item = app.table.get_item(Key={"pk": f"site#{app.SITE_KEY}"}).get("Item")
        saved = json.loads(item["snapshotJson"])
        assert {l["url"] for l in saved} == {LINK_A["url"], LINK_B["url"]}
