variable "location" {
  description = "Azure region. Must support availability zones."
  type        = string
  default     = "eastus2"
}

variable "owner" {
  description = "Value of the owner tag."
  type        = string
  default     = "platform-team"
}

variable "aks_admin_group_object_ids" {
  description = "Entra groups that get cluster admin."
  type        = list(string)
  default     = []
}

variable "api_server_authorized_ip_ranges" {
  description = "Corporate egress / CI runner CIDRs allowed to reach the Kubernetes API."
  type        = list(string)
  default     = []
}

variable "alert_emails" {
  description = "Budget and platform alert recipients."
  type        = list(string)
  default     = []
}
