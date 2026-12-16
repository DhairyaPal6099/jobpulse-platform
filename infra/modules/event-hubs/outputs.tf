output "namespace_id" {
  value = azurerm_eventhub_namespace.this.id
}

output "namespace_name" {
  value = azurerm_eventhub_namespace.this.name
}

output "event_hub_ids" {
  description = "Map of event hub name to ID, for scoping role assignments to a single topic."
  value       = { for k, h in azurerm_eventhub.this : k => h.id }
}

output "kafka_bootstrap_server" {
  description = "Kafka endpoint clients connect to (port 9093, SASL_SSL)."
  value       = "${azurerm_eventhub_namespace.this.name}.servicebus.windows.net:9093"
}
