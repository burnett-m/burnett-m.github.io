import boto3
from botocore.exceptions import ClientError

# Regions to scan
REGIONS = [
    "us-west-2",
]

DRY_RUN = False  # Set to False to actually delete

for region in REGIONS:
    print(f"\nScanning {region}...")

    batch = boto3.client("batch", region_name=region)

    paginator = batch.get_paginator("describe_compute_environments")

    for page in paginator.paginate():
        for ce in page["computeEnvironments"]:

            name = ce["computeEnvironmentName"]
            arn = ce["computeEnvironmentArn"]
            state = ce["state"]
            status = ce["status"]

            if state != "DISABLED":
                continue

            if DRY_RUN:
                print(f"[DRY RUN] Would delete {name} ({status})")
                continue

            try:
                print(f"Deleting {name}...")
                batch.delete_compute_environment(
                    computeEnvironment=arn
                )
                print("  ✓ Deleted")
            except ClientError as e:
                print(
                    f"  ✗ Failed: "
                    f"{e.response['Error']['Code']} - "
                    f"{e.response['Error']['Message']}"
                )