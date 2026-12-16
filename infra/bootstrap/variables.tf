variable "location" {
  description = "Azure region for the state storage account."
  type        = string
  default     = "eastus2"
}

variable "github_repository" {
  description = "GitHub repository (owner/name) allowed to log in through OIDC."
  type        = string
  default     = "DhairyaPal6099/jobpulse-platform"
}
