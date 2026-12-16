resource "azurerm_eventhub_namespace" "this" {
  name                = "evhns-${var.name}-${var.suffix}"
  location            = var.location
  resource_group_name = var.resource_group_name
  # Standard is the cheapest tier with the Kafka endpoint, which lets the same client code
  # talk to Redpanda locally and to Event Hubs in Azure.
  sku                 = "Standard"
  capacity            = var.capacity
  minimum_tls_version = "1.2"
  tags                = var.tags

  # Clients authenticate with Entra ID (Workload Identity), not shared access keys.
  local_authentication_enabled  = var.local_authentication_enabled
  public_network_access_enabled = var.private_endpoint == null
}

resource "azurerm_eventhub" "this" {
  for_each = var.event_hubs

  name              = each.key
  namespace_id      = azurerm_eventhub_namespace.this.id
  partition_count   = each.value.partition_count
  message_retention = each.value.message_retention_days
}

locals {
  consumer_groups = merge([
    for hub, cfg in var.event_hubs : {
      for cg in cfg.consumer_groups : "${hub}/${cg}" => { hub = hub, name = cg }
    }
  ]...)
}

resource "azurerm_eventhub_consumer_group" "this" {
  for_each = local.consumer_groups

  name                = each.value.name
  namespace_name      = azurerm_eventhub_namespace.this.name
  eventhub_name       = azurerm_eventhub.this[each.value.hub].name
  resource_group_name = var.resource_group_name
}

resource "azurerm_private_endpoint" "this" {
  count = var.private_endpoint == null ? 0 : 1

  name                = "pe-${azurerm_eventhub_namespace.this.name}"
  location            = var.location
  resource_group_name = var.resource_group_name
  subnet_id           = var.private_endpoint.subnet_id
  tags                = var.tags

  private_service_connection {
    name                           = "psc-eventhub"
    private_connection_resource_id = azurerm_eventhub_namespace.this.id
    subresource_names              = ["namespace"]
    is_manual_connection           = false
  }

  private_dns_zone_group {
    name                 = "default"
    private_dns_zone_ids = [var.private_endpoint.private_dns_zone_id]
  }
}
