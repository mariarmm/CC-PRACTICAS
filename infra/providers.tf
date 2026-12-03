# Bloque "terraform": ajustes del propio Terraform
# Fija las reglas del proyecto
terraform {
  # Versión mínima de Terraform que exige este proyecto
  required_version = ">= 1.5.0"

  # Plugins (providers) que necesita el proyecto
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm" # de dónde se descarga el plugin
      version = "~> 4.0"            # cualquier 4.x, pero no la 5
    }
  }
}

# Bloque "provider": configuración del plugin de Azure
provider "azurerm" {
  # Obligatorio en el provider azurerm, aunque vaya vacío
  features {}

  # Suscripción donde se crearán los recursos
  subscription_id = var.subscription_id
}
