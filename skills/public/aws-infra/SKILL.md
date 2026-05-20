---
name: aws-infra
description: >
  Review AWS infrastructure code and configurations for production readiness. Use this skill
  when reviewing CloudFormation, CDK, Terraform for AWS, or IAM policies. Also trigger when
  discussing EC2, ECS, Lambda, RDS, S3, SQS, or other AWS services configuration, or when
  the user asks about AWS best practices, cost optimization, or security hardening.
---

# AWS Infrastructure Review Skill

Production readiness review for AWS infrastructure and configurations.

---

## Scope

- IAM policies and roles
- VPC and networking
- Compute (EC2, ECS, Lambda)
- Storage (S3, EBS, EFS)
- Database (RDS, DynamoDB, DocumentDB)
- Messaging (SQS, SNS, EventBridge)
- Secrets and configuration
- Monitoring and alerting

---

## Security Checklist

### 1. IAM

**Principle of Least Privilege:**
```json
// ❌ Bad: overly permissive
{
  "Effect": "Allow",
  "Action": "s3:*",
  "Resource": "*"
}

// ✅ Good: specific actions and resources
{
  "Effect": "Allow",
  "Action": ["s3:GetObject", "s3:PutObject"],
  "Resource": "arn:aws:s3:::my-bucket/uploads/*"
}
```

**Common Issues:**
- `*` in Action or Resource without justification
- Missing condition keys where applicable
- Service accounts with console access
- Long-lived access keys instead of IAM roles

**Role Trust Policies:**
```json
// Check who can assume the role
{
  "Principal": {
    "Service": "ecs-tasks.amazonaws.com"  // ✅ Specific service
  },
  "Condition": {
    "ArnLike": {
      "aws:SourceArn": "arn:aws:ecs:region:account:*"
    }
  }
}
```

### 2. Network Security

**Security Groups:**
```hcl
// ❌ Bad: open to world
ingress {
  from_port   = 22
  to_port     = 22
  protocol    = "tcp"
  cidr_blocks = ["0.0.0.0/0"]
}

// ✅ Good: restricted
ingress {
  from_port       = 22
  to_port         = 22
  protocol        = "tcp"
  security_groups = [aws_security_group.bastion.id]
}
```

**VPC Design:**
- Private subnets for databases, internal services
- NAT Gateway for private subnet egress
- VPC endpoints for AWS services (S3, DynamoDB, Secrets Manager)
- No public IPs on internal services

### 3. Encryption

**At Rest:**
- S3: SSE-S3 minimum, SSE-KMS for sensitive data
- RDS: encrypted storage enabled
- EBS: encrypted volumes
- DynamoDB: encryption enabled

**In Transit:**
- ALB: HTTPS listeners only (redirect HTTP → HTTPS)
- RDS: `require_ssl` parameter
- ElastiCache: in-transit encryption enabled

**KMS Key Policies:**
- Explicit key policies over IAM alone
- Separate keys for different data classifications
- Key rotation enabled

### 4. Secrets Management

```hcl
// ❌ Bad: secrets in code/config
resource "aws_ecs_task_definition" "app" {
  container_definitions = jsonencode([{
    environment = [{
      name  = "DB_PASSWORD"
      value = "hardcoded-password"
    }]
  }])
}

// ✅ Good: Secrets Manager
resource "aws_ecs_task_definition" "app" {
  container_definitions = jsonencode([{
    secrets = [{
      name      = "DB_PASSWORD"
      valueFrom = aws_secretsmanager_secret.db_password.arn
    }]
  }])
}
```

---

## Reliability Checklist

### 1. High Availability

**Multi-AZ:**
- RDS: Multi-AZ enabled for production
- ECS: tasks spread across AZs
- ALB: cross-zone load balancing
- Auto Scaling: min 2 instances

```hcl
resource "aws_autoscaling_group" "app" {
  min_size         = 2
  max_size         = 10
  desired_capacity = 2
  
  # Spread across AZs
  vpc_zone_identifier = [
    aws_subnet.private_a.id,
    aws_subnet.private_b.id,
  ]
}
```

### 2. Backups

**RDS:**
```hcl
resource "aws_db_instance" "main" {
  backup_retention_period = 7
  backup_window          = "03:00-04:00"
  delete_protection      = true
  skip_final_snapshot    = false
}
```

**DynamoDB:**
- Point-in-time recovery enabled
- On-demand backups for compliance

**S3:**
- Versioning enabled for critical buckets
- Lifecycle rules for cost management

### 3. Health Checks

**ALB:**
```hcl
resource "aws_lb_target_group" "app" {
  health_check {
    path                = "/health"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    timeout             = 5
    interval            = 30
    matcher             = "200"
  }
}
```

**ECS:**
- Health check grace period for slow-starting apps
- Container health checks in task definition

---

## Cost Optimization

### 1. Right-Sizing

- Review CloudWatch metrics before sizing
- Use Compute Optimizer recommendations
- Reserved Instances / Savings Plans for stable workloads

### 2. Common Waste

- Unused EBS volumes
- Idle NAT Gateways
- Over-provisioned RDS instances
- Unattached Elastic IPs
- Old AMI/snapshot retention

### 3. Cost-Aware Patterns

```hcl
// Spot instances for non-critical workloads
resource "aws_autoscaling_group" "workers" {
  mixed_instances_policy {
    instances_distribution {
      spot_allocation_strategy = "capacity-optimized"
      on_demand_percentage_above_base_capacity = 25
    }
  }
}

// S3 lifecycle rules
resource "aws_s3_bucket_lifecycle_configuration" "logs" {
  rule {
    id     = "archive-old-logs"
    status = "Enabled"
    
    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }
    
    transition {
      days          = 90
      storage_class = "GLACIER"
    }
  }
}
```

---

## Monitoring & Alerting

### Required Alarms

**Application:**
- ALB 5XX rate > threshold
- Target group unhealthy hosts
- ECS service running tasks < desired

**Database:**
- RDS CPU > 80% sustained
- RDS free storage < 20%
- RDS connection count near max

**Lambda:**
- Error rate > threshold
- Throttles > 0
- Duration approaching timeout

**Cost:**
- Budget exceeded threshold
- Anomaly detection alerts

### Logging

- CloudWatch Logs with retention policy
- VPC Flow Logs for network debugging
- CloudTrail for API audit

---

## Review Output Format

### 🔴 Security Blocking
- IAM `*` permissions without justification
- Secrets in plaintext
- Security groups open to 0.0.0.0/0
- No encryption at rest

### 🟡 Reliability/Cost Suggestions
- Single-AZ deployment
- Missing health checks
- No backup retention
- Over-provisioned resources

### 🟢 Positives
- Proper IAM boundaries
- Multi-AZ with auto-scaling
- Encryption enabled
- Cost optimization applied

---

## Quick Reference

| Service | Minimum Production Config |
|---------|--------------------------|
| RDS | Multi-AZ, encryption, 7-day backups, deletion protection |
| S3 | Versioning, encryption, lifecycle rules, block public access |
| ECS | Multi-AZ, health checks, auto-scaling, secrets from SSM/SM |
| Lambda | VPC if DB access, timeout < SQS visibility, DLQ configured |
| ALB | HTTPS only, WAF if public, access logs enabled |
