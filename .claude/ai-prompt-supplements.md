# AI Prompt Supplements

This file contains manually curated sections for the AI usage prompt that cannot be auto-generated from the CLI structure.

**Purpose:** Keep AI guide comprehensive and up-to-date across code changes.

## Version Tracking

- **Last Updated:** 2026-12-28
- **Commands Covered:** connect, search, create, update, delete, link, ai, tempo, workflow, project component, JSON output
- **Last Reviewed By:** Human developer
- **Recent Changes:** Added component creation/update/search and project component administration guidance (#158)

## Common Workflows for AI Assistants

### 1. Search for User's Open Issues
```bash
budjira search --assignee currentUser() --status "In Progress"
```

**When to use:**
- User asks "what am I working on?"
- Need to find user's current tasks
- Daily standup preparation

### 2. Create Issue from Conversation Context
```bash
# Interactive when details are unclear
budjira create issue "Summary from conversation"

# Non-interactive when all details are known
budjira create issue "Implement feature X" \
  --type Story \
  --description "Detailed requirements..." \
  --priority High \
  --label feature \
  --no-interactive
```

**When to use:**
- User describes a problem or feature request
- Converting conversation into actionable tickets
- Batch issue creation from requirements

### 3. Find Recent Activity in Project
```bash
budjira search "project = PROJ ORDER BY updated DESC" --max 20
```

**When to use:**
- User asks "what's new in project X?"
- Understanding recent project activity
- Finding recently updated issues

### 4. Search by Keywords/Text
```bash
budjira search "project = PROJ AND text ~ 'authentication'" --max 10
```

**When to use:**
- User mentions specific terms or keywords
- Finding related issues by content
- Searching descriptions and comments

### 5. Check Bugs Assigned to User
```bash
budjira search --type Bug --assignee currentUser() --status Open
```

**When to use:**
- Bug triage sessions
- Finding issues to fix
- Sprint planning

### 6. Tempo Time Tracking (Enterprise)
```bash
# Setup Tempo for connection
budjira connect tempo-setup

# Log work to Tempo
budjira tempo log PROJ-123 2h --comment "Development work"
budjira tempo log PROJ-456 3h30m --started yesterday --comment "Client meeting"

# View worklogs
budjira tempo worklogs PROJ-123
budjira tempo worklogs --from 2024-10-01 --to 2024-10-31

# List billing accounts
budjira tempo accounts

# Month end: lock the period against further bookings
budjira tempo timesheet status --period 2026-08     # state, hours, allowed actions
budjira tempo timesheet submit --period 2026-08 --comment "All bookings complete"
budjira tempo timesheet approve --period 2026-08    # approver role (team lead)
budjira tempo timesheet reopen --period 2026-08     # unlock again if needed
```

**When to use:**
- Organization uses Tempo Timesheets instead of standard Jira time tracking
- Need to track time against specific Tempo accounts for billing
- Enterprise time tracking with advanced reporting
- Tempo is installed in Jira instance
- Month end: an APPROVED timesheet locks the period against further bookings
  and edits (submit/approve require the action to be available — approve
  needs the approver role)

**Note:** Requires separate Tempo API token (different from Jira token)

### 7. Combined Issue + Time Tracking Workflow
```bash
# Standard Jira time tracking
budjira worklog add PROJ-123 2h --comment "Bug fixing"

# OR for Tempo users
budjira tempo log PROJ-123 2h --comment "Bug fixing"

# View logged time (shows worklog IDs)
budjira worklog list PROJ-123    # Standard Jira
budjira tempo worklogs PROJ-123   # Tempo

# Correct a wrong worklog entry (preferred: keeps ID + audit trail)
budjira worklog update PROJ-123 12345 --time-spent 6h
budjira worklog update PROJ-123 12345 --started yesterday --comment "Fixed"
budjira tempo update-worklog 12345 --time-spent 4h --force   # Tempo

# Delete wrong worklog entry (only if update is not enough)
budjira worklog delete PROJ-123 12345         # Standard Jira (with confirmation)
budjira worklog delete PROJ-123 12345 --force # Standard Jira (skip confirmation)
budjira tempo delete-worklog 12345 --force    # Tempo
```

**When to use:**
- Daily time logging
- End of day time tracking
- Tracking time across multiple issues
- Correcting accidentally logged worklogs (prefer `update` over delete + re-add — delete creates a new worklog ID and breaks the audit trail)

### 8. Delete Issues (Cleanup)
```bash
# Delete a single issue with confirmation
budjira issue delete PROJ-123

# Delete without confirmation (automation/scripting)
budjira issue delete PROJ-123 --force

# Delete issue and its subtasks
budjira issue delete PROJ-123 --delete-subtasks --force
```

**When to use:**
- Cleanup of test issues or duplicates
- Removing accidentally created issues
- Batch cleanup in scripting workflows

**Note:** Requires 'Delete Issues' permission in Jira. Always confirms unless `--force` is used.

### 9. Attachments & Inline Images
```bash
# Attach file(s) to an issue (no comment)
budjira attach PROJ-123 chart.png report.pdf

# Comment with attachment references (images embed via !file! wiki markup)
budjira comment add PROJ-123 "See the chart" --attach chart.png

# Comment with an image rendered inline in the body (Jira Cloud)
budjira comment add PROJ-123 "Before/after:" --embed chart.png
```

**When to use:**
- Documenting results on a ticket (charts, screenshots, logs)
- Before/after comparisons that should render inside the comment

**Note:** `--embed` posts the comment as ADF via REST API v3 — Jira Cloud only. On Jira Server/DC use `--attach` instead.

### 10. Cross-Instance Workflow (Planning + Booking)
```bash
# Setup workflow profile connecting planning + booking instances
budjira workflow setup

# Check how much time is booked vs estimated
budjira workflow status EK-123 --profile ek-to-k

# Book time — automatically resolves shadow ticket and logs via Tempo
budjira workflow book EK-123 2h --profile ek-to-k --comment "Development"
budjira workflow book EK-456 3h --profile ek-to-k --started yesterday

# Manage profiles
budjira workflow list
budjira workflow show ek-to-k
budjira workflow remove ek-to-k

# JSON output for reporting
budjira --format json workflow status EK-123 --profile ek-to-k

# Monthly billing report: billable vs. non-billable (needs [profiles.billing] block)
budjira workflow billing --profile ek-to-k --month 2026-08
budjira workflow billing --profile ek-to-k --validate   # label hygiene, exit 1 on violations
budjira --format json workflow billing --profile ek-to-k   # current month, machine-readable
```

**When to use:**
- Organization has separate Jira instances for planning and time booking
- Shadow tickets in booking instance mirror planning tickets
- Need to check estimate vs spent time across instances
- Want overbooking protection (warn/confirm/block policies)
- Automated cross-instance time logging via Tempo
- Monthly billable/non-billable split for retainer customers

**Key concepts:**
- **Shadow ticket**: Booking instance ticket that mirrors a planning ticket (found via JQL summary search)
- **Overbooking policy**: Controls what happens when booking would exceed estimate (warn=default, confirm, block)
- **Project mapping**: Maps planning project keys to booking project keys (e.g., EK -> K)
- **Billing buckets**: `[profiles.billing]` maps issue labels to free-form buckets; `uncategorised`
  catches unlabelled issues, `exclude_from_total` (default: `project`) keeps fixed-fee work out of
  the grand total, `rate`/`currency` add amounts (absent = hours-only)

**Note:** Booking connection must have Tempo enabled. If shadow ticket not found, a helpful message is shown (sync may be pending).

### 11. JSON Output for Automation and Reporting
```bash
# Export Tempo worklogs to JSON (scoped to the connection's project)
budjira --format json tempo worklogs --from 2025-10-01 --to 2025-10-31

# Export to file for processing
budjira -f json tempo worklogs --from 2025-10-01 --to 2025-10-31 > worklogs.json

# Pipe to jq for analysis
budjira --format json tempo worklogs --from 2025-10-01 | jq '.worklogs[].time_spent_seconds' | jq -s add

# Extract epic information
budjira -f json tempo worklogs PROJ-123 | jq '.worklogs[] | {issue: .issue_key, epic: .epic_name, time: .time_spent_display}'

# Performance mode (skip epic fetching)
budjira --format json tempo worklogs --from 2025-10-01 --no-epic
```

`tempo worklogs` is scoped to the connection's project by default; the JSON
`filters` field shows the effective scope (`projects`, `mine`, `issue`), and
`skipped_unknown_project` counts entries whose project could not be
determined. Use `--all-projects` for instance-wide exports.

**When to use:**
- FoU (Forsknings- och utvecklingsavdrag) reporting for Swedish tax compliance
- Exporting time tracking data for analysis
- Integration with reporting tools or data pipelines
- Automation workflows that need machine-readable output
- Batch processing of worklog data

**Output structure:**
```json
{
  "total": 2,
  "worklogs": [
    {
      "id": 619,
      "issue_key": "PRD-1",
      "epic_key": "PRD-1",
      "epic_name": "budjira Development",
      "time_spent_seconds": 900,
      "time_spent_display": "15m",
      "date": "2025-10-26",
      "author_account_id": "712020:5...",
      "author_display_name": "Fred Thiele",
      "description": "Testing budjira Tempo integration"
    }
  ]
}
```

**Note:** Epic information requires additional Jira API calls. Use `--no-epic` for faster output when epic data is not needed.

## AI Assistant Tips

### Connection Management
1. **Always verify connection first**: Use `budjira connect current` to check active connection
2. **Handle multiple instances**: Use `--connection NAME` when user works with multiple Jira instances
3. **Guide token creation**: If connection fails, guide user to https://id.atlassian.com/manage-profile/security/api-tokens

### Search Strategies
1. **Prefer filters over JQL**: Use `--status`, `--assignee`, `--type` for simple queries
2. **Use JQL for complex queries**: When combining multiple conditions or using advanced operators
3. **Limit results sensibly**: Default to `--max 50` or less for better performance
4. **Order results**: Add `ORDER BY updated DESC` for recent issues first

### Issue Creation
1. **Interactive for missing details**: Use interactive mode when user hasn't provided all information
2. **Non-interactive for automation**: Use `--no-interactive` when all details are available from context
3. **Suggest reasonable defaults**: Based on conversation context (priority, type, labels)
4. **Validate before creation**: Confirm key details with user before creating issues

### Tempo Integration
1. **Check if Tempo is installed**: Ask user if their organization uses Tempo
2. **Separate tokens**: Tempo requires its own API token (different from Jira)
3. **Setup first**: Run `budjira connect tempo-setup` before using tempo commands
4. **Choose correct command**: Use `tempo` commands for Tempo, `worklog` for standard Jira
5. **Account awareness**: Tempo accounts are used for billing/project tracking

### Error Handling
1. **Connection errors**: Check network, credentials, and API token validity
2. **Invalid JQL**: Simplify query or use filters instead
3. **Missing project**: Verify project key exists and user has access
4. **Authentication failures**: Guide user to regenerate API token
5. **Tempo not enabled**: Run `budjira connect tempo-setup` if "Tempo is not enabled" error occurs
6. **Missing Tempo token**: Verify Tempo API token is configured correctly

### Workflow Profiles
1. **Check if multi-instance setup**: Ask user if they have separate planning and booking Jira instances
2. **Setup first**: Run `budjira workflow setup` to create a profile before using workflow commands
3. **Shadow ticket sync**: If shadow not found, it may not have synced yet — suggest waiting or manual creation
4. **Overbooking awareness**: Default policy is "warn" — inform user about overbooking but don't block
5. **No estimate = no check**: If planning issue has no estimate, overbooking checks are skipped
6. **Booking connection needs Tempo**: Ensure booking connection has Tempo enabled before workflow setup

### JSON Output
1. **Use `--format json` for automation**: Machine-readable output for scripts and pipelines
2. **Combine with jq**: Powerful JSON processing (e.g., `| jq '.worklogs[].time_spent_seconds'`)
3. **Epic performance**: Use `--no-epic` flag when epic data not needed (faster, fewer API calls)
4. **Banner suppression**: Banner/header automatically hidden in JSON mode
5. **Global flag**: `--format` applies to all list-based commands (future extensibility)
6. **Export workflows**: Redirect to file (`> output.json`) or pipe to other tools

### Output Parsing
1. **Use `-q` for programmatic access**: Suppress header when parsing output (table mode)
2. **Use `--format json` for structured data**: Machine-readable JSON for automation
3. **Parse table output**: Extract key, summary, status from search results
4. **Handle empty results**: Inform user when no issues match criteria

## Edge Cases and Gotchas

### Connection Resolution
- `--connection` flag overrides environment variable
- `BUDJIRA_CONNECTION` env var overrides config default
- Always show which connection is being used for clarity

### JQL Syntax
- Status names with spaces need quotes: `status = 'In Progress'`
- Use `currentUser()` for current user, not email address
- Text search uses `~` operator: `text ~ "keyword"`
- Date comparisons: `updated > "2025-01-01"`

### Issue Creation
- Some fields are project-specific (custom fields)
- Assignee can be username or account ID
- Labels cannot contain spaces (use hyphens instead)
- Components use `--component` / `--add-component` / `--remove-component`, not custom fields
- Updates use Jira's add/remove operations and preserve unmentioned components
- Component names are validated before writes; errors list the project's available names
- Description supports Jira formatting (not Markdown)

### Performance
- Large result sets can be slow (use `--max` to limit)
- Complex JQL queries may timeout
- Connection tests should be quick (< 2 seconds)

## Update Checklist

When CLI commands change, review and update:

- [ ] Workflows still work with new parameters
- [ ] Examples reflect current command syntax
- [ ] Tips address new features or changes
- [ ] Edge cases cover new functionality
- [ ] Version tracking updated

## Notes for Future Sessions

This file should be reviewed whenever:
- New CLI commands are added
- Existing commands get new parameters
- Command behavior changes significantly
- New use cases emerge from user feedback

The pre-commit hook will remind you when CLI files change.
