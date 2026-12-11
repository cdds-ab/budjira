"""Tests for Tempo CLI commands."""

import json
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest
from budjira.cli.main import app
from budjira.tempo.models import (
    TempoAccount,
    TempoAuthor,
    TempoIssue,
    TempoTimesheetApproval,
    TempoTimesheetApprovalStatus,
    TempoWorklog,
)
from typer.testing import CliRunner

runner = CliRunner()


@pytest.fixture
def mock_tempo_client():
    """Mock TempoClient for testing."""
    with patch("budjira.cli.tempo.TempoClient") as mock:
        yield mock.return_value


@pytest.fixture
def mock_jira_client():
    """Mock JiraClient for testing."""
    with patch("budjira.cli.tempo.JiraClient") as mock:
        # Mock myself() API call to return accountId (Bug #5 fix)
        mock.from_connection.return_value.client.myself.return_value = {
            "accountId": "557058:abc123",
            "emailAddress": "test@example.com",
            "displayName": "Test User",
        }
        # Mock issue() API call to return numeric ID (Bug #5 fix continued)
        mock_issue = MagicMock()
        mock_issue.id = "12345"  # Jira returns as string
        mock_issue.key = "PROJ-123"
        mock.from_connection.return_value.client.issue.return_value = mock_issue
        yield mock


@pytest.fixture
def mock_tempo_connection(mock_connection):
    """Create a mock connection with Tempo enabled."""
    mock_connection.tempo_enabled = True
    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.resolve_tempo_token", return_value="tempo_token_123"):
            yield mock_connection


def test_tempo_log_success(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test successful worklog creation via Tempo."""
    # Mock worklog creation response
    mock_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/12345",
        tempoWorklogId=12345,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="PROJ-123"),
        timeSpentSeconds=7200,
        startDate=date(2025, 10, 25),
        startTime="09:00:00",
        description="Development work",
        createdAt=datetime(2025, 10, 25, 9, 15),
        updatedAt=datetime(2025, 10, 25, 9, 15),
        author=TempoAuthor(
            self="https://api.tempo.io/users/123",
            accountId="557058:abc123",
        ),
    )
    mock_tempo_client.create_worklog.return_value = mock_worklog

    result = runner.invoke(
        app,
        ["tempo", "log", "PROJ-123", "2h", "--comment", "Development work"],
    )

    assert result.exit_code == 0
    assert "Logged 2h to PROJ-123 via Tempo" in result.stdout
    assert "Tempo Worklog ID: 12345" in result.stdout
    mock_tempo_client.create_worklog.assert_called_once()


def test_tempo_log_passes_correct_account_id(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that tempo log correctly retrieves and passes Jira accountId to Tempo API (Bug #5).

    Regression test for Bug #5: tempo log must use myself() to get accountId,
    not current_user() which returns username.
    """
    # Mock Jira API myself() response with accountId
    mock_jira_client.from_connection.return_value.client.myself.return_value = {
        "accountId": "557058:abc123def456",
        "emailAddress": "user@example.com",
        "displayName": "Test User",
    }

    # Mock successful worklog creation
    mock_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/99999",
        tempoWorklogId=99999,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-1"),
        timeSpentSeconds=1800,
        startDate=date(2025, 10, 26),
        startTime="09:00:00",
        description="Testing accountId",
        createdAt=datetime(2025, 10, 26, 9, 0),
        updatedAt=datetime(2025, 10, 26, 9, 0),
        author=TempoAuthor(
            self="https://api.tempo.io/users/123",
            accountId="557058:abc123def456",
        ),
    )
    mock_tempo_client.create_worklog.return_value = mock_worklog

    result = runner.invoke(
        app,
        ["tempo", "log", "TEST-1", "30m", "--comment", "Testing accountId"],
    )

    assert result.exit_code == 0

    # CRITICAL: Verify that create_worklog was called with the correct accountId
    mock_tempo_client.create_worklog.assert_called_once()
    call_kwargs = mock_tempo_client.create_worklog.call_args[1]
    assert call_kwargs["author_account_id"] == "557058:abc123def456", (
        "author_account_id must be the Jira accountId from myself() API, not the username from current_user()"
    )


def test_tempo_log_uses_issue_id_not_key(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that tempo log uses numeric issueId from Jira API, not issueKey (Bug #5 continued).

    Regression test: Tempo API requires issueId (numeric like 12345), not issueKey (string like "PROJ-123").
    The code must fetch the issue from Jira API to get the numeric ID.

    Root cause from user's curl test:
    {"errors":[{"message":"Issue id cannot be null"}]}
    """
    # Mock Jira API myself() response
    mock_jira_client.from_connection.return_value.client.myself.return_value = {
        "accountId": "557058:testuser",
        "emailAddress": "test@example.com",
    }

    # Mock Jira API issue() response with numeric ID
    mock_issue = MagicMock()
    mock_issue.id = "12345"  # Jira returns this as string
    mock_issue.key = "PROJ-123"
    mock_jira_client.from_connection.return_value.client.issue.return_value = mock_issue

    # Mock successful Tempo worklog creation
    mock_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/88888",
        tempoWorklogId=88888,
        issue=TempoIssue(self="https://api.tempo.io/issues/12345", key="PROJ-123", id=12345),
        timeSpentSeconds=1800,
        startDate=date(2025, 10, 26),
        startTime="09:00:00",
        description="Testing issueId",
        createdAt=datetime(2025, 10, 26, 10, 0),
        updatedAt=datetime(2025, 10, 26, 10, 0),
        author=TempoAuthor(
            self="https://api.tempo.io/users/123",
            accountId="557058:testuser",
        ),
    )
    mock_tempo_client.create_worklog.return_value = mock_worklog

    result = runner.invoke(
        app,
        ["tempo", "log", "PROJ-123", "30m", "--comment", "Testing issueId"],
    )

    assert result.exit_code == 0

    # CRITICAL 1: Verify Jira API was called to fetch the issue (to get numeric ID)
    mock_jira_client.from_connection.return_value.client.issue.assert_called_once_with("PROJ-123")

    # CRITICAL 2: Verify that create_worklog was called with numeric issueId, NOT issueKey
    mock_tempo_client.create_worklog.assert_called_once()
    call_kwargs = mock_tempo_client.create_worklog.call_args[1]
    assert "issue_id" in call_kwargs, "Tempo API requires 'issue_id' parameter"
    assert call_kwargs["issue_id"] == 12345, (
        "issue_id must be numeric ID (12345) from Jira API, "
        "not issueKey string ('PROJ-123'). Tempo returns: "
        '{"errors":[{"message":"Issue id cannot be null"}]}'
    )
    assert "issue_key" not in call_kwargs, "issue_key should not be sent to Tempo API, only issue_id"


def test_tempo_log_with_started_date(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test worklog creation with custom start date."""
    mock_worklog = MagicMock()
    mock_worklog.tempoWorklogId = 54321
    mock_tempo_client.create_worklog.return_value = mock_worklog

    result = runner.invoke(
        app,
        ["tempo", "log", "PROJ-456", "3h30m", "--started", "yesterday", "--comment", "Bug fixing"],
    )

    assert result.exit_code == 0
    assert "Logged 3h30m to PROJ-456 via Tempo" in result.stdout


def test_tempo_log_native_fallback_when_tempo_disabled(mock_connection):
    """Test that tempo log falls back to a native Jira worklog when Tempo is disabled (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.TempoClient") as mock_tempo_class:
            with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
                mock_jira = mock_jira_class.from_connection.return_value
                mock_jira.worklogs.add.return_value = "67890"

                result = runner.invoke(app, ["tempo", "log", "PROJ-123", "2h", "--comment", "Native work"])

    assert result.exit_code == 0
    assert "Logged 2h to PROJ-123 (native Jira worklog)" in result.stdout
    assert "Worklog ID: 67890" in result.stdout
    mock_tempo_class.assert_not_called()
    mock_jira.worklogs.add.assert_called_once()
    call_args = mock_jira.worklogs.add.call_args
    assert call_args[0][0] == "PROJ-123"
    assert call_args[0][1] == 120  # 2h in minutes
    assert call_args[0][2] == "Native work"


def test_tempo_log_no_token(mock_connection):
    """Test error when Tempo token is not configured."""
    mock_connection.tempo_enabled = True

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.resolve_tempo_token", return_value=None):
            result = runner.invoke(app, ["tempo", "log", "PROJ-123", "2h"])

            assert result.exit_code == 1
            assert "Tempo token not found" in result.stdout


def test_tempo_worklogs_success(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test successful worklog listing with issue filter."""
    mock_worklogs = [
        TempoWorklog(
            self="https://api.tempo.io/worklogs/1",
            tempoWorklogId=1,
            issue=TempoIssue(self="https://api.tempo.io/issues/123", key="PROJ-123"),
            timeSpentSeconds=7200,
            startDate=date(2025, 10, 25),
            createdAt=datetime(2025, 10, 25, 9, 0),
            updatedAt=datetime(2025, 10, 25, 9, 0),
            author=TempoAuthor(
                self="https://api.tempo.io/users/1",
                accountId="557058:abc",
                displayName="John Doe",
            ),
            description="Work done",
        ),
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    result = runner.invoke(app, ["tempo", "worklogs", "PROJ-123"])

    assert result.exit_code == 0
    assert "PROJ-123" in result.stdout
    assert "2h 0m" in result.stdout
    assert "John Doe" in result.stdout

    # Verify that get_worklogs was called with numeric issue_id, not issue_key
    mock_tempo_client.get_worklogs.assert_called_once()
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert "issue_id" in call_kwargs
    assert call_kwargs["issue_id"] == 12345  # Numeric ID from mock_jira_client
    assert "issue_key" not in call_kwargs


def test_tempo_worklogs_with_date_range(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test worklog listing with date range filter."""
    mock_tempo_client.get_worklogs.return_value = []

    result = runner.invoke(
        app,
        ["tempo", "worklogs", "--from", "2025-10-01", "--to", "2025-10-31"],
    )

    assert result.exit_code == 0
    mock_tempo_client.get_worklogs.assert_called_once()
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert call_kwargs["from_date"] == date(2025, 10, 1)
    assert call_kwargs["to_date"] == date(2025, 10, 31)


def test_tempo_worklogs_empty_results(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test worklog listing with no results."""
    mock_tempo_client.get_worklogs.return_value = []

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "No worklogs found" in result.stdout


def test_tempo_worklogs_without_issue_key(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test worklog listing handles worklogs without issue key."""
    from datetime import date, datetime

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Create worklog without issue key
    worklog_no_key = TempoWorklog(
        self="https://api.tempo.io/worklogs/999",
        tempoWorklogId=999,
        issue=TempoIssue(self="https://api.tempo.io/issues/999"),  # No key
        timeSpentSeconds=3600,
        startDate=date(2025, 10, 25),
        createdAt=datetime(2025, 10, 25, 10, 0),
        updatedAt=datetime(2025, 10, 25, 10, 0),
        author=TempoAuthor(
            self="https://api.tempo.io/users/123",
            accountId="557058:test",
            displayName="Test User",
        ),
    )
    mock_tempo_client.get_worklogs.return_value = [worklog_no_key]

    result = runner.invoke(app, ["tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0
    assert "999" in result.stdout  # Worklog ID shown
    assert "N/A" in result.stdout or "n/a" in result.stdout.lower()  # No issue key


def test_tempo_worklogs_table_issue_key_backfill(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test issue_key backfill in table output when Tempo API returns null key (Bug #61).

    Regression test for Bug #61: tempo worklogs table output shows N/A for issue
    even when the worklog has a valid issue.id that can be resolved via Jira API.
    """
    from datetime import date, datetime

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Create worklog with null issue_key but valid issue_id (Bug #61 scenario)
    worklog_null_key = TempoWorklog(
        self="https://api.tempo.io/worklogs/729",
        tempoWorklogId=729,
        issue=TempoIssue(
            self="https://api.tempo.io/issues/10428",
            key=None,  # Tempo returns null
            id=10428,  # But has valid ID
        ),
        timeSpentSeconds=7200,
        startDate=date(2025, 10, 25),
        startTime="09:00:00",
        createdAt=datetime(2025, 10, 25, 9, 0),
        updatedAt=datetime(2025, 10, 25, 9, 0),
        author=TempoAuthor(
            self="https://api.tempo.io/users/123",
            accountId="557058:test",
            displayName="Test User",
        ),
    )
    mock_tempo_client.get_worklogs.return_value = [worklog_null_key]

    # Mock Jira API issue() call for backfill - returns the resolved key
    mock_issue = MagicMock()
    mock_issue.key = "PROJ-456"
    mock_jira_client.from_connection.return_value.client.issue.return_value = mock_issue

    result = runner.invoke(app, ["tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0

    # CRITICAL: Verify Jira API was called to backfill issue_key (as string)
    mock_jira_client.from_connection.return_value.client.issue.assert_called_once_with("10428", fields="key")

    # CRITICAL: Verify table output shows the resolved issue key, NOT "N/A"
    assert "PROJ-456" in result.stdout, (
        "Table output should show backfilled issue_key from Jira API, not N/A. "
        "Bug #61: Tempo API returns null key but valid issue.id"
    )
    assert "N/A" not in result.stdout, "N/A should not appear when issue_key can be backfilled from Jira API"


def test_tempo_worklogs_uses_issue_id_not_key(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that tempo worklogs uses numeric issueId for filtering (Bug #7).

    Regression test for Bug #7: tempo worklogs ISSUE-KEY fails with 400 Bad Request.
    The Tempo API requires numeric issueId (like 12345) not issueKey (like "PROJ-123")
    when filtering worklogs by issue.

    Root cause from user report:
    400 Client Error: Bad Request for url: https://api.tempo.io/4/worklogs?issue=PROJ-123
    """
    # Mock Jira API issue() response with numeric ID
    mock_issue = MagicMock()
    mock_issue.id = "12345"  # Jira returns as string
    mock_issue.key = "PROJ-123"
    mock_jira_client.from_connection.return_value.client.issue.return_value = mock_issue

    # Mock empty worklog response
    mock_tempo_client.get_worklogs.return_value = []

    result = runner.invoke(app, ["tempo", "worklogs", "PROJ-123"])
    assert result.exit_code == 0

    # CRITICAL 1: Verify Jira API was called to fetch the issue (to get numeric ID)
    mock_jira_client.from_connection.return_value.client.issue.assert_called_once_with("PROJ-123")

    # CRITICAL 2: Verify that get_worklogs was called with numeric issue_id, NOT issue_key
    mock_tempo_client.get_worklogs.assert_called_once()
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert "issue_id" in call_kwargs, "Tempo API requires 'issue_id' parameter"
    assert call_kwargs["issue_id"] == 12345, (
        "issue_id must be numeric ID (12345) from Jira API, "
        "not issueKey string ('PROJ-123'). Tempo returns 400 Bad Request otherwise."
    )
    assert "issue_key" not in call_kwargs, "issue_key should not be sent to Tempo API, only issue_id"


def test_tempo_delete_worklog_with_confirmation(mock_tempo_connection, mock_tempo_client):
    """Test worklog deletion with user confirmation."""
    result = runner.invoke(
        app,
        ["tempo", "delete-worklog", "12345"],
        input="y\n",  # Confirm deletion
    )

    assert result.exit_code == 0
    assert "Deleted Tempo worklog 12345" in result.stdout
    mock_tempo_client.delete_worklog.assert_called_once_with(12345)


def test_tempo_delete_worklog_cancelled(mock_tempo_connection, mock_tempo_client):
    """Test worklog deletion cancelled by user."""
    result = runner.invoke(
        app,
        ["tempo", "delete-worklog", "12345"],
        input="n\n",  # Cancel deletion
    )

    assert result.exit_code == 0
    assert "Deletion cancelled" in result.stdout
    mock_tempo_client.delete_worklog.assert_not_called()


def test_tempo_delete_worklog_force(mock_tempo_connection, mock_tempo_client):
    """Test worklog deletion with --force flag."""
    result = runner.invoke(
        app,
        ["tempo", "delete-worklog", "12345", "--force"],
    )

    assert result.exit_code == 0
    assert "Deleted Tempo worklog 12345" in result.stdout
    mock_tempo_client.delete_worklog.assert_called_once_with(12345)


def test_tempo_accounts_success(mock_tempo_connection, mock_tempo_client):
    """Test successful accounts listing."""
    mock_accounts = [
        TempoAccount(
            self="https://api.tempo.io/accounts/1",
            key="ACCT-1",
            id=1,
            name="Project Account",
            status="OPEN",
        ),
        TempoAccount(
            self="https://api.tempo.io/accounts/2",
            key="ACCT-2",
            id=2,
            name="Global Account",
            status="OPEN",
        ),
    ]
    mock_tempo_client.get_accounts.return_value = mock_accounts

    result = runner.invoke(app, ["tempo", "accounts"])

    assert result.exit_code == 0
    assert "ACCT-1" in result.stdout
    assert "Project Account" in result.stdout
    assert "ACCT-2" in result.stdout


def test_tempo_accounts_empty(mock_tempo_connection, mock_tempo_client):
    """Test accounts listing with no results."""
    mock_tempo_client.get_accounts.return_value = []

    result = runner.invoke(app, ["tempo", "accounts"])

    assert result.exit_code == 0
    assert "No Tempo accounts found" in result.stdout


# JSON Output Tests (Feature Request #8)


def test_tempo_worklogs_json_output(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test tempo worklogs with JSON output format."""
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock worklogs
    mock_worklogs = [
        TempoWorklog(
            self="https://api.tempo.io/worklogs/100",
            tempoWorklogId=100,
            issue=TempoIssue(self="https://api.tempo.io/issues/1", key="TEST-1"),
            timeSpentSeconds=3600,
            startDate=date(2025, 10, 26),
            startTime="09:00:00",
            description="Test work",
            createdAt=datetime(2025, 10, 26, 9, 0),
            updatedAt=datetime(2025, 10, 26, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="123"),
        ),
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Mock epic fetching
    mock_jira_client.from_connection.return_value.get_issue_epic.return_value = ("EPIC-1", "Test Epic")

    # Run command with --format json
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs"])

    assert result.exit_code == 0

    # Parse JSON output
    output = json.loads(result.stdout)
    assert output["total"] == 1
    assert len(output["worklogs"]) == 1

    worklog = output["worklogs"][0]
    assert worklog["id"] == 100
    assert worklog["issue_key"] == "TEST-1"
    assert worklog["time_spent_seconds"] == 3600
    assert worklog["time_spent_display"] == "1h 0m"
    assert worklog["date"] == "2025-10-26"
    assert worklog["epic_key"] == "EPIC-1"
    assert worklog["epic_name"] == "Test Epic"


def test_tempo_worklogs_json_no_epic_flag(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test tempo worklogs JSON output with --no-epic flag (performance mode)."""
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock worklogs
    mock_worklogs = [
        TempoWorklog(
            self="https://api.tempo.io/worklogs/100",
            tempoWorklogId=100,
            issue=TempoIssue(self="https://api.tempo.io/issues/1", key="TEST-1"),
            timeSpentSeconds=1800,
            startDate=date(2025, 10, 26),
            startTime="09:00:00",
            description="Test work",
            createdAt=datetime(2025, 10, 26, 9, 0),
            updatedAt=datetime(2025, 10, 26, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="123", displayName="Test User"),
        ),
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Run command with --format json --no-epic
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs", "--no-epic"])

    assert result.exit_code == 0

    # Parse JSON output
    output = json.loads(result.stdout)
    assert output["total"] == 1

    worklog = output["worklogs"][0]
    assert worklog["id"] == 100
    assert worklog["time_spent_display"] == "30m"
    assert worklog["author_display_name"] == "Test User"
    # Epic fields should not be present when --no-epic is used
    assert "epic_key" not in worklog
    assert "epic_name" not in worklog

    # Verify get_issue_epic was NOT called (performance optimization)
    mock_jira_client.from_connection.return_value.get_issue_epic.assert_not_called()


def test_tempo_worklogs_json_empty_results(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test tempo worklogs JSON output with no results."""
    import json

    mock_tempo_client.get_worklogs.return_value = []

    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs"])

    assert result.exit_code == 0

    # Parse JSON output
    output = json.loads(result.stdout)
    assert output["total"] == 0
    assert output["worklogs"] == []


def test_tempo_worklogs_json_epic_caching(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that epic information is cached when multiple worklogs have same issue."""
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock 3 worklogs on the same issue
    mock_worklogs = [
        TempoWorklog(
            self=f"https://api.tempo.io/worklogs/{i}",
            tempoWorklogId=i,
            issue=TempoIssue(self="https://api.tempo.io/issues/1", key="TEST-1"),
            timeSpentSeconds=3600,
            startDate=date(2025, 10, 26),
            startTime="09:00:00",
            description=f"Work {i}",
            createdAt=datetime(2025, 10, 26, 9, 0),
            updatedAt=datetime(2025, 10, 26, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="123"),
        )
        for i in range(1, 4)
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Mock epic fetching
    mock_jira_client.from_connection.return_value.get_issue_epic.return_value = ("EPIC-1", "Test Epic")

    # Run command
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs"])

    assert result.exit_code == 0

    # Verify epic was fetched only ONCE (cached for subsequent worklogs)
    assert mock_jira_client.from_connection.return_value.get_issue_epic.call_count == 1

    # Parse JSON output - all worklogs should have epic info
    output = json.loads(result.stdout)
    assert output["total"] == 3
    for worklog in output["worklogs"]:
        assert worklog["epic_key"] == "EPIC-1"
        assert worklog["epic_name"] == "Test Epic"


def test_tempo_worklogs_json_issue_key_backfill(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test issue_key backfill when Tempo API returns null key (Bug #10).

    Regression test for Bug #10: Tempo API sometimes returns issue.key as null
    even when worklog has valid issueId. The code should backfill the key from
    Jira API to enable automation and epic lookup.

    Root cause: Tempo REST API response contains:
    {"issue": {"self": "...", "key": null, "id": 12345}}
    """
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock worklog with null issue_key but valid issue_id (Bug #10 scenario)
    mock_worklogs = [
        TempoWorklog(
            self="https://api.tempo.io/worklogs/622",
            tempoWorklogId=622,
            issue=TempoIssue(
                self="https://api.tempo.io/issues/12345",
                key=None,  # Tempo returns null
                id=12345,  # But has valid ID
            ),
            timeSpentSeconds=18000,
            startDate=date(2025, 10, 7),
            startTime="09:00:00",
            description="Development work",
            createdAt=datetime(2025, 10, 7, 9, 0),
            updatedAt=datetime(2025, 10, 7, 9, 0),
            author=TempoAuthor(
                self="https://api.tempo.io/users/1",
                accountId="557058:abc",
                displayName="Test User",
            ),
        ),
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Mock Jira API issue() call for backfill
    mock_issue = MagicMock()
    mock_issue.key = "PRD-4"
    mock_jira_client.from_connection.return_value.client.issue.return_value = mock_issue

    # Mock epic fetching
    mock_jira_client.from_connection.return_value.get_issue_epic.return_value = ("PRD-1", "budjira Development")

    # Run command with JSON format
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0

    # CRITICAL 1: Verify Jira API was called to backfill issue_key (as string for mypy compatibility)
    mock_jira_client.from_connection.return_value.client.issue.assert_called_once_with("12345", fields="key")

    # CRITICAL 2: Verify JSON output has backfilled issue_key
    output = json.loads(result.stdout)
    assert output["total"] == 1
    worklog = output["worklogs"][0]
    assert worklog["issue_key"] == "PRD-4", (
        "issue_key should be backfilled from Jira API when Tempo returns null. "
        "This is critical for FoU tax reporting and epic aggregation."
    )

    # CRITICAL 3: Verify epic information is populated (depends on issue_key)
    assert worklog["epic_key"] == "PRD-1"
    assert worklog["epic_name"] == "budjira Development"


def test_tempo_worklogs_json_issue_key_caching(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that issue_key backfill is one batch query for multiple worklogs with same issue_id (Bug #10, #142)."""
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock 3 worklogs with null issue_key but same issue_id
    mock_worklogs = [
        TempoWorklog(
            self=f"https://api.tempo.io/worklogs/{i}",
            tempoWorklogId=i,
            issue=TempoIssue(
                self="https://api.tempo.io/issues/12345",
                key=None,  # All have null key
                id=12345,  # Same issue ID
            ),
            timeSpentSeconds=3600 * i,
            startDate=date(2025, 10, 7),
            startTime="09:00:00",
            description=f"Work {i}",
            createdAt=datetime(2025, 10, 7, 9, 0),
            updatedAt=datetime(2025, 10, 7, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="123"),
        )
        for i in range(1, 4)
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Mock the batch backfill (id-in JQL, #142): one query resolves all ids
    resolved = MagicMock()
    resolved.id = "12345"
    resolved.key = "TEST-100"
    mock_jira_client.from_connection.return_value.client.search_issues.return_value = [resolved]

    # Mock epic fetching
    mock_jira_client.from_connection.return_value.get_issue_epic.return_value = ("EPIC-50", "Test Epic")

    # Run command
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs"])

    assert result.exit_code == 0

    # CRITICAL: Verify backfill was ONE batch query, no per-entry issue() calls
    search = mock_jira_client.from_connection.return_value.client.search_issues
    search.assert_called_once()
    assert search.call_args[0][0] == "id in (12345)"
    mock_jira_client.from_connection.return_value.client.issue.assert_not_called()

    # Verify all worklogs have backfilled issue_key
    output = json.loads(result.stdout)
    assert output["total"] == 3
    for worklog in output["worklogs"]:
        assert worklog["issue_key"] == "TEST-100"


def test_tempo_worklogs_json_no_issue_id(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test handling of worklogs with null issue_key AND null issue_id (Bug #10 edge case)."""
    import json

    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock worklog with both null key and null id
    mock_worklogs = [
        TempoWorklog(
            self="https://api.tempo.io/worklogs/999",
            tempoWorklogId=999,
            issue=TempoIssue(
                self="https://api.tempo.io/issues/999",
                key=None,  # No key
                id=None,  # No ID either
            ),
            timeSpentSeconds=3600,
            startDate=date(2025, 10, 7),
            startTime="09:00:00",
            description="Test work",
            createdAt=datetime(2025, 10, 7, 9, 0),
            updatedAt=datetime(2025, 10, 7, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="123"),
        ),
    ]
    mock_tempo_client.get_worklogs.return_value = mock_worklogs

    # Run command (--all-projects: both key and id are null, the project is undeterminable)
    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0

    # Verify Jira API was NOT called (no issue_id to backfill)
    mock_jira_client.from_connection.return_value.client.issue.assert_not_called()

    # Verify JSON output has null issue_key (cannot backfill)
    output = json.loads(result.stdout)
    assert output["total"] == 1
    worklog = output["worklogs"][0]
    assert worklog["issue_key"] is None
    # Epic fields should not be present (requires issue_key)
    assert "epic_key" not in worklog
    assert "epic_name" not in worklog


def _scoped_worklog(worklog_id: int, key: str | None, seconds: int = 3600) -> TempoWorklog:
    """Worklog builder for the project-scope tests (#142)."""
    return TempoWorklog(
        self=f"https://api.tempo.io/worklogs/{worklog_id}",
        tempoWorklogId=worklog_id,
        issue=TempoIssue(self=f"https://api.tempo.io/issues/{worklog_id}", key=key, id=worklog_id),
        timeSpentSeconds=seconds,
        startDate=date(2026, 10, 12),
        createdAt=datetime(2026, 10, 12, 9, 0),
        updatedAt=datetime(2026, 10, 12, 9, 0),
        author=TempoAuthor(
            self="https://api.tempo.io/users/1",
            accountId="557058:abc123",
            displayName="Test User",
        ),
    )


def test_tempo_worklogs_scopes_to_connection_project_by_default(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """Default: only worklogs of the connection's project (TEST) are listed (#142)."""
    mock_tempo_client.get_worklogs.return_value = [
        _scoped_worklog(1, "TEST-1"),
        _scoped_worklog(2, "OTHER-9"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "TEST-1" in result.stdout
    assert "OTHER-9" not in result.stdout
    assert "project TEST" in result.stdout

    # Scoped fetch pages through the endpoint (page size 1000), not a single --max fetch
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert call_kwargs["limit"] == 1000
    assert call_kwargs["offset"] == 0


def test_tempo_worklogs_all_projects_disables_scope(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """--all-projects restores the previous behaviour: every project, one --max fetch (#142)."""
    mock_tempo_client.get_worklogs.return_value = [
        _scoped_worklog(1, "TEST-1"),
        _scoped_worklog(2, "OTHER-9"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0
    assert "TEST-1" in result.stdout
    assert "OTHER-9" in result.stdout
    assert "all projects" in result.stdout

    mock_tempo_client.get_worklogs.assert_called_once()
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert call_kwargs["limit"] == 50  # default --max, single unpaged fetch


def test_tempo_worklogs_project_option_selects_other_project(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """--project scopes to the named project instead of the connection default (#142)."""
    mock_tempo_client.get_worklogs.return_value = [
        _scoped_worklog(1, "TEST-1"),
        _scoped_worklog(2, "OTHER-9"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs", "--project", "other"])

    assert result.exit_code == 0
    assert "OTHER-9" in result.stdout
    assert "TEST-1" not in result.stdout
    assert "project OTHER" in result.stdout


def test_tempo_worklogs_project_and_all_projects_conflict(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """--project and --all-projects are mutually exclusive (#142)."""
    result = runner.invoke(app, ["tempo", "worklogs", "--project", "TEST", "--all-projects"])

    assert result.exit_code == 1
    assert "cannot be used together" in result.stdout
    mock_tempo_client.get_worklogs.assert_not_called()


def test_tempo_worklogs_mine_filters_by_account_id(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """--mine maps to the endpoint's accountId author filter (#142)."""
    mock_tempo_client.get_worklogs.return_value = [_scoped_worklog(1, "TEST-1")]

    result = runner.invoke(app, ["tempo", "worklogs", "--mine"])

    assert result.exit_code == 0
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert call_kwargs["account_id"] == "557058:abc123"  # from mocked myself()
    assert "mine" in result.stdout


def test_tempo_worklogs_scope_skips_undeterminable_project(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Entries whose project cannot be determined are skipped with a warning (#142)."""
    unkeyed = _scoped_worklog(99, None)
    unkeyed.issue.id = None  # no key and no id: backfill impossible
    mock_tempo_client.get_worklogs.return_value = [_scoped_worklog(1, "TEST-1"), unkeyed]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "TEST-1" in result.stdout
    assert "1 worklog(s) skipped" in result.stdout


def test_tempo_worklogs_issue_key_bypasses_scope(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """An explicit issue key bypasses project scoping (#142)."""
    mock_tempo_client.get_worklogs.return_value = [_scoped_worklog(2, "OTHER-9")]

    result = runner.invoke(app, ["tempo", "worklogs", "OTHER-9"])

    assert result.exit_code == 0
    assert "OTHER-9" in result.stdout
    assert "issue OTHER-9" in result.stdout
    call_kwargs = mock_tempo_client.get_worklogs.call_args[1]
    assert call_kwargs["issue_id"] == 12345  # from the mocked Jira issue lookup
    assert call_kwargs["limit"] == 50  # single unpaged fetch


def test_tempo_worklogs_scope_paginates_until_enough_matches(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """Scoped fetch pulls further pages until --max matches or exhaustion (#142, same class as #140)."""
    foreign_page = [_scoped_worklog(1000 + i, f"OTHER-{i}") for i in range(1000)]
    own_page = [_scoped_worklog(1, "TEST-1"), _scoped_worklog(2, "TEST-2")]
    mock_tempo_client.get_worklogs.side_effect = [foreign_page, own_page]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "TEST-1" in result.stdout
    assert "OTHER-1" not in result.stdout
    assert mock_tempo_client.get_worklogs.call_count == 2
    second_call = mock_tempo_client.get_worklogs.call_args_list[1][1]
    assert second_call["offset"] == 1000


def test_tempo_worklogs_native_jql_scoped_to_connection_project(mock_connection):
    """Native fallback adds the connection's project to the worklogAuthor JQL (#142)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.client.search_issues.return_value = []

            result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    jql = mock_jira.client.search_issues.call_args[0][0]
    assert jql.startswith("project in (TEST) AND worklogAuthor = currentUser()")


def test_tempo_worklogs_native_all_projects_omits_project_clause(mock_connection):
    """Native fallback with --all-projects sends no project clause (#142)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.client.search_issues.return_value = []

            result = runner.invoke(app, ["tempo", "worklogs", "--all-projects"])

    assert result.exit_code == 0
    jql = mock_jira.client.search_issues.call_args[0][0]
    assert "project" not in jql


def _unkeyed_worklog(worklog_id: int) -> TempoWorklog:
    """Worklog with null issue key but a numeric id (backfill scenario, #142)."""
    worklog = _scoped_worklog(worklog_id, None)
    worklog.issue.id = worklog_id
    return worklog


def _jira_issue_stub(issue_id: int, key: str) -> MagicMock:
    stub = MagicMock()
    stub.id = str(issue_id)
    stub.key = key
    return stub


def test_tempo_worklogs_scope_backfills_keys_in_one_batch(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Missing issue keys are resolved via ONE id-in-JQL query per page, not per entry (#142 review)."""
    mock_tempo_client.get_worklogs.return_value = [_unkeyed_worklog(101), _unkeyed_worklog(202)]
    mock_jira_client.from_connection.return_value.client.search_issues.return_value = [
        _jira_issue_stub(101, "TEST-101"),
        _jira_issue_stub(202, "OTHER-202"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "TEST-101" in result.stdout
    assert "OTHER-202" not in result.stdout

    # One batch query for both ids, no per-entry issue() calls
    search = mock_jira_client.from_connection.return_value.client.search_issues
    search.assert_called_once()
    assert search.call_args[0][0] == "id in (101, 202)"
    mock_jira_client.from_connection.return_value.client.issue.assert_not_called()


def test_tempo_worklogs_scope_backfill_failure_aborts(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """A failed key lookup aborts instead of silently dropping entries (#142 review)."""
    mock_tempo_client.get_worklogs.return_value = [_unkeyed_worklog(101)]
    mock_jira_client.from_connection.return_value.client.search_issues.side_effect = RuntimeError("429")

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 1
    assert "Cannot resolve" in result.stdout


def test_tempo_worklogs_scope_backfill_cache_shared_with_display(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """The scoped fetch's backfill cache is reused by the display step (#142 review)."""
    mock_tempo_client.get_worklogs.return_value = [_unkeyed_worklog(101), _unkeyed_worklog(101)]
    mock_tempo_client.get_worklogs.return_value[1].tempoWorklogId = 102
    mock_jira_client.from_connection.return_value.client.search_issues.return_value = [
        _jira_issue_stub(101, "TEST-101"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert result.stdout.count("TEST-101") >= 2
    # Exactly one batch query for both entries and nothing refetched for display
    mock_jira_client.from_connection.return_value.client.search_issues.assert_called_once()


def test_tempo_worklogs_max_truncates_within_page(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """--max caps the collected matches even when a page yields more (#142 review)."""
    mock_tempo_client.get_worklogs.return_value = [
        _scoped_worklog(1, "TEST-1"),
        _scoped_worklog(2, "TEST-2"),
        _scoped_worklog(3, "TEST-3"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs", "--max", "2"])

    assert result.exit_code == 0
    assert "(2 entries)" in result.stdout
    assert "TEST-3" not in result.stdout


def test_tempo_worklogs_invalid_project_key_rejected(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """--project values are validated before they reach a JQL string (#142 review)."""
    result = runner.invoke(app, ["tempo", "worklogs", "--project", "foo bar"])

    assert result.exit_code == 1
    assert "Invalid project key" in result.stdout
    mock_tempo_client.get_worklogs.assert_not_called()


def test_tempo_worklogs_issue_key_with_project_flags_notes_bypass(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """Issue key + project flags: scoping is bypassed and the bypass is announced (#142 review)."""
    mock_tempo_client.get_worklogs.return_value = [_scoped_worklog(2, "OTHER-9")]

    result = runner.invoke(app, ["tempo", "worklogs", "OTHER-9", "--project", "TEST"])

    assert result.exit_code == 0
    assert "bypassed" in result.stdout
    assert "OTHER-9" in result.stdout


def test_tempo_worklogs_empty_json_carries_filter_metadata(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Even an empty JSON result reports filters, skip count and truncation (#142 review)."""
    undeterminable = _scoped_worklog(101, None)
    undeterminable.issue.id = None  # no key and no id: project undeterminable
    mock_tempo_client.get_worklogs.return_value = [undeterminable]

    result = runner.invoke(app, ["--format", "json", "tempo", "worklogs"])

    assert result.exit_code == 0
    output = json.loads(result.stdout)
    assert output["total"] == 0
    assert output["filters"] == {"projects": ["TEST"], "mine": False, "issue": None}
    assert output["skipped_unknown_project"] == 1
    assert output["scan_truncated"] is False


def test_tempo_worklogs_scope_backfill_partial_result_aborts(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """A short id-in result (page cap / deleted issue) aborts instead of skipping (#142 review r2)."""
    mock_tempo_client.get_worklogs.return_value = [_unkeyed_worklog(101), _unkeyed_worklog(202)]
    mock_jira_client.from_connection.return_value.client.search_issues.return_value = [
        _jira_issue_stub(101, "TEST-101"),
    ]

    result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 1
    assert "only 1 of 2" in result.stdout
    assert "202" in result.stdout  # the unresolved id is named


def test_tempo_worklogs_scan_limit_warns(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Hitting the scan limit sets the truncation warning (#142 review r2)."""
    foreign_page = [_scoped_worklog(1000 + i, f"OTHER-{i}") for i in range(1000)]
    mock_tempo_client.get_worklogs.side_effect = [foreign_page, foreign_page]

    with patch("budjira.cli.tempo._SCOPE_SCAN_LIMIT", 2000):
        result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "Scan stopped" in result.stdout
    assert mock_tempo_client.get_worklogs.call_count == 2


def test_tempo_worklogs_native_scan_limit_flagged(mock_connection):
    """Native path: a full 200-issue page is reported as possibly incomplete (#142 review r2)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.client.search_issues.return_value = [_jira_issue_stub(i, f"TEST-{i}") for i in range(200)]
            mock_jira.worklogs.list.return_value = []

            result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    assert "first 200 issues" in result.stdout


def test_tempo_update_worklog_success(mock_tempo_connection, mock_tempo_client):
    """Test successful worklog update with all fields."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock current worklog
    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=123),
        timeSpentSeconds=7200,  # 2h
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        description="Original comment",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    # Mock updated worklog
    updated_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=123),
        timeSpentSeconds=14400,  # 4h
        startDate=date(2025, 10, 28),
        startTime="14:00:00",
        description="Updated comment",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 10, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    mock_tempo_client.get_worklog.return_value = current_worklog
    mock_tempo_client.update_worklog.return_value = updated_worklog

    # Run command with --force to skip confirmation
    result = runner.invoke(
        app,
        [
            "tempo",
            "update-worklog",
            "642",
            "--time-spent",
            "4h",
            "--started",
            "2025-10-28 14:00",
            "--comment",
            "Updated comment",
            "--force",
        ],
    )

    assert result.exit_code == 0
    assert "Updated Tempo worklog 642" in result.stdout
    assert "TEST-123" in result.stdout
    assert "4.00h" in result.stdout
    assert "Updated comment" in result.stdout

    # Verify API calls
    mock_tempo_client.get_worklog.assert_called_once_with(642)
    mock_tempo_client.update_worklog.assert_called_once()


def test_tempo_update_worklog_partial(mock_tempo_connection, mock_tempo_client):
    """Test partial worklog update (only date)."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=123),
        timeSpentSeconds=7200,
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        description="Test work",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    updated_worklog = current_worklog.model_copy(update={"startDate": date(2025, 10, 28)})

    mock_tempo_client.get_worklog.return_value = current_worklog
    mock_tempo_client.update_worklog.return_value = updated_worklog

    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--started", "2025-10-28", "--force"])

    assert result.exit_code == 0
    assert "Updated Tempo worklog 642" in result.stdout
    mock_tempo_client.update_worklog.assert_called_once()


def test_tempo_update_worklog_with_confirmation(mock_tempo_connection, mock_tempo_client, monkeypatch):
    """Test worklog update with confirmation prompt."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=123),
        timeSpentSeconds=7200,
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        description="Test work",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    updated_worklog = current_worklog.model_copy(update={"timeSpentSeconds": 3600})

    mock_tempo_client.get_worklog.return_value = current_worklog
    mock_tempo_client.update_worklog.return_value = updated_worklog

    # Simulate user confirming
    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--time-spent", "1h"], input="y\n")

    assert result.exit_code == 0
    assert "Worklog Update Preview" in result.stdout
    assert "2.00h → 1.00h" in result.stdout  # Show change
    assert "Updated Tempo worklog 642" in result.stdout
    mock_tempo_client.update_worklog.assert_called_once()


def test_tempo_update_worklog_cancelled(mock_tempo_connection, mock_tempo_client):
    """Test worklog update cancelled by user."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=123),
        timeSpentSeconds=7200,
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    mock_tempo_client.get_worklog.return_value = current_worklog

    # User declines confirmation
    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--time-spent", "3h"], input="n\n")

    assert result.exit_code == 0
    assert "Update cancelled" in result.stdout
    mock_tempo_client.update_worklog.assert_not_called()


def test_tempo_update_worklog_no_fields(mock_tempo_connection):
    """Test worklog update with no fields specified."""
    result = runner.invoke(app, ["tempo", "update-worklog", "642"])

    assert result.exit_code == 1
    assert "No updates specified" in result.stdout


def test_tempo_update_worklog_not_found(mock_tempo_connection, mock_tempo_client):
    """Test worklog update with non-existent worklog ID."""
    from budjira.utils.errors import JiraAPIError

    mock_tempo_client.get_worklog.side_effect = JiraAPIError("Worklog 99999 not found")

    result = runner.invoke(app, ["tempo", "update-worklog", "99999", "--time-spent", "2h", "--force"])

    assert result.exit_code == 1
    assert "Worklog 99999 not found" in result.stdout


def test_tempo_update_worklog_native_fallback_when_tempo_disabled(mock_connection):
    """Test that update-worklog falls back to native Jira worklogs when Tempo is disabled (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.worklogs.get.return_value = {
                "id": "67890",
                "author": "Test User",
                "authorAccountId": "557058:abc123",
                "timeSpent": "2h",
                "timeSpentSeconds": 7200,
                "started": "2026-08-20T10:00:00.000+0000",
                "created": "2026-08-20T10:00:00.000+0000",
                "comment": "Old comment",
            }
            mock_jira.worklogs.update.return_value = {
                "id": "67890",
                "author": "Test User",
                "authorAccountId": "557058:abc123",
                "timeSpent": "3h",
                "timeSpentSeconds": 10800,
                "started": "2026-08-20T10:00:00.000+0000",
                "created": "2026-08-20T10:00:00.000+0000",
                "comment": "Old comment",
            }

            result = runner.invoke(
                app,
                ["tempo", "update-worklog", "67890", "--issue", "PROJ-123", "--time-spent", "3h", "--force"],
            )

    assert result.exit_code == 0
    assert "Updated worklog 67890 on PROJ-123 (native Jira)" in result.stdout
    mock_jira.worklogs.update.assert_called_once_with(
        "PROJ-123", "67890", time_spent_minutes=180, comment=None, started=None
    )


def test_tempo_update_worklog_native_requires_issue(mock_connection):
    """Test that native update-worklog without --issue fails with an actionable error (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        result = runner.invoke(app, ["tempo", "update-worklog", "67890", "--time-spent", "2h", "--force"])

    assert result.exit_code == 1
    assert "--issue is required" in result.stdout
    assert "worklog list" in result.stdout


def test_tempo_update_worklog_authentication_error(mock_tempo_connection, mock_tempo_client):
    """Test worklog update with authentication error."""
    from budjira.utils.errors import AuthenticationError

    mock_tempo_client.get_worklog.side_effect = AuthenticationError("Tempo authentication failed")

    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--time-spent", "2h", "--force"])

    assert result.exit_code == 1
    assert "Tempo authentication failed" in result.stdout


def test_tempo_update_worklog_null_issue_id_resolves_from_jira(
    mock_tempo_connection, mock_tempo_client, mock_jira_client
):
    """Test update-worklog resolves issue ID from Jira when Tempo returns None (#72)."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock current worklog with None issue.id but valid key
    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key="TEST-123", id=None),
        timeSpentSeconds=7200,
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        description="Test work",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    updated_worklog = current_worklog.model_copy(update={"timeSpentSeconds": 3600})

    mock_tempo_client.get_worklog.return_value = current_worklog
    mock_tempo_client.update_worklog.return_value = updated_worklog

    # Mock Jira API issue() call for ID resolution
    mock_issue = MagicMock()
    mock_issue.id = "12345"
    mock_issue.key = "TEST-123"
    mock_jira_client.from_connection.return_value.client.issue.return_value = mock_issue

    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--time-spent", "1h", "--force"])

    assert result.exit_code == 0
    assert "Updated Tempo worklog 642" in result.stdout

    # Verify update was called with the resolved issue_id
    mock_tempo_client.update_worklog.assert_called_once()
    call_kwargs = mock_tempo_client.update_worklog.call_args[1]
    assert call_kwargs["issue_id"] == 12345


def test_tempo_update_worklog_null_issue_id_and_no_key(mock_tempo_connection, mock_tempo_client):
    """Test update-worklog fails gracefully when both issue.id and issue.key are None (#72)."""
    from budjira.tempo.models import TempoAuthor, TempoIssue, TempoWorklog

    # Mock current worklog with None issue.id AND None issue.key
    current_worklog = TempoWorklog(
        self="https://api.tempo.io/worklogs/642",
        tempoWorklogId=642,
        issue=TempoIssue(self="https://api.tempo.io/issues/123", key=None, id=None),
        timeSpentSeconds=7200,
        startDate=date(2025, 11, 2),
        startTime="09:00:00",
        createdAt=datetime(2025, 11, 2, 9, 0),
        updatedAt=datetime(2025, 11, 2, 9, 0),
        author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
    )

    mock_tempo_client.get_worklog.return_value = current_worklog

    result = runner.invoke(app, ["tempo", "update-worklog", "642", "--time-spent", "1h", "--force"])

    assert result.exit_code == 1
    assert "no associated issue" in result.stdout

    # Verify update was NOT called
    mock_tempo_client.update_worklog.assert_not_called()


class TestWorkflowPolicyCheck:
    """Test workflow booking policy enforcement in tempo log (#70)."""

    def _make_mock_settings(self) -> MagicMock:
        """Create mock settings with a workflow profile."""
        from budjira.models.workflow import (
            OverbookingPolicy,
            ProjectMapping,
            ShadowTicketStrategy,
            WorkflowProfile,
            WorkflowProfileList,
        )

        profile = WorkflowProfile(
            name="test-workflow",
            planning_connection="planning-conn",
            booking_connection="booking-conn",
            project_mappings=[
                ProjectMapping(planning_project="PLAN", booking_project="BOOK"),
            ],
            shadow_strategy=ShadowTicketStrategy.SUMMARY_SEARCH,
            overbooking_policy=OverbookingPolicy.WARN,
        )
        mock_settings = MagicMock()
        mock_settings.workflows = WorkflowProfileList(profiles=[profile])
        return mock_settings

    def test_blocks_direct_booking_on_planning_connection(
        self, mock_tempo_connection, mock_tempo_client, mock_jira_client
    ):
        """Direct tempo log on planning connection should be blocked."""
        mock_settings = self._make_mock_settings()

        with (
            patch("budjira.cli.tempo.get_settings", return_value=mock_settings),
            patch("budjira.cli.tempo.get_active_connection") as mock_get_conn,
        ):
            mock_conn = MagicMock()
            mock_conn.name = "planning-conn"
            mock_get_conn.return_value = mock_conn

            result = runner.invoke(app, ["tempo", "log", "PLAN-123", "2h", "--connection", "planning-conn"])

            assert result.exit_code == 1
            assert "Direct booking is not allowed" in result.stdout
            assert "workflow book" in result.stdout
            assert "test-workflow" in result.stdout

    def test_allows_booking_on_non_planning_connection(
        self, mock_tempo_connection, mock_tempo_client, mock_jira_client
    ):
        """Tempo log on a non-planning connection should proceed normally."""
        mock_settings = self._make_mock_settings()
        mock_tempo_client.create_worklog.return_value = TempoWorklog(
            self="https://api.tempo.io/worklogs/1",
            tempoWorklogId=1,
            issue=TempoIssue(self="https://api.tempo.io/issues/123", key="OTHER-123"),
            timeSpentSeconds=7200,
            startDate=date(2025, 10, 25),
            createdAt=datetime(2025, 10, 25, 9, 0),
            updatedAt=datetime(2025, 10, 25, 9, 0),
            author=TempoAuthor(
                self="https://api.tempo.io/users/1",
                accountId="557058:abc",
                displayName="Test User",
            ),
        )

        with patch("budjira.cli.tempo.get_settings", return_value=mock_settings):
            result = runner.invoke(app, ["tempo", "log", "OTHER-123", "2h"])

            assert result.exit_code == 0

    def test_force_flag_bypasses_policy(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        """--force should bypass the workflow policy check."""
        mock_settings = self._make_mock_settings()
        mock_tempo_client.create_worklog.return_value = TempoWorklog(
            self="https://api.tempo.io/worklogs/1",
            tempoWorklogId=1,
            issue=TempoIssue(self="https://api.tempo.io/issues/123", key="PLAN-123"),
            timeSpentSeconds=7200,
            startDate=date(2025, 10, 25),
            createdAt=datetime(2025, 10, 25, 9, 0),
            updatedAt=datetime(2025, 10, 25, 9, 0),
            author=TempoAuthor(
                self="https://api.tempo.io/users/1",
                accountId="557058:abc",
                displayName="Test User",
            ),
        )

        with (
            patch("budjira.cli.tempo.get_settings", return_value=mock_settings),
            patch("budjira.cli.tempo.get_active_connection") as mock_get_conn,
        ):
            mock_conn = mock_tempo_connection
            mock_conn.name = "planning-conn"
            mock_get_conn.return_value = mock_conn

            result = runner.invoke(
                app,
                ["tempo", "log", "PLAN-123", "2h", "--connection", "planning-conn", "--force"],
            )

            assert result.exit_code == 0
            mock_tempo_client.create_worklog.assert_called_once()

    def test_no_profiles_allows_booking(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        """When no workflow profiles exist, booking should proceed normally."""
        from budjira.models.workflow import WorkflowProfileList

        mock_settings = MagicMock()
        mock_settings.workflows = WorkflowProfileList(profiles=[])
        mock_tempo_client.create_worklog.return_value = TempoWorklog(
            self="https://api.tempo.io/worklogs/1",
            tempoWorklogId=1,
            issue=TempoIssue(self="https://api.tempo.io/issues/123", key="PLAN-123"),
            timeSpentSeconds=7200,
            startDate=date(2025, 10, 25),
            createdAt=datetime(2025, 10, 25, 9, 0),
            updatedAt=datetime(2025, 10, 25, 9, 0),
            author=TempoAuthor(
                self="https://api.tempo.io/users/1",
                accountId="557058:abc",
                displayName="Test User",
            ),
        )

        with patch("budjira.cli.tempo.get_settings", return_value=mock_settings):
            result = runner.invoke(app, ["tempo", "log", "PLAN-123", "2h"])

            assert result.exit_code == 0


# --- Native Jira worklog fallback tests (#113) ---


def _native_worklog(
    worklog_id: str = "67890",
    author: str = "Test User",
    account_id: str = "557058:abc123",
    seconds: int = 7200,
    started: str = "2026-08-20T10:00:00.000+0000",
    comment: str | None = "Native work",
) -> dict[str, object]:
    """Create a native worklog dict as returned by WorklogService."""
    worklog = {
        "id": worklog_id,
        "author": author,
        "authorAccountId": account_id,
        "timeSpent": f"{seconds // 3600}h" if seconds >= 3600 else f"{seconds // 60}m",
        "timeSpentSeconds": seconds,
        "started": started,
        "created": started,
    }
    if comment:
        worklog["comment"] = comment
    return worklog


def test_tempo_worklogs_native_issue_scoped_filters_current_user(mock_connection):
    """Test native worklogs for an issue show only the current user's entries (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.worklogs.list.return_value = [
                _native_worklog("67890", "Test User", "557058:abc123", 7200, comment="Mine"),
                _native_worklog("67891", "Someone Else", "other-account", 3600, comment="Theirs"),
            ]

            result = runner.invoke(app, ["tempo", "worklogs", "PROJ-123"])

    assert result.exit_code == 0
    assert "Jira Worklogs — issue PROJ-123, mine (1 entries)" in result.stdout
    assert "Mine" in result.stdout
    assert "Theirs" not in result.stdout
    mock_jira.worklogs.list.assert_called_once_with("PROJ-123")


def test_tempo_worklogs_native_date_filter(mock_connection):
    """Test native worklogs honor --from/--to against the started date (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.worklogs.list.return_value = [
                _native_worklog("1", started="2026-08-05T10:00:00.000+0000", comment="Early August"),
                _native_worklog("2", started="2026-08-20T10:00:00.000+0000", comment="Mid August"),
            ]

            result = runner.invoke(app, ["tempo", "worklogs", "PROJ-123", "--from", "2026-08-10"])

    assert result.exit_code == 0
    assert "Mid August" in result.stdout
    assert "Early August" not in result.stdout


def test_tempo_worklogs_native_user_scoped_uses_jql(mock_connection):
    """Test native worklogs without issue key search via worklogAuthor JQL (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            issue_a = MagicMock()
            issue_a.key = "PROJ-1"
            issue_b = MagicMock()
            issue_b.key = "PROJ-2"
            mock_jira.client.search_issues.return_value = [issue_a, issue_b]
            mock_jira.worklogs.list.side_effect = lambda key: {
                "PROJ-1": [_native_worklog("1", started="2026-08-20T10:00:00.000+0000", comment="On P1")],
                "PROJ-2": [_native_worklog("2", started="2026-08-21T10:00:00.000+0000", comment="On P2")],
            }[key]

            result = runner.invoke(app, ["tempo", "worklogs", "--from", "2026-08-01", "--to", "2026-08-31"])

    assert result.exit_code == 0
    assert "On P1" in result.stdout
    assert "On P2" in result.stdout

    jql = mock_jira.client.search_issues.call_args[0][0]
    assert "worklogAuthor = currentUser()" in jql
    assert "worklogDate >= '2026-08-01'" in jql
    assert "worklogDate <= '2026-08-31'" in jql


def test_tempo_worklogs_native_user_scoped_defaults_to_current_month(mock_connection):
    """Test native user-scoped listing defaults the range to the current month (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.client.search_issues.return_value = []

            result = runner.invoke(app, ["tempo", "worklogs"])

    assert result.exit_code == 0
    expected_from = date.today().replace(day=1).isoformat()
    jql = mock_jira.client.search_issues.call_args[0][0]
    assert f"worklogDate >= '{expected_from}'" in jql
    assert "worklogDate <=" not in jql


def test_tempo_worklogs_native_json_with_epic(mock_connection):
    """Test native worklogs JSON output includes epic info unless --no-epic (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.worklogs.list.return_value = [_native_worklog()]
            mock_jira.get_issue_epic.return_value = ("EPIC-1", "Big Epic")

            result = runner.invoke(app, ["--format", "json", "tempo", "worklogs", "PROJ-123"])

    assert result.exit_code == 0
    assert '"issue_key": "PROJ-123"' in result.stdout
    assert '"epic_key": "EPIC-1"' in result.stdout
    assert '"author_account_id": "557058:abc123"' in result.stdout


def test_tempo_worklogs_native_json_no_epic(mock_connection):
    """Test native worklogs JSON output with --no-epic skips epic fetching (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.client.myself.return_value = {"accountId": "557058:abc123"}
            mock_jira.worklogs.list.return_value = [_native_worklog()]

            result = runner.invoke(app, ["--format", "json", "tempo", "worklogs", "PROJ-123", "--no-epic"])

    assert result.exit_code == 0
    assert "epic_key" not in result.stdout
    mock_jira.get_issue_epic.assert_not_called()


def test_tempo_delete_worklog_native_with_issue(mock_connection):
    """Test native delete-worklog deletes via the Jira worklog service (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value

            result = runner.invoke(app, ["tempo", "delete-worklog", "67890", "--issue", "PROJ-123", "--force"])

    assert result.exit_code == 0
    assert "Deleted worklog 67890 from PROJ-123 (native Jira)" in result.stdout
    mock_jira.worklogs.delete.assert_called_once_with("PROJ-123", "67890")


def test_tempo_delete_worklog_native_requires_issue(mock_connection):
    """Test native delete-worklog without --issue fails with an actionable error (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        result = runner.invoke(app, ["tempo", "delete-worklog", "67890", "--force"])

    assert result.exit_code == 1
    assert "--issue is required" in result.stdout
    assert "worklog list" in result.stdout


def test_tempo_delete_worklog_native_cancelled(mock_connection):
    """Test native delete-worklog honours a declined confirmation (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value

            result = runner.invoke(app, ["tempo", "delete-worklog", "67890", "--issue", "PROJ-123"], input="n\n")

    assert result.exit_code == 0
    assert "Deletion cancelled" in result.stdout
    mock_jira.worklogs.delete.assert_not_called()


def test_tempo_update_worklog_native_confirm_preview(mock_connection):
    """Test native update-worklog shows a preview and updates on confirmation (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.worklogs.get.return_value = {
                "id": "67890",
                "author": "Test User",
                "authorAccountId": "557058:abc123",
                "timeSpent": "2h",
                "timeSpentSeconds": 7200,
                "started": "2026-08-20T10:00:00.000+0000",
                "created": "2026-08-20T10:00:00.000+0000",
                "comment": "Old comment",
            }
            mock_jira.worklogs.update.return_value = {
                "id": "67890",
                "author": "Test User",
                "authorAccountId": "557058:abc123",
                "timeSpent": "3h",
                "timeSpentSeconds": 10800,
                "started": "2026-08-21T09:30:00.000+0000",
                "created": "2026-08-20T10:00:00.000+0000",
                "comment": "New comment",
            }

            result = runner.invoke(
                app,
                [
                    "tempo",
                    "update-worklog",
                    "67890",
                    "--issue",
                    "PROJ-123",
                    "--time-spent",
                    "3h",
                    "--started",
                    "2026-08-21 09:30",
                    "--comment",
                    "New comment",
                ],
                input="y\n",
            )

    assert result.exit_code == 0
    assert "Worklog Update Preview:" in result.stdout
    assert "2.00h" in result.stdout
    assert "3.00h" in result.stdout
    assert "Old comment" in result.stdout
    assert "New comment" in result.stdout
    mock_jira.worklogs.update.assert_called_once()


def test_tempo_update_worklog_native_cancelled(mock_connection):
    """Test native update-worklog honours a declined confirmation (#113)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.JiraClient") as mock_jira_class:
            mock_jira = mock_jira_class.from_connection.return_value
            mock_jira.worklogs.get.return_value = {
                "id": "67890",
                "author": "Test User",
                "authorAccountId": "557058:abc123",
                "timeSpent": "2h",
                "timeSpentSeconds": 7200,
                "started": "2026-08-20T10:00:00.000+0000",
                "created": "2026-08-20T10:00:00.000+0000",
            }

            result = runner.invoke(
                app,
                ["tempo", "update-worklog", "67890", "--issue", "PROJ-123", "--time-spent", "3h"],
                input="n\n",
            )

    assert result.exit_code == 0
    assert "Update cancelled" in result.stdout
    mock_jira.worklogs.update.assert_not_called()


class TestCollectiveBookingPolicy:
    """Direct tempo log against collective booking targets (#131)."""

    def _make_mock_settings(self) -> MagicMock:
        from budjira.models.workflow import (
            OverbookingPolicy,
            ProjectMapping,
            ShadowTicketStrategy,
            WorkflowProfile,
            WorkflowProfileList,
        )

        profile = WorkflowProfile(
            name="acme-shadow",
            planning_connection="planning-conn",
            booking_connection="booking-conn",
            project_mappings=[ProjectMapping(planning_project="PLAN", booking_project="BOOK")],
            shadow_strategy=ShadowTicketStrategy.COLLECTIVE,
            booking_targets={"dev": "BOOK-101", "ops": "BOOK-102"},
            mirror_target="dev",
            direct_booking_prefixes=["MEETING:", "KT:"],
            daily_cap="8h",
            weekdays_only=True,
            overbooking_policy=OverbookingPolicy.WARN,
        )
        mock_settings = MagicMock()
        mock_settings.workflows = WorkflowProfileList(profiles=[profile])
        return mock_settings

    def _created_worklog(self, key: str) -> TempoWorklog:
        return TempoWorklog(
            self="https://api.tempo.io/worklogs/1",
            tempoWorklogId=1,
            issue=TempoIssue(self="https://api.tempo.io/issues/1", key=key, id=12345),
            timeSpentSeconds=3600,
            startDate=date(2026, 9, 15),
            createdAt=datetime(2026, 9, 15, 9, 0),
            updatedAt=datetime(2026, 9, 15, 9, 0),
            author=TempoAuthor(self="https://api.tempo.io/users/1", accountId="557058:abc123"),
        )

    def _invoke(self, mock_tempo_connection, mock_tempo_client, args: list[str]):
        mock_tempo_connection.name = "booking-conn"
        mock_tempo_client.get_worklogs.return_value = []
        mock_tempo_client.create_worklog.return_value = self._created_worklog(args[0])
        with patch("budjira.cli.tempo.get_settings", return_value=self._make_mock_settings()):
            return runner.invoke(app, ["tempo", "log", *args, "--connection", "booking-conn"])

    def test_mirror_target_without_marker_refused(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(
            mock_tempo_connection,
            mock_tempo_client,
            ["BOOK-101", "1h", "--comment", "did stuff", "--started", "2026-09-15"],
        )
        assert result.exit_code == 1
        assert "MEETING:" in result.stdout
        assert "workflow book" in result.stdout
        mock_tempo_client.create_worklog.assert_not_called()

    def test_mirror_target_without_comment_refused(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(mock_tempo_connection, mock_tempo_client, ["BOOK-101", "1h", "--started", "2026-09-15"])
        assert result.exit_code == 1
        mock_tempo_client.create_worklog.assert_not_called()

    def test_mirror_target_with_planning_key_redirected(
        self, mock_tempo_connection, mock_tempo_client, mock_jira_client
    ):
        result = self._invoke(
            mock_tempo_connection,
            mock_tempo_client,
            ["BOOK-101", "1h", "--comment", "PLAN-123: did stuff", "--started", "2026-09-15"],
        )
        assert result.exit_code == 1
        assert "workflow book PLAN-123" in result.stdout
        mock_tempo_client.create_worklog.assert_not_called()

    def test_mirror_target_with_marker_allowed(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(
            mock_tempo_connection,
            mock_tempo_client,
            ["BOOK-101", "1h", "--comment", "MEETING: weekly sync", "--started", "2026-09-15"],
        )
        assert result.exit_code == 0, result.stdout
        mock_tempo_client.create_worklog.assert_called_once()

    def test_other_target_is_free_form(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(
            mock_tempo_connection,
            mock_tempo_client,
            ["BOOK-102", "1h", "--comment", "anything", "--started", "2026-09-15"],
        )
        assert result.exit_code == 0, result.stdout
        mock_tempo_client.create_worklog.assert_called_once()

    def test_weekend_refused_on_any_target(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(
            mock_tempo_connection,
            mock_tempo_client,
            ["BOOK-102", "1h", "--comment", "anything", "--started", "2026-09-12"],
        )
        assert result.exit_code == 1
        assert "Saturday" in result.stdout
        mock_tempo_client.create_worklog.assert_not_called()

    def test_daily_cap_refused_on_any_target(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        mock_tempo_connection.name = "booking-conn"
        existing = MagicMock()
        existing.issue.id = 12345  # the fixture resolves every key to id 12345
        existing.timeSpentSeconds = 7 * 3600 + 1800
        mock_tempo_client.get_worklogs.return_value = [existing]
        with patch("budjira.cli.tempo.get_settings", return_value=self._make_mock_settings()):
            result = runner.invoke(
                app,
                [
                    "tempo",
                    "log",
                    "BOOK-102",
                    "1h",
                    "--comment",
                    "x",
                    "--started",
                    "2026-09-15",
                    "--connection",
                    "booking-conn",
                ],
            )
        assert result.exit_code == 1
        assert "8h" in result.stdout
        mock_tempo_client.create_worklog.assert_not_called()

    def test_unrelated_issue_untouched(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(mock_tempo_connection, mock_tempo_client, ["BOOK-777", "1h", "--started", "2026-09-12"])
        assert result.exit_code == 0, result.stdout
        mock_tempo_client.get_worklogs.assert_not_called()

    def test_force_bypasses_policy_and_guards(self, mock_tempo_connection, mock_tempo_client, mock_jira_client):
        result = self._invoke(
            mock_tempo_connection, mock_tempo_client, ["BOOK-101", "1h", "--started", "2026-09-12", "--force"]
        )
        assert result.exit_code == 0, result.stdout
        mock_tempo_client.create_worklog.assert_called_once()


# --- Timesheet approval workflow (period locking, #137) ---


def _make_approval(status_key: str, actions: dict[str, str], required: int = 147200, spent: int = 80000):
    """Build a TempoTimesheetApproval for testing."""
    return TempoTimesheetApproval(
        status=TempoTimesheetApprovalStatus(key=status_key),
        requiredSeconds=required,
        timeSpentSeconds=spent,
        actions=actions,
    )


def test_timesheet_status_table(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test timesheet status shows period, state, hours and allowed actions."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 0
    assert "2026-08-01" in result.stdout
    assert "2026-08-31" in result.stdout
    assert "OPEN" in result.stdout
    assert "40.89h" in result.stdout  # 147200s required
    assert "22.22h" in result.stdout  # 80000s spent
    assert "submit" in result.stdout

    # Verify the accountId comes from the Jira myself() call and the month resolves fully
    mock_tempo_client.get_timesheet_approval.assert_called_once_with(
        "557058:abc123", date(2026, 8, 1), date(2026, 8, 31)
    )


def test_timesheet_status_leap_year_february(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test --period resolves February in a leap year to the 29th."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {})

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2024-02"])

    assert result.exit_code == 0
    mock_tempo_client.get_timesheet_approval.assert_called_once_with(
        "557058:abc123", date(2024, 2, 1), date(2024, 2, 29)
    )


def test_timesheet_status_from_to_range(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test timesheet status with an explicit --from/--to range."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("IN_REVIEW", {})

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--from", "2026-08-10", "--to", "2026-08-20"])

    assert result.exit_code == 0
    assert "IN_REVIEW" in result.stdout
    mock_tempo_client.get_timesheet_approval.assert_called_once_with(
        "557058:abc123", date(2026, 8, 10), date(2026, 8, 20)
    )


def test_timesheet_status_approved_shows_lock(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test an APPROVED timesheet visibly shows the period is locked."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("APPROVED", {"reopen": "https://x/reopen"})

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 0
    assert "APPROVED" in result.stdout
    assert "locked" in result.stdout


def test_timesheet_status_no_allowed_actions(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test status output when the caller has no allowed actions."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("IN_REVIEW", {})

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 0
    assert "(none)" in result.stdout


def test_timesheet_status_json(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test timesheet status with global --format json."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})

    result = runner.invoke(app, ["--format", "json", "tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 0
    output = json.loads(result.stdout)
    assert output["period"] == {"from": "2026-08-01", "to": "2026-08-31"}
    assert output["status"] == "OPEN"
    assert output["required_seconds"] == 147200
    assert output["required_hours"] == 40.89
    assert output["time_spent_seconds"] == 80000
    assert output["time_spent_hours"] == 22.22
    assert output["allowed_actions"] == ["submit"]


def test_timesheet_period_invalid_format(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test --period with a malformed value is rejected."""
    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-8"])

    assert result.exit_code == 1
    assert "YYYY-MM" in result.stdout
    mock_tempo_client.get_timesheet_approval.assert_not_called()


def test_timesheet_period_invalid_month(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test --period with month 13 is rejected."""
    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-13"])

    assert result.exit_code == 1
    assert "month" in result.stdout
    mock_tempo_client.get_timesheet_approval.assert_not_called()


def test_timesheet_period_combined_with_from(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test --period cannot be combined with --from/--to."""
    result = runner.invoke(
        app,
        ["tempo", "timesheet", "status", "--period", "2026-08", "--from", "2026-08-01", "--to", "2026-08-31"],
    )

    assert result.exit_code == 1
    assert "cannot be combined" in result.stdout
    mock_tempo_client.get_timesheet_approval.assert_not_called()


def test_timesheet_missing_period(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that a period argument is required."""
    result = runner.invoke(app, ["tempo", "timesheet", "status"])

    assert result.exit_code == 1
    assert "Specify a period" in result.stdout
    mock_tempo_client.get_timesheet_approval.assert_not_called()


def test_timesheet_from_without_to(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that --from without --to is rejected."""
    result = runner.invoke(app, ["tempo", "timesheet", "status", "--from", "2026-08-01"])

    assert result.exit_code == 1
    assert "Specify a period" in result.stdout


def test_timesheet_from_after_to(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that --from after --to is rejected."""
    result = runner.invoke(app, ["tempo", "timesheet", "status", "--from", "2026-08-31", "--to", "2026-08-01"])

    assert result.exit_code == 1
    assert "must not be after" in result.stdout


def test_timesheet_invalid_date(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test that a malformed --from date is rejected."""
    result = runner.invoke(app, ["tempo", "timesheet", "status", "--from", "2026-08-32", "--to", "2026-09-01"])

    assert result.exit_code == 1
    assert "Invalid date" in result.stdout


def test_timesheet_tempo_disabled(mock_connection, mock_jira_client):
    """Test timesheet commands error out on a planning-only connection (Tempo disabled)."""
    mock_connection.tempo_enabled = False

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Tempo is not enabled" in result.stdout


def test_timesheet_submit_success(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test submitting an OPEN timesheet prints the resulting state."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})
    mock_tempo_client.submit_timesheet.return_value = _make_approval("IN_REVIEW", {})

    result = runner.invoke(
        app, ["tempo", "timesheet", "submit", "--period", "2026-08", "--comment", "All bookings complete"]
    )

    assert result.exit_code == 0
    assert "Timesheet submitted" in result.stdout
    assert "IN_REVIEW" in result.stdout
    mock_tempo_client.submit_timesheet.assert_called_once_with(
        "557058:abc123", date(2026, 8, 1), date(2026, 8, 31), comment="All bookings complete"
    )


def test_timesheet_submit_refused_when_action_missing(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test submit refuses with an actionable message when not in the actions map."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("APPROVED", {"reopen": "https://x/reopen"})

    result = runner.invoke(app, ["tempo", "timesheet", "submit", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Cannot submit" in result.stdout
    assert "APPROVED" in result.stdout
    assert "reopen" in result.stdout
    mock_tempo_client.submit_timesheet.assert_not_called()


def test_timesheet_approve_success_locks_period(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test approving a submitted timesheet shows the resulting lock."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval(
        "IN_REVIEW", {"approve": "https://x/approve"}
    )
    mock_tempo_client.approve_timesheet.return_value = _make_approval("APPROVED", {"reopen": "https://x/reopen"})

    result = runner.invoke(app, ["tempo", "timesheet", "approve", "--period", "2026-08", "--comment", "Reviewed"])

    assert result.exit_code == 0
    assert "Timesheet approved" in result.stdout
    assert "APPROVED" in result.stdout
    assert "locked" in result.stdout
    mock_tempo_client.approve_timesheet.assert_called_once_with(
        "557058:abc123", date(2026, 8, 1), date(2026, 8, 31), comment="Reviewed"
    )


def test_timesheet_approve_refused_without_approver_role(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test approve refuses with the approver-role hint when the action is missing."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})

    result = runner.invoke(app, ["tempo", "timesheet", "approve", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Cannot approve" in result.stdout
    assert "approver role" in result.stdout
    mock_tempo_client.approve_timesheet.assert_not_called()


def test_timesheet_approve_json(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test approve with --format json outputs the resulting state."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval(
        "IN_REVIEW", {"approve": "https://x/approve"}
    )
    mock_tempo_client.approve_timesheet.return_value = _make_approval("APPROVED", {})

    result = runner.invoke(app, ["--format", "json", "tempo", "timesheet", "approve", "--period", "2026-08"])

    assert result.exit_code == 0
    output = json.loads(result.stdout)
    assert output["action"] == "approve"
    assert output["status"] == "APPROVED"
    assert output["allowed_actions"] == []


def test_timesheet_reopen_success(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test reopening an APPROVED timesheet removes the lock."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("APPROVED", {"reopen": "https://x/reopen"})
    mock_tempo_client.reopen_timesheet.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})

    result = runner.invoke(app, ["tempo", "timesheet", "reopen", "--period", "2026-08"])

    assert result.exit_code == 0
    assert "Timesheet reopened" in result.stdout
    assert "OPEN" in result.stdout
    mock_tempo_client.reopen_timesheet.assert_called_once_with(
        "557058:abc123", date(2026, 8, 1), date(2026, 8, 31), comment=None
    )


def test_timesheet_reopen_refused_when_open(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test reopen refuses on an OPEN timesheet (nothing to reopen)."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})

    result = runner.invoke(app, ["tempo", "timesheet", "reopen", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Cannot reopen" in result.stdout
    mock_tempo_client.reopen_timesheet.assert_not_called()


def test_timesheet_no_token(mock_connection):
    """Test timesheet commands error out when the Tempo token is missing."""
    mock_connection.tempo_enabled = True

    with patch("budjira.cli.tempo.get_active_connection", return_value=mock_connection):
        with patch("budjira.cli.tempo.resolve_tempo_token", return_value=None):
            result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Tempo token not found" in result.stdout


def test_timesheet_status_api_error(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test a Tempo API error surfaces as an actionable error message."""
    from budjira.utils.errors import JiraAPIError

    mock_tempo_client.get_timesheet_approval.side_effect = JiraAPIError("Tempo API error: User not found")

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Tempo API error: User not found" in result.stdout


def test_timesheet_status_unexpected_error(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test an unexpected error points at --debug instead of a traceback."""
    mock_tempo_client.get_timesheet_approval.side_effect = RuntimeError("boom")

    result = runner.invoke(app, ["tempo", "timesheet", "status", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Unexpected error" in result.stdout
    assert "--debug" in result.stdout


def test_timesheet_submit_api_error_on_write(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test an API error during the submit write surfaces cleanly."""
    from budjira.utils.errors import JiraAPIError

    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("OPEN", {"submit": "https://x/submit"})
    mock_tempo_client.submit_timesheet.side_effect = JiraAPIError("Tempo API error: period closed")

    result = runner.invoke(app, ["tempo", "timesheet", "submit", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Tempo API error: period closed" in result.stdout


def test_timesheet_reopen_unexpected_error(mock_tempo_connection, mock_tempo_client, mock_jira_client):
    """Test an unexpected error on reopen exits with the generic message."""
    mock_tempo_client.get_timesheet_approval.return_value = _make_approval("APPROVED", {"reopen": "https://x/reopen"})
    mock_tempo_client.reopen_timesheet.side_effect = RuntimeError("boom")

    result = runner.invoke(app, ["tempo", "timesheet", "reopen", "--period", "2026-08"])

    assert result.exit_code == 1
    assert "Unexpected error" in result.stdout
