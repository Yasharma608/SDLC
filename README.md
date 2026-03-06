# Automated SDLC — Module 4

Automates the full software development lifecycle for a JIRA Epic — from fetching requirements to pushing code and closing tickets — with zero manual intervention.

## What it does

```
JIRA Epic → Stories → Validate → Generate Code → Run Tests → Git Push → Close Ticket
```

1. **Fetch** — Pulls pending User Stories from a JIRA Epic
2. **Validate** — Claude API checks each story for completeness (description, acceptance criteria, scope)
3. **Execute** — Claude Code SDK sub-agent reads existing project files and applies the required code changes
4. **Test** — Runs pytest; retries code execution up to 2 times if tests fail
5. **Sync** — Stages, commits, and pushes changes to a feature branch (commit linked to ticket ID)
6. **Close** — Transitions the JIRA ticket to Done and adds a summary comment

## Stack

| Layer | Technology |
|-------|-----------|
| Orchestration | Custom async pipeline (`src/pipeline.py`) |
| LLM — Validation | Claude API (`anthropic` SDK) |
| LLM — Code Execution | Claude Code SDK (`claude-code-sdk`) |
| Project Management | JIRA REST API |
| Version Control | GitPython |
| Database Migrations | SQLAlchemy + Alembic |
| CLI | Typer + Rich |
| Config | Pydantic Settings |
| Logging | Loguru |

## Complete Setup & Run Guide

### Step 1 — Check Python version

You need Python 3.11 or higher.

```bash
python --version
```

If your system Python is older (e.g. 3.9), use conda or pyenv to get 3.11+:

```bash
# Option A — conda (recommended)
conda create -n sdlc-env python=3.12 -y
conda activate sdlc-env

# Option B — pyenv
pyenv install 3.12.0
pyenv local 3.12.0
```

---

### Step 2 — Clone or download the project

```bash
git clone <your-repo-url>
cd automated-sdlc
```

---

### Step 3 — Install Claude Code CLI

The code execution agent requires the Claude Code CLI:

```bash
npm install -g @anthropic-ai/claude-code
```

### Step 4 — Install Python dependencies

```bash
pip install -e ".[dev]"
```

This installs the project in editable mode along with all runtime and dev dependencies (anthropic, claude-code-sdk, JIRA, GitPython, pytest, etc).

Verify the install:
```bash
python -c "import anthropic, jira, git; print('All dependencies OK')"
```

---

### Step 5 — Get your API credentials

You need three things before running:

**A. Anthropic API Key**
1. Go to [https://console.anthropic.com/](https://console.anthropic.com/)
2. Navigate to API Keys and click "Create Key"
3. Copy the key (starts with `sk-ant-`)

**B. JIRA API Token**
1. Go to your Atlassian account: [https://id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Click "Create API token"
3. Give it a name (e.g. `sdlc-pipeline`) and copy the token
4. Your JIRA URL is `https://yourcompany.atlassian.net`
5. Your JIRA user is the email address of your Atlassian account

**C. Target Git repository path**
- This is the absolute path to the local Git repo the pipeline will write code into
- Example: `/Users/yourname/projects/my-app`
- The repo must already exist locally and have a remote (origin) configured

---

### Step 6 — Create your .env file

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

```env
# Anthropic Claude
ANTHROPIC_API_KEY=sk-ant-XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
CLAUDE_MODEL=claude-sonnet-4-6

# JIRA
JIRA_URL=https://yourcompany.atlassian.net
JIRA_USER=you@yourcompany.com
JIRA_TOKEN=your_jira_api_token_here

# Git — absolute path to the repo the pipeline will modify
GIT_REPO_PATH=/Users/yourname/projects/my-app
GIT_BRANCH_PREFIX=feature/

# Database — only needed if stories require schema changes
DB_URL=postgresql://user:password@localhost:5432/yourdb

# Pipeline behaviour
MAX_CODE_RETRIES=2
LOG_LEVEL=INFO
```

Verify settings load correctly:
```bash
python -c "from config.settings import settings; print('JIRA URL:', settings.jira_url)"
```

---

### Step 7 — Run the tests

Confirm everything is wired up correctly before running against real services:

```bash
pytest tests/ -v
```

Expected output:
```
40 passed in ~10s
```

---

### Step 8 — Run the pipeline

**Validate stories first (safe — no code changes)**
```bash
sdlc validate --epic EPIC-123
```
This fetches stories from JIRA and uses Claude API to check if they are complete enough to execute. No files are written, no git changes are made.

**Run the full pipeline**
```bash
sdlc run --epic EPIC-123
```

This will:
1. Fetch all pending User Stories under `EPIC-123` from JIRA
2. Validate the first story with Claude API
3. Read your target repo and generate the required code changes
4. Run pytest — retrying up to 2 times if tests fail
5. Commit and push the changes to a feature branch
6. Transition the JIRA ticket to Done and add a summary comment

**With verbose logging**
```bash
sdlc run --epic EPIC-123 --log-level DEBUG
```

---

### Step 9 — Check the output

After a successful run you will see a Rich summary table:

```
┌─────────────────────────────────┐
│      SDLC Pipeline Summary      │
├──────────────────┬──────────────┤
│ Epic             │ EPIC-123     │
│ Story            │ PROJ-42 — …  │
│ Validation       │ PASS         │
│ Tests Passed     │ 5            │
│ Tests Failed     │ 0            │
│ Commit SHA       │ abc123ef     │
│ Branch           │ feature/…    │
│ JIRA Status      │ Done         │
│ Error            │ None         │
└──────────────────┴──────────────┘
```

Logs are also written to `sdlc.log` in the project root.

---

### CLI Reference

| Command | Description |
|---------|-------------|
| `sdlc run --epic EPIC-123` | Run the full pipeline |
| `sdlc validate --epic EPIC-123` | Validate stories only, no code changes |
| `sdlc run --epic EPIC-123 --log-level DEBUG` | Full pipeline with debug logging |
| `sdlc run --epic EPIC-123 --dry-run` | Validate and plan only, skip execution |
| `sdlc --help` | Show all commands |
| `sdlc run --help` | Show options for run command |

---

### Troubleshooting

**`ModuleNotFoundError` on any import**
```bash
pip install -e ".[dev]"
```

**`ValidationError: Field required` for settings**
Your `.env` file is missing or incomplete. Check that all required fields are filled in:
```bash
cat .env
```

**`JIRA unreachable` or `401 Unauthorized`**
- Check `JIRA_URL` includes `https://` and no trailing slash
- Check `JIRA_TOKEN` is a valid API token (not your password)
- Check `JIRA_USER` is your Atlassian account email

**`git.exc.InvalidGitRepositoryError`**
- `GIT_REPO_PATH` must point to an existing local git repository
- Run `git status` inside that path to confirm it is a valid repo

**Tests fail with `No module named 'jira'`**
You are using the wrong Python. Confirm:
```bash
which python
python --version  # must be 3.11+
```

**`claude-sonnet-4-6` model error**
Change the model in `.env`:
```env
CLAUDE_MODEL=claude-haiku-4-5-20251001
```

## Project Structure

```
automated-sdlc/
├── config/
│   └── settings.py         # Pydantic settings (loaded from .env)
├── src/
│   ├── state/
│   │   └── sdlc_state.py   # Shared pipeline state schema (SDLCState)
│   ├── tools/
│   │   ├── jira_tool.py    # JIRA API functions
│   │   ├── git_tool.py     # Git functions
│   │   ├── filesystem_tool.py  # File I/O functions
│   │   └── db_tool.py      # Alembic/SQLAlchemy functions
│   ├── agents/
│   │   ├── jira_agent.py   # fetch_stories + update_jira nodes
│   │   ├── validator_agent.py  # validate_story node (Claude API)
│   │   ├── code_agent.py   # execute_code node (Claude Code SDK)
│   │   ├── test_agent.py   # run_tests node
│   │   └── git_agent.py    # sync_git node
│   ├── pipeline.py         # Async pipeline runner (main orchestrator)
│   └── graph.py            # Backward-compat shim
├── main.py                 # CLI entry point
└── tests/                  # pytest test suite
```

## Running tests

```bash
pytest
# or with output
pytest -v
```

## Pipeline graph

```
START
  └── fetch_stories
        ├── error/no stories ──── END
        └── validate_story
              ├── invalid ──────── END
              └── execute_code ←──────────────┐
                    └── run_tests             │ retry (max 2x)
                          ├── fail ───────────┘
                          ├── retries exhausted ── END
                          └── pass
                                └── sync_git
                                      └── update_jira
                                            └── END
```

## Logs

- Console: INFO level and above (colourised)
- File: `sdlc.log` — DEBUG level, rotated at 10 MB, kept for 7 days

---

## Deploying to Google Cloud Run

This pipeline deploys as a **Cloud Run Job** (not a Service) — designed for one-shot batch workloads that run to completion.

Quick summary:
```bash
# 1. Build and push Docker image
docker build -t $REGION-docker.pkg.dev/$PROJECT_ID/sdlc-repo/automated-sdlc:latest .
docker push $REGION-docker.pkg.dev/$PROJECT_ID/sdlc-repo/automated-sdlc:latest

# 2. Create the job (secrets stored in Secret Manager)
gcloud run jobs create automated-sdlc-job \
  --image=$IMAGE_URI --region=$REGION ...

# 3. Execute for an Epic
gcloud run jobs execute automated-sdlc-job \
  --region=$REGION \
  --args="--epic,EPIC-123"
```

For the full step-by-step deployment guide including:
- Artifact Registry setup
- Secret Manager configuration
- Service account & IAM permissions
- Scheduled runs via Cloud Scheduler
- CI/CD trigger via GitHub Actions
- Troubleshooting

See **[DEPLOYMENT.md](./DEPLOYMENT.md)**
