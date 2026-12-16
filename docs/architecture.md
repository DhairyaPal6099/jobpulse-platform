# Architecture

## Services

| Service | Type | Consumes | Produces | Azure permissions |
|---|---|---|---|---|
| `ingestion-svc` | CronJob | Public job APIs | `job-postings-raw` | Event Hubs Data Sender on `job-postings-raw` |
| `parser-worker` | Deployment, KEDA-scaled on consumer lag | `job-postings-raw` | `job-postings-parsed`, Postgres rows | Receiver on raw, Sender on parsed, Key Vault Secrets User |
| `notifier-svc` | Deployment | `job-postings-parsed` | Alerts | Event Hubs Data Receiver on `job-postings-parsed` |
| `tracker-api` | Deployment + HPA | HTTP | Postgres rows | Key Vault Secrets User |
| `web` | Deployment | HTTP | - | none |

Each service has its own Kubernetes service account and its own Entra managed identity, linked by
a federated credential. Role assignments are scoped to the single topic or vault the service
uses, so a compromised parser can't publish to topics it doesn't own.

## Azure resources (dev)

```mermaid
flowchart TB
    subgraph rg[rg-jobpulse-dev]
        subgraph vnet[vnet-jobpulse-dev 10.10.0.0/16]
            SAKS[snet-aks /20]
            SPG[snet-postgres /24<br/>delegated]
            SPE[snet-private-endpoints /24]
        end
        AKS[aks-jobpulse-dev<br/>CNI Overlay + Cilium]
        ACR[ACR Basic]
        KV[Key Vault<br/>RBAC mode]
        EH[Event Hubs Standard<br/>Kafka endpoint]
        PG[PostgreSQL Flexible<br/>B1ms, private only]
        LAW[Log Analytics<br/>0.5 GB/day cap]
        BUD[Budget + action group]
        MI[4 × managed identities<br/>+ federated credentials]
    end

    AKS --- SAKS
    PG --- SPG
    AKS -->|AcrPull, kubelet identity| ACR
    MI -->|scoped roles| EH
    MI -->|Secrets User| KV
```

## Key decisions

**One stack, thin environment roots.** `stacks/platform` contains the whole architecture;
`envs/dev` and `envs/prod` only set inputs. Environments can't drift structurally, and comparing
the two `main.tf` files shows exactly what changes between dev and production.

**Kafka protocol everywhere.** Services use a standard Kafka client. Locally the broker is Redpanda;
in Azure it's the Event Hubs Kafka endpoint (Standard tier is the cheapest tier that has it), with
OAuth through Workload Identity instead of connection strings.

**No long-lived credentials.** GitHub Actions logs in to Azure through OIDC federation, pods use
Workload Identity, nodes pull images with their kubelet identity, and the state storage account
has shared keys disabled. The only generated secret (the Postgres admin password) lives in Key Vault.

**CNI Overlay + Cilium.** Pod IPs come from an overlay range, so the node subnet stays small and
the VNet design doesn't have to plan for pod counts. Cilium enforces Kubernetes NetworkPolicy.

**Cost.** dev is sized to fit free-trial vCPU quotas and is destroyed after each test session.
Budget alerts and a Log Analytics ingestion cap are part of the code, not an afterthought.

## Security scanning exceptions

Checkov runs on every PR and fails the build on any finding not listed in
[`infra/.checkov.yaml`](../infra/.checkov.yaml). Each exception there has a written reason; most
are settings that prod enables through variables but a static scan of the modules can't see.
