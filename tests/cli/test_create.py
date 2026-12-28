# mypy: disable-error-code="arg-type,call-arg"
"""Tests for create command."""

from unittest.mock import MagicMock, Mock, patch

import pytest
from budjira.cli.create import app
from budjira.models.connection import Connection
from budjira.models.custom_field import CustomFieldConfig, CustomFieldType
from budjira.models.issue import Issue
from budjira.utils.errors import JiraAPIError, PermissionError
from typer.testing import CliRunner

runner = CliRunner()


@pytest.fixture
def mock_connection() -> Connection:
    """Create mock connection."""
    return Connection(
        name="test-connection",
        url="https://test.atlassian.net",
        email="test@example.com",
        project_key="TEST",
    )


@pytest.fixture
def mock_created_issue() -> Issue:
    """Create mock created issue."""
    return Issue(
        key="TEST-456",
        summary="New test issue",
        description="Test description",
        issue_type="Bug",
        status="To Do",
        priority="High",
        assignee="John Doe",
        labels=["bug", "urgent"],
        project_key="TEST",
    )


class TestCreateCommand:
    """Test create command."""

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_non_interactive_minimal(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with minimal fields in non-interactive mode."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(
            app,
            ["New bug", "--type", "Bug", "--no-interactive"],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        assert "TEST-456" in result.stdout
        mock_client.create_issue.assert_called_once_with(
            project_key="TEST",
            summary="New bug",
            issue_type="Bug",
            description=None,
            priority=None,
            priority_id=None,
            assignee=None,
            labels=[],
            description_dialect="markdown",
            components=None,
        )

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_non_interactive_full(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with all fields in non-interactive mode."""
        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--description",
                "Detailed description",
                "--priority",
                "High",
                "--assignee",
                "jdoe",
                "--label",
                "bug",
                "--label",
                "urgent",
                "--no-interactive",
                "--skip-dor",
            ],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        assert "TEST-456" in result.stdout
        mock_client.create_issue.assert_called_once_with(
            project_key="TEST",
            summary="New bug",
            issue_type="Bug",
            description="Detailed description",
            priority="High",
            priority_id=None,
            assignee="jdoe",
            labels=["bug", "urgent"],
            description_dialect="markdown",
            components=None,
        )

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_uses_connection_description_dialect(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_created_issue: Issue,
    ) -> None:
        """A wiki connection makes create send its description verbatim."""
        mock_get_active_connection.return_value = Connection(
            name="wiki-connection",
            url="https://test.atlassian.net",
            email="test@example.com",
            project_key="TEST",
            description_dialect="wiki",
        )

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["New bug", "--type", "Bug", "--description", "# first", "--no-interactive", "--skip-dor"],
        )

        assert result.exit_code == 0
        assert mock_client.create_issue.call_args.kwargs["description_dialect"] == "wiki"

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_description_dialect_option_overrides_connection(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_created_issue: Issue,
    ) -> None:
        """A single call can deviate from the connection setting."""
        mock_get_active_connection.return_value = Connection(
            name="wiki-connection",
            url="https://test.atlassian.net",
            email="test@example.com",
            project_key="TEST",
            description_dialect="wiki",
        )

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--description",
                "## Title",
                "--description-dialect",
                "markdown",
                "--no-interactive",
                "--skip-dor",
            ],
        )

        assert result.exit_code == 0
        assert mock_client.create_issue.call_args.kwargs["description_dialect"] == "markdown"

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_rejects_unknown_description_dialect(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """An unsupported dialect fails before anything is sent to Jira."""
        mock_get_active_connection.return_value = mock_connection
        mock_client = MagicMock()
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["New bug", "--type", "Bug", "--description-dialect", "adf", "--no-interactive"],
        )

        assert result.exit_code != 0
        mock_client.create_issue.assert_not_called()

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_project_override(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with project override."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--project",
                "OTHER",
                "--no-interactive",
            ],
        )

        # Verify
        assert result.exit_code == 0
        call_args = mock_client.create_issue.call_args[1]
        assert call_args["project_key"] == "OTHER"

    @patch("budjira.cli.create.Prompt")
    @patch("budjira.cli.create.Confirm")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_interactive_minimal(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_confirm: Mock,
        mock_prompt: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create in interactive mode with minimal input."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Mock prompts
        mock_prompt.ask.side_effect = ["New bug", "Task"]
        mock_confirm.ask.return_value = False  # No to all optional fields

        # Run command with --interactive (default)
        result = runner.invoke(app, [])

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()
        call_args = mock_client.create_issue.call_args[1]
        assert call_args["summary"] == "New bug"
        assert call_args["issue_type"] == "Task"

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.Prompt")
    @patch("budjira.cli.create.Confirm")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_interactive_full(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_confirm: Mock,
        mock_prompt: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create in interactive mode with all optional fields."""
        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Mock prompts
        mock_prompt.ask.side_effect = [
            "New bug",  # summary
            "Bug",  # issue_type
            "Detailed description",  # description
            "High",  # priority
            "jdoe",  # assignee
            "bug, urgent",  # labels
            "TEST-100",  # epic
        ]
        mock_confirm.ask.return_value = True  # Yes to all optional fields (including epic)

        # Run command
        result = runner.invoke(app, [])

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()
        call_args = mock_client.create_issue.call_args[1]
        assert call_args["description"] == "Detailed description"
        assert call_args["priority"] == "High"
        assert call_args["assignee"] == "jdoe"
        assert call_args["labels"] == ["bug", "urgent"]

    @patch("budjira.cli.create.get_active_connection")
    def test_create_no_connection(
        self,
        mock_get_active_connection: Mock,
    ) -> None:
        """Test create without connection configured."""
        # Setup mocks
        from budjira.utils.errors import BudjiraError

        mock_get_active_connection.side_effect = BudjiraError("No active connection configured")

        # Run command
        result = runner.invoke(app, ["Test", "--type", "Bug", "--no-interactive"])

        # Verify
        assert result.exit_code == 1
        assert "No active connection" in result.stdout

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_missing_summary(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Test create without summary in non-interactive mode."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        # Run command without summary
        result = runner.invoke(app, ["--type", "Bug", "--no-interactive"])

        # Verify
        assert result.exit_code == 1
        assert "Summary is required" in result.stdout

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_missing_type(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Test create without issue type in non-interactive mode."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        # Run command without type
        result = runner.invoke(app, ["Test summary", "--no-interactive"])

        # Verify
        assert result.exit_code == 1
        assert "Issue type is required" in result.stdout

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_api_error(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Test create with API error."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.side_effect = JiraAPIError("Invalid issue data")
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(app, ["Test", "--type", "Bug", "--no-interactive"])

        # Verify
        assert result.exit_code == 1
        assert "Invalid issue data" in result.stdout

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_permission_error(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Test create with permission error."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.side_effect = PermissionError("Access denied")
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(app, ["Test", "--type", "Bug", "--no-interactive"])

        # Verify
        assert result.exit_code == 1
        assert "Access denied" in result.stdout

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_displays_issue_url(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test that created issue URL is displayed."""
        # Setup mocks
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(app, ["Test", "--type", "Bug", "--no-interactive"])

        # Verify
        assert result.exit_code == 0
        # URL should not have double slashes
        assert "https://test.atlassian.net/browse/TEST-456" in result.stdout


class TestCreateWithDoR:
    """Test create command with DoR integration."""

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_dor_description(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with DoR-formatted description."""
        from budjira.models.dor import DEFAULT_STORY_TEMPLATE, DorTemplateConfig

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        mock_settings.global_config.dor_validation_level = "off"
        mock_settings.dor_templates = DorTemplateConfig(templates={"Story": DEFAULT_STORY_TEMPLATE})
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # DoR-formatted description
        dor_description = """## Context

User needs authentication

## User Story
As a user
I want to log in
So that I can access my account

## Acceptance Criteria
- [ ] Login form exists
- [ ] Password is hashed
"""

        # Run command with DoR description
        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--description",
                dor_description,
                "--no-interactive",
            ],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()
        call_args = mock_client.create_issue.call_args[1]
        assert call_args["description"] == dor_description

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_skip_dor_flag(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with --skip-dor flag."""
        from budjira.models.dor import DEFAULT_STORY_TEMPLATE, DorTemplateConfig

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        mock_settings.dor_templates = DorTemplateConfig(templates={"Story": DEFAULT_STORY_TEMPLATE})
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command with --skip-dor
        result = runner.invoke(
            app,
            ["New story", "--type", "Story", "--skip-dor", "--no-interactive"],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        # DoR template should not be used
        mock_client.create_issue.assert_called_once()

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_dor_disabled(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create when DoR is disabled in config."""
        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command
        result = runner.invoke(
            app,
            ["New story", "--type", "Story", "--no-interactive"],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_issue_type_without_dor_template(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with issue type that has no DoR template."""
        from budjira.models.dor import DEFAULT_STORY_TEMPLATE, DorTemplateConfig

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        # Only Story template exists
        mock_settings.dor_templates = DorTemplateConfig(templates={"Story": DEFAULT_STORY_TEMPLATE})
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Run command with Task (no DoR template for Task)
        result = runner.invoke(
            app,
            ["New task", "--type", "Task", "--no-interactive"],
        )

        # Verify
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        # DoR template should not be used for Task
        mock_client.create_issue.assert_called_once()

    @patch("budjira.cli.create.validate_description")
    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_dor_validation_strict_mode(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_validate: Mock,
        mock_connection: Connection,
    ) -> None:
        """Test create with DoR validation in strict mode."""
        from budjira.models.dor import (
            DEFAULT_STORY_TEMPLATE,
            DorTemplateConfig,
            ValidationLevel,
            ValidationResult,
        )

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        mock_settings.dor_templates = DorTemplateConfig(
            templates={"Story": DEFAULT_STORY_TEMPLATE},
            default_validation_level=ValidationLevel.STRICT,
        )
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        # Mock validation failure
        validation_result = ValidationResult(
            valid=False,
            errors=["Missing required section 'Context'"],
            warnings=[],
            missing_sections=["Context"],
            empty_sections=[],
        )
        mock_validate.return_value = validation_result

        # Run command with invalid description
        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--description",
                "Invalid description without DoR sections",
                "--no-interactive",
            ],
        )

        # Verify - should fail in strict mode
        assert result.exit_code == 1
        assert "DoR validation failed" in result.stdout or "Missing required section" in result.stdout

    @patch("budjira.cli.create.validate_description")
    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_dor_validation_warn_mode(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_validate: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with DoR validation in warn mode."""
        from budjira.models.dor import (
            DEFAULT_STORY_TEMPLATE,
            DorTemplateConfig,
            ValidationLevel,
            ValidationResult,
        )

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        mock_settings.global_config.dor_validation_level = "warn"
        mock_settings.dor_templates = DorTemplateConfig(
            templates={"Story": DEFAULT_STORY_TEMPLATE},
            default_validation_level=ValidationLevel.WARN,
        )
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Mock validation failure
        validation_result = ValidationResult(
            valid=False,
            errors=[],
            warnings=["Missing required section 'Context'"],
            missing_sections=["Context"],
            empty_sections=[],
        )
        mock_validate.return_value = validation_result

        # Run command with invalid description
        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--description",
                "Invalid description without DoR sections",
                "--no-interactive",
            ],
        )

        # Verify - should succeed in warn mode
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()

    @patch("budjira.cli.create.Confirm")
    @patch("budjira.cli.create.validate_description")
    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_warn_mode_non_interactive_never_prompts(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_get_settings: Mock,
        mock_validate: Mock,
        mock_confirm: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test that warn mode under --no-interactive continues without prompting (#130)."""
        from budjira.models.dor import (
            DEFAULT_STORY_TEMPLATE,
            DorTemplateConfig,
            ValidationResult,
        )

        # Setup mocks
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = True
        mock_settings.global_config.dor_validation_level = "warn"
        mock_settings.dor_templates = DorTemplateConfig(templates={"Story": DEFAULT_STORY_TEMPLATE})
        mock_get_settings.return_value = mock_settings

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        mock_validate.return_value = ValidationResult(
            valid=True,
            warnings=["Section 'Context' appears to be empty or contains only placeholder text"],
        )

        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--description",
                "Some description",
                "--no-interactive",
            ],
        )

        # Warnings must not block or prompt: the issue is created
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        mock_client.create_issue.assert_called_once()
        mock_confirm.ask.assert_not_called()

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_issue_with_original_estimate(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with original estimate."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.dor_validation_level = "off"
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "Fix bug",
                "--type",
                "Bug",
                "--original-estimate",
                "2h",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        # Verify timetracking field was passed
        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "timetracking" in call_kwargs
        assert call_kwargs["timetracking"]["originalEstimate"] == "2h"

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_issue_with_remaining_estimate(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with remaining estimate."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.dor_validation_level = "off"
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New feature",
                "--type",
                "Story",
                "--remaining-estimate",
                "3h30m",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0

        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "timetracking" in call_kwargs
        assert call_kwargs["timetracking"]["remainingEstimate"] == "3h30m"

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_issue_with_both_estimates(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with both original and remaining estimate."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.dor_validation_level = "off"
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "Task with estimates",
                "--type",
                "Task",
                "--original-estimate",
                "8h",
                "--remaining-estimate",
                "5h",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0

        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "timetracking" in call_kwargs
        assert call_kwargs["timetracking"]["originalEstimate"] == "8h"
        assert call_kwargs["timetracking"]["remainingEstimate"] == "5h"

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_issue_without_estimates(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue without time estimates."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.dor_validation_level = "off"
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["Task without estimates", "--type", "Task", "--no-interactive"],
        )

        assert result.exit_code == 0

        # Verify timetracking field was NOT passed
        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "timetracking" not in call_kwargs


class TestValidateDorPrompt:
    """Unit tests for _validate_dor prompt behavior (#130)."""

    def _warn_settings(self) -> MagicMock:
        """Settings with DoR enforcement at warn level."""
        from budjira.models.dor import DEFAULT_STORY_TEMPLATE, DorTemplateConfig

        settings = MagicMock()
        settings.global_config.enforce_dor = True
        settings.global_config.dor_validation_level = "warn"
        settings.dor_templates = DorTemplateConfig(templates={"Story": DEFAULT_STORY_TEMPLATE})
        return settings

    @patch("budjira.cli.create.Confirm")
    def test_non_interactive_continues_without_prompt(self, mock_confirm: Mock) -> None:
        """Non-interactive mode applies the prompt default instead of reading stdin."""
        from budjira.cli.create import _validate_dor

        _validate_dor("No DoR sections here", "Story", False, self._warn_settings(), interactive=False)

        mock_confirm.ask.assert_not_called()

    @patch("budjira.cli.create.Confirm")
    def test_interactive_still_prompts_and_aborts_on_no(self, mock_confirm: Mock) -> None:
        """Interactive warn mode keeps asking and aborts when the user declines."""
        import typer
        from budjira.cli.create import _validate_dor

        mock_confirm.ask.return_value = False

        with pytest.raises(typer.Exit):
            _validate_dor("No DoR sections here", "Story", False, self._warn_settings(), interactive=True)

    @patch("budjira.cli.create.Confirm")
    def test_interactive_continues_on_yes(self, mock_confirm: Mock) -> None:
        """Interactive warn mode continues when the user accepts."""
        from budjira.cli.create import _validate_dor

        mock_confirm.ask.return_value = True

        _validate_dor("No DoR sections here", "Story", False, self._warn_settings(), interactive=True)

        mock_confirm.ask.assert_called_once()


class TestCreateWithEpic:
    """Test create command with epic linking."""

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_epic_flag_success(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with --epic flag successfully links to epic."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        # Mock epic issue
        epic_issue = Issue(
            key="TEST-100",
            summary="Epic Title",
            issue_type="Epic",
            status="In Progress",
            project_key="TEST",
        )

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_client.get_issue.return_value = epic_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--epic",
                "TEST-100",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        assert "Linked to epic: TEST-100 (Epic Title)" in result.stdout
        assert "Epic" in result.stdout
        assert "TEST-100" in result.stdout

        # Verify link_to_epic was called
        mock_client.link_to_epic.assert_called_once_with("TEST-456", "TEST-100")
        mock_client.get_issue.assert_called_once_with("TEST-100")

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_epic_flag_link_fails(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue when epic link fails but issue creation succeeds."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_client.link_to_epic.side_effect = JiraAPIError("Epic not found")
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--epic",
                "TEST-999",
                "--no-interactive",
            ],
        )

        # Should succeed with warning
        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        assert "Warning: Failed to link to epic TEST-999" in result.stdout
        assert "Issue was created successfully but epic link failed" in result.stdout

        # Verify issue was created
        mock_client.create_issue.assert_called_once()
        # Verify link attempt was made
        mock_client.link_to_epic.assert_called_once_with("TEST-456", "TEST-999")

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_without_epic_flag(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue without --epic flag does not attempt linking."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["New story", "--type", "Story", "--no-interactive"],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        # Verify link_to_epic was NOT called
        mock_client.link_to_epic.assert_not_called()
        mock_client.get_issue.assert_not_called()

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_epic_and_other_fields(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with --epic and other fields."""
        mock_get_conn.return_value = mock_connection
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        epic_issue = Issue(
            key="TEST-100",
            summary="Epic Title",
            issue_type="Epic",
            status="In Progress",
            project_key="TEST",
        )

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_client.get_issue.return_value = epic_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New story",
                "--type",
                "Story",
                "--epic",
                "TEST-100",
                "--priority",
                "High",
                "--label",
                "feature",
                "--original-estimate",
                "2h",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout
        assert "Linked to epic: TEST-100" in result.stdout

        # Verify both create_issue and link_to_epic were called
        mock_client.create_issue.assert_called_once()
        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert call_kwargs["priority"] == "High"
        assert call_kwargs["labels"] == ["feature"]
        assert "timetracking" in call_kwargs

        mock_client.link_to_epic.assert_called_once_with("TEST-456", "TEST-100")


class TestCreateWithCustomFields:
    """Test create command with custom fields."""

    @pytest.fixture
    def mock_connection_with_custom_fields(self) -> Connection:
        """Create mock connection with custom fields configured."""
        custom_fields = {
            "affected_system": CustomFieldConfig(
                field_id="customfield_10001",
                type=CustomFieldType.SELECT,
                required=True,
                options=["Infrastructure", "Application", "Database"],
                label="Affected System",
            ),
            "environment": CustomFieldConfig(
                field_id="customfield_10002",
                type=CustomFieldType.TEXT,
                required=False,
                default="Production",
            ),
            "severity": CustomFieldConfig(
                field_id="customfield_10003",
                type=CustomFieldType.NUMBER,
                required=False,
            ),
        }
        return Connection(
            name="test-connection",
            url="https://test.atlassian.net",
            email="test@example.com",
            project_key="TEST",
            custom_fields=custom_fields,
        )

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_custom_field_flag(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with --custom flag."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "affected_system=Infrastructure",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        # Verify custom field was passed with correct Jira field ID
        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "customfield_10001" in call_kwargs
        assert call_kwargs["customfield_10001"] == {"value": "Infrastructure"}

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_multiple_custom_fields(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with multiple --custom flags."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "affected_system=Database",
                "--custom",
                "environment=Staging",
                "--custom",
                "severity=5",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert call_kwargs["customfield_10001"] == {"value": "Database"}
        assert call_kwargs["customfield_10002"] == "Staging"
        assert call_kwargs["customfield_10003"] == 5

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_custom_field_invalid_name(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
    ) -> None:
        """Test create with unknown custom field name."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "unknown_field=value",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 1
        assert "Unknown custom field" in result.stdout
        assert "unknown_field" in result.stdout

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_custom_field_invalid_format(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
    ) -> None:
        """Test create with invalid custom field format (no equals sign)."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "invalid-format",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 1
        assert "Invalid custom field format" in result.stdout
        assert "name=value" in result.stdout

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_custom_field_invalid_select_option(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
    ) -> None:
        """Test create with invalid option for select field."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "affected_system=InvalidOption",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 1
        assert "Invalid" in result.stdout
        assert "InvalidOption" in result.stdout

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_missing_required_custom_field(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
    ) -> None:
        """Test create without required custom field in non-interactive mode."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 1
        assert "Missing required custom field" in result.stdout
        assert "Affected System" in result.stdout

    @patch("budjira.cli.create.Prompt")
    @patch("budjira.cli.create.Confirm")
    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_custom_field_interactive_prompt(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_confirm: MagicMock,
        mock_prompt: MagicMock,
        mock_connection_with_custom_fields: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test that required custom fields are prompted in interactive mode."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Mock prompts
        mock_prompt.ask.side_effect = [
            "New bug",  # summary
            "Bug",  # issue_type
            "Infrastructure",  # affected_system (required custom field)
        ]
        mock_confirm.ask.return_value = False  # No to all optional prompts

        result = runner.invoke(app, [])

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        # Verify custom field was passed
        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert "customfield_10001" in call_kwargs
        assert call_kwargs["customfield_10001"] == {"value": "Infrastructure"}

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_no_custom_fields_configured(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test create with --custom flag but no custom fields configured."""
        mock_get_conn.return_value = mock_connection  # Has no custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--custom",
                "some_field=value",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 1
        assert "Unknown custom field" in result.stdout

    @patch("budjira.cli.create.get_settings")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_custom_field_and_other_options(
        self,
        mock_get_conn: MagicMock,
        mock_jira_client_class: MagicMock,
        mock_get_settings: MagicMock,
        mock_connection_with_custom_fields: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test creating issue with custom fields combined with other options."""
        mock_get_conn.return_value = mock_connection_with_custom_fields
        mock_settings = MagicMock()
        mock_settings.global_config.enforce_dor = False
        mock_get_settings.return_value = mock_settings

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--priority",
                "High",
                "--label",
                "urgent",
                "--custom",
                "affected_system=Infrastructure",
                "--original-estimate",
                "2h",
                "--no-interactive",
            ],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout

        call_kwargs = mock_client.create_issue.call_args.kwargs
        assert call_kwargs["priority"] == "High"
        assert call_kwargs["labels"] == ["urgent"]
        assert call_kwargs["customfield_10001"] == {"value": "Infrastructure"}
        assert "timetracking" in call_kwargs


class TestCreateWithProjectMetadata:
    """Test create command with project metadata integration."""

    @patch("budjira.cli.create._load_project_metadata")
    @patch("budjira.cli.create.Prompt")
    @patch("budjira.cli.create.Confirm")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_interactive_shows_discovered_issue_types(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_confirm: Mock,
        mock_prompt: Mock,
        mock_load_metadata: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test that interactive mode shows discovered issue types from metadata."""
        from datetime import datetime, timezone

        from budjira.models.project_metadata import IssueTypeMetadata, ProjectMetadata

        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        # Provide project metadata with custom types
        mock_load_metadata.return_value = ProjectMetadata(
            project_key="TEST",
            project_name="Test",
            issue_types=[
                IssueTypeMetadata(id="1", name="Change Request"),
                IssueTypeMetadata(id="2", name="Service Request"),
            ],
            priorities=["FK1", "FK2", "FK3"],
            fetched_at=datetime.now(tz=timezone.utc),
        )

        # Mock prompts
        mock_prompt.ask.side_effect = ["New issue", "Change Request"]
        mock_confirm.ask.return_value = False

        result = runner.invoke(app, [])

        assert result.exit_code == 0
        # Verify Prompt.ask was called with discovered types
        type_prompt_call = mock_prompt.ask.call_args_list[1]
        assert "Change Request" in type_prompt_call[0][0]
        assert "Service Request" in type_prompt_call[0][0]

    @patch("budjira.cli.create._load_project_metadata")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_non_interactive_works_without_metadata(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_load_metadata: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        """Test that non-interactive mode works when no metadata is cached."""
        mock_get_active_connection.return_value = mock_connection

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        mock_load_metadata.return_value = None

        result = runner.invoke(
            app,
            ["New bug", "--type", "Bug", "--no-interactive"],
        )

        assert result.exit_code == 0
        assert "Issue created successfully" in result.stdout


class TestIsSubtaskType:
    """Unit tests for _is_subtask_type helper."""

    def test_metadata_flag_wins(self) -> None:
        from datetime import datetime, timezone

        from budjira.cli.create import _is_subtask_type
        from budjira.models.project_metadata import IssueTypeMetadata, ProjectMetadata

        metadata = ProjectMetadata(
            project_key="TEST",
            project_name="Test",
            issue_types=[
                IssueTypeMetadata(id="1", name="Story", subtask=False),
                # Instance uses a non-standard label but marks it as a subtask
                IssueTypeMetadata(id="2", name="Work Item", subtask=True),
            ],
            priorities=[],
            fetched_at=datetime.now(tz=timezone.utc),
        )
        assert _is_subtask_type("Work Item", metadata) is True
        assert _is_subtask_type("Story", metadata) is False

    def test_heuristic_fallback_without_metadata(self) -> None:
        from budjira.cli.create import _is_subtask_type

        # Both common spellings normalize to "subtask"
        assert _is_subtask_type("Subtask", None) is True
        assert _is_subtask_type("Sub-task", None) is True
        assert _is_subtask_type("sub task", None) is True
        assert _is_subtask_type("Story", None) is False


class TestCreateSubtask:
    """Test sub-task creation via --parent (#85)."""

    @patch("budjira.cli.create._load_project_metadata")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_subtask_with_parent_passes_parent_field(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_load_metadata: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        mock_get_active_connection.return_value = mock_connection
        mock_load_metadata.return_value = None

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["Work block", "--type", "Subtask", "--parent", "TEST-123", "--no-interactive"],
        )

        assert result.exit_code == 0
        kwargs = mock_client.create_issue.call_args.kwargs
        assert kwargs["parent"] == {"key": "TEST-123"}

    @patch("budjira.cli.create._load_project_metadata")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_subtask_without_parent_fails_fast(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_load_metadata: Mock,
        mock_connection: Connection,
    ) -> None:
        mock_get_active_connection.return_value = mock_connection
        mock_load_metadata.return_value = None

        mock_client = MagicMock()
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(
            app,
            ["Work block", "--type", "Subtask", "--no-interactive"],
        )

        assert result.exit_code == 1
        assert "requires a parent" in result.stdout
        # Must fail before hitting the API
        mock_client.create_issue.assert_not_called()

    @patch("budjira.cli.create._load_project_metadata")
    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_non_subtask_does_not_require_parent(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_load_metadata: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        mock_get_active_connection.return_value = mock_connection
        mock_load_metadata.return_value = None

        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(app, ["A story", "--type", "Story", "--no-interactive"])

        assert result.exit_code == 0
        # No parent field should be passed for a regular type
        assert "parent" not in mock_client.create_issue.call_args.kwargs

    @patch("budjira.cli.create.Prompt")
    def test_interactive_prompts_for_parent_on_subtask(self, mock_prompt: Mock) -> None:
        from budjira.cli.create import _get_parent_input

        mock_prompt.ask.return_value = "TEST-999"
        result = _get_parent_input(interactive=True, parent=None, issue_type="Subtask", metadata=None)
        assert result == "TEST-999"
        mock_prompt.ask.assert_called_once()

    @patch("budjira.cli.create.Prompt")
    def test_interactive_does_not_prompt_for_non_subtask(self, mock_prompt: Mock) -> None:
        from budjira.cli.create import _get_parent_input

        result = _get_parent_input(interactive=True, parent=None, issue_type="Story", metadata=None)
        assert result is None
        mock_prompt.ask.assert_not_called()

    @patch("budjira.cli.create.Prompt")
    def test_explicit_parent_skips_prompt(self, mock_prompt: Mock) -> None:
        from budjira.cli.create import _get_parent_input

        result = _get_parent_input(interactive=True, parent="TEST-1", issue_type="Subtask", metadata=None)
        assert result == "TEST-1"
        mock_prompt.ask.assert_not_called()


class TestCreateDryRun:
    """Test create issue --dry-run."""

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_dry_run_makes_no_api_call(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Dry run prints the exact payload and never constructs a client."""
        mock_get_active_connection.return_value = mock_connection

        result = runner.invoke(
            app,
            [
                "New bug",
                "--type",
                "Bug",
                "--description",
                "## Heading",
                "--priority",
                "High",
                "--label",
                "bug",
                "--parent",
                "TEST-1",
                "--no-interactive",
                "--dry-run",
            ],
        )

        assert result.exit_code == 0
        assert "Dry run" in result.stdout
        assert "fields payload" in result.stdout
        assert '"key": "TEST"' in result.stdout
        assert '"name": "Bug"' in result.stdout
        assert '"name": "High"' in result.stdout
        assert '"key": "TEST-1"' in result.stdout
        mock_jira_client_class.from_connection.assert_not_called()

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_dry_run_shows_converted_description(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """Markdown is shown after conversion - the exact string that would be sent."""
        mock_get_active_connection.return_value = mock_connection

        result = runner.invoke(
            app,
            ["T", "--type", "Bug", "--description", "## Heading", "--no-interactive", "--dry-run"],
        )

        assert result.exit_code == 0
        assert "h2. Heading" in result.stdout
        mock_jira_client_class.from_connection.assert_not_called()

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_dry_run_wiki_dialect_passes_description_through(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
    ) -> None:
        """A wiki-dialect connection shows the description unchanged."""
        mock_get_active_connection.return_value = Connection(
            name="wiki-connection",
            url="https://test.atlassian.net",
            email="test@example.com",
            project_key="TEST",
            description_dialect="wiki",
        )

        result = runner.invoke(
            app,
            ["T", "--type", "Bug", "--description", "# not a heading", "--no-interactive", "--dry-run"],
        )

        assert result.exit_code == 0
        assert "# not a heading" in result.stdout
        assert "h1." not in result.stdout
        mock_jira_client_class.from_connection.assert_not_called()

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_dry_run_shows_priority_id_payload(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        """--priority-id appears in the preview as {"id": ...}, still without an API call."""
        mock_get_active_connection.return_value = mock_connection

        result = runner.invoke(
            app,
            ["T", "--type", "Bug", "--priority-id", "3", "--no-interactive", "--dry-run"],
        )

        assert result.exit_code == 0
        assert '"id": "3"' in result.stdout
        mock_jira_client_class.from_connection.assert_not_called()


class TestCreatePriorityId:
    """--priority-id sends the priority as {"id": ...}."""

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_with_priority_id(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
        mock_created_issue: Issue,
    ) -> None:
        mock_get_active_connection.return_value = mock_connection
        mock_client = MagicMock()
        mock_client.create_issue.return_value = mock_created_issue
        mock_jira_client_class.from_connection.return_value = mock_client

        result = runner.invoke(app, ["New bug", "--type", "Bug", "--priority-id", "3", "--no-interactive"])

        assert result.exit_code == 0
        assert mock_client.create_issue.call_args.kwargs["priority_id"] == "3"

    @patch("budjira.cli.create.JiraClient")
    @patch("budjira.cli.create.get_active_connection")
    def test_create_priority_and_priority_id_conflict(
        self,
        mock_get_active_connection: Mock,
        mock_jira_client_class: Mock,
        mock_connection: Connection,
    ) -> None:
        mock_get_active_connection.return_value = mock_connection

        result = runner.invoke(
            app,
            ["New bug", "--type", "Bug", "--priority", "High", "--priority-id", "3", "--no-interactive"],
        )

        assert result.exit_code == 1
        assert "cannot be used together" in result.stdout
        mock_jira_client_class.from_connection.assert_not_called()


@patch("budjira.cli.create.JiraClient")
@patch("budjira.cli.create.get_active_connection")
def test_create_with_components_reaches_service(
    mock_get_active_connection: Mock,
    mock_jira_client_class: Mock,
    mock_connection: Connection,
    mock_created_issue: Issue,
) -> None:
    mock_get_active_connection.return_value = mock_connection
    mock_client = MagicMock()
    mock_client.create_issue.return_value = mock_created_issue
    mock_jira_client_class.from_connection.return_value = mock_client

    result = runner.invoke(
        app,
        [
            "New issue",
            "--type",
            "Task",
            "--component",
            "A",
            "--component",
            "B",
            "--no-interactive",
            "--skip-dor",
        ],
    )

    assert result.exit_code == 0, result.stdout
    assert mock_client.create_issue.call_args.kwargs["components"] == ["A", "B"]


@patch("budjira.cli.create.JiraClient")
@patch("budjira.cli.create.get_active_connection")
def test_create_components_dry_run_matches_payload_and_makes_no_client(
    mock_get_active_connection: Mock,
    mock_jira_client_class: Mock,
    mock_connection: Connection,
) -> None:
    mock_get_active_connection.return_value = mock_connection

    result = runner.invoke(
        app,
        [
            "New issue",
            "--type",
            "Task",
            "--component",
            "A",
            "--component",
            "B",
            "--no-interactive",
            "--dry-run",
        ],
    )

    assert result.exit_code == 0, result.stdout
    assert '"components"' in result.stdout
    assert result.stdout.count('"name": "A"') == 1
    assert result.stdout.count('"name": "B"') == 1
    mock_jira_client_class.from_connection.assert_not_called()
