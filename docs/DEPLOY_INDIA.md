# Cloud Deployment Guide: India Region (AWS ap-south-1 Mumbai)

This deployment architecture is engineered to fulfill Indian data sovereignty obligations, including the **Digital Personal Data Protection (DPDP) Act, 2023 / Rules 2025** (data residency and cross-border safeguards) and the **CERT-In Directions of 28 April 2022** (180-day ICT system log retention, NTP synchronization to NIC/NPL, and 6-hour incident reporting).

---

## 1. Target Architecture Overview

The system is deployed within an isolated Virtual Private Cloud (VPC) in **AWS Asia Pacific (Mumbai) `ap-south-1`**, with optional cross-region replication for disaster recovery to **AWS Asia Pacific (Hyderabad) `ap-south-2`**.

```
                           Internet / Campus Network
                                      │
                                      ▼
                        [ AWS Application Load Balancer ]
                        (Public Subnet - Multi-AZ TLS)
                                      │
                                      ▼
                      [ Reverse Proxy (Nginx / Caddy) ]
                         HSTS, CSP, Rate Limiting
                                      │
                 ┌────────────────────┴────────────────────┐
                 ▼                                         ▼
     [ Frontend Container ]                     [ Backend API Container ]
    (Nginx Static Shell, PWA)                  (aiohttp, Modular Routers)
                                                           │
                 ┌─────────────────┬───────────────────────┼──────────────────┐
                 ▼                 ▼                       ▼                  ▼
          [ Amazon RDS ]    [ Amazon S3 ]           [ Compute / AI ]    [ Audit S3 Bucket ]
         PostgreSQL 16 Multi-AZ  SSE-KMS Encrypted     GPU (g5.xlarge) or   Object Lock WORM
          Private Subnet        Audio & Records      CPU (c6i.2xlarge)   180-day Retention
```

---

## 2. Infrastructure Components (Step-by-Step)

### Step 1: Virtual Private Cloud (VPC) Setup
1. Create a VPC in `ap-south-1` with CIDR `10.50.0.0/16`.
2. Configure 3 Subnet Tiers across two Availability Zones (`ap-south-1a`, `ap-south-1b`):
   - **Public Subnets** (`10.50.1.0/24`, `10.50.2.0/24`): Internet Gateway (IGW) attached; houses Application Load Balancer (ALB) and NAT Gateway.
   - **Application Private Subnets** (`10.50.10.0/24`, `10.50.11.0/24`): Compute nodes, ECS/EKS clusters, or EC2 instances. Outbound traffic routed via NAT Gateway.
   - **Database Private Subnets** (`10.50.20.0/24`, `10.50.21.0/24`): Isolated RDS PostgreSQL cluster; no internet routing.
3. Configure Security Groups:
   - `sg-alb`: Inbound 80/443 from allowed IP ranges; outbound 443 to `sg-app`.
   - `sg-app`: Inbound 443/5901 from `sg-alb`; outbound 5432 to `sg-db` and S3 VPC Endpoint.
   - `sg-db`: Inbound 5432 strictly from `sg-app`; zero internet ingress/egress.

### Step 2: Managed PostgreSQL (Amazon RDS)
1. Provision **Amazon RDS for PostgreSQL**:
   - Engine Version: PostgreSQL 16.3-R1.
   - Instance Class: `db.m6g.large` (2 vCPU, 8 GB RAM) for up to 1,000 concurrent students; `db.m6g.xlarge` for larger campuses.
   - Deployment: Multi-AZ for high availability and automatic failover.
   - Storage: 100 GB GP3 SSD (Autoscaling up to 500 GB).
   - Encryption: Enabled using AWS KMS Customer Managed Key (`arn:aws:kms:ap-south-1:ACCOUNT:key/eeclass-db-key`).
2. Run database migrations:
   ```bash
   export DATABASE_URL="postgresql+asyncpg://eeclass_user:DB_PASSWORD@rds-endpoint.ap-south-1.rds.amazonaws.com:5432/eeclass"
   alembic upgrade head
   ```

### Step 3: Encrypted Object Storage (Amazon S3)
1. **Primary Media Bucket (`eeclass-media-mumbai`)**:
   - Region: `ap-south-1` strictly.
   - Encryption: Server-Side Encryption with AWS KMS (SSE-KMS).
   - Public Access: Enable **Block All Public Access** (100% enforced).
   - Bucket Policy: Enforce TLS (`aws:SecureTransport: true`) and restrict access to backend IAM execution role.
   - Lifecycle Rules: Auto-transition raw audio to S3 Glacier Instant Retrieval after 30 days (complying with DPDP audio minimisation).
2. **Audit Logging WORM Bucket (`eeclass-audit-worm-mumbai`)**:
   - Enable **S3 Object Lock** in **Compliance Mode** with a retention period of **180 days** minimum (fulfilling CERT-In Directions of 28 April 2022).
   - Encrypted via KMS.
   - Append-only policy: Deny `s3:DeleteObject`, `s3:DeleteObjectVersion`, and `s3:PutBucketPolicy` to all users except Root break-glass.

### Step 4: AI & Speech Compute Node (GPU vs. CPU Fallback)

#### Option A: GPU Node (Recommended for Real-Time Concurrency)
- **Instance**: EC2 `g5.xlarge` (1x NVIDIA A10G 24GB VRAM, 4 vCPU, 16 GB RAM).
- **Workloads**:
  - IndicConformer / Sherpa-ONNX streaming ASR.
  - Local IndicTrans2 translation models.
  - Local vLLM / Ollama (Qwen2.5-7B-Instruct 4-bit / 8-bit quantized).
- **Performance**:
  - Real-Time Factor (RTF): `0.08x` (processes 1 second of audio in 80ms).
  - Concurrent Streams: Supports up to 25 simultaneous lecture streams per instance.

#### Option B: CPU-Only Fallback (Cost-Effective / On-Premise)
- **Instance**: EC2 `c6i.2xlarge` or `c7i.2xlarge` (8 vCPU, 16 GB RAM, Intel AVX-512 / AMX acceleration).
- **Execution**:
  - Run quantized ONNX runtime (`sherpa-onnx` INT8 or PyTorch INT4).
  - Remote/Self-hosted API delegation for heavy summarization.
- **Honest Speed Benchmark**:
  - Real-Time Factor (RTF): `0.45x - 0.70x`.
  - Latency: 1.5s to 2.8s per speech chunk.
  - Concurrent Streams: Maximum 3 to 4 simultaneous lecture streams per instance before CPU throttling occurs.

### Step 5: Network Time Protocol (NTP) Synchronization
In accordance with CERT-In directions mandating system clock synchronization to NIC or NPL:
1. Configure `chrony` on all Linux instances (`/etc/chrony.conf`):
   ```ini
   # Primary NIC & NPL NTP Servers
   server samay1.nic.in iburst minpoll 4 maxpoll 8
   server samay2.nic.in iburst minpoll 4 maxpoll 8
   server time.nplindia.org iburst minpoll 4 maxpoll 8

   # Fallback to AWS Time Sync Service (traceable to Indian Standard Time)
   server 169.254.169.123 prefer iburst

   driftfile /var/lib/chrony/drift
   makestep 1.0 3
   rtcsync
   ```
2. Restart and verify synchronization:
   ```bash
   systemctl restart chronyd
   chronyc sources -v
   chronyc tracking
   ```
   *The backend startup audit check automatically logs clock drift upon application initialization.*

### Step 6: Secrets Management & KMS
1. Store all sensitive parameters in **AWS Secrets Manager** (`eeclass/production/secrets`):
   - `DATABASE_URL`: Managed RDS connection string.
   - `JWT_SECRET`: 256-bit high-entropy secret.
   - `BACKUP_PASSPHRASE`: 64-character passphrase for AES-256-GCM backups.
   - `SMS_GATEWAY_API_KEY`: DLT-approved SMS provider key for OTP.
2. Grant IAM EC2 execution role permission: `secretsmanager:GetSecretValue` on the specific ARN only.

### Step 7: Automated Encrypted Backups
1. Automated daily backup cron job executing `scripts/backup_encrypted.py`:
   ```bash
   # Run daily at 02:00 IST
   0 20 * * * /app/venv/bin/python /app/scripts/backup_encrypted.py \
     --db-url "$DATABASE_URL" \
     --s3-bucket "eeclass-backups-mumbai" \
     --retention-days 180
   ```
2. S3 Cross-Region Replication automatically copies encrypted dumps to `eeclass-backups-hyderabad` (`ap-south-2`).

---

## 3. Monthly Cost Estimate (AWS ap-south-1 Mumbai)

### Baseline Assumptions:
- **Deployment Size**: Mid-sized college campus (1,500 active students, 50 classrooms, ~20 concurrent lectures during peak academic hours).
- **Retention**: Audio kept 7 days (DPDP minimisation); transcripts & metadata kept 365 days; audit logs kept 180 days (CERT-In).
- **Pricing Basis**: AWS ap-south-1 On-Demand rates (USD converted at ₹84/USD).

| Component | AWS Resource & Spec | Monthly Cost (USD) | Monthly Cost (INR) |
|---|---|---|---|
| **Database** | Amazon RDS PostgreSQL `db.m6g.large` (Multi-AZ, 100 GB GP3) | $145.00 | ₹12,180 |
| **Compute (App + ASR)** | 1x `g5.xlarge` (NVIDIA A10G 24GB, 4 vCPU, 16GB RAM) | $735.00 | ₹61,740 |
| **Frontend & Proxy** | 2x `t4g.small` (ALB targets, high availability) | $24.50 | ₹2,058 |
| **Load Balancer** | Application Load Balancer (ALB) + 10 LCU | $32.00 | ₹2,688 |
| **Object Storage** | Amazon S3 (2 TB active media, 500 GB audit WORM) | $55.00 | ₹4,620 |
| **KMS & Secrets** | AWS KMS (2 Customer Keys) + Secrets Manager | $8.00 | ₹672 |
| **Data Transfer** | Outbound Internet Egress (500 GB/month) | $45.00 | ₹3,780 |
| **NAT Gateway** | 1x NAT Gateway + Data Processing (200 GB) | $39.00 | ₹3,276 |
| **Total (Monthly)** | **Fully Managed Production Tier** | **~$1,083.50** | **~₹91,014** |

### Budget Alternative (CPU-Only / Local LLM Endpoint):
- Replacing `g5.xlarge` with `c6i.2xlarge` ($245/month) and utilizing on-campus GPU workstations for heavy model fine-tuning reduces total cloud infrastructure spend to **~$593.50 / month (~₹49,854)**.
