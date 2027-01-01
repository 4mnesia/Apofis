# Actualizaciones — Apofis

Cómo se mantiene al día el server sin perder el control (RF-01, RF-23, ADR-008).

## Qué se actualiza y cómo

| Qué | Cómo llega | Quién decide |
|---|---|---|
| **Build de Paper** (26.3 build 277 → 279) | El workflow **Paper** la busca cada día y abre un issue y un PR. La prueba de arranque de la CI levanta el server con ella | Tú, al fusionar el PR |
| **Versión de Minecraft** (26.3 → 26.4.1) | El mismo workflow abre un issue cuando Paper tiene una build **estable** de la versión nueva. No abre PR | Tú, tras revisar plugins y guardar un backup aparte: no tiene vuelta atrás para el mundo |
| **Imágenes Docker** (server, backups, playit) y acciones de la CI | Dependabot abre un PR `chore(deps)` | Tú, al fusionar el PR |
| **Plugins** | A mano: PR que cambia su ID en `MODRINTH_PROJECTS` ([CONFIGURACION §6](CONFIGURACION.md)) | Tú |

En todos los casos lo fusionado a `main` hay que aplicarlo en el server: `git pull && docker compose up -d`, desde la carpeta del repo en la PC del server.

## El workflow Paper

- Corre todos los días a las 09:17 UTC, y también se puede lanzar a mano desde **Actions → Paper → Run workflow**. La casilla **simular** muestra lo que haría sin abrir nada.
- Solo propone builds del canal **estable**. Las alpha y beta no cuentan.
- No repite nada: si el issue o el PR de esa build ya existen, no hace nada. Si sale una build más nueva y la anterior sigue sin fusionar, cierra el PR viejo y abre uno nuevo.
- Código: `.github/scripts/buscar_paper.py`, con tests en `tests/test_buscar_paper.py`.

## El token `ACTUALIZADOR_TOKEN` (una vez, lo haces tú)

GitHub no lanza la CI en los PR que crea un workflow con su token automático (`GITHUB_TOKEN`). Sin la CI, los checks obligatorios nunca pasan y el PR no se puede fusionar. Por eso el workflow usa un token tuyo. **Sin él funciona igual, pero solo abre el issue.**

1. En GitHub: tu foto → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Nombre: `apofis-actualizador`. Caducidad: 1 año (GitHub te avisa por correo antes de que caduque).
3. **Repository access:** *Only select repositories* → `4mnesia/Apofis`.
4. **Permissions → Repository permissions:** `Contents`, `Issues` y `Pull requests` en **Read and write**. Nada más.
5. Copia el token y, en la terminal de tu PC, desde la carpeta del repo:

   ```powershell
   gh secret set ACTUALIZADOR_TOKEN
   ```

   Pega el token cuando lo pida y pulsa Enter. No lo pegues en ningún chat, issue ni archivo.

Los PR y commits salen a tu nombre, como el resto del repo. Para renovarlo, repite los pasos y vuelve a ejecutar `gh secret set`.

## Fusionar una actualización

Cuando el PR tenga la CI en verde:

```powershell
gh pr merge <número> --squash --delete-branch
```

Si la prueba de arranque falla, no lo fusiones: el issue queda abierto para revisar qué cambió en esa build.
