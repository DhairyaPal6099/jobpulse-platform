terraform {
  required_version = ">= 1.9"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Partial config: the storage account details come from backend.hcl (see backend.hcl.example).
  backend "azurerm" {}
}

# The subscription comes from the ARM_SUBSCRIPTION_ID environment variable.
provider "azurerm" {
  storage_use_azuread = true

  features {
    key_vault {
      purge_soft_delete_on_destroy = true
    }
    resource_group {
      # AKS add-ons can create resources Terraform doesn't track; dev must always destroy cleanly.
      prevent_deletion_if_contains_resources = false
    }
  }
}
