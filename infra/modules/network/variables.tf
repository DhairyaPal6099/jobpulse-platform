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

variable "address_space" {
  description = "VNet CIDR. Must be a /16 so the subnet maths in main.tf works."
  type        = string
  default     = "10.10.0.0/16"

  validation {
    condition     = can(cidrhost(var.address_space, 0)) && endswith(var.address_space, "/16")
    error_message = "address_space must be a valid /16 CIDR."
  }
}

variable "enable_private_endpoints" {
  description = "Create Private Link DNS zones for Key Vault, ACR and Event Hubs."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
