# ADR 0006: Local S3-compatible object storage

**Status:** Proposed

## Context

The plan named MinIO as the example S3-compatible store. MinIO no longer
publishes its server and client images on Docker Hub.

## Decision

Use SeaweedFS (Apache-2.0) as the `object-storage` container in development, CI
and the pilot. The API talks to it only through the S3 API (boto3), and the
bucket is created by the `storage-init` job using the same API image.

## Consequences

Switching to a managed S3 service in production is a configuration change
(`S3_ENDPOINT_URL`, credentials) with no code change.
