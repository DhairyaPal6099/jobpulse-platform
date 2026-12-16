variable "name" {
  description = "Base name used in resource names, e.g. jobpulse-dev."
  type        = string
}

variable "suffix" {
  description = "Random suffix that keeps the globally unique server name unique."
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
  description = "Delegated subnet for VNet integration."
  type        = string
}

variable "private_dns_zone_id" {
  description = "Private DNS zone ending in postgres.database.azure.com."
  type        = string
}

variable "key_vault_id" {
  description = "Key Vault that stores the admin password."
  type        = string
}

variable "postgres_version" {
  description = "PostgreSQL major version."
  type        = string
  default     = "16"
}

variable "sku_name" {
  description = "B_Standard_B1ms is included in the Azure free account (750 hours/month for 12 months)."
  type        = string
  default     = "B_Standard_B1ms"
}

variable "storage_mb" {
  description = "Storage size in MB. 32768 is the minimum and is free-account eligible."
  type        = number
  default     = 32768
}

variable "zone" {
  description = "Availability zone for the primary server. Null lets Azure choose."
  type        = string
  default     = null
}

variable "backup_retention_days" {
  description = "Point-in-time restore window (7-35 days)."
  type        = number
  default     = 7
}

variable "geo_redundant_backup_enabled" {
  description = "Copy backups to the paired region."
  type        = bool
  default     = false
}

variable "high_availability" {
  description = "Zone-redundant standby replica. Not supported on Burstable SKUs, and doubles the cost."
  type        = bool
  default     = false
}

variable "databases" {
  description = "Databases to create on the server."
  type        = list(string)
  default     = ["jobpulse"]
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
