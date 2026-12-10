# Storage: EBS and S3

Domain: resilient

## EBS Volumes

An Elastic Block Store volume is a network disk attached to one instance in one AZ (io1/io2 support multi-attach in
limited cases). gp3 is the general-purpose SSD type: a baseline of 3,000 IOPS and 125 MB/s, each raised independently
of size. Snapshots are incremental copies stored in S3 by AWS; they are how you back up a volume, copy it to another
AZ or Region, and create new volumes from it. A volume cannot move between AZs except through a snapshot.

## S3 Buckets and Policies

S3 stores objects in buckets, with 99.999999999% (eleven nines) designed durability by keeping copies across at least
three AZs (except the One Zone classes). Storage classes trade price for access: Standard, Intelligent-Tiering,
Standard-IA, One Zone-IA, Glacier Instant Retrieval, Glacier Flexible Retrieval and Glacier Deep Archive. Lifecycle
rules move or expire objects by age. Versioning keeps every version of an object; with MFA delete or Object Lock it
protects against deletion.

Block storage for one instance: EBS. Shared POSIX file system across instances or AZs: EFS. Objects at any scale,
static websites, data lakes, backups: S3. Cheapest long-term archive with hours to retrieve: Glacier Deep Archive.

## This Cluster

LiteLLM's Postgres (`litellm/deploy/litellm-db.yaml`) keeps its data on a 1 GiB gp3 volume through the StorageClass
`gp3` (`platform/storage-class.yaml`, the EBS CSI driver). The StatefulSet is marked not safe to evict because the
volume is tied to one AZ: a pod rescheduled to another AZ could not attach it. Every volume is tagged with the
cluster's name, and `platform/sweep-ebs-volumes.sh` deletes left-over volumes after a destroy, because an
unattached volume still bills. The diagram flags those as unattached.

The `s3-storage` service streams FlixTube's videos from an S3 bucket, and Terraform keeps its state in S3 with a lock
file. The tutor's history is dumped to S3 before a destroy, so it survives the cluster.
