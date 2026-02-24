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
- Git-tracked files: `template.yaml`, `samconfig.sample.toml`.
- Ignored files: `.aws-sam/`, `samconfig.toml`, `samconfig.local.toml` (see `.gitignore`).

## Deploy
```bash
sam build
sam deploy --config-file samconfig.local.toml --no-fail-on-empty-changeset
```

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
- I need to get to grips with local testing of Lambdas and put in place some strategy - probably more on the integration level than anything else - so for my sins no automated tests are included yet. Current verification is via the manual test email path above, and at the very worst a daily email sent to my wife.
