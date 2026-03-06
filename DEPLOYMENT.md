# Deploying to Google Cloud Run Jobs

This pipeline runs as a **Cloud Run Job** — not a Cloud Run Service.

- **Cloud Run Service** = long-running HTTP server (APIs, web apps)
- **Cloud Run Job** = one-shot batch process that runs to completion (this pipeline)

When you trigger a Cloud Run Job execution, it runs `sdlc run --epic EPIC-123`,
completes the full pipeline, and exits. You can trigger it manually, on a schedule,
or from a CI/CD pipeline.

---

## Prerequisites

- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) installed and authenticated
- Docker installed and running
- A Google Cloud project with billing enabled
- The following APIs enabled in your project:
  - Cloud Run API
  - Artifact Registry API
  - Secret Manager API
  - Cloud Build API (optional, for remote builds)

Enable them all at once:
```bash
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  cloudbuild.googleapis.com
```

---

## Step 1 — Set your project variables

Run these once in your terminal. Replace the values with your own:

```bash
export PROJECT_ID=your-gcp-project-id
export REGION=us-central1
export REPO_NAME=sdlc-repo
export IMAGE_NAME=automated-sdlc
export JOB_NAME=automated-sdlc-job
```

Set your default project:
```bash
gcloud config set project $PROJECT_ID
```

---

## Step 2 — Create an Artifact Registry repository

Artifact Registry is where your Docker image will be stored.

```bash
gcloud artifacts repositories create $REPO_NAME \
  --repository-format=docker \
  --location=$REGION \
  --description="Automated SDLC pipeline images"
```

Authenticate Docker to push to it:
```bash
gcloud auth configure-docker $REGION-docker.pkg.dev
```

---

## Step 3 — Build and push the Docker image

From the project root (`automated-sdlc/`):

```bash
# Full image path
IMAGE_URI=$REGION-docker.pkg.dev/$PROJECT_ID/$REPO_NAME/$IMAGE_NAME:latest

# Build
docker build -t $IMAGE_URI .

# Push
docker push $IMAGE_URI
```

Verify the image was pushed:
```bash
gcloud artifacts docker images list $REGION-docker.pkg.dev/$PROJECT_ID/$REPO_NAME
```

---

## Step 4 — Store secrets in Secret Manager

Never pass secrets as plain environment variables in Cloud Run.
Use Google Secret Manager instead.

Create a secret for each required credential:

```bash
# Anthropic API Key
echo -n "sk-ant-your_key_here" | \
  gcloud secrets create ANTHROPIC_API_KEY --data-file=-

# JIRA Token
echo -n "your_jira_api_token" | \
  gcloud secrets create JIRA_TOKEN --data-file=-

# JIRA User
echo -n "you@yourcompany.com" | \
  gcloud secrets create JIRA_USER --data-file=-

# JIRA URL
echo -n "https://yourcompany.atlassian.net" | \
  gcloud secrets create JIRA_URL --data-file=-

# Git Repo Path (path inside the container or mounted volume)
echo -n "/workspace/target-repo" | \
  gcloud secrets create GIT_REPO_PATH --data-file=-
```

List all created secrets:
```bash
gcloud secrets list
```

---

## Step 5 — Create a service account

Give the job a dedicated identity with only the permissions it needs.

```bash
# Create the service account
gcloud iam service-accounts create sdlc-runner \
  --display-name="Automated SDLC Job Runner"

SA_EMAIL=sdlc-runner@$PROJECT_ID.iam.gserviceaccount.com

# Grant access to read all secrets you created
for SECRET in ANTHROPIC_API_KEY JIRA_TOKEN JIRA_USER JIRA_URL GIT_REPO_PATH; do
  gcloud secrets add-iam-policy-binding $SECRET \
    --member="serviceAccount:$SA_EMAIL" \
    --role="roles/secretmanager.secretAccessor"
done
```

---

## Step 6 — Create the Cloud Run Job

```bash
gcloud run jobs create $JOB_NAME \
  --image=$IMAGE_URI \
  --region=$REGION \
  --service-account=$SA_EMAIL \
  --memory=1Gi \
  --cpu=1 \
  --task-timeout=30m \
  --max-retries=0 \
  --set-secrets="ANTHROPIC_API_KEY=ANTHROPIC_API_KEY:latest" \
  --set-secrets="JIRA_TOKEN=JIRA_TOKEN:latest" \
  --set-secrets="JIRA_USER=JIRA_USER:latest" \
  --set-secrets="JIRA_URL=JIRA_URL:latest" \
  --set-secrets="GIT_REPO_PATH=GIT_REPO_PATH:latest" \
  --set-env-vars="CLAUDE_MODEL=claude-sonnet-4-6" \
  --set-env-vars="MAX_CODE_RETRIES=2" \
  --set-env-vars="LOG_LEVEL=INFO"
```

Verify the job was created:
```bash
gcloud run jobs describe $JOB_NAME --region=$REGION
```

---

## Step 7 — Execute the job

Pass the Epic ID as a command override:

```bash
gcloud run jobs execute $JOB_NAME \
  --region=$REGION \
  --args="--epic,EPIC-123"
```

Watch the execution status:
```bash
gcloud run jobs executions list --job=$JOB_NAME --region=$REGION
```

Stream logs in real time:
```bash
gcloud logging read \
  "resource.type=cloud_run_job AND resource.labels.job_name=$JOB_NAME" \
  --limit=100 \
  --format="table(timestamp, textPayload)" \
  --freshness=10m
```

Or view in Cloud Console:
```
https://console.cloud.google.com/run/jobs?project=YOUR_PROJECT_ID
```

---

## Step 8 — Update the job (after code changes)

Rebuild and push the image, then update the job to use the new image:

```bash
# Rebuild and push
docker build -t $IMAGE_URI .
docker push $IMAGE_URI

# Update the job
gcloud run jobs update $JOB_NAME \
  --image=$IMAGE_URI \
  --region=$REGION
```

---

## Optional — Trigger on a schedule (Cloud Scheduler)

Run the pipeline automatically every day at 9am UTC for a fixed Epic:

```bash
gcloud scheduler jobs create http sdlc-daily \
  --schedule="0 9 * * *" \
  --uri="https://$REGION-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/$PROJECT_ID/jobs/$JOB_NAME:run" \
  --message-body='{"overrides": {"containerOverrides": [{"args": ["--epic", "EPIC-123"]}]}}' \
  --oauth-service-account-email=$SA_EMAIL \
  --location=$REGION
```

---

## Optional — Trigger from CI/CD (GitHub Actions)

Add this to `.github/workflows/run-pipeline.yml`:

```yaml
name: Run SDLC Pipeline

on:
  workflow_dispatch:
    inputs:
      epic_id:
        description: JIRA Epic ID
        required: true

jobs:
  run-pipeline:
    runs-on: ubuntu-latest
    steps:
      - name: Authenticate to Google Cloud
        uses: google-github-actions/auth@v2
        with:
          credentials_json: ${{ secrets.GCP_CREDENTIALS }}

      - name: Execute Cloud Run Job
        uses: google-github-actions/run-cloud-run@v2
        with:
          job: automated-sdlc-job
          region: us-central1
          flags: --args="--epic,${{ github.event.inputs.epic_id }}"
```

---

## Environment Variables Reference

| Variable | Source in Cloud Run | Required |
|----------|---------------------|----------|
| `ANTHROPIC_API_KEY` | Secret Manager | Yes |
| `JIRA_URL` | Secret Manager | Yes |
| `JIRA_USER` | Secret Manager | Yes |
| `JIRA_TOKEN` | Secret Manager | Yes |
| `GIT_REPO_PATH` | Secret Manager | Yes |
| `CLAUDE_MODEL` | Env var | No (default: `claude-sonnet-4-6`) |
| `GIT_BRANCH_PREFIX` | Env var | No (default: `feature/`) |
| `MAX_CODE_RETRIES` | Env var | No (default: `2`) |
| `LOG_LEVEL` | Env var | No (default: `INFO`) |
| `DB_URL` | Secret Manager | Only if DB changes needed |

---

## Troubleshooting

**Job exits immediately with code 1**
Check the logs — most likely a missing secret or wrong Epic ID:
```bash
gcloud logging read "resource.type=cloud_run_job AND resource.labels.job_name=$JOB_NAME" \
  --limit=50 --format="value(textPayload)"
```

**`Permission denied` reading a secret**
The service account does not have `secretmanager.secretAccessor` on that secret:
```bash
gcloud secrets add-iam-policy-binding SECRET_NAME \
  --member="serviceAccount:$SA_EMAIL" \
  --role="roles/secretmanager.secretAccessor"
```

**`git.exc.InvalidGitRepositoryError`**
`GIT_REPO_PATH` inside the container does not point to a valid git repo.
For Cloud Run Jobs, the target repo must either be cloned at container startup
or mounted via Cloud Storage FUSE. See the note below.

**Job times out**
Increase `--task-timeout`:
```bash
gcloud run jobs update $JOB_NAME --task-timeout=60m --region=$REGION
```

---

## Important Note — Git Repository Access

Cloud Run containers are stateless. The `GIT_REPO_PATH` must be accessible
inside the container. There are two approaches:

**Option A — Clone the repo at container startup (recommended)**

Modify `main.py` to clone the target repo before running the pipeline:
```python
import subprocess
repo_url = os.environ.get("GIT_REPO_URL")
repo_path = "/workspace/repo"
subprocess.run(["git", "clone", repo_url, repo_path], check=True)
os.environ["GIT_REPO_PATH"] = repo_path
```
Add `GIT_REPO_URL` as a secret and `GIT_REPO_PATH=/workspace/repo` as an env var.

**Option B — Mount via Cloud Storage FUSE**

Mount a GCS bucket as a filesystem volume in the job definition.
Suitable if your repo is mirrored to GCS.

For most setups, **Option A** is simpler and more reliable.
