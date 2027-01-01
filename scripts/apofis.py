#!/usr/bin/env python3
"""CLI de administración de Apofis (issues #10, #46, #54 y #70).

Desde la PC del admin opera el server por SSH: funciona igual en Windows, Linux y macOS,
con Python 3.10 o posterior (solo la biblioteca estándar) y el cliente OpenSSH (ssh y
scp). La configuración se lee de ~/.apofis.json (plantilla:
scripts/apofis.config.example.json).

En la propia PC del server funciona sin configuración: usa Docker directamente.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import posixpath
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

RUTA_CONFIG = Path.home() / ".apofis.json"
# Carpeta del repo en la que está esta CLI
REPO = Path(__file__).resolve().parent.parent

# Estado del server en un solo viaje por SSH (ver comando_script).
ESTADO_REMOTO = r"""
id=$(docker compose ps -q mc 2>/dev/null)
if [ -z "$id" ]; then echo "Estado:    apagado"; exit 0; fi
limpiar() { sed -E 's/\x1b\[[0-9;]*m//g; s/§.//g'; }
echo "Estado:    $(docker inspect -f '{{.State.Status}}{{if .State.Health}} ({{.State.Health.Status}}){{end}}' "$id")"
echo "Jugadores: $(docker compose exec -T mc rcon-cli minecraft:list 2>/dev/null | limpiar | head -1)"
echo "TPS:       $(docker compose exec -T mc rcon-cli tps 2>/dev/null | limpiar | head -1)"
echo "RAM:       $(docker stats --no-stream --format '{{.MemUsage}}' "$id")"
echo "Mundo:     $(du -shc data/world data/world_nether data/world_the_end 2>/dev/null | tail -1 | cut -f1)"
echo "Disco:     $(df -h . | awk 'NR==2 {print $4 " libres de " $2}')"
ultimo=$(ls -t backups/ 2>/dev/null | grep -v '^latest' | head -1)
echo "Backup:    ${ultimo:-ninguno}"
tunel=$(docker compose ps -a --format '{{.State}}' tunnel 2>/dev/null | head -1)
echo "Túnel:     ${tunel:-no creado}"
"""

# Terminal del server (#70): el log en vivo y, debajo, los comandos por RCON. Así se ven
# también las respuestas que algunos plugins (LuckPerms, spark) escriben en el log en
# lugar de devolverlas por RCON. El log va en segundo plano, donde bash le da una entrada
# estándar vacía, para no quitarle el teclado a rcon-cli.
CONSOLA = r"""
echo "Terminal de Apofis: escribe comandos sin '/'. Para salir: exit o Ctrl+C (el server sigue encendido)."
docker compose logs -f --tail 20 --no-log-prefix mc &
logs=$!
trap 'kill $logs 2>/dev/null' EXIT
sleep 1
docker compose exec mc rcon-cli
"""

# Nombre de las copias que crea itzg/mc-backup: world-AAAAMMDD-HHMMSS.tar.zst
PATRON_COPIA = re.compile(r"^.+-\d{8}-\d{6}\.(tar\.zst|tar\.gz|tgz)$")


class ErrorApofis(Exception):
    """Error esperado: se muestra al usuario sin traza."""


# ---------------------------------------------------------------- configuración


def normalizar_config(datos: dict, origen: str = "la configuración") -> dict:
    """Valida el JSON de configuración y aplica los valores por defecto.

    Con "Host": "local" la CLI corre en la propia PC del server y no usa SSH.
    """
    local = datos.get("Host") == "local"
    obligatorios = ("Host",) if local else ("Host", "Usuario", "RutaRepo")
    faltan = [campo for campo in obligatorios if not datos.get(campo)]
    if faltan:
        raise ErrorApofis(f"Faltan campos en {origen}: {', '.join(faltan)}")
    carpeta = datos.get("CarpetaBackups") or str(Path.home() / "apofis-backups")
    return {
        "local": local,
        "host": datos["Host"],
        "usuario": datos.get("Usuario") or "",
        "ruta_repo": datos.get("RutaRepo") or str(REPO),
        "puerto": int(datos.get("Puerto") or 22),
        "mac": datos.get("Mac") or "",
        "broadcast": datos.get("Broadcast") or "255.255.255.255",
        "carpeta_backups": Path(carpeta).expanduser(),
        "max_copias": int(datos.get("MaxCopiasLocales") or 1),
    }


def en_el_server(repo: Path = REPO, sistema: str = os.name) -> bool:
    """La CLI corre en la propia PC del server: Linux, el repo con su .env y Docker."""
    return (sistema == "posix" and (repo / "docker-compose.yml").is_file()
            and (repo / ".env").is_file() and shutil.which("docker") is not None)


def cargar_config(ruta: Path = RUTA_CONFIG, repo: Path = REPO) -> dict:
    if not ruta.exists():
        # En la PC del server no hace falta configurar nada: se opera en local (#70)
        if en_el_server(repo):
            return normalizar_config({"Host": "local", "RutaRepo": str(repo)})
        raise ErrorApofis(
            f"No existe {ruta}. Copia scripts/apofis.config.example.json a esa ruta y ajusta los valores."
        )
    try:
        # utf-8-sig: acepta el archivo aunque un editor de Windows le haya puesto BOM
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise ErrorApofis(f"{ruta} no es un JSON válido: {error}") from error
    return normalizar_config(datos, str(ruta))


# ------------------------------------------------------------------------- SSH


def destino(cfg: dict) -> str:
    return f"{cfg['usuario']}@{cfg['host']}"


def comando_ssh(cfg: dict, bash: str, interactivo: bool = False) -> list[str]:
    """Comando ssh que ejecuta `bash` en la carpeta del repo, en la PC del server."""
    opciones = ["-t"] if interactivo else ["-o", "BatchMode=yes"]
    remoto = f"cd {shlex.quote(cfg['ruta_repo'])} && {bash}"
    return ["ssh", "-p", str(cfg["puerto"]), *opciones, destino(cfg), remoto]


def comando_servidor(cfg: dict, bash: str, interactivo: bool = False) -> list[str]:
    """Comando que ejecuta `bash` en la carpeta del repo del server: por SSH desde la PC
    del admin, o directamente si la CLI corre en el propio server (#70)."""
    if cfg["local"]:
        return ["bash", "-c", f"cd {shlex.quote(cfg['ruta_repo'])} && {bash}"]
    return comando_ssh(cfg, bash, interactivo)


def exigir_pc_admin(cfg: dict, que: str) -> None:
    if cfg["local"]:
        raise ErrorApofis(f"{que} se hace desde tu PC de administración, no desde el server.")


def ejecutar(argumentos: list[str], capturar: bool = False) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            argumentos, capture_output=capturar, text=True, encoding="utf-8", errors="replace"
        )
    except FileNotFoundError as error:
        pista = " Instala el cliente OpenSSH (ssh y scp)." if argumentos[0] in ("ssh", "scp") else ""
        raise ErrorApofis(f"No se encontró '{argumentos[0]}'.{pista}") from error


def comando_script(script: str) -> str:
    """Comando que ejecuta un script de varias líneas en el server.

    Viaja en base64 para no depender de comillas ni saltos de línea entre sistemas, y
    como argumento de `bash -c`, no por la entrada estándar: `docker compose exec -T`
    lee esa entrada y se tragaría el resto del script (#66).
    """
    codificado = base64.b64encode(script.strip().encode("utf-8")).decode("ascii")
    return f'bash -c "$(echo {codificado} | base64 -d)"'


def remoto(cfg: dict, bash: str, interactivo: bool = False, capturar: bool = False):
    return ejecutar(comando_servidor(cfg, bash, interactivo), capturar)


def ssh_disponible(cfg: dict) -> bool:
    if cfg["local"]:
        return True
    argumentos = ["ssh", "-p", str(cfg["puerto"]), "-o", "BatchMode=yes",
                  "-o", "ConnectTimeout=5", destino(cfg), "true"]
    return ejecutar(argumentos, capturar=True).returncode == 0


def esperar_servidor(cfg: dict, segundos: int = 300) -> bool:
    """Espera a que el server responda por RCON."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        prueba = "docker compose exec -T mc rcon-cli minecraft:list >/dev/null 2>&1"
        if remoto(cfg, prueba, capturar=True).returncode == 0:
            return True
        time.sleep(5)
    return False


# ---------------------------------------------------------------- Wake-on-LAN


def paquete_wol(mac: str) -> bytes:
    """Paquete mágico: 6 bytes 0xFF seguidos de la MAC repetida 16 veces."""
    partes = re.split(r"[:-]", mac.strip())
    if len(partes) != 6 or not all(re.fullmatch(r"[0-9A-Fa-f]{2}", p) for p in partes):
        raise ErrorApofis(f"MAC no válida: {mac!r} (formato AA:BB:CC:DD:EE:FF)")
    return b"\xff" * 6 + bytes(int(p, 16) for p in partes) * 16


def enviar_wol(mac: str, broadcast: str) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexion:
        conexion.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        conexion.sendto(paquete_wol(mac), (broadcast, 9))


# ------------------------------------------------------------------- backups


def es_copia(nombre: str) -> bool:
    return bool(PATRON_COPIA.match(nombre)) and not nombre.startswith("latest")


def plan_descargas(remotas: list[str], locales: set[str]) -> list[str]:
    """Copias del server que aún no están en la PC de administración."""
    return sorted(n for n in remotas if es_copia(n) and n not in locales)


def plan_poda(locales: list[str], maximo: int) -> list[str]:
    """Copias locales más antiguas que sobran para quedarse con `maximo`."""
    copias = sorted(n for n in locales if es_copia(n))
    if maximo <= 0 or len(copias) <= maximo:
        return []
    return copias[: len(copias) - maximo]


def descargar_backups(cfg: dict) -> None:
    """Copia a la PC de administración los backups nuevos del server (RF-15, #46)."""
    exigir_pc_admin(cfg, "Copiar los backups a tu PC")
    listado = remoto(cfg, "ls -1 backups/ 2>/dev/null", capturar=True)
    if listado.returncode != 0:
        raise ErrorApofis("No se pudo listar backups/ en el server.")
    carpeta: Path = cfg["carpeta_backups"]
    carpeta.mkdir(parents=True, exist_ok=True)
    locales = {p.name for p in carpeta.iterdir() if p.is_file()}
    nuevas = plan_descargas(listado.stdout.split(), locales)
    for nombre in nuevas:
        origen = posixpath.join(cfg["ruta_repo"], "backups", nombre)
        parcial = carpeta / (nombre + ".parcial")
        copia = ejecutar(["scp", "-P", str(cfg["puerto"]), "-o", "BatchMode=yes",
                          f"{destino(cfg)}:{origen}", str(parcial)])
        if copia.returncode != 0:
            parcial.unlink(missing_ok=True)
            raise ErrorApofis(f"Falló la descarga de {nombre}.")
        # Solo se da por buena al terminar: una descarga cortada no cuenta como copia
        parcial.replace(carpeta / nombre)
        print(f"  descargado {nombre}")
    sobrantes = plan_poda([p.name for p in carpeta.iterdir() if p.is_file()], cfg["max_copias"])
    for nombre in sobrantes:
        (carpeta / nombre).unlink()
    print(f"Backups en {carpeta}: {len(nuevas)} nuevos, {len(sobrantes)} antiguos borrados "
          f"(se guardan los {cfg['max_copias']} más recientes).")


# ---------------------------------------------------------------- pregenerar


def comandos_pregenerar(radio: int) -> list[str]:
    """Comandos de Chunky: el mundo normal alrededor del spawn y el Nether en proporción (÷ 8)."""
    if radio <= 0:
        raise ErrorApofis("El radio debe ser un número de bloques mayor que 0.")
    return [
        "chunky world world", "chunky spawn", f"chunky radius {radio}", "chunky start",
        "chunky world world_nether", "chunky center 0 0", f"chunky radius {max(radio // 8, 1)}", "chunky start",
    ]


# ------------------------------------------------------------------- comandos


def mostrar_estado(cfg: dict) -> None:
    salida = remoto(cfg, comando_script(ESTADO_REMOTO), capturar=True)
    print(salida.stdout, end="")
    if salida.returncode != 0:
        raise ErrorApofis(salida.stderr.strip() or "No se pudo obtener el estado.")


def cmd_wake(cfg: dict, _args) -> None:
    exigir_pc_admin(cfg, "Encender la PC con Wake-on-LAN")
    if not cfg["mac"]:
        raise ErrorApofis("Falta el campo 'Mac' en la configuración para usar Wake-on-LAN.")
    enviar_wol(cfg["mac"], cfg["broadcast"])
    print("Paquete de Wake-on-LAN enviado.")


def cmd_start(cfg: dict, _args) -> None:
    if not ssh_disponible(cfg):
        if not cfg["mac"]:
            raise ErrorApofis("La PC del server no responde por SSH y no hay MAC configurada para despertarla.")
        print("La PC no responde: enviando Wake-on-LAN...")
        enviar_wol(cfg["mac"], cfg["broadcast"])
        limite = time.monotonic() + 180
        while not ssh_disponible(cfg):
            if time.monotonic() > limite:
                raise ErrorApofis("La PC no respondió por SSH en 3 minutos.")
            time.sleep(5)
    print("Levantando el stack...")
    if remoto(cfg, "docker compose up -d").returncode != 0:
        raise ErrorApofis("docker compose up falló. ¿Falta secrets/playit_secret_key? Ver docs/PLAYIT.md.")
    print("Esperando a que Paper esté listo...")
    if not esperar_servidor(cfg):
        raise ErrorApofis("El server no respondió en 5 minutos. Revisa: apofis logs")
    print("Apofis en línea.")
    mostrar_estado(cfg)


def cmd_stop(cfg: dict, args) -> None:
    if args.aviso > 0:
        mensaje = shlex.quote(f"minecraft:say El server se apagará en {args.aviso} segundos")
        remoto(cfg, f"docker compose exec -T mc rcon-cli {mensaje} >/dev/null", capturar=True)
        print(f"Aviso enviado al chat; esperando {args.aviso} s...")
        time.sleep(args.aviso)
    print("Backup final...")
    if remoto(cfg, "docker compose exec -T backup backup now").returncode != 0:
        print("Aviso: el backup final falló; se apaga igualmente (queda el último backup horario).")
    if cfg["local"]:
        print("El backup queda en backups/. Para copiarlo a tu PC: apofis backups desde ahí.")
    else:
        print("Copiando los backups a esta PC...")
        try:
            descargar_backups(cfg)
        except ErrorApofis as error:
            print(f"Aviso: {error}")
    print("Apagando (Paper guarda el mundo al cerrar)...")
    if remoto(cfg, "docker compose down").returncode != 0:
        raise ErrorApofis("docker compose down falló. Revisa: apofis logs")
    print("Apofis apagado.")
    if args.apagar_pc:
        print("Apagando la PC del server (pedirá tu contraseña de sudo)...")
        remoto(cfg, "sudo shutdown -h now", interactivo=True)


def cmd_status(cfg: dict, _args) -> None:
    mostrar_estado(cfg)


def cmd_console(cfg: dict, _args) -> None:
    remoto(cfg, comando_script(CONSOLA), interactivo=True)


def cmd_logs(cfg: dict, _args) -> None:
    remoto(cfg, "docker compose logs -f --tail 100 mc", interactivo=True)


def cmd_backup(cfg: dict, _args) -> None:
    if remoto(cfg, "docker compose exec -T backup backup now").returncode != 0:
        raise ErrorApofis("El backup falló. ¿Está encendido el server?")
    print("Backup hecho.")


def cmd_backups(cfg: dict, _args) -> None:
    descargar_backups(cfg)


def cmd_pregenerar(cfg: dict, args) -> None:
    if args.pausar:
        comandos = ["chunky pause"]
    elif args.continuar:
        comandos = ["chunky continue"]
    else:
        comandos = comandos_pregenerar(args.radio)
    for comando in comandos:
        resultado = remoto(cfg, f"docker compose exec -T mc rcon-cli {shlex.quote(comando)}", capturar=True)
        if resultado.returncode != 0:
            raise ErrorApofis(f"Falló '{comando}'. ¿Está encendido el server?")
    if args.pausar:
        print("Pregeneración pausada. Continúa con: apofis pregenerar --continuar")
    elif args.continuar:
        print("Pregeneración reanudada.")
    else:
        print(f"Pregeneración iniciada: radio {args.radio} en el mundo normal y {max(args.radio // 8, 1)} "
              "en el Nether. Sigue el progreso con: apofis logs")


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apofis",
        description="Administra el server de Minecraft Apofis: por SSH desde tu PC, o en el propio server.",
    )
    sub = parser.add_subparsers(dest="comando", required=True, metavar="comando")
    sub.add_parser("start", help="enciende la PC si hace falta, levanta el stack y espera a Paper").set_defaults(func=cmd_start)
    stop = sub.add_parser("stop", help="avisa, hace un backup final, lo copia a esta PC y apaga")
    stop.add_argument("--aviso", type=int, default=30, help="segundos de aviso en el chat (0 = sin aviso)")
    stop.add_argument("--apagar-pc", action="store_true", help="apaga también la PC del server")
    stop.set_defaults(func=cmd_stop)
    sub.add_parser("status", help="estado, jugadores, TPS, RAM, mundo, disco, backup y túnel").set_defaults(func=cmd_status)
    sub.add_parser("console", help="terminal del server: log en vivo y comandos (RCON)").set_defaults(func=cmd_console)
    sub.add_parser("logs", help="logs del server en vivo").set_defaults(func=cmd_logs)
    sub.add_parser("backup", help="backup manual inmediato en el server").set_defaults(func=cmd_backup)
    sub.add_parser("backups", help="copia a esta PC los backups nuevos del server").set_defaults(func=cmd_backups)
    sub.add_parser("wake", help="enciende la PC del server (Wake-on-LAN)").set_defaults(func=cmd_wake)
    preg = sub.add_parser("pregenerar", help="pregenera el centro del mapa con Chunky (sin nadie jugando)")
    preg.add_argument("--radio", type=int, default=3000, help="radio en bloques alrededor del spawn (por defecto 3000)")
    accion = preg.add_mutually_exclusive_group()
    accion.add_argument("--pausar", action="store_true", help="pausa la pregeneración en curso")
    accion.add_argument("--continuar", action="store_true", help="reanuda una pregeneración pausada")
    preg.set_defaults(func=cmd_pregenerar)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Salida en UTF-8 en todos los sistemas, también cuando va por una tubería en Windows
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            # line_buffering: cada línea sale al momento, en orden con la de docker
            flujo.reconfigure(encoding="utf-8", line_buffering=True)
    args = crear_parser().parse_args(argv)
    try:
        args.func(cargar_config(), args)
    except ErrorApofis as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
