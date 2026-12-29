# ---------------------------------------------------------------
# GRUPO DE RECURSOS
# Contenedor lógico de Azure: todo lo que se cree va dentro.
# Al destruirlo, se borra todo lo que contiene.
# ---------------------------------------------------------------
resource "azurerm_resource_group" "main" {
  name     = "rg-${var.project_name}" # -> rg-agrotrace
  location = var.location             # región de la UE (variables.tf)
}

# ---------------------------------------------------------------
# RED VIRTUAL (VNet)
# Red privada que engloba todas las subredes. El rango 10.0.0.0/16
# da 65.536 direcciones IP internas.
# ---------------------------------------------------------------
resource "azurerm_virtual_network" "main" {
  name          = "vnet-${var.project_name}"
  address_space = ["10.0.0.0/16"]

  # Estas dos líneas "enganchan" la red al grupo de recursos.
  # Referenciar otro recurso (tipo.nombre.atributo) también le dice a
  # Terraform en qué orden crear las cosas.
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
}

# ---------------------------------------------------------------
# SUBRED PÚBLICA
# Aquí irá la VM que sirve la aplicación. Rango 10.0.1.0/24
# (256 direcciones dentro de la VNet).
# ---------------------------------------------------------------
resource "azurerm_subnet" "public" {
  name                 = "snet-public"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.0.1.0/24"]
}

# ---------------------------------------------------------------
# SUBRED PRIVADA
# Para recursos que no deben ser accesibles desde Internet.
# Rango 10.0.2.0/24.
# ---------------------------------------------------------------
resource "azurerm_subnet" "private" {
  name                 = "snet-private"
  resource_group_name  = azurerm_resource_group.main.name
  virtual_network_name = azurerm_virtual_network.main.name
  address_prefixes     = ["10.0.2.0/24"]
}


# ---------------------------------------------------------------
# GRUPO DE SEGURIDAD (NSG) DE LA SUBRED PÚBLICA
# Azure bloquea por defecto todo el tráfico entrante desde Internet,
# así que solo se declara lo que SÍ se permite (mínimo privilegio).
# ---------------------------------------------------------------
resource "azurerm_network_security_group" "public" {
  name                = "nsg-${var.project_name}-public"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  # Regla 1: puertos de los microservicios (FastAPI) desde Internet
  security_rule {
    name                       = "allow-app"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_ranges    = ["8001", "8002", "8003"] # plural: lista de puertos
    source_address_prefix      = "Internet"
    destination_address_prefix = "*"
  }

  # Regla 2: SSH solo desde la IP autorizada
  security_rule {
    name                       = "allow-ssh-admin"
    priority                   = 120
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = var.allowed_ssh_cidr
    destination_address_prefix = "*"
  }
}

# ---------------------------------------------------------------
# ASOCIACIÓN NSG <-> SUBRED PÚBLICA
# Un NSG no protege nada hasta que se asocia a una subred.
# ---------------------------------------------------------------
resource "azurerm_subnet_network_security_group_association" "public" {
  subnet_id                 = azurerm_subnet.public.id
  network_security_group_id = azurerm_network_security_group.public.id
}


# ---------------------------------------------------------------
# IP PÚBLICA
# Dirección por la que se accede a la VM desde Internet.
# SKU Standard exige asignación estática. Cobra mientras exista,
# aunque la VM esté apagada.
# ---------------------------------------------------------------
resource "azurerm_public_ip" "vm" {
  name                = "pip-${var.project_name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  allocation_method   = "Static"
  sku                 = "Standard"
}

# ---------------------------------------------------------------
# TARJETA DE RED (NIC)
# Conecta la VM a la subred pública y le asigna la IP pública.
# ---------------------------------------------------------------
resource "azurerm_network_interface" "vm" {
  name                = "nic-${var.project_name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.public.id
    private_ip_address_allocation = "Dynamic" # IP privada asignada por Azure
    public_ip_address_id          = azurerm_public_ip.vm.id
  }
}

# ---------------------------------------------------------------
# MÁQUINA VIRTUAL LINUX
# Ubuntu 24.04 con acceso solo por clave SSH (sin contraseña).
# ---------------------------------------------------------------
resource "azurerm_linux_virtual_machine" "main" {
  name                = "vm-${var.project_name}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  size                = var.vm_size
  admin_username      = var.admin_username

  # Desactiva el acceso por contraseña: solo vale la clave SSH
  disable_password_authentication = true

  admin_ssh_key {
    username   = var.admin_username
    public_key = var.ssh_public_key
  }

  network_interface_ids = [azurerm_network_interface.vm.id]

  # Script de arranque: instala Docker en el primer inicio.
  # templatefile() sustituye ${admin_username} dentro del fichero,
  # y Azure exige que el contenido vaya codificado en base64.
  custom_data = base64encode(templatefile("${path.module}/cloud-init.yaml", {
    admin_username = var.admin_username
  }))

  # Disco del sistema operativo
  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS" # HDD estándar, el más barato
    disk_size_gb         = 30
  }

  # Imagen del sistema operativo
  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server-gen1"
    version   = "latest"
  }
}

# ---------------------------------------------------------------
# DISCO DE DATOS
# Disco gestionado independiente de la VM, para los datos de
# PostgreSQL. Standard_LRS = HDD estándar, el más barato.
# Cobra mientras exista, aunque la VM esté apagada.
# ---------------------------------------------------------------
resource "azurerm_managed_disk" "data" {
  name                 = "disk-${var.project_name}-data"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  storage_account_type = "Standard_LRS"
  create_option        = "Empty" # disco vacío, sin imagen ni datos previos
  disk_size_gb         = 10
}

# ---------------------------------------------------------------
# ASOCIACIÓN DISCO <-> VM
# Conecta el disco a la VM. "lun" es el número de ranura del disco.
# ---------------------------------------------------------------
resource "azurerm_virtual_machine_data_disk_attachment" "data" {
  managed_disk_id    = azurerm_managed_disk.data.id
  virtual_machine_id = azurerm_linux_virtual_machine.main.id
  lun                = 0
  caching            = "ReadWrite"
}

# ---------------------------------------------------------------
# TABLA DE RUTAS DE LA SUBRED PÚBLICA
# Una única ruta por defecto: todo el tráfico (0.0.0.0/0) sale
# directamente a Internet.
# ---------------------------------------------------------------
resource "azurerm_route_table" "public" {
  name                = "rt-${var.project_name}-public"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  route {
    name           = "default-to-internet"
    address_prefix = "0.0.0.0/0" # cualquier destino
    next_hop_type  = "Internet"  # siguiente salto: Internet
  }
}

# ---------------------------------------------------------------
# TABLA DE RUTAS DE LA SUBRED PRIVADA
# La ruta por defecto va a "None": el tráfico hacia fuera de la
# red virtual se descarta, así que la subred no tiene Internet.
# El tráfico interno de la VNet sigue funcionando (ruta del sistema).
# ---------------------------------------------------------------
resource "azurerm_route_table" "private" {
  name                = "rt-${var.project_name}-private"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  route {
    name           = "block-internet"
    address_prefix = "0.0.0.0/0"
    next_hop_type  = "None" # descartar el tráfico
  }
}

# ---------------------------------------------------------------
# ASOCIACIONES TABLA DE RUTAS <-> SUBRED
# Como con el NSG, una tabla no tiene efecto hasta asociarla.
# ---------------------------------------------------------------
resource "azurerm_subnet_route_table_association" "public" {
  subnet_id      = azurerm_subnet.public.id
  route_table_id = azurerm_route_table.public.id
}

resource "azurerm_subnet_route_table_association" "private" {
  subnet_id      = azurerm_subnet.private.id
  route_table_id = azurerm_route_table.private.id
}
