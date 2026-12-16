variable "name" {
  description = "Base name used in resource names, e.g. jobpulse-dev."
  type        = string
}

variable "suffix" {
  description = "Random suffix that keeps the globally unique namespace name unique."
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

variable "capacity" {
  description = "Throughput units. Each one bills hourly, even when idle."
  type        = number
  default     = 1
}

variable "local_authentication_enabled" {
  description = "Allow shared access key (SAS) auth. Keep false so only Entra ID identities can connect."
  type        = bool
  default     = false
}

variable "event_hubs" {
  description = "Event hubs (Kafka topics) to create, keyed by name."
  type = map(object({
    partition_count        = number
    message_retention_days = number
    consumer_groups        = list(string)
  }))
}

variable "private_endpoint" {
  description = "Subnet and Private DNS zone for a private endpoint. Null keeps the namespace public."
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
