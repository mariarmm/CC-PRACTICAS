# Hito 3 · Infraestructura como código con Terraform en Azure

En este hito he creado con Terraform, en Azure, la infraestructura donde se desplegará **AgroTrace**. También he comprobado cómo funciona el patrón *Reconciler*.

## 1. Qué se ha construido

Terraform gestiona **15 recursos**, organizados en las tres capas que pide el enunciado:

| Capa | Qué incluye |
|---|---|
| **Red** | Red virtual, subred pública y subred privada, una tabla de rutas por subred y un grupo de seguridad (NSG) que actúa como cortafuegos |
| **Cómputo** | Una máquina virtual Linux con Docker, una IP pública y una tarjeta de red |
| **Persistencia** | Un disco aparte para los datos de PostgreSQL |

Todo está en la región `austriaeast`, dentro de la Unión Europea (RGPD).

## 2. Cómo funciona Terraform

Con Terraform no escribo los pasos para crear las cosas, sino **cómo quiero que quede todo**, y él calcula qué hay que hacer. Maneja tres "estados":

| Estado | Qué es | Dónde está |
|---|---|---|
| **Deseado** | Lo que dice mi código | Ficheros `.tf` |
| **Conocido** | Lo que Terraform recuerda haber creado | Fichero de estado |
| **Real** | Lo que existe ahora mismo en Azure | La nube |

Y cuatro comandos:

- `terraform init`: descarga el plugin de Azure.
- `terraform plan`: compara y enseña qué cambiaría, sin tocar nada.
- `terraform apply`: hace los cambios para que lo real coincida con el código.
- `terraform destroy`: borra todo lo que gestiona.

El **patrón *Reconciler*** consiste en observar el estado real, compararlo con el deseado y corregir la diferencia. Kubernetes lo hace de forma continua. Terraform lo hace solo cuando lo ejecuto (`plan` observa y compara, `apply` corrige).

## 3. Decisiones y por qué las tomé

| Decisión | Por qué |
|---|---|
| **Azure con la cuenta de estudiante** | Da 100 dólares de crédito durante 12 meses **sin pedir tarjeta**, y si se agota la suscripción se desactiva sin cobrar. Con AWS habría tenido más documentación, pero exige tarjeta |
| **Terraform** | Es la herramienta que se explica en prácticas, es declarativa y detecta diferencias entre lo deseado y lo real, que es justo lo que pide el experimento |
| **Región `austriaeast`** | El RGPD pide una región de la UE. La suscripción solo permite cinco regiones (`switzerlandnorth`, `austriaeast`, `italynorth`, `francecentral` y `germanywestcentral`). Descarté Suiza porque no es de la UE, y las pruebas de disponibilidad y cuota dejaron Austria como la única viable (ver sección 8) |
| **Dos subredes, pública y privada** | Es lo habitual para separar lo que debe verse desde Internet (la VM) de lo que no. La privada queda reservada para una futura base de datos separada |
| **Tabla de rutas por subred** | La pública sale a Internet (`0.0.0.0/0 → Internet`). La privada descarta el tráfico hacia fuera (`0.0.0.0/0 → None`) |
| **NSG con solo dos reglas** | Azure ya bloquea todo lo que entra por defecto, así que solo declaro lo mínimo: los puertos 8001-8003 de los microservicios (abiertos a Internet) y el puerto 22 de SSH, **solo desde mi IP** |
| **Puertos 8001-8003 y no 80/443** | Mi idea inicial era 80/443, pero cada microservicio se expone directamente en su puerto. La base de datos no publica ningún puerto: se comunica con los servicios por la red interna de Docker |
| **Una VM y no un servicio gestionado de contenedores** | Da control total, encaja con el Docker Compose que ya tengo y su coste es fácil de prever. Los servicios gestionados suelen cobrar por segundo de CPU y memoria |
| **Acceso solo por clave SSH** | Sin contraseña. Una clave `ed25519` es mucho más difícil de atacar. La clave **privada** nunca sale de mi equipo; solo la **pública** va a la VM |
| **Docker instalado con cloud-init** | Azure permite pasar a la VM un script que se ejecuta en el primer arranque. Así la VM nace siempre con Docker, sin pasos manuales. Usé los paquetes de Ubuntu (`docker.io`, `docker-compose-v2`) por simplicidad |
| **Disco de datos independiente (10 GB, `Standard_LRS`)** | Los datos de PostgreSQL tienen su propio recurso, que se puede ampliar o mover sin tocar la VM. Elegí el tipo más barato porque 10 GB bastan para este proyecto |
| **Sin NAT Gateway, balanceador, base de datos gestionada ni autoescalado** | Todos cobran por hora aunque no tengan tráfico y gastarían el crédito rápido |

### Tamaño de la VM e imagen

Usé `Standard_D2_v2_Promo` (2 vCPU y 7 GB de RAM) con Ubuntu 24.04. No era mi primera opción, sino la única viable tras descartar las demás:

1. La serie B (`Standard_B2s`) no existe en `westeurope` y en otras regiones aparece bloqueada.
2. En `germanywestcentral` y `francecentral` solo quedan tamaños enormes de la serie M, demasiado caros.
3. En `italynorth` había tamaños libres, pero mi cuota de vCPU para esa familia era 0.
4. En `austriaeast`, este tamaño no tiene restricciones y su familia sí tiene cuota. Como es de una generación antigua, solo admite máquinas de **generación 1**, así que la imagen es la variante `server-gen1`.

## 4. Código y secretos

```
infra/
├── providers.tf              # con qué nube habla Terraform y qué versiones usa
├── variables.tf              # valores que cambian (región, tamaño de VM...)
├── main.tf                   # los recursos: red, seguridad, VM y disco
├── outputs.tf                # IP pública y comando SSH
├── cloud-init.yaml           # instala Docker en el primer arranque
├── backend.tf                # estado remoto (preparado, comentado)
├── bootstrap-backend.sh      # crea el almacenamiento del estado
├── terraform.tfvars.example  # plantilla de variables, sin valores reales
├── .terraform.lock.hcl       # versiones exactas de los plugins
└── .gitignore                # excluye estado, variables y caché
```

**Secretos:** `subscription_id`, `allowed_ssh_cidr` y `ssh_public_key` son variables **sin valor por defecto**. Su valor real está en `terraform.tfvars`, que está en el `.gitignore`. Así Terraform me obliga a darlos desde fuera y es imposible subirlos por accidente.

| Fichero | ¿Se sube a Git? |
|---|---|
| `terraform.tfvars` (ID de suscripción, mi IP, clave pública) | No |
| `terraform.tfvars.example` (plantilla con valores falsos) | Sí |
| Estado de Terraform (`terraform.tfstate`) | No: puede contener datos sensibles |
| Clave SSH privada | No, nunca |
| `.terraform.lock.hcl` | **Sí**: fija las versiones y hace el despliegue reproducible |

## 5. Estado remoto

Terraform guarda su estado en un fichero local por defecto. Si lo pierdo, Terraform olvida lo que creó, y un pipeline de CI/CD no puede acceder a mi portátil. Por eso preparé un **backend remoto** en un blob de Azure Storage, que además **bloquea el estado** mientras alguien ejecuta una operación para que dos ejecuciones a la vez no lo corrompan.

El almacenamiento tiene que existir *antes* de que Terraform pueda guardar su estado ahí, así que no puede crearlo el mismo código. Lo crea un script aparte (`bootstrap-backend.sh`), en un **grupo de recursos distinto** (`rg-agrotrace-tfstate`) para que un `terraform destroy` no borre el propio estado. Configuración del almacenamiento:

- TLS 1.2 como mínimo y sin acceso público a los blobs.
- Versionado de blobs, para recuperar un estado anterior si se corrompe.
- Autenticación con mi sesión de `az login` (Microsoft Entra ID), sin guardar claves en ningún fichero.

Como indica el enunciado, en este hito basta con tenerlo configurado: `backend.tf` está comentado y el script no se ha ejecutado. Se activará en el hito 4.

## 6. Cómo desplegarlo

Requisitos: Terraform 1.5 o superior, Azure CLI y una suscripción de Azure.

```bash
cd infra
az login                                              # entrar en Azure
ssh-keygen -t ed25519 -f ~/.ssh/agrotrace -C "agrotrace"   # crear la clave SSH

cp terraform.tfvars.example terraform.tfvars          # y rellenar los tres valores:
az account show --query id -o tsv                     #   ID de suscripción
curl -4 ifconfig.me                                   #   mi IP pública (con /32)
cat ~/.ssh/agrotrace.pub                              #   clave pública

terraform init
terraform plan
terraform apply
terraform output                                      # IP y comando SSH
```

Para comprobar que la VM arrancó bien (dentro de la VM): `cloud-init status --wait` debe decir `status: done`, y `docker --version` debe mostrar la versión. **Al terminar de trabajar, siempre `terraform destroy`.**

## 7. Experimento del patrón Reconciler

### Fase 1 · Estado deseado

Primero compruebo que parto de cero:

![Portal sin el grupo de recursos rg-agrotrace](img/hito3/01-portal-sin-rg.png)


Después creo la infraestructura:

```bash
terraform apply
```

![Apply inicial: 15 recursos creados](img/hito3/02-apply-inicial.png.png)

![Recursos en el portal](img/hito3/03-portal-recursos.png)

![Reglas del NSG antes del cambio](img/hito3/04-nsg-antes.png)


Y compruebo que lo real coincide exactamente con el código. Sin esta línea base no podría atribuir ninguna diferencia posterior al experimento:

```bash
terraform plan
```

![Plan sin cambios](img/hito3/05-no-changes.png)


También entro por SSH y compruebo Docker.

![SSH y Docker en la VM](img/hito3/06-ssh-docker.png)


### Fase 2 · Cambio manual (drift)

En el portal, en el NSG `nsg-agrotrace-public`, edito la regla `allow-ssh-admin` y cambio su origen de **mi IP** a **cualquier origen**. Elegí este cambio porque es realista: es lo que alguien podría hacer "para salir del paso", y deja el SSH abierto a todo Internet.

![Cambio manual en el portal](img/hito3/07-cambio-portal.png)


### Fase 3 · Observación

```bash
terraform plan -detailed-exitcode
echo "Código de salida: ${PIPESTATUS[0]}"
```

Terraform compara mi código con Azure y marca el NSG con `~ update in-place`. La diferencia está en una sola línea de la regla `allow-ssh-admin`:

```diff
- source_address_prefix = "*"            # estado real (cambiado a mano)
+ source_address_prefix = "<MI_IP>/32"   # estado deseado (mi código)
```

El resumen es `Plan: 0 to add, 1 to change, 0 to destroy`.

> `allow-app` aparece igual en las líneas `-` y `+`. No es un cambio: Terraform imprime la lista entera de reglas cuando una de ellas cambia.

El código de salida fue **2**. Con `-detailed-exitcode`: **0** es "sin cambios", **1** es "error" y **2** es "hay diferencias". Leo el código con `PIPESTATUS[0]`porque,alpasarlasalidapor`tee`,lavariable`?` daría el resultado de `tee` (siempre 0) y no el de Terraform.

![Plan con la diferencia detectada](img/hito3/08-plan-drift.png)


### Fase 4 · Reconciliación

```bash
terraform apply
```

Terraform propone modificar un solo recurso en el sitio, sin destruir nada, y devuelve la regla a como dice el código.

![Apply de reconciliación en la terminal](img/hito3/09_terminal_apply.png)

![Regla restaurada en el portal](img/hito3/10-portal-regla-restaurada.png)


### Qué demuestra

Terraform detectó que la realidad se había separado del código, identificó **exactamente** qué había cambiado y lo corrigió con el cambio mínimo. El código es la **fuente de verdad**, y `apply` se puede repetir las veces que haga falta y siempre llega al mismo resultado. A diferencia de Kubernetes, la comprobación solo ocurre cuando yo la lanzo.

## 8. Apagado (teardown)

La infraestructura cobra mientras existe (VM, disco e IP pública), así que la destruyo al terminar cada sesión:

```bash
terraform destroy
```

Para comprobar que no queda nada activo:

```bash
terraform state list                         # debe salir vacío
az group list -o table                       # solo debe aparecer NetworkWatcherRG
az resource list -g rg-agrotrace -o table    # debe decir ResourceGroupNotFound
```

`NetworkWatcherRG` lo crea Azure automáticamente, no lo gestiona Terraform y no tiene coste.

![Terraform destroy](./img/hito3/11-destroy.png)


## 9. Problemas que encontré

**1. Región bloqueada.** Azure respondió `RequestDisallowedByAzure`. Con `az policy assignment list` vi que la suscripción solo permite cinco regiones. Elegí una de la UE de esa lista.

**2. Tamaño de VM sin disponibilidad ni cuota.** Primero el tamaño no existía en la región, y después, en `italynorth`, el `apply` creó la red pero falló al crear la VM con `exceeding approved quota ... Current Limit: 0`. Lo diagnostiqué con `az vm list-skus` y `az vm list-usage`. Aprendí que **un tamaño sin restricciones no implica tener cuota para usarlo**: son dos comprobaciones distintas. La solución fue `Standard_D2_v2_Promo` en `austriaeast`.

**3. El estado de Terraform y la realidad dejaron de coincidir.** Es el problema más interesante, porque muestra el patrón *Reconciler* en una situación **no planificada**.

- *Síntoma:* el `apply` fallaba con `404 Not Found`, luego con `already exists` y luego con `Provider produced inconsistent result ... Root object was present, but now absent`.
- *Diagnóstico:* `az vm list` mostraba que la VM **sí existía**, y el registro de actividad de Azure confirmaba `Create or Update Virtual Machine: Succeeded`. Pero `terraform state list` no la tenía.
- *Causa:* Azure creaba los recursos, pero Terraform no conseguía leerlos justo después y abortaba **sin anotarlos**. Quedaban recursos que existían en la nube pero que Terraform no conocía. **No he podido determinar la causa exacta** (puede ser un retraso entre Azure y el plugin, pero es solo una hipótesis). Tampoco es un *drift* en sentido estricto, porque nadie cambió nada a mano: fue un fallo.
- *Solución:* adopté los recursos existentes con `terraform import` (el NSG y la VM), ejecuté `terraform apply` (que solo creó lo que faltaba) y `terraform plan` terminó con `No changes`.

**4. `NicInUse` al destruir.** Consecuencia del problema anterior: la VM existía pero Terraform no la conocía, así que intentó borrar su tarjeta de red mientras la VM la usaba. Lo resolví con `az group delete --name rg-agrotrace --yes`.

**Lecciones:**
- Las restricciones de una suscripción de estudiante no se ven con `terraform plan`: aparecen en el `apply`. Conviene comprobarlas antes con la CLI de Azure.
- Si un `apply` falla a medias, no hay que repetirlo a ciegas: primero se mira qué existe de verdad (`az ... list`) y qué cree Terraform que existe (`terraform state list`).

## 10. Costes y limitaciones

**Costes.** Los recursos de red básicos (red virtual, subredes, NSG, rutas) son gratuitos. Cuestan la VM encendida, el disco y la IP pública, por eso la infraestructura solo existe durante las sesiones de trabajo y se destruye al terminar. Gracias a Terraform, volver a crearla es un único `terraform apply`. Tras la sesión de aprovisionamiento y del experimento, el gasto fue de unos **0,04 USD**.

**Limitaciones de este hito:**

- El backend remoto está preparado pero no activado.
- El disco de datos está conectado a la VM pero sin formatear ni montar.
- Hay una sola VM, sin alta disponibilidad ni escalado automático.
- El SSH depende de mi IP actual; si cambia, hay que actualizarla en `terraform.tfvars`.
- Los microservicios se exponen directamente, sin proxy inverso ni TLS.


