import os

import boto3
import pytest
from moto import mock_aws

# Must be set before src.app is imported — the module reads these at import time.
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_SECURITY_TOKEN", "testing")
os.environ.setdefault("AWS_SESSION_TOKEN", "testing")

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("TARGET_URL", "https://example.com/vacancies/")
os.environ.setdefault("FROM_EMAIL", "from@example.com")
os.environ.setdefault("TO_EMAIL", "to@example.com")


@pytest.fixture
def aws_env():
    """Activate moto, create the DynamoDB table, and verify the SES sender identity."""
    with mock_aws():
        boto3.resource("dynamodb", region_name="us-east-1").create_table(
            TableName="test-table",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        boto3.client("ses", region_name="us-east-1").verify_email_identity(
            EmailAddress="from@example.com"
        )
        yield
