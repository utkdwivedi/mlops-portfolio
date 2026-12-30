"""Exercise versioned S3 storage exclusively on a local Moto server."""
import hashlib
import json
import sys
import time
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import EndpointConnectionError

model = Path("model/spring.onnx").read_bytes()
sha = json.loads(Path("model/manifest.json").read_text())["sha256"]
assert hashlib.sha256(model).hexdigest() == sha
s3 = boto3.client("s3", region_name="us-east-1", endpoint_url="http://localhost:5000",
                  aws_access_key_id="test",aws_secret_access_key="test",
                  config=Config(s3={"addressing_style":"path"},retries={"max_attempts":1}))
bucket="oscillator-lab-artifacts"
key=f"models/{sha}/spring.onnx"
for attempt in range(20):
    try:
        s3.create_bucket(Bucket=bucket)
        break
    except EndpointConnectionError:
        time.sleep(1)
s3.put_bucket_versioning(Bucket=bucket,VersioningConfiguration={"Status":"Enabled"})
version=s3.put_object(Bucket=bucket,Key=key,Body=model)["VersionId"]
assert version and version!="null"
s3.put_object(Bucket=bucket,Key=key,Body=b"deliberate test of version pinning")
assert s3.get_object(Bucket=bucket,Key=key)["Body"].read()!=model
data=s3.get_object(Bucket=bucket,Key=key,VersionId=version)["Body"].read()
assert hashlib.sha256(data).hexdigest()==sha
s3.put_object(Bucket=bucket,Key=key,Body=model)
Path("/stage/spring.onnx").write_bytes(data)
print(json.dumps(dict(backend="Moto local S3",version_id=version,key=key,sha256=sha,latest_bypassed=True),indent=2))
