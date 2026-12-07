# AgroTrace: Gestión de tratamientos en explotaciones agrícolas

Repositorio de prácticas de la asignatura de Cloud Computing del máster en Ingeniería Informática de la Universidad de Granada.

Autora: María Ramos Martínez

## Enlaces
- [Tablero activo](https://github.com/users/mariarmm/projects/1)
- [Historias de usuario](https://github.com/mariarmm/CC-PRACTICAS/issues?q=is%3Aissue+state%3Aopen+label%3Auser-story)
- Hitos:
  - [**Hito 1:** Definición del Proyecto, Modelo de Negocio y Arquitectura de Referencia](/hitos/hito1.md).
  - [**Hito 2:** Empaquetado Cloud Native, Entorno Local e Integración Continua (CI)](/hitos/hito2.md).
  - [**Hito 3:** Aprovisionamiento con Infraestructura como Código (IaC) y Verificación del Reconciler Pattern](/hitos/hito3.md)

## Estrategia de ramas
El proyecto usará **main** como rama principal, destinada a mantener una versión estable del código y la documentación.

Las nuevas funcionalidades se desarrollarán en ramas independientes siguiendo la nomenclatura **feature/nombre-funcionalidad**. Las correciones de errores se desarrollarán en ramas con prefijo **fix/**.

Cuando se finalicen los cambios, se creará un Pull Request para revisar e integrar las modificaciones en el **main**.

Esta estrategia se aplicará a medida que avance el desarrollo del proyecto.

## Convención de commits
Se utilizará una convención de commits semánticos para identificar el propósito de cada cambio:
- feat: nuevas funcionalidades
- fix: correcciones de errores
- docs: cambios en la documentación
- refactor: reorganización del código sin cambios funcionales
- test: incorporación o modificación de pruebas
- chore: tareas de mantenimiento y configuración

 Esta convención se aplicará a los nuevos commits del proyecto para facilitar la comprensión del historial de cambios.
