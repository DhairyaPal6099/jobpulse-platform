output "id" {
  value = azurerm_key_vault.this.id
}

output "name" {
  value = azurerm_key_vault.this.name
}

output "uri" {
  value = azurerm_key_vault.this.vault_uri
}

output "deployer_role_assignment_id" {
  description = "Depend on this before writing secrets, so the role has been granted first."
  value       = azurerm_role_assignment.deployer_secrets_officer.id
}
