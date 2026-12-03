# Se muestran al terminar "terraform apply".
output "vm_public_ip" {
  description = "IP pública de la VM"
  value       = azurerm_public_ip.vm.ip_address
}

output "ssh_command" {
  description = "Comando para conectarse por SSH"
  value       = "ssh -i ~/.ssh/agrotrace ${var.admin_username}@${azurerm_public_ip.vm.ip_address}"
}
