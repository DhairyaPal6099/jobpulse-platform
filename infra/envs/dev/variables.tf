variable "location" {
  description = "Azure region. Pick one where your subscription has vCPU quota for B-series VMs."
  type        = string
  default     = "eastus2"
}

variable "owner" {
  description = "Value of the owner tag."
  type        = string
  default     = "platform-team"
}

variable "api_server_authorized_ip_ranges" {
  description = "Your public IP as a /32, so only you can reach the Kubernetes API. Set it in a *.local.tfvars file."
  type        = list(string)
  default     = []
}

variable "alert_emails" {
  description = "Budget alert recipients. Set it in a *.local.tfvars file so emails stay out of git."
  type        = list(string)
  default     = []
}
