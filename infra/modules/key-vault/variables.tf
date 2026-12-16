variable "name" {
  description = "Base name used in resource names, e.g. jobpulse-dev."
  type        = string
}

variable "suffix" {
  description = "Random suffix that keeps the globally unique vault name unique."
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

variable "soft_delete_retention_days" {
  description = "Days a deleted vault stays recoverable (7-90)."
  type        = number
  default     = 7
}

variable "purge_protection_enabled" {
  description = "Prevents permanent deletion during the retention period. Keep false in dev so terraform destroy fully cleans up."
  type        = bool
  default     = false
}

variable "private_endpoint" {
  description = "Subnet and Private DNS zone for a private endpoint. Null keeps the vault public."
  type = object({
    subnet_id           = string
    private_dns_zone_id = string
  })
  default = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
