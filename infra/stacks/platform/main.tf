# The whole JobPulse platform. Every environment (dev, prod) calls this same stack and only
# changes the inputs: same architecture, different size.

locals {
  name = "jobpulse-${var.environment}"

  tags = merge({
    project     = "jobpulse"
    environment = var.environment
    owner       = var.owner
    managed_by  = "terraform"
  }, var.extra_tags)

  pe_subnet_id = module.network.private_endpoints_subnet_id
  pe_zones     = module.network.private_dns_zone_ids

  # Kafka topics. Each service gets its own consumer group.
  event_hubs = {
    "job-postings-raw" = {
      partition_count        = var.event_hub_partitions
      message_retention_days = 1
      consumer_groups        = ["parser-worker"]
    }
    "job-postings-parsed" = {
      partition_count        = var.event_hub_partitions
      message_retention_days = 1
      consumer_groups        = ["notifier-svc"]
    }
  }
}

resource "random_string" "suffix" {
  length  = 4
  upper   = false
  special = false
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}

module "network" {
  source = "../../modules/network"

  name                     = local.name
  location                 = var.location
  resource_group_name      = azurerm_resource_group.this.name
  address_space            = var.address_space
  enable_private_endpoints = var.enable_private_endpoints
  tags                     = local.tags
}

module "observability" {
  source = "../../modules/observability"

  name                = local.name
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  resource_group_id   = azurerm_resource_group.this.id
  daily_quota_gb      = var.log_daily_quota_gb
  alert_emails        = var.alert_emails
  monthly_budget      = var.monthly_budget
  budget_start_date   = formatdate("YYYY-MM-01'T'00:00:00Z", plantimestamp())
  tags                = local.tags
}

module "aks" {
  source = "../../modules/aks"

  name                            = local.name
  location                        = var.location
  resource_group_name             = azurerm_resource_group.this.name
  subnet_id                       = module.network.aks_subnet_id
  kubernetes_version              = var.kubernetes_version
  sku_tier                        = var.aks_sku_tier
  zones                           = var.zones
  system_pool                     = var.system_pool
  workload_pool                   = var.workload_pool
  entra_rbac_enabled              = var.aks_entra_rbac_enabled
  admin_group_object_ids          = var.aks_admin_group_object_ids
  api_server_authorized_ip_ranges = var.api_server_authorized_ip_ranges
  log_analytics_workspace_id      = var.enable_container_insights ? module.observability.log_analytics_workspace_id : null
  tags                            = local.tags
}

module "acr" {
  source = "../../modules/acr"

  name                = local.name
  suffix              = random_string.suffix.result
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  sku                 = var.acr_sku
  tags                = local.tags

  private_endpoint = var.enable_private_endpoints ? {
    subnet_id           = local.pe_subnet_id
    private_dns_zone_id = local.pe_zones["acr"]
  } : null
}

# Nodes pull images with their kubelet identity, so no registry credentials exist in the cluster.
resource "azurerm_role_assignment" "aks_acr_pull" {
  scope                = module.acr.id
  role_definition_name = "AcrPull"
  principal_id         = module.aks.kubelet_identity_object_id
}

module "key_vault" {
  source = "../../modules/key-vault"

  name                     = local.name
  suffix                   = random_string.suffix.result
  location                 = var.location
  resource_group_name      = azurerm_resource_group.this.name
  purge_protection_enabled = var.key_vault_purge_protection
  tags                     = local.tags

  private_endpoint = var.enable_private_endpoints ? {
    subnet_id           = local.pe_subnet_id
    private_dns_zone_id = local.pe_zones["keyvault"]
  } : null
}

module "event_hubs" {
  source = "../../modules/event-hubs"

  name                = local.name
  suffix              = random_string.suffix.result
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  capacity            = var.event_hub_capacity
  event_hubs          = local.event_hubs
  tags                = local.tags

  private_endpoint = var.enable_private_endpoints ? {
    subnet_id           = local.pe_subnet_id
    private_dns_zone_id = local.pe_zones["eventhub"]
  } : null
}

module "postgres" {
  source = "../../modules/postgres"

  name                         = local.name
  suffix                       = random_string.suffix.result
  location                     = var.location
  resource_group_name          = azurerm_resource_group.this.name
  subnet_id                    = module.network.postgres_subnet_id
  private_dns_zone_id          = module.network.postgres_private_dns_zone_id
  key_vault_id                 = module.key_vault.id
  sku_name                     = var.postgres_sku_name
  zone                         = var.postgres_zone
  high_availability            = var.postgres_high_availability
  backup_retention_days        = var.postgres_backup_retention_days
  geo_redundant_backup_enabled = var.postgres_geo_redundant_backup
  tags                         = local.tags

  depends_on = [module.key_vault]
}

# Least privilege: each service can only touch the topics and secrets it actually uses.
locals {
  hub_ids = module.event_hubs.event_hub_ids

  service_roles = {
    "ingestion-svc" = [
      { role = "Azure Event Hubs Data Sender", scope = local.hub_ids["job-postings-raw"] },
    ]
    "parser-worker" = [
      { role = "Azure Event Hubs Data Receiver", scope = local.hub_ids["job-postings-raw"] },
      { role = "Azure Event Hubs Data Sender", scope = local.hub_ids["job-postings-parsed"] },
      { role = "Key Vault Secrets User", scope = module.key_vault.id },
    ]
    "notifier-svc" = [
      { role = "Azure Event Hubs Data Receiver", scope = local.hub_ids["job-postings-parsed"] },
    ]
    "tracker-api" = [
      { role = "Key Vault Secrets User", scope = module.key_vault.id },
    ]
  }
}

module "workload_identity" {
  source   = "../../modules/workload-identity"
  for_each = local.service_roles

  name                = local.name
  location            = var.location
  resource_group_name = azurerm_resource_group.this.name
  oidc_issuer_url     = module.aks.oidc_issuer_url
  namespace           = var.app_namespace
  service_account     = each.key
  role_assignments    = each.value
  tags                = local.tags
}
