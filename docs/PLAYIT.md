# Túnel playit.gg — Apofis

Por qué playit y por qué con Proxy Protocol: ADR-004 y ADR-006 en [ARQUITECTURA.md](ARQUITECTURA.md). Implementación: issue #7.

## Cómo funciona

```
Jugador ──► nombre.joinmc.link ──► playit (nube)
                                       ▲
                                       │ conexión saliente (no se abre ningún puerto)
                              contenedor tunnel ──► 127.0.0.1:25565 ──► mc (Paper)
                              (comparte la red de mc)      + cabecera Proxy Protocol v2
```

- El agente (`tunnel`) **sale** hacia playit. No se abre ningún puerto en el router ni en el host.
- `tunnel` comparte la red del contenedor `mc` (`network_mode: service:mc`), así que para el agente el server está en `127.0.0.1:25565`.
- Paper recibe en cada conexión una cabecera Proxy Protocol con la IP real del jugador, y **rechaza** las conexiones que no la traen. Por eso todos, también tú desde casa, entran por la dirección del túnel.

## 1. Cuenta y clave del agente (una sola vez, la haces tú)

1. Crea una cuenta gratis en [playit.gg](https://playit.gg) con una contraseña única, guardada en tu gestor de contraseñas.
2. Genera la **clave secreta del agente** para Docker desde el [asistente oficial](https://playit.gg/account/setup/wizard/new-account/docker/docker-name).
3. Guárdala en dos sitios:
   - En tu gestor de contraseñas.
   - En la PC del server, en `secrets/playit_secret_key` dentro del repo. Esa carpeta está en `.gitignore`. El archivo contiene **solo la clave**, en una línea, y conviene ponerle `chmod 600`.

> ⚠️ Quien tenga esta clave controla tus túneles. **Nunca** la pegues en un issue, PR, chat ni commit. La CI (gitleaks) intenta detectarla, pero la primera línea de defensa eres tú.

## 2. Crear el túnel (en el panel de playit)

Los nombres de los campos pueden variar un poco en el panel:

| Campo | Valor |
|---|---|
| Tipo | Minecraft Java |
| Región | Global (la del plan gratis) |
| Origen / dirección local | `127.0.0.1:25565` |
| Proxy Protocol | `proxy-protocol-v2` |
| Agente | El creado en el paso 1 |

Apunta la dirección pública que te asigne (tipo `nombre.joinmc.link`): es la que compartirás con los jugadores.

**Si el plan gratis no ofrece Proxy Protocol:** déjalo desactivado en el túnel, pon `PROXY_PROTOCOL=false` en `.env`, ejecuta `docker compose up -d` y anótalo en #7 para revisar ADR-006. Lo importante es que **ambos lados coincidan**; si no, nadie podrá entrar.

## 3. Activar el túnel en la PC del server

El repo ya trae el servicio `tunnel` en `docker-compose.yml` (#48): comparte la red de `mc`, lee la clave de `secrets/playit_secret_key` y Paper tiene el Proxy Protocol activado. Solo falta la clave:

```sh
nano secrets/playit_secret_key        # pega la clave (solo la clave, una línea) y guarda
chmod 600 secrets/playit_secret_key
docker compose up -d                  # levanta también el túnel
docker compose logs -f tunnel         # debe conectar con playit sin errores
```

Sin ese archivo, `docker compose up -d` falla al no encontrar el *secret*. Para arrancar solo el server sin túnel: `docker compose up -d mc backup`.

**Probado en la CI:** con Proxy Protocol activado, Paper acepta conexiones con la cabecera PROXY (el healthcheck de la imagen la envía y el contenedor queda *healthy*) y rechaza las conexiones directas.

## 4. Comprobar que funciona

- [ ] Un jugador **fuera de casa** entra con `nombre.joinmc.link`.
- [ ] En los logs (`apofis logs`), la línea de conexión del jugador muestra **su IP real**, no la de playit.
- [ ] Una conexión directa a la IP del server no funciona (no hay puerto publicado).
- [ ] Ping medido desde al menos 2 jugadores (objetivo < 80 ms).

## 5. Mantenimiento y problemas

| Situación | Qué hacer |
|---|---|
| La clave se filtró | Genera una nueva en el panel de playit, reemplaza `secrets/playit_secret_key`, ejecuta `docker compose up -d tunnel` y elimina el agente viejo en el panel |
| Versión nueva del agente | Dependabot abre un PR `chore(deps)`; se revisa como cualquier otro |
| Ping alto | Primero mira la [guía oficial para bajar el ping](https://playit.gg/support/how-to-lower-ping/). Si no basta, la alternativa son los túneles regionales de Premium, que son un gasto y requieren aprobación (RNF-09) |
| Un jugador ve "Unknown host" | [Guía oficial](https://playit.gg/support/minecraft-java-unknown-host/) (suele ser un problema de DNS de su lado) |
| Nadie puede entrar tras cambiar algo | Revisa que el Proxy Protocol esté activado (o desactivado) **en los dos lados**: el túnel y Paper |
