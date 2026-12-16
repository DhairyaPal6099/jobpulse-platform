variable "name" {
  description = "Base name used in resource names, e.g. jobpulse-dev."
  type        = string
}

variable "location" {
  description = "Azure region."
  type        = string
}

variable "resource_group_name" {
  description = "Resource group to deploy into."
  type        = string
}

variable "subnet_id" {
  description = "Subnet for the cluster nodes."
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes minor version, e.g. 1.33. Null means the AKS default."
  type        = string
  default     = null
}

variable "sku_tier" {
  description = "Free (no uptime SLA) or Standard (financially backed SLA)."
  type        = string
  default     = "Free"

  validation {
    condition     = contains(["Free", "Standard"], var.sku_tier)
    error_message = "sku_tier must be Free or Standard."
  }
}

variable "zones" {
  description = "Availability zones for node pools. Empty list means no zone pinning."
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
  description = "Optional user node pool for application workloads. Null means apps run on the system pool."
  type = object({
    vm_size   = string
    min_count = number
    max_count = number
    spot      = bool
  })
  default = null
}

variable "entra_rbac_enabled" {
  description = "Use Entra ID + Azure RBAC for cluster access and disable local accounts."
  type        = bool
  default     = false
}

variable "admin_group_object_ids" {
  description = "Entra group object IDs that get cluster admin when entra_rbac_enabled is true."
  type        = list(string)
  default     = []
}

variable "api_server_authorized_ip_ranges" {
  description = "CIDRs allowed to reach the API server. Empty list leaves it open."
  type        = list(string)
  default     = []
}

variable "log_analytics_workspace_id" {
  description = "Enables Container Insights when set."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
