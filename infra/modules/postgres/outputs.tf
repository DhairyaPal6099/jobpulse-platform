output "id" {
  value = azurerm_postgresql_flexible_server.this.id
}

output "fqdn" {
  value = azurerm_postgresql_flexible_server.this.fqdn
}

output "admin_password_secret_name" {
  value = azurerm_key_vault_secret.admin_password.name
}
