# ---- General -------------------------------------------------------------------------------

variable "environment" {
  description = "Environment name, e.g. dev or prod."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]{2,8}$", var.environment))
    error_message = "environment must be 2-8 lowercase letters or digits."
  }
}

variable "location" {
  description = "Azure region."
  type        = string
}

variable "owner" {
  description = "Value of the owner tag."
  type        = string
}

variable "extra_tags" {
  description = "Additional tags merged into the standard set."
  type        = map(string)
  default     = {}
}

variable "app_namespace" {
  description = "Kubernetes namespace the JobPulse services run in."
  type        = string
  default     = "jobpulse"
}

# ---- Network -------------------------------------------------------------------------------

variable "address_space" {
  description = "VNet CIDR (/16)."
  type        = string
  default     = "10.10.0.0/16"
}

variable "enable_private_endpoints" {
  description = "Put Key Vault, ACR and Event Hubs behind private endpoints. Each endpoint bills hourly."
  type        = bool
  default     = false
}

# ---- AKS -----------------------------------------------------------------------------------

variable "kubernetes_version" {
  description = "Kubernetes minor version. Null means the AKS default."
  type        = string
  default     = null
}

variable "aks_sku_tier" {
  description = "Free or Standard (uptime SLA, billed hourly)."
  type        = string
  default     = "Free"
}

variable "zones" {
  description = "Availability zones for node pools."
  type        = list(string)
  default     = []
}

variable "system_pool" {
  description = "System node pool sizing."
  type = object({
    vm_size              = string
    min_count            = number
    max_count            = number
    critical_addons_only = bool
  })
}

variable "workload_pool" {
  description = "Optional user node pool. Null means apps share the system pool."
  type = object({
    vm_size   = string
    min_count = number
    max_count = number
    spot      = bool
  })
  default = null
}

variable "aks_entra_rbac_enabled" {
  description = "Entra ID + Azure RBAC for cluster access, local accounts disabled."
  type        = bool
  default     = false
}

variable "aks_admin_group_object_ids" {
  description = "Entra groups that get cluster admin."
  type        = list(string)
  default     = []
}

variable "api_server_authorized_ip_ranges" {
  description = "CIDRs allowed to reach the Kubernetes API server."
  type        = list(string)
  default     = []
}

variable "enable_container_insights" {
  description = "Send container logs and metrics to Log Analytics (billed per GB ingested)."
  type        = bool
  default     = false
}

# ---- Registry, secrets, messaging ----------------------------------------------------------

variable "acr_sku" {
  description = "Container registry tier."
  type        = string
  default     = "Basic"

  validation {
    condition     = !var.enable_private_endpoints || var.acr_sku == "Premium"
    error_message = "Private endpoints for ACR require acr_sku = \"Premium\"."
  }
}

variable "key_vault_purge_protection" {
  description = "Block permanent deletion of the vault. Keep false where you need terraform destroy to fully clean up."
  type        = bool
  default     = false
}

variable "event_hub_capacity" {
  description = "Event Hubs throughput units."
  type        = number
  default     = 1
}

variable "event_hub_partitions" {
  description = "Partitions per topic. This caps how many consumers can read in parallel, and can't be lowered later."
  type        = number
  default     = 2
}

# ---- PostgreSQL ----------------------------------------------------------------------------

variable "postgres_sku_name" {
  description = "PostgreSQL Flexible Server SKU."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "postgres_zone" {
  description = "Availability zone for the primary server."
  type        = string
  default     = null
}

variable "postgres_high_availability" {
  description = "Zone-redundant standby. Requires a General Purpose or Memory Optimized SKU."
  type        = bool
  default     = false

  validation {
    condition     = !var.postgres_high_availability || !startswith(var.postgres_sku_name, "B_")
    error_message = "High availability is not available on Burstable (B_) SKUs."
  }
}

variable "postgres_backup_retention_days" {
  description = "Point-in-time restore window."
  type        = number
  default     = 7
}

variable "postgres_geo_redundant_backup" {
  description = "Copy backups to the paired region."
  type        = bool
  default     = false
}

# ---- Cost & alerting -----------------------------------------------------------------------

variable "log_daily_quota_gb" {
  description = "Daily Log Analytics ingestion cap. -1 means unlimited."
  type        = number
  default     = 0.5
}

variable "alert_emails" {
  description = "Recipients for budget alerts. Empty list skips the budget."
  type        = list(string)
  default     = []
}

variable "monthly_budget" {
  description = "Monthly budget for the resource group."
  type        = number
  default     = 20
}
