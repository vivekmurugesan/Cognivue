"""Create the private artifact bucket if it does not exist. Runs as the storage-init job."""

from __future__ import annotations

import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import get_settings


def main(attempts: int = 60) -> int:
    settings = get_settings()
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.secret("s3_secret_key"),
        region_name="us-east-1",
        config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
    )
    for attempt in range(1, attempts + 1):
        try:
            existing = {b["Name"] for b in client.list_buckets().get("Buckets", [])}
            if settings.s3_bucket not in existing:
                client.create_bucket(Bucket=settings.s3_bucket)
                print(f"created bucket {settings.s3_bucket}")
            else:
                print(f"bucket {settings.s3_bucket} exists")
            return 0
        except (BotoCoreError, ClientError) as exc:
            print(f"storage not ready ({attempt}/{attempts}): {exc}", file=sys.stderr)
            time.sleep(2)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
