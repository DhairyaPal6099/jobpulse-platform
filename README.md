# JobPulse Platform

An event-driven job hunting platform built the way enterprise platform teams build things:
**Terraform-provisioned Azure infrastructure, microservices on Kubernetes, Helm, GitOps with Argo CD,
CI/CD with GitHub Actions, and full observability.**

It runs end to end on a laptop for free (k3d), and the same services deploy to Azure (AKS) with
one `terraform apply`. Only the backing services change between the two: Redpanda becomes Event
Hubs, in-cluster Postgres becomes Azure Database for PostgreSQL, Kubernetes Secrets become Key Vault.

> **Status:** Phase 1 (Azure infrastructure as code) is done. See the [roadmap](#roadmap).

## Architecture

```mermaid
flowchart LR
    subgraph sources[Public job APIs]
        A1[Adzuna]
        A2[USAJobs]
        A3[HN Who's Hiring]
    end

    subgraph aks[AKS / k3d: namespace jobpulse]
        ING[ingestion-svc<br/>CronJob]
        PAR[parser-worker<br/>KEDA autoscaled]
        TRK[tracker-api<br/>FastAPI]
        NOT[notifier-svc]
        WEB[web]
    end

    subgraph data[Backing services]
        K[(Kafka<br/>Event Hubs / Redpanda)]
        PG[(PostgreSQL)]
        KV[Key Vault]
    end

    subgraph obs[Observability]
        PROM[Prometheus] --> GRAF[Grafana]
        LOKI[Loki] --> GRAF
        PROM --> AM[Alertmanager]
    end

    sources --> ING -->|job-postings-raw| K
    K --> PAR -->|job-postings-parsed| K
    PAR --> PG
    K --> NOT
    WEB --> TRK --> PG
    KV -. secrets via CSI driver .-> aks
    aks -. metrics and logs .-> obs
```

More detail in [docs/architecture.md](docs/architecture.md).

## What this project demonstrates

| Area | Implementation |
|---|---|
| **Infrastructure as code** | Reusable Terraform modules, one shared stack and thin per-environment roots (`dev`, `prod`), remote state in Entra ID-only storage with blob versioning |
| **Kubernetes** | AKS with Azure CNI Overlay + Cilium network policy, autoscaled system/workload node pools, spot nodes, Azure Policy add-on |
| **Security** | Workload Identity (no secrets in pods), Key Vault + CSI driver, least-privilege RBAC per service, private endpoints in prod, VNet-integrated Postgres |
| **CI/CD** | GitHub Actions with OIDC to Azure (no stored credentials): fmt, validate, tflint, Checkov (SARIF to the Security tab), plan posted to the PR |
| **Cost control** | Budget alerts, Log Analytics daily cap, everything sized for free credits and torn down after testing |
| **Observability** | Prometheus, Grafana, Loki, Alertmanager *(phase 3)* |
| **GitOps** | Helm charts deployed by Argo CD *(phase 2)* |

## Same stack, two sizes

`infra/envs/dev` and `infra/envs/prod` call the **same** Terraform stack. Only the inputs differ:

| Setting | dev (deployed on free credits) | prod (planned in CI, never applied) |
|---|---|---|
| AKS tier | Free | Standard (uptime SLA) |
| Nodes | 1-2 × B2ms, apps share the system pool | 3-5 system + 3-10 workload × D4ds_v5, 3 zones |
| Cluster access | Local accounts, IP-restricted API | Entra ID + Azure RBAC, local accounts disabled |
| Network | Public PaaS endpoints | Private endpoints for Key Vault, ACR, Event Hubs |
| Registry | ACR Basic | ACR Premium |
| PostgreSQL | Burstable B1ms (free-account eligible) | General Purpose, zone-redundant HA, geo-redundant backups |
| Logs | In-cluster Loki, 0.5 GB/day cap | Container Insights, uncapped |

## Repository layout

```
infra/
  bootstrap/          one-time: remote state storage + GitHub OIDC identity
  modules/            network, aks, acr, key-vault, event-hubs, postgres, observability, workload-identity
  stacks/platform/    composes the modules into the full platform
  envs/dev, envs/prod thin roots: same stack, different sizing
.github/workflows/    CI pipelines
docs/                 architecture and design decisions
```

## Getting started

### Prerequisites
Terraform ≥ 1.9 and the Azure CLI. For the Kubernetes phases you'll also need Docker, kubectl, Helm and k3d.

### Deploy dev to Azure (then destroy it)
```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)

# 1. One-time: state storage and the GitHub Actions identity
cd infra/bootstrap
terraform init && terraform apply
terraform output -raw backend_config > ../envs/dev/backend.hcl

# 2. The platform
cd ../envs/dev
cp example.local.tfvars.example dev.local.tfvars   # add your IP and email
terraform init -backend-config=backend.hcl
terraform plan -var-file=dev.local.tfvars -out=tfplan
terraform apply tfplan

# 3. When you're done: everything billable goes away
terraform destroy -var-file=dev.local.tfvars
```

The dev environment bills while it exists (mainly the AKS node, Event Hubs Standard and Postgres),
so apply it, test it, and destroy it in the same sitting.

### Enable the Azure plan in CI
After the bootstrap, add the values from `terraform output github_actions_variables` as GitHub
**repository variables**. The `plan-dev` job switches itself on and posts the plan on every PR.

## Roadmap

- [x] **Phase 1:** Terraform modules, dev/prod environments, remote state, OIDC, CI checks
- [ ] **Phase 2:** Services (FastAPI), Dockerfiles, Helm charts, local k3d cluster, Argo CD
- [ ] **Phase 3:** Prometheus, Grafana dashboards, Loki, Alertmanager rules
- [ ] **Phase 4:** Image build/scan/push pipeline, GitOps promotion, KEDA autoscaling
- [ ] **Phase 5:** Load testing (k6), runbooks, demo recording
