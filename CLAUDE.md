# CLAUDE.md

Contexto e instrucciones para Claude (u otra IA) que trabaje en este repo.

## Proyecto

**Apofis** ([4mnesia/Apofis](https://github.com/4mnesia/Apofis)): servidor de Minecraft Java (Paper) para 5–15 jugadores, en Docker sobre una PC Linux en casa, encendido bajo demanda. El ISP usa CGNAT, así que la conexión externa va por un túnel de playit.gg.

## Fuentes de verdad

- [docs/REQUISITOS.md](docs/REQUISITOS.md): qué se construye y por qué. Cada requisito tiene un ID (`RF-xx`, `RNF-xx`, `RP-xx`).
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): cómo se construye: servicios, datos, despliegue, seguridad y decisiones (`ADR-xxx`).
- [docs/CONFIGURACION.md](docs/CONFIGURACION.md): valores base del server. Cualquier valor distinto del defecto debe tener aquí su motivo.
- **Issues de GitHub:** qué se hace ahora. El tablero indica el estado.
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): cómo se trabaja (trunk-based, ramas, PRs).

Si una petición contradice REQUISITOS.md, avisa antes de implementarla.

## Documentación

Toda la documentación nueva va en `docs/`. Solo `README.md` y `CLAUDE.md` quedan en la raíz.

## Cómo trabajar

1. Parte siempre de un issue. Si no existe, propón crearlo con la plantilla adecuada antes de escribir código.
2. Lee el issue completo (sobre todo los criterios de aceptación) y el requisito al que apunta.
3. Crea la rama desde `main` actualizado: `tipo/<nº issue>-descripcion-corta`.
4. Haz commits pequeños con mensajes en Conventional Commits.
5. Abre el PR contra `main` con la plantilla: `Closes #N`, IDs de requisitos afectados y cómo se probó. Ponle la etiqueta `ia`.
6. **No hagas merge a `main` ni push directo a `main`.** El admin revisa y fusiona.
7. Si tomas una decisión que no está en REQUISITOS.md, explícala en el PR y propón actualizar el documento en ese mismo PR.

## Prohibido

- Subir `.env`, `data/`, `backups/` o cualquier secreto.
- Añadir `Co-Authored-By`, "Generated with Claude Code" u otras firmas de IA en commits o PRs: el único autor es el admin.
- Usar imágenes Docker con tag `latest`.
- Cambiar la configuración editando archivos en el host (o desde un panel): la CLI `apofis` es para operar; todo cambio de configuración va por PR.
- Añadir servicios o capas nuevas (proxy, bases de datos, monitoreo) sin un requisito y una decisión (ADR) que lo justifiquen.
- Ejecutar acciones destructivas sobre el mundo (borrar `data/`, restaurar backups, bajar de versión) sin confirmación explícita.

## Comandos útiles

```sh
gh issue list --state open          # backlog
gh issue view <N>                   # detalle y criterios de aceptación
gh pr create --base main --label ia # tras hacer push de la rama
yamllint --strict .                 # lo mismo que el check "yaml" de la CI
docker compose config -q            # validar el compose
docker compose logs mc --tail 100   # logs del server
```
