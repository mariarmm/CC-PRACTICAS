# BACKEND REMOTO (preparado, desactivado hasta crear el almacenamiento).
# Para activarlo: ejecutar bootstrap-backend.sh, poner el nombre de la cuenta
# que imprime, descomentar este bloque y lanzar "terraform init -migrate-state".
#
# terraform {
#   backend "azurerm" {
#     resource_group_name  = "rg-agrotrace-tfstate"
#     storage_account_name = "<NOMBRE_DE_LA_CUENTA>"
#     container_name       = "tfstate"
#     key                  = "agrotrace.terraform.tfstate"  # nombre del blob
#     use_azuread_auth     = true   # autentica con tu sesión de "az login", sin claves
#   }
# }
