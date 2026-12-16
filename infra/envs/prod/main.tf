# prod: the enterprise-sized version of the exact same stack. It's validated and planned in CI
# but never applied, because it would cost real money. Compare it with ../dev/main.tf to see
# which settings change between a single-person dev environment and production.

module "platform" {
  source = "../../stacks/platform"

  environment = "prod"
  location    = var.location
  owner       = var.owner

  address_space            = "10.20.0.0/16"
  enable_private_endpoints = true

  aks_sku_tier = "Standard" # financially backed uptime SLA
  zones        = ["1", "2", "3"]
  system_pool = {
    vm_size              = "Standard_D4ds_v5"
    min_count            = 3
    max_count            = 5
    critical_addons_only = true # keep system components isolated from apps
  }
  workload_pool = {
    vm_size   = "Standard_D4ds_v5"
    min_count = 3
    max_count = 10
    spot      = false
  }
  aks_entra_rbac_enabled          = true
  aks_admin_group_object_ids      = var.aks_admin_group_object_ids
  api_server_authorized_ip_ranges = var.api_server_authorized_ip_ranges
  enable_container_insights       = true

  acr_sku                    = "Premium" # required for private endpoints
  key_vault_purge_protection = true
  event_hub_capacity         = 2
  event_hub_partitions       = 4

  postgres_sku_name              = "GP_Standard_D2ds_v5"
  postgres_zone                  = "1"
  postgres_high_availability     = true
  postgres_backup_retention_days = 35
  postgres_geo_redundant_backup  = true

  log_daily_quota_gb = -1
  alert_emails       = var.alert_emails
  monthly_budget     = 1500
}
