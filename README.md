# Job Vacancy Notifier

This is a custom project that, in this case, monitors the Grappenhall Heys vacancies page once per day. When links change, it sends a diff email via SES; otherwise it can send a daily status email. It can also trigger a manual test email on demand via the Lambda console or CLI.

It is hosted on AWS using a Lambda handler and DynamoDB for monitoring the jobs, and SES to send the notification email.

There is additional set up required to configure SES to send email from my domain which I haven't documented here as it's available on AWS. There is also the need to have an IAM account with sufficient permissions to create/write to CloudFormation, SES, Dynamo, and Lambda.

## Components
- AWS SAM template (`template.yaml`) defining the Lambda, schedule, and DynamoDB state table.
- Lambda handler (`src/app.py`) that scrapes, diffs, and emails via SES.
- Local configs for deployment (`samconfig.local.toml`) and a committed sample (`samconfig.sample.toml`).

## Configuration & secrets hygiene
- Real values stay in `samconfig.local.toml` (ignored by git). Copy from `samconfig.sample.toml` and fill in:
  - `FromEmail` (SES-verified), `ReplyToEmail`, `SenderName`, `ToEmail`, `ScheduleExpression`, `ScheduleTimezone`.
- `ScheduleState` defaults to `ENABLED`. Change it to `DISABLED` in `samconfig.local.toml` and redeploy to pause all alerts (see [Pausing alerts](#pausing-alerts)).
- Git-tracked files: `template.yaml`, `samconfig.sample.toml`.
- Ignored files: `.aws-sam/`, `samconfig.toml`, `samconfig.local.toml` (see `.gitignore`).

## Deploy
Tests run automatically before every build and deploy via `make`:
```bash
make deploy   # test → sam build → sam deploy
make build    # test → sam build (no deploy)
```

Or run the SAM commands directly if you want to skip the Makefile:
```bash
sam build
sam deploy --config-file samconfig.local.toml --no-fail-on-empty-changeset
```

## Pausing alerts

To turn alerts completely off, set `ScheduleState` to `DISABLED` in `samconfig.local.toml` and redeploy:

```toml
parameter_overrides = "... ScheduleState=\"DISABLED\""
```

```bash
make deploy
```

The Lambda, schedule, and DynamoDB table remain in place — the schedule is simply suspended. When you re-enable (`ScheduleState=\"ENABLED\"` and redeploy), the next run diffs correctly against the last saved snapshot.

## Triggering the Lambda
- **Scheduled**: EventBridge Scheduler uses `ScheduleExpression`/`ScheduleTimezone` from parameters.
- **On-demand test email**: invoke with an `action` field; state is untouched.
  - Lambda console test event:
    ```json
    { "action": "test_email" }
    ```
  - CLI example:
    ```bash
    aws lambda invoke \
      --function-name <stack-name-JobMonitorFunction> \
      --payload '{"action":"test_email"}' /tmp/out.json
    ```

## Local smoke test (optional)
- Ensure environment variables match your SES/Dynamo config (FROM_EMAIL, TO_EMAIL, etc.).
- Run locally with SAM (uses the internet to scrape):
  ```bash
  sam local invoke JobMonitorFunction \
    --event <(echo '{"action":"test_email"}')
  ```
  (Create an `--env-vars` file if you prefer; see `template.yaml` for required vars.)

## Tests
Unit tests cover `fetch_vacancy_links` and `lambda_handler`. AWS calls are mocked in-process (moto for DynamoDB, `unittest.mock` for SES; no real AWS credentials needed).

Install dev dependencies (once):
```bash
make install
# or: pip install -r requirements-dev.txt
```

Run the tests:
```bash
make test
# or: python -m pytest -v
```

Tests are also run automatically as part of `make build` and `make deploy`, so a failed test will abort the build before any SAM commands run.

### Test structure
```
tests/
  conftest.py       # env-var setup and moto fixtures shared across test files
  test_fetch.py     # fetch_vacancy_links: URL filtering, dedup, sort, HTTP errors
  test_handler.py   # lambda_handler: test-email action, first-run, no-change, diff cases
```
