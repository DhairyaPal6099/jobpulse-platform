output "log_analytics_workspace_id" {
  value = azurerm_log_analytics_workspace.this.id
}

output "action_group_id" {
  value = try(azurerm_monitor_action_group.this[0].id, null)
}
