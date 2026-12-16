output "resource_group_name" {
  value = azurerm_resource_group.this.name
}

output "aks_name" {
  value = module.aks.name
}

output "acr_login_server" {
  value = module.acr.login_server
}

output "key_vault_name" {
  value = module.key_vault.name
}

output "key_vault_uri" {
  value = module.key_vault.uri
}

output "kafka_bootstrap_server" {
  value = module.event_hubs.kafka_bootstrap_server
}

output "postgres_fqdn" {
  value = module.postgres.fqdn
}

output "workload_identity_client_ids" {
  description = "Service account name to client ID. These go into the Helm values for each service."
  value       = { for sa, wi in module.workload_identity : sa => wi.client_id }
}
