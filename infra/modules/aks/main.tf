data "azurerm_client_config" "current" {}

resource "azurerm_kubernetes_cluster" "this" {
  name                = "aks-${var.name}"
  location            = var.location
  resource_group_name = var.resource_group_name
  dns_prefix          = var.name
  node_resource_group = "rg-${var.name}-aks-nodes"
  kubernetes_version  = var.kubernetes_version
  sku_tier            = var.sku_tier
  tags                = var.tags

  # Workload Identity: pods get Entra tokens through federated credentials, so no secrets are stored.
  oidc_issuer_enabled       = true
  workload_identity_enabled = true

  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"

  local_account_disabled = var.entra_rbac_enabled

  # Azure Policy for Kubernetes (Gatekeeper): enforces guardrails like "no privileged pods". Free.
  azure_policy_enabled = true

  dynamic "azure_active_directory_role_based_access_control" {
    for_each = var.entra_rbac_enabled ? [1] : []
    content {
      tenant_id              = data.azurerm_client_config.current.tenant_id
      azure_rbac_enabled     = true
      admin_group_object_ids = var.admin_group_object_ids
    }
  }

  default_node_pool {
    name                         = "system"
    vm_size                      = var.system_pool.vm_size
    vnet_subnet_id               = var.subnet_id
    auto_scaling_enabled         = true
    min_count                    = var.system_pool.min_count
    max_count                    = var.system_pool.max_count
    zones                        = var.zones
    only_critical_addons_enabled = var.system_pool.critical_addons_only
    max_pods                     = 110
    temporary_name_for_rotation  = "systemtmp"

    upgrade_settings {
      max_surge = "10%"
    }
  }

  identity {
    type = "SystemAssigned"
  }

  # Azure CNI Overlay + Cilium: pod IPs don't consume VNet space, and Cilium enforces NetworkPolicy.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    load_balancer_sku   = "standard"
    pod_cidr            = "192.168.0.0/16"
    service_cidr        = "172.16.0.0/16"
    dns_service_ip      = "172.16.0.10"
  }

  # Mounts Key Vault secrets into pods through the Secrets Store CSI driver.
  key_vault_secrets_provider {
    secret_rotation_enabled = true
  }

  dynamic "api_server_access_profile" {
    for_each = length(var.api_server_authorized_ip_ranges) > 0 ? [1] : []
    content {
      authorized_ip_ranges = var.api_server_authorized_ip_ranges
    }
  }

  dynamic "oms_agent" {
    for_each = var.log_analytics_workspace_id == null ? [] : [1]
    content {
      log_analytics_workspace_id      = var.log_analytics_workspace_id
      msi_auth_for_monitoring_enabled = true
    }
  }

  lifecycle {
    # The cluster autoscaler owns node_count.
    ignore_changes = [default_node_pool[0].node_count]
  }
}

# The cluster identity needs to manage load balancers and IPs in our own (BYO) subnet.
resource "azurerm_role_assignment" "aks_subnet_network_contributor" {
  scope                = var.subnet_id
  role_definition_name = "Network Contributor"
  principal_id         = azurerm_kubernetes_cluster.this.identity[0].principal_id
}

# Separate pool for application workloads. Spot cuts compute cost by up to ~90%; it suits stateless services.
resource "azurerm_kubernetes_cluster_node_pool" "workload" {
  count = var.workload_pool == null ? 0 : 1

  name                  = "workload"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.this.id
  vm_size               = var.workload_pool.vm_size
  vnet_subnet_id        = var.subnet_id
  auto_scaling_enabled  = true
  min_count             = var.workload_pool.min_count
  max_count             = var.workload_pool.max_count
  max_pods              = 110
  zones                 = var.zones
  priority              = var.workload_pool.spot ? "Spot" : "Regular"
  eviction_policy       = var.workload_pool.spot ? "Delete" : null
  spot_max_price        = var.workload_pool.spot ? -1 : null
  node_labels           = { "jobpulse.io/pool" = "workload" }
  node_taints           = var.workload_pool.spot ? ["kubernetes.azure.com/scalesetpriority=spot:NoSchedule"] : []
  tags                  = var.tags

  lifecycle {
    ignore_changes = [node_count]
  }
}
