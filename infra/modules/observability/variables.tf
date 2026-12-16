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

variable "resource_group_id" {
  description = "Resource group the budget watches."
  type        = string
}

variable "retention_in_days" {
  description = "Log retention. 30 days is included in the ingestion price."
  type        = number
  default     = 30
}

variable "daily_quota_gb" {
  description = "Daily ingestion cap in GB. -1 means unlimited."
  type        = number
  default     = 0.5
}

variable "alert_emails" {
  description = "Who gets budget and platform alerts. Empty list skips the action group and budget."
  type        = list(string)
  default     = []
}

variable "monthly_budget" {
  description = "Monthly budget for the resource group, in the billing currency."
  type        = number
  default     = 20
}

variable "budget_start_date" {
  description = "First day of a month, in RFC3339 format, e.g. 2026-12-01T00:00:00Z."
  type        = string
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
