# Run once, with local state, before any environment. Creates:
#   1. A locked-down storage account that holds the remote state for every environment.
#   2. A managed identity that GitHub Actions logs in as through OIDC (no client secrets).
# Storage costs cents per month; nothing here bills meaningfully while idle.

data "azurerm_client_config" "current" {}

data "azurerm_subscription" "current" {}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

resource "azurerm_resource_group" "tfstate" {
  name     = "rg-jobpulse-tfstate"
  location = var.location
  tags     = local.tags
}

locals {
  tags = {
    project    = "jobpulse"
    purpose    = "terraform-state"
    managed_by = "terraform"
  }
}

resource "azurerm_storage_account" "tfstate" {
  name                     = "stjobpulsetf${random_string.suffix.result}"
  resource_group_name      = azurerm_resource_group.tfstate.name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = "TLS1_2"
  tags                     = local.tags

  # Entra ID auth only: no account keys that could leak.
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  allow_nested_items_to_be_public = false

  blob_properties {
    # Every state write is kept as a version, so a corrupted state can be rolled back.
    versioning_enabled = true

    delete_retention_policy {
      days = 30
    }

    container_delete_retention_policy {
      days = 30
    }
  }
}

resource "azurerm_storage_container" "tfstate" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "deployer_state_access" {
  scope                = azurerm_storage_account.tfstate.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}

# ---- GitHub Actions identity (OIDC) -----------------------------------------------------------

resource "azurerm_user_assigned_identity" "github" {
  name                = "id-jobpulse-github-actions"
  location            = var.location
  resource_group_name = azurerm_resource_group.tfstate.name
  tags                = local.tags
}

locals {
  # Which GitHub workflow runs may log in as the identity.
  github_subjects = {
    "pull-request" = "repo:${var.github_repository}:pull_request"
    "main-branch"  = "repo:${var.github_repository}:ref:refs/heads/main"
    "env-dev"      = "repo:${var.github_repository}:environment:dev"
  }

  github_roles = {
    # Create and manage resources.
    "contributor" = { role = "Contributor", scope = data.azurerm_subscription.current.id }
    # The stack creates role assignments (AcrPull, Workload Identity roles).
    "rbac-admin" = { role = "Role Based Access Control Administrator", scope = data.azurerm_subscription.current.id }
    # Read and write remote state.
    "state" = { role = "Storage Blob Data Contributor", scope = azurerm_storage_account.tfstate.id }
  }
}

resource "azurerm_federated_identity_credential" "github" {
  for_each = local.github_subjects

  name                = "github-${each.key}"
  resource_group_name = azurerm_resource_group.tfstate.name
  parent_id           = azurerm_user_assigned_identity.github.id
  issuer              = "https://token.actions.githubusercontent.com"
  subject             = each.value
  audience            = ["api://AzureADTokenExchange"]
}

resource "azurerm_role_assignment" "github" {
  for_each = local.github_roles

  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = azurerm_user_assigned_identity.github.principal_id
}
