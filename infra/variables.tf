# Variable: ID de la suscripción de Azure donde se crea todo.
# Sin "default": Terraform obliga a darle un valor (vía tfvars).
variable "subscription_id" {
  description = "ID de la suscripción de Azure"
  type        = string
}

# Variable: región de Azure.
variable "location" {
  description = "Región de Azure"
  type        = string
  default     = "austriaeast"
}

# Variable: prefijo para nombrar todos los recursos.
variable "project_name" {
  description = "Nombre del proyecto, usado como prefijo en los recursos"
  type        = string
  default     = "agrotrace"
}

# IP (o rango) desde la que se permite SSH a la VM.
# Sin "default": hay que ponerla en terraform.tfvars, así no queda en Git.
variable "allowed_ssh_cidr" {
  description = "CIDR autorizado para SSH, por ejemplo 203.0.113.5/32"
  type        = string
}

# Clave pública SSH que se instala en la VM.
variable "ssh_public_key" {
  description = "Contenido de la clave pública SSH para acceder a la VM"
  type        = string
}

# Usuario administrador de la VM.
variable "admin_username" {
  description = "Nombre del usuario administrador de la VM"
  type        = string
  default     = "azureuser"
}

# Tamaño de la VM. B2s = 2 vCPU y 4 GB de RAM, suficiente para
# 3 microservicios y PostgreSQL en contenedores.
variable "vm_size" {
  description = "Tamaño de la máquina virtual"
  type        = string
  default     = "Standard_D2_v2_Promo"
}
