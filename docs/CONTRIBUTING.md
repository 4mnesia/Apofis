# Cómo trabajamos

Este repo usa **trunk-based development**: `main` es la única rama permanente y siempre debe poder desplegarse en el server.

## Flujo de una tarea

1. **Toma un issue** del tablero (columna *Por hacer*), asígnatelo y muévelo a *En progreso*.
2. **Crea una rama corta** desde `main` actualizado:
   ```sh
   git switch main
   git pull
   git switch -c feat/12-backups
   ```
3. **Haz commits pequeños** mientras trabajas.
4. **Abre el PR pronto** contra `main` (como borrador si aún no está listo) y escribe `Closes #12` en la descripción.
5. **Espera la CI en verde** y repasa la checklist del PR.
6. **Squash merge** y borra la rama. El issue se cierra solo y pasa a *Hecho*.
7. **Despliega** en la PC del server:
   ```sh
   git pull
   docker compose up -d
   ```

## Reglas

- **Ramas de vida corta:** máximo ~2 días. Si una tarea es más grande, divídela en varios issues y PRs.
- **Nada directo a `main`:** todo pasa por PR.
- **Historial lineal:** solo squash merge.
- **Trabajo a medias, apagado:** si algo se fusiona sin estar terminado, va desactivado con un perfil de Compose o una variable en `.env`, nunca en una rama larga.
- **Nunca subir** `.env`, `data/` ni `backups/`.

## CI

Cada PR contra `main` ejecuta cinco checks obligatorios ([ci.yml](../.github/workflows/ci.yml) y [pr.yml](../.github/workflows/pr.yml)). Sin los cinco en verde no se puede fusionar.

| Check | Qué valida | Probarlo en local |
|---|---|---|
| `yaml` | Sintaxis y estilo de todos los YAML ([.yamllint.yml](../.yamllint.yml)), los workflows con actionlint y los scripts de shell con shellcheck | `yamllint --strict .`, `actionlint` y `shellcheck` |
| `compose` | Que los archivos de Compose sean válidos usando `.env.example` como `.env`, que ninguna imagen use `latest` ni le falte el tag (RF-23), y que los parches de `config/patches/` sean JSON válido | `docker compose config -q` |
| `docs` | Que ningún enlace entre archivos del repo esté roto (los enlaces externos no se comprueban) | `lychee --offline './**/*.md'` |
| `secretos` | Que no haya contraseñas, tokens ni claves en los commits (gitleaks) | `gitleaks git .` |
| `trazabilidad` | Que el título del PR siga Conventional Commits y la descripción enlace su issue (`Closes #N`) | — |

Hay un sexto check, **`arranque`**, que todavía no es obligatorio. Levanta el server de verdad con la configuración del repo y comprueba que Paper arranca, que los valores de [CONFIGURACION.md](CONFIGURACION.md) se aplican, que no hay puertos publicados, que ningún plugin falla, que se apaga guardando el mundo y que lo conserva al recrear el contenedor ([prueba-arranque.sh](../.github/scripts/prueba-arranque.sh)). Solo corre en la CI, porque crea y descarta un mundo de prueba. Tarda unos minutos.

Además, cada lunes la CI escanea **todo** el historial en busca de secretos, y también se puede lanzar a mano desde *Actions → CI → Run workflow*.

Si un check falla por un falso positivo de gitleaks, no lo silencies a ciegas: explícalo en el PR y añade la excepción en `.gitleaksignore`.

### Dependabot

Cada lunes, [Dependabot](../.github/dependabot.yml) abre PR `chore(deps): ...` cuando hay versiones nuevas de las acciones de GitHub o de las imágenes del compose. Se revisan como cualquier otro PR. Si suben la imagen de Minecraft, se hace backup antes de desplegar.

## Nombres de ramas

`tipo/numero-descripcion-corta`, por ejemplo `feat/12-backups`.

| Tipo | Uso |
|---|---|
| `feat` | Funcionalidad nueva (plugin, servicio, script) |
| `fix` | Corrección |
| `docs` | Documentación |
| `chore` | Mantenimiento: actualizar versiones, CI, limpieza |

## Títulos de PR

El squash merge usa el título del PR como mensaje del commit en `main`, así que sigue [Conventional Commits](https://www.conventionalcommits.org/es/):

```
feat(plugins): añadir CoreProtect
fix(backup): corregir la retención de copias
chore(deps): actualizar la imagen de Paper
```

## Versiones

Cuando `main` queda en un estado probado con jugadores, se etiqueta (`v0.1.0`, `v0.2.0`...). Para volver atrás:

```sh
git checkout v0.1.0
docker compose up -d
```

Si el cambio que se revierte tocó el mundo (actualización de versión o de plugins), restaura también el backup previo: una versión antigua de Minecraft no puede abrir un mundo guardado por una más nueva.

## Tablero

- **Columnas:** Backlog → Por hacer → En progreso → En revisión → Hecho
- **Prioridad** (etiqueta): `prioridad:debe` / `prioridad:debería` / `prioridad:podría`, igual que en [REQUISITOS.md](REQUISITOS.md)
- **Fase** (milestone): Fase 0 — Fundaciones · Fase 1 — MVP jugable · Fase 2 — Extras
- **Área** (etiqueta): `area:infra`, `area:red`, `area:plugins`, `area:backups`, `area:ci`, `area:docs`

Para filtrar desde la terminal: `gh issue list --milestone "Fase 1 — MVP jugable" --label prioridad:debe`.
