# One Entra identity per Kubernetes service account. A pod running as
# system:serviceaccount:<namespace>/<service account> can exchange its Kubernetes token for an
# Entra token for this identity. No client secrets exist anywhere.
resource "azurerm_user_assigned_identity" "this" {
  name                = "id-${var.name}-${var.service_account}"
  location            = var.location
  resource_group_name = var.resource_group_name
  tags                = var.tags
}

resource "azurerm_federated_identity_credential" "this" {
  name                = "fic-${var.service_account}"
  resource_group_name = var.resource_group_name
  parent_id           = azurerm_user_assigned_identity.this.id
  issuer              = var.oidc_issuer_url
  subject             = "system:serviceaccount:${var.namespace}:${var.service_account}"
  audience            = ["api://AzureADTokenExchange"]
}

resource "azurerm_role_assignment" "this" {
  for_each = { for r in var.role_assignments : "${r.role}|${r.scope}" => r }

  scope                = each.value.scope
  role_definition_name = each.value.role
  principal_id         = azurerm_user_assigned_identity.this.principal_id
}
