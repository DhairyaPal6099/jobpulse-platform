output "vnet_id" {
  value = azurerm_virtual_network.this.id
}

output "aks_subnet_id" {
  value = azurerm_subnet.aks.id
}

output "postgres_subnet_id" {
  value = azurerm_subnet.postgres.id
}

output "private_endpoints_subnet_id" {
  value = azurerm_subnet.private_endpoints.id
}

output "postgres_private_dns_zone_id" {
  value = azurerm_private_dns_zone.postgres.id
}

output "private_dns_zone_ids" {
  description = "Map of keyvault/acr/eventhub to Private Link DNS zone IDs. Empty when private endpoints are disabled."
  value       = { for k, z in azurerm_private_dns_zone.private_link : k => z.id }
}
