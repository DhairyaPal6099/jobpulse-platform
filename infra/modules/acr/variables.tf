variable "name" {
  description = "Base name used in resource names, e.g. jobpulse-dev."
  type        = string
}

variable "suffix" {
  description = "Random suffix that keeps the globally unique registry name unique."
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

variable "sku" {
  description = "Basic, Standard or Premium. Private endpoints need Premium."
  type        = string
  default     = "Basic"

  validation {
    condition     = contains(["Basic", "Standard", "Premium"], var.sku)
    error_message = "sku must be Basic, Standard or Premium."
  }
}

variable "private_endpoint" {
  description = "Subnet and Private DNS zone for a private endpoint. Null keeps the registry public."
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
