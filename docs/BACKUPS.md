# Backups — Apofis

Requisitos: RF-14 a RF-16, RNF-03 (pérdida máxima ≤ 1 h) y RNF-04 (restauración ≤ 30 min). Servicio `backup` en [docker-compose.yml](../docker-compose.yml), con la imagen `itzg/mc-backup`.

## Qué se copia y cuándo

| | |
|---|---|
| **Frecuencia** | Cada hora mientras el server está encendido; la primera, 5 minutos después de arrancar |
| **Qué** | Todo `data/` (mundos y datos de los plugins: claims, registros de CoreProtect, rangos), sin los `.jar`, la caché ni los logs, que se recuperan solos |
| **Cómo** | Por RCON pausa el guardado automático del server, fuerza un guardado, copia y lo reactiva, para que la copia sea coherente aunque haya gente jugando |
| **Formato** | `tar` comprimido con zstd, en `backups/`. `backups/latest.tar.zst` apunta siempre a la última copia |
| **Retención** | **Una sola copia** (#64): cada backup nuevo reemplaza al anterior cuando termina. Ver [Por qué solo una copia](#por-qué-solo-una-copia) |
| **Al apagar** | `apofis stop` hace un backup final y lo copia a tu PC de administración antes de apagar |
| **Copia fuera del server** | En tu PC de administración (Windows o Linux), en `CarpetaBackups` de `~/.apofis.json` (por defecto `~/apofis-backups`). También una sola copia, la más reciente (`MaxCopiasLocales`, por defecto 1) |

`backups/` está fuera de git. Lo ideal es que esté en **otro disco** distinto del de `data/`: basta con montar ese disco en la carpeta `backups/` del repo.

## Copia en tu PC de administración (RF-15)

Si el disco o la PC del server fallan, las copias de `backups/` se perderían con ellas. Por eso la CLI las copia a tu PC:

- **`apofis backups`:** descarga por `scp` las copias que aún no tienes y borra las más antiguas por encima del límite. Una descarga cortada no se da por buena: se guarda primero como `.parcial`.
- **`apofis stop`:** lo hace solo, tras el backup final.

Para restaurar desde tu PC, primero sube la copia al server (`scp <copia> apofis:~/apofis/backups/`) y sigue los pasos de [Restaurar](#restaurar).

**Por qué no se pausan los backups sin jugadores:** la opción `PAUSE_IF_NO_PLAYERS` consulta el puerto del juego, y con Proxy Protocol (ADR-006) el server rechaza esa consulta: los backups se detendrían sin avisar. Como el server es bajo demanda, solo está encendido mientras se juega.

## Por qué solo una copia

Decidido por el admin (#64): el otro server de la PC llegó a casi 100 GB en backups. Con un mundo sin borde, guardar muchas copias multiplica el tamaño del mundo (48 copias de un mundo de 2 GB serían 96 GB). Con una sola, los backups ocupan como mucho lo que ocupa el mundo comprimido. Durante unos segundos, mientras se escribe la copia nueva, conviven las dos.

| Se mantiene | Se pierde |
|---|---|
| Copia cada hora y al apagar (RF-14): como mucho se pierde 1 h de juego (RNF-03) | El historial: no se puede volver a un estado anterior a la última copia |
| Copia en tu PC de administración (RF-15), por si falla la PC del server | Margen para notar un problema: si el mundo se daña y no te das cuenta antes del siguiente backup, la copia buena se reemplaza |

**El griefing no depende de los backups:** se deshace con el rollback de CoreProtect (`/co rollback`), que guarda su propio registro de 60 días.

**Antes de un cambio arriesgado** (subir de versión, cambiar plugins), guarda una copia **fuera de `backups/`**, para que no la reemplace el siguiente backup:

```sh
mkdir -p ~/apofis-guardadas
cp backups/latest.tar.zst ~/apofis-guardadas/antes-de-X.tar.zst
```

Dentro de `backups/` no sirve: la limpieza deja solo el archivo `.tar.zst` más reciente, se llame como se llame. Las copias de `~/apofis-guardadas` se quedan hasta que las borres tú. `apofis actualizar` guarda ahí `antes-de-actualizar.tar.zst` antes de cada actualización que reinicia ([ACTUALIZACIONES.md](ACTUALIZACIONES.md)).

Para guardar más copias, sube `PRUNE_BACKUPS_COUNT` en `docker-compose.yml` y `MaxCopiasLocales` en `~/.apofis.json`.

## Backup manual

```sh
docker compose exec backup backup now
```

Con la CLI: `apofis backup` (y `apofis backups` para traerla a tu PC).

## Restaurar

> ⚠️ Restaurar **sustituye el mundo actual** por el de la copia. Se pierde lo jugado después de esa copia. La carpeta actual no se borra: se aparta por si hay que volver atrás.

En la PC del server, desde la carpeta del repo:

```sh
ls -lh backups/                              # elige la copia (o usa latest.tar.zst)
docker compose stop mc backup
mv data "data.antes-de-restaurar-$(date +%Y%m%d-%H%M)"
mkdir data
tar -xf backups/latest.tar.zst -C data       # o el archivo elegido
docker compose up -d
docker compose logs -f mc                    # espera a "Done"
```

Al arrancar, la imagen vuelve a descargar Paper y los plugins (los `.jar` no van en las copias). Cuando compruebes en el juego que todo está bien, puedes borrar `data.antes-de-restaurar-*`.

**Probado en la CI:** cada PR hace un backup, aparta `data/`, restaura la copia y comprueba que la semilla del mundo es la misma. El tiempo de restauración queda en el log de la prueba de arranque.
