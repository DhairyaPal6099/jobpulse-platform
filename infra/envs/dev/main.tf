# dev: the environment that actually gets deployed, on free credits, and destroyed right after.
# Sized to fit free-trial vCPU quotas: 1-2 small nodes, Burstable Postgres, no private endpoints.

module "platform" {
  source = "../../stacks/platform"

  environment = "dev"
  location    = var.location
  owner       = var.owner

  address_space            = "10.10.0.0/16"
  enable_private_endpoints = false

  aks_sku_tier = "Free"
  zones        = []
  system_pool = {
    vm_size              = "Standard_B2ms" # 2 vCPU / 8 GiB, burstable
    min_count            = 1
    max_count            = 2
    critical_addons_only = false # apps share the system pool to save cost
  }
  workload_pool                   = null
  aks_entra_rbac_enabled          = false
  api_server_authorized_ip_ranges = var.api_server_authorized_ip_ranges
  enable_container_insights       = false # Prometheus/Grafana/Loki run in-cluster instead

  acr_sku                    = "Basic"
  key_vault_purge_protection = false # so terraform destroy leaves nothing behind
  event_hub_capacity         = 1
  event_hub_partitions       = 2

  postgres_sku_name              = "B_Standard_B1ms" # included in the Azure free account
  postgres_high_availability     = false
  postgres_backup_retention_days = 7
  postgres_geo_redundant_backup  = false

  log_daily_quota_gb = 0.5
  alert_emails       = var.alert_emails
  monthly_budget     = 10
}
