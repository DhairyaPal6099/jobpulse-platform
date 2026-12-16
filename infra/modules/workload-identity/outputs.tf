output "client_id" {
  description = "Goes in the service account's azure.workload.identity/client-id annotation."
  value       = azurerm_user_assigned_identity.this.client_id
}

output "principal_id" {
  value = azurerm_user_assigned_identity.this.principal_id
}
