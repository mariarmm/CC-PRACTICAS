#!/usr/bin/env bash
# Crea (una sola vez, a mano) el almacenamiento donde Terraform guardará su estado.
# Está FUERA del código de Terraform a propósito: no puede gestionar su propio backend.

# Aborta si falla un comando, si se usa una variable sin definir o si falla un pipe
set -euo pipefail

LOCATION="austriaeast"                   # región permitida de la UE
RG="rg-agrotrace-tfstate"                # grupo aparte: el "destroy" no lo toca
SA="stagrotrace${RANDOM}${RANDOM}"       # el nombre debe ser único en todo Azure
CONTAINER="tfstate"                      # contenedor (carpeta) dentro de la cuenta

# 1. Grupo de recursos para el estado
az group create --name "$RG" --location "$LOCATION"

# 2. Cuenta de almacenamiento: HTTPS y TLS 1.2 mínimo, sin acceso público
az storage account create \
  --name "$SA" --resource-group "$RG" --location "$LOCATION" \
  --sku Standard_LRS --kind StorageV2 \
  --min-tls-version TLS1_2 --allow-blob-public-access false

# 3. Versionado de blobs: permite recuperar un estado anterior si se corrompe
az storage account blob-service-properties update \
  --account-name "$SA" --resource-group "$RG" --enable-versioning true

# 4. Permiso para que mi usuario lea y escriba blobs (autenticación sin claves)
SA_ID=$(az storage account show --name "$SA" --resource-group "$RG" --query id -o tsv)
az role assignment create \
  --assignee "$(az ad signed-in-user show --query id -o tsv)" \
  --role "Storage Blob Data Contributor" --scope "$SA_ID"

# 5. Contenedor donde vivirá el fichero de estado
az storage container create --name "$CONTAINER" --account-name "$SA" --auth-mode login

echo "Cuenta de almacenamiento creada: $SA"
