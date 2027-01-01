# Configuración base — Apofis

Versión 0.1 · 2026-12-04 · Requisitos: [REQUISITOS.md](REQUISITOS.md) · Arquitectura: [ARQUITECTURA.md](ARQUITECTURA.md)

Valores iniciales del server. Los **técnicos** son una propuesta razonada. Los **de juego** (§5) los decidió el admin el 2026-12-04 ([#11](https://github.com/4mnesia/Apofis/issues/11)).

## 1. Principios

1. **Valores por defecto salvo motivo.** Cada cambio respecto al defecto se justifica aquí.
2. **Medir antes de optimizar.** Tras la primera sesión con jugadores se ajusta con datos de spark, no a ciegas.
3. **Todo declarado en git.** Lo que la imagen permite configurar por variables va en `docker-compose.yml` / `.env`; el resto, en `config/`.
4. **No cambiar la mecánica del juego por rendimiento** sin acordarlo antes (redstone, granjas, spawns).

## 2. Versión y runtime

| Ajuste | Valor | Motivo |
|---|---|---|
| Versión de Minecraft | **26.3**, fijada en `docker-compose.yml` | RF-01, RF-23. Es la última estable de Paper: la 26.4.1 solo tiene builds alpha (2026-12-21). Los clientes 26.4.1 entran con ViaVersion (RF-30, ADR-007) |
| Build de Paper | La última del canal **estable** para esa versión, fijada en `docker-compose.yml` | Las actualizaciones son deliberadas: un workflow diario propone cada build nueva por PR, y la prueba de arranque la valida antes del merge (#78, ADR-008, [ACTUALIZACIONES.md](ACTUALIZACIONES.md)). El número no se repite aquí porque cambia con cada PR |
| Imagen | `itzg/minecraft-server`, variante `java25`, con el tag fijado en `docker-compose.yml` | RF-23. Paper 26.3 exige Java 25. El tag exacto no se repite aquí porque Dependabot lo actualiza en el compose |
| Memoria de Java (heap) | 6 GB (`MEMORY=6G`); 5 GB si la PC tiene 8 GB | Suficiente para 15 jugadores con plugins. Dar mucha más no mejora el rendimiento y le quita RAM al sistema y a la caché de disco |
| Flags de la JVM | Las que **recomienda Paper para 26.3**, publicadas en su API (`JVM_XX_OPTS`) | Fuente oficial y específica de la versión, en lugar de las flags genéricas de Aikar. Al subir de versión se revisan |
| Límite de memoria del contenedor | Heap + ~1,5 GB | Java usa memoria fuera del heap; un límite demasiado justo provoca cierres por falta de memoria |
| **En la PC del server** (15 GB, #2) | **10 GB** de heap y **12 GB** de límite (`MEMORY=10G`, `MEM_LIMIT=12288m` en su `.env`) | Decidido por el admin el 2026-12-31 (#68): la PC es para el server. Al sistema y a la caché del disco les quedan unos 3 GB. Con discos mecánicos esa caché importa, así que no se le da toda la RAM. Por eso, **mientras Apofis está encendido**, ni el otro server ni modelos de Ollama: el otro server se cayó 13 veces por falta de memoria con 10 GB y sin límite. El límite del contenedor hace que, si Java se pasa, se reinicie solo Minecraft en vez de congelarse la PC |

## 3. `server.properties` — ajustes técnicos

| Propiedad | Valor | Defecto | Motivo |
|---|---|---|---|
| `online-mode` | `false` | `true` | RF-02, ADR-010: entran launchers no oficiales. Nada verifica quién es cada jugador, así que nadie tiene OP por nombre: el compose no pasa `OPS` (#87) |
| `white-list` | `false` | `false` | RF-02, ADR-010: entra cualquiera que tenga la dirección. El compose no pasa `WHITELIST`: la imagen activa la whitelist sola si trae nombres (#87) |
| `enforce-whitelist` | `false` | `false` | Sin efecto sin whitelist |
| `enforce-secure-profile` | `false` | `true` | Sin `online-mode` no hay firma de chat; con `true`, los launchers no oficiales no podrían entrar |
| `max-players` | `20` | `20` | Margen sobre los 15 previstos |
| `view-distance` | `10` (`8` si la PC está en el mínimo de hardware) | `10` | Lo que ven los jugadores; cuesta sobre todo red y RAM |
| `simulation-distance` | `8` | `10` | Lo que "funciona" alrededor de cada jugador (mobs, cultivos, redstone); es lo que más CPU consume. Se baja a `6` solo si spark muestra lag |
| `enable-rcon` | `true` | `false` | Lo usan la CLI y los backups; el puerto no sale de la red de Docker |
| `enable-command-block` | `false` | `false` | Sin bloques de comandos en survival |
| `enable-query` | `false` | `false` | No hace falta |
| `pause-when-empty-seconds` | `300` (`PAUSE_WHEN_EMPTY_SECONDS` en `.env`) | `60` | RF-19 (#15). Pausa **nativa** de Minecraft: sin jugadores deja de simular el mundo y ahorra CPU, pero sigue aceptando conexiones, RCON y backups. Un jugador al entrar la reanuda. 5 minutos evitan pausar y reanudar cada vez que alguien se desconecta un momento. La pausa automática de la imagen (`ENABLE_AUTOPAUSE`) se descarta: su propia documentación no la recomienda desde 1.21.2, y congela el proceso, así que no despertaría con las conexiones del túnel, que entran por la interfaz local |

## 4. Paper — ajustes seguros

En `paper-global.yml` y `paper-world-defaults.yml`. Ninguno cambia la mecánica del juego.

**Cómo se aplican:** con parches JSON en `config/patches/`, que cambian solo las claves indicadas sobre la configuración por defecto de Paper; nunca se copia el archivo entero. La imagen descarga antes la configuración por defecto de la versión, así que los parches funcionan desde el primer arranque. `proxies.proxy-protocol` toma su valor de `PROXY_PROTOCOL` en `.env` (por defecto `true`), para poder desactivarlo si el plan de playit no lo permite.

| Ajuste | Valor | Defecto | Motivo |
|---|---|---|---|
| `proxies.proxy-protocol` (global) | `true` (`PROXY_PROTOCOL` en `.env`) | `false` | ADR-006: Paper recibe la IP real desde el túnel. Con esto rechaza cualquier conexión directa sin la cabecera del túnel. El healthcheck de la imagen pasa a modo proxy (`USES_PROXY_PROTOCOL`) |
| `anticheat.anti-xray.enabled` | `true` | `false` | RF-29: evita trampas de minería |
| `anticheat.anti-xray.engine-mode` | `1` | `1` | Oculta los minerales con muy poco coste de CPU |
| `environment.optimize-explosions` | `true` | `false` | Explosiones (TNT, creepers) más baratas con el mismo resultado |
| `collisions.max-entity-collisions` | `2` | `8` | Menos cálculo con mobs amontonados; apenas se nota al jugar |
| `chunks.entity-per-chunk-save-limit` | 16 para flechas, orbes de experiencia, bolas de nieve y bolas de fuego; **las perlas de ender sin límite** | Sin límite | Evita que un chunk con miles de entidades bloquee el guardado. Las perlas no se limitan para no romper las cámaras de perlas (principio 4) |
| `chunks.prevent-moving-into-unloaded-chunks` | `true` | `false` | Evita lag y errores al moverse muy rápido (elytra) |

**No se tocan de entrada:** implementación de redstone, rangos de despawn, límites de spawn ni tolvas. Cambian la mecánica; solo se ajustan si spark lo justifica y se acuerda en un issue.

## 5. Juego — decidido

Decidido por el admin el 2026-12-04 ([#11](https://github.com/4mnesia/Apofis/issues/11)). Perfil: **survival exigente con PvP**.

| Ajuste | Valor | Notas |
|---|---|---|
| `difficulty` | `hard` | Más daño, se puede morir de hambre y los zombis rompen puertas |
| `gamemode` / `hardcore` | `survival` / `false` | Morir no expulsa del server |
| `pvp` | `true` | PvP en todo el mundo, también dentro de los claims. Única excepción: el spawn. En 26.3 existe como propiedad y como regla de juego `pvp`; ambas están en `true` (lo comprueba la CI) |
| `keep_inventory` | `false` | Al morir se sueltan los objetos (vanilla) |
| `players_sleeping_percentage` | `30` | Con 15 jugadores bastan unos 5. Desde 1.21.11 las reglas usan nombres en `snake_case` (antes `playersSleepingPercentage`). Es una regla de juego, no una propiedad: se aplica por RCON en cada arranque (`RCON_CMDS_STARTUP`) |
| `spawn-protection` | `0` | El spawn se protege con un claim de admin de GriefPrevention (bloques y PvP) |
| Borde del mundo | Sin borde | Ver consecuencias abajo |
| Semilla | Aleatoria | |
| Nether y End | Activados | Valor por defecto, no se discutió |
| `motd` | `✦ INCA KOLA SERVER ✦` / `⛏ Survival con sabor nacional ⛏` | Nombre que se ve en la lista de servidores, en amarillo y azul. Elegido por el admin. El proyecto sigue llamándose Apofis |
| Ícono | `config/server-icon.png` (64x64), con `ICON` y `OVERRIDE_ICON` | Elegido por el admin (#76): un gatito con la bandera de Perú en los cachetes, una Inca Kola y un cebiche. Es una foto-meme recortada y reducida a 64x64; incluye el logo de Inca Kola y el admin decidió versionarla aunque el repo es público. La portada del menú de `apofis` se dibuja con la misma imagen. Sustituye a la botella en pixel art de #72, que queda en el historial de git |
| `player-idle-timeout` | `0` (no expulsar) | Valor por defecto, no se discutió. Si spark muestra que los AFK causan lag, se pone 30 min |

### PvP

Se configura en GriefPrevention.

| Protección | Estado | Efecto |
|---|---|---|
| Spawn seguro | **Sí** | Sin PvP dentro del claim de admin del spawn |
| PvP dentro de los claims de jugadores | **Permitido** | Los claims protegen bloques y cofres, no a las personas |
| Protección de novatos | No | Se puede atacar a quien acaba de reaparecer fuera del spawn |
| Castigo por desconectarse en combate | No | Desconectarse sirve para huir |
| Bloqueo de `/home`, `/tpa`, `/spawn` y `/back` en combate | No | Estos comandos sirven para huir |

GriefPrevention trae activadas por defecto la protección de novatos, el castigo por desconexión y el bloqueo de `/home;/vanish;/spawn;/tpa` en combate, y protege a los jugadores dentro de sus claims. Por eso se **desactivan explícitamente** con el parche `config/patches/griefprevention.json` (#38), que cambia estas claves de `plugins/GriefPreventionData/config.yml`:

| Clave | Valor |
|---|---|
| `GriefPrevention.PvP.ProtectFreshSpawns` | `false` |
| `GriefPrevention.PvP.PunishLogout` | `false` |
| `GriefPrevention.PvP.BlockedSlashCommands` | `""` (ninguno) |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.PlayerOwnedClaims` | `false` |
| `GriefPrevention.PvP.ProtectPlayersInLandClaims.AdministrativeClaims` / `AdministrativeSubdivisions` | `true` (spawn seguro) |

GriefPrevention crea su config en el primer arranque, así que el parche se aplica **a partir del segundo** (la guía de despliegue indica reiniciar una vez tras el primer arranque, [DESPLIEGUE.md](DESPLIEGUE.md) paso 5). Las protecciones desactivadas se pueden volver a activar sin tocar el mundo; si se ven abusos, se abre un issue.

### Consecuencias de no tener borde

- El mundo crece sin límite en disco a medida que se explora, y los backups con él.
- No se puede pregenerar entero: RF-09 pasa a pregenerar solo un radio central alrededor del spawn (#13).
- **Mitigación:** `apofis status` muestra el tamaño del mundo y el disco libre, y la retención de backups se revisa si el mundo crece rápido.
- Si el disco se vuelve un problema, se puede añadir un borde más adelante sin perder lo construido dentro.

## 6. Plugins esenciales

### Origen y versiones

Las versiones exactas viven en `docker-compose.yml`; la imagen descarga los plugins al arrancar y nunca se copian a mano.

| Plugin | De dónde sale | Cómo se fija |
|---|---|---|
| LuckPerms, CoreProtect, GriefPrevention, EssentialsX, EssentialsX Spawn, ViaVersion, Chunky, VaultUnlocked, QuickShop-Hikari | Modrinth (`MODRINTH_PROJECTS`), todos en versión estable | Por **ID de versión**, que identifica un archivo concreto |
| spark | Viene **incluido en Paper** | No se instala aparte (RF-07) |

**Cómo se actualizan:** Dependabot no ve estas versiones, así que se suben a mano con un PR que cambie el ID o la URL. La prueba de arranque de la CI comprueba que los cinco plugins cargan y que spark responde. Si un plugin cambia el formato de sus datos, se hace backup antes de desplegar.

### Rangos (LuckPerms)

| Rango | Puede | Permisos |
|---|---|---|
| `default` (jugador) | Jugar, reclamar terreno, hasta 3 homes, `/tpa`, `/spawn`, `/back` (también al lugar de su muerte), mensajes privados, `/list`, `/rules` | `essentials.home`, `sethome`, `delhome`, `sethome.multiple`, `tpa`, `tpaccept`, `tpdeny`, `spawn`, `back`, `back.ondeath`, `msg`, `r`, `list`, `help`, `rules`, `motd`. Crear claims ya viene permitido por GriefPrevention |
| `mod` (hereda de jugador) | Lo anterior + 5 homes, expulsar, silenciar, banear temporalmente y desbanear, inspeccionar, consultar, revertir y restaurar con CoreProtect, ver claims ajenos | `essentials.sethome.multiple.vip`, `kick`, `mute`, `tempban`, `unban`, `coreprotect.inspect`, `lookup`, `rollback`, `restore`, `griefprevention.claimslistother` |
| `admin` (hereda de mod) | Todo, incluidos homes sin límite | `*` |

**Decidido (2026-12-22, #11):** `/back` también lleva al lugar de la muerte (`essentials.back.ondeath`). El riesgo sigue existiendo: el inventario queda en el suelo y otro jugador puede llegar antes.

**Cómo se aplican:** los permisos son comandos `lp` en `RCON_CMDS_STARTUP` del compose (versionados y revisables en cada PR), y se ejecutan en cada arranque. **Quitar una línea no quita el permiso**, porque LuckPerms lo guarda en su base de datos: hay que añadir `lp group <rango> permission unset <permiso>`. Asignar un rango a alguien es una operación, no configuración: `lp user <nombre> parent add mod` desde la consola. Los admins además son op (`OPS` en `.env`).

### Ajustes clave

| Plugin | Ajuste | Valor inicial | Motivo |
|---|---|---|---|
| GriefPrevention | Bloques de claim iniciales y por hora | Valores por defecto | Se ajustan tras la primera semana según el uso |
| GriefPrevention | Claim de admin en el spawn | Sí | Sustituye a `spawn-protection` |
| CoreProtect | Retención de registros | Purga mensual de lo que tenga más de 60 días (`/co purge t:60d`) | Controla el tamaño de su base de datos |
| EssentialsX + EssentialsX Spawn | Módulos | Solo esos dos | `/spawn` vive en el módulo Spawn; el resto no hace falta |
| EssentialsX | Homes por rango | Jugador 3 · mod 5 · admin sin límite | Usa los grupos que ya trae su config por defecto (`default: 3`, `vip: 5`) mediante permisos, sin tocar su config |
| LuckPerms | Cómo se versiona | Comandos `lp` en `RCON_CMDS_STARTUP` del compose | LuckPerms guarda los permisos en su base de datos, no en YAML; los comandos versionados mantienen la trazabilidad |
| spark | — | Por defecto (incluido en Paper) | Se usa bajo demanda: `/spark tps`, `/spark profiler` |
| EssentialsX | Economía (RF-08, #12) | Moneda `$`, **saldo inicial 100** (parche `config/patches/essentials.json`; por defecto 0) | Con saldo 0, en una economía solo entre jugadores nadie puede hacer la primera compra. **Decisión a revisar:** el importe, y si se añaden otras fuentes de dinero (premios de admin con `/eco give`, venta al server con `/sell`) |
| VaultUnlocked | Puente de economía | Por defecto | Reemplazo mantenido de Vault (se registra como `Vault`): conecta la economía de EssentialsX con QuickShop |
| QuickShop-Hikari | Tiendas en cofres (RF-08, #12) | Por defecto | El jugador crea, gestiona y consulta el historial de sus tiendas. **No** puede crear tiendas de admin, tiendas en cofres de ender ni librarse de impuestos |
| Chunky | Pregeneración (RF-09, #13) | Radio 3000 alrededor del spawn y 375 en el Nether (÷ 8), lanzado a mano con `apofis pregenerar` | El mundo no tiene borde, así que se pregenera solo el centro, donde se concentra la actividad. Unos 1–2 GB; el tamaño real se anota al hacerlo. Chunky guarda el progreso y se puede pausar y reanudar |

## 7. A validar en la primera sesión

Los resultados se anotan en el issue de la sesión de prueba del MVP.

- **CPU:** si el MSPT pasa de 40 ms de forma sostenida, bajar `simulation-distance` a 6; si no basta, revisar entidades y granjas con spark.
- **RAM:** uso del heap tras 1 h; si sobra mucho, bajar a 5 GB.
- **Red:** ping de cada jugador a través del túnel (objetivo < 80 ms).
- **Disco:** tamaño del mundo tras la sesión. Después se revisa semanalmente con `apofis status`, porque no hay borde.
