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
| Versión de Minecraft | **26.3**, fijada en `docker-compose.yml` | RF-01, RF-23. A 2026-12-05 es la única con soporte de Paper (la 26.2 lo perdió el 2026-11-03) |
| Build de Paper | **273** (canal estable, 2026-12-01) | Las actualizaciones son deliberadas |
| Imagen | `itzg/minecraft-server`, variante `java25`, con el tag fijado en `docker-compose.yml` | RF-23. Paper 26.3 exige Java 25. El tag exacto no se repite aquí porque Dependabot lo actualiza en el compose |
| Memoria de Java (heap) | 6 GB (`MEMORY=6G`); 5 GB si la PC tiene 8 GB | Suficiente para 15 jugadores con plugins. Dar mucha más no mejora el rendimiento y le quita RAM al sistema y a la caché de disco |
| Flags de la JVM | Las que **recomienda Paper para 26.3**, publicadas en su API (`JVM_XX_OPTS`) | Fuente oficial y específica de la versión, en lugar de las flags genéricas de Aikar. Al subir de versión se revisan |
| Límite de memoria del contenedor | Heap + ~1,5 GB | Java usa memoria fuera del heap; un límite demasiado justo provoca cierres por falta de memoria |

## 3. `server.properties` — ajustes técnicos

| Propiedad | Valor | Defecto | Motivo |
|---|---|---|---|
| `online-mode` | `true` | `true` | RF-02: solo cuentas oficiales |
| `white-list` | `true` | `false` | RF-02 |
| `enforce-whitelist` | `true` | `false` | Expulsa al momento a quien se quite de la lista |
| `max-players` | `20` | `20` | Margen sobre los 15 previstos |
| `view-distance` | `10` (`8` si la PC está en el mínimo de hardware) | `10` | Lo que ven los jugadores; cuesta sobre todo red y RAM |
| `simulation-distance` | `8` | `10` | Lo que "funciona" alrededor de cada jugador (mobs, cultivos, redstone); es lo que más CPU consume. Se baja a `6` solo si spark muestra lag |
| `enable-rcon` | `true` | `false` | Lo usan la CLI y los backups; el puerto no sale de la red de Docker |
| `enable-command-block` | `false` | `false` | Sin bloques de comandos en survival |
| `enable-query` | `false` | `false` | No hace falta |

## 4. Paper — ajustes seguros

En `paper-global.yml` y `paper-world-defaults.yml`. Ninguno cambia la mecánica del juego.

**Cómo se aplican:** con parches JSON en `config/patches/`, que cambian solo las claves indicadas sobre la configuración por defecto de Paper; nunca se copia el archivo entero. La imagen descarga antes la configuración por defecto de la versión, así que los parches funcionan desde el primer arranque. `proxies.proxy-protocol` se activa junto con el túnel (#7), porque desactiva la entrada directa.

| Ajuste | Valor | Defecto | Motivo |
|---|---|---|---|
| `proxies.proxy-protocol` (global) | `true` | `false` | ADR-006: Paper recibe la IP real desde el túnel. Con esto rechaza cualquier conexión directa sin la cabecera del túnel |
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
| `motd` | `Apofis` | Valor por defecto, no se discutió |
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

GriefPrevention puede traer alguna de estas protecciones activada por defecto en mundos con PvP: hay que **desactivarlas explícitamente** en su config (#8). Las tres últimas se pueden activar más adelante sin tocar el mundo; si se ven abusos, se abre un issue.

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
| LuckPerms, CoreProtect, GriefPrevention | Modrinth (`MODRINTH_PROJECTS`) | Por **ID de versión**, que identifica un archivo concreto |
| EssentialsX + EssentialsX Spawn | Build de desarrollo oficial, del repo Maven de snapshots de EssentialsX (`PLUGINS`) | Por URL con fecha y número de build. Es temporal hasta que exista versión estable para 26.3 (RF-01, #35) |
| spark | Viene **incluido en Paper** | No se instala aparte (RF-07) |

**Cómo se actualizan:** Dependabot no ve estas versiones, así que se suben a mano con un PR que cambie el ID o la URL. La prueba de arranque de la CI comprueba que los cinco plugins cargan y que spark responde. Si un plugin cambia el formato de sus datos, se hace backup antes de desplegar.

### Rangos (LuckPerms)

| Rango | Puede |
|---|---|
| `default` (jugador) | Jugar, reclamar terreno, homes, `/tpa`, `/spawn`, `/back` |
| `mod` | Lo anterior + expulsar, silenciar, banear temporalmente, inspeccionar y revertir con CoreProtect, ver claims ajenos |
| `admin` | Todo |

### Ajustes clave

| Plugin | Ajuste | Valor inicial | Motivo |
|---|---|---|---|
| GriefPrevention | Bloques de claim iniciales y por hora | Valores por defecto | Se ajustan tras la primera semana según el uso |
| GriefPrevention | Claim de admin en el spawn | Sí | Sustituye a `spawn-protection` |
| CoreProtect | Retención de registros | Purga mensual de lo que tenga más de 60 días (`/co purge t:60d`) | Controla el tamaño de su base de datos |
| EssentialsX + EssentialsX Spawn | Módulos | Solo esos dos | `/spawn` vive en el módulo Spawn; el resto no hace falta |
| EssentialsX | Homes por rango | Jugador 3 · mod 5 · admin sin límite | |
| LuckPerms | Cómo se versiona | Script de comandos `/lp` en `config/luckperms/` que se aplica al desplegar | LuckPerms guarda los permisos en su base de datos, no en YAML; el script mantiene la trazabilidad |
| spark | — | Por defecto (incluido en Paper) | Se usa bajo demanda: `/spark tps`, `/spark profiler` |

## 7. A validar en la primera sesión

Los resultados se anotan en el issue de la sesión de prueba del MVP.

- **CPU:** si el MSPT pasa de 40 ms de forma sostenida, bajar `simulation-distance` a 6; si no basta, revisar entidades y granjas con spark.
- **RAM:** uso del heap tras 1 h; si sobra mucho, bajar a 5 GB.
- **Red:** ping de cada jugador a través del túnel (objetivo < 80 ms).
- **Disco:** tamaño del mundo tras la sesión. Después se revisa semanalmente con `apofis status`, porque no hay borde.
