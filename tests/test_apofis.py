"""Tests de la CLI apofis (#54). Solo biblioteca estándar: python -m unittest discover -s tests"""

import base64
import io
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apofis  # noqa: E402

CONFIG_MINIMA = {"Host": "servidor", "Usuario": "admin", "RutaRepo": "/home/admin/apofis"}


class TestConfig(unittest.TestCase):
    def test_valores_por_defecto(self):
        cfg = apofis.normalizar_config(CONFIG_MINIMA)
        self.assertEqual(cfg["puerto"], 22)
        self.assertEqual(cfg["broadcast"], "255.255.255.255")
        self.assertEqual(cfg["max_copias"], 1)
        self.assertEqual(cfg["mac"], "")
        self.assertEqual(cfg["carpeta_backups"], Path.home() / "apofis-backups")

    def test_faltan_campos(self):
        with self.assertRaises(apofis.ErrorApofis) as ctx:
            apofis.normalizar_config({"Host": "servidor"})
        self.assertIn("Usuario", str(ctx.exception))
        self.assertIn("RutaRepo", str(ctx.exception))

    def test_archivo_con_bom(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "apofis.json"
            ruta.write_text('{"Host": "s", "Usuario": "u", "RutaRepo": "/r", "Puerto": 2222}',
                            encoding="utf-8-sig")
            self.assertEqual(apofis.cargar_config(ruta)["puerto"], 2222)

    def test_archivo_inexistente(self):
        with self.assertRaises(apofis.ErrorApofis) as ctx:
            apofis.cargar_config(Path(tempfile.gettempdir()) / "no-existe-apofis.json",
                                 repo=Path(tempfile.gettempdir()))
        self.assertIn("apofis.config.example.json", str(ctx.exception))

    def test_json_invalido(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "apofis.json"
            ruta.write_text("{roto", encoding="utf-8")
            with self.assertRaises(apofis.ErrorApofis):
                apofis.cargar_config(ruta)


class TestSsh(unittest.TestCase):
    def setUp(self):
        self.cfg = apofis.normalizar_config({**CONFIG_MINIMA, "Puerto": 2222})

    def test_no_interactivo_usa_batchmode(self):
        cmd = apofis.comando_ssh(self.cfg, "docker compose ps")
        self.assertEqual(cmd[:3], ["ssh", "-p", "2222"])
        self.assertIn("BatchMode=yes", cmd)
        self.assertNotIn("-t", cmd)
        self.assertEqual(cmd[-2], "admin@servidor")
        self.assertEqual(cmd[-1], "cd /home/admin/apofis && docker compose ps")

    def test_interactivo_usa_tty(self):
        cmd = apofis.comando_ssh(self.cfg, "docker compose logs", interactivo=True)
        self.assertIn("-t", cmd)
        self.assertNotIn("BatchMode=yes", cmd)

    def test_ruta_con_espacios_va_entre_comillas(self):
        cfg = apofis.normalizar_config({**CONFIG_MINIMA, "RutaRepo": "/home/admin/mi server"})
        self.assertTrue(apofis.comando_ssh(cfg, "true")[-1].startswith("cd '/home/admin/mi server' && "))


class TestModoLocal(unittest.TestCase):
    """#70: la CLI también funciona dentro de la PC del server, sin SSH."""

    def test_config_local_no_pide_usuario_ni_ruta(self):
        cfg = apofis.normalizar_config({"Host": "local"})
        self.assertTrue(cfg["local"])
        self.assertEqual(cfg["ruta_repo"], str(apofis.REPO))

    def test_config_remota_no_es_local(self):
        self.assertFalse(apofis.normalizar_config(CONFIG_MINIMA)["local"])

    def test_comando_local_no_usa_ssh(self):
        cfg = apofis.normalizar_config({"Host": "local", "RutaRepo": "/home/admin/mi server"})
        self.assertEqual(apofis.comando_servidor(cfg, "docker compose ps"),
                         ["bash", "-c", "cd '/home/admin/mi server' && docker compose ps"])

    def test_comando_remoto_usa_ssh(self):
        cfg = apofis.normalizar_config(CONFIG_MINIMA)
        self.assertEqual(apofis.comando_servidor(cfg, "true"), apofis.comando_ssh(cfg, "true"))

    def test_detecta_la_pc_del_server(self):
        with tempfile.TemporaryDirectory() as carpeta:
            repo = Path(carpeta)
            (repo / "docker-compose.yml").write_text("name: apofis\n", encoding="utf-8")
            with mock.patch.object(apofis.shutil, "which", return_value="/usr/bin/docker"):
                self.assertFalse(apofis.en_el_server(repo, sistema="posix"))  # aún sin .env
                (repo / ".env").write_text("", encoding="utf-8")
                self.assertTrue(apofis.en_el_server(repo, sistema="posix"))
                self.assertFalse(apofis.en_el_server(repo, sistema="nt"))
            with mock.patch.object(apofis.shutil, "which", return_value=None):
                self.assertFalse(apofis.en_el_server(repo, sistema="posix"))

    def test_sin_configuracion_en_el_server_usa_modo_local(self):
        with tempfile.TemporaryDirectory() as carpeta, \
                mock.patch.object(apofis, "en_el_server", return_value=True):
            cfg = apofis.cargar_config(Path(carpeta) / "no-existe.json", repo=Path(carpeta))
        self.assertTrue(cfg["local"])
        self.assertEqual(cfg["ruta_repo"], str(Path(carpeta)))

    def test_backups_y_wake_solo_desde_la_pc_del_admin(self):
        cfg = apofis.normalizar_config({"Host": "local"})
        for comando in (apofis.cmd_backups, apofis.cmd_wake):
            with self.assertRaises(apofis.ErrorApofis) as ctx:
                comando(cfg, None)
            self.assertIn("PC de administración", str(ctx.exception))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "necesita bash de Linux o macOS")
    def test_terminal_no_le_quita_el_teclado_a_rcon(self):
        # Docker falso: "logs" intenta leer el teclado (no debe poder) y "exec" hace de rcon-cli
        with tempfile.TemporaryDirectory() as carpeta:
            falso = Path(carpeta) / "docker"
            falso.write_text(
                "#!/bin/sh\n"
                'case "$2" in\n'
                '  logs) echo "linea del log"; read -r robado && echo "ROBADO: $robado"; exec sleep 30 ;;\n'
                '  exec) read -r comando; echo "rcon recibe: $comando" ;;\n'
                "esac\n", encoding="utf-8")
            falso.chmod(0o755)
            entorno = {**os.environ, "PATH": f"{carpeta}:{os.environ['PATH']}"}
            salida = subprocess.run(["bash", "-c", apofis.comando_script(apofis.CONSOLA)], input="list\n",
                                    capture_output=True, text=True, env=entorno, timeout=20)
        self.assertIn("linea del log", salida.stdout)
        self.assertIn("rcon recibe: list", salida.stdout)
        self.assertNotIn("ROBADO", salida.stdout)


def png_de_prueba(pixeles, canales=3, filtro=0):
    """Codifica un PNG de 8 bits aplicando a cada fila el filtro indicado (0 a 4)."""
    ancho, paso = len(pixeles[0]), len(pixeles[0]) * canales
    datos, anterior = b"", bytes(paso)
    for fila_pixeles in pixeles:
        fila = bytes(v for pixel in fila_pixeles for v in pixel)
        filtrada = bytearray()
        for i in range(paso):
            a = fila[i - canales] if i >= canales else 0
            b = anterior[i]
            c = anterior[i - canales] if i >= canales else 0
            p = a + b - c
            prediccion = [0, a, b, (a + b) // 2,
                          a if abs(p - a) <= abs(p - b) and abs(p - a) <= abs(p - c)
                          else b if abs(p - b) <= abs(p - c) else c][filtro]
            filtrada.append((fila[i] - prediccion) & 255)
        datos += bytes([filtro]) + bytes(filtrada)
        anterior = fila

    def chunk(tipo, cuerpo):
        return struct.pack(">I", len(cuerpo)) + tipo + cuerpo + struct.pack(">I", zlib.crc32(tipo + cuerpo))

    cabecera = struct.pack(">IIBBBBB", ancho, len(pixeles), 8, {3: 2, 4: 6}[canales], 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", cabecera) + chunk(b"IDAT", zlib.compress(datos))
            + chunk(b"IEND", b""))


def imagen(lado, canales=3):
    return [[((x * 37 + y * 11) % 256, (x * 7 + y * 53) % 256, (x * 101 + y * 3) % 256, 200)[:canales]
             for x in range(lado)] for y in range(lado)]


class TestMenu(unittest.TestCase):
    """#74: menú interactivo con la botella del ícono en la portada."""

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)

    def guardar(self, contenido, nombre="icono.png"):
        ruta = Path(self.carpeta.name) / nombre
        ruta.write_bytes(contenido)
        return ruta

    def test_lee_png_con_los_cinco_filtros(self):
        original = imagen(6)
        esperado = [[pixel[:3] for pixel in fila] for fila in original]
        for filtro in range(5):
            with self.subTest(filtro=filtro):
                ruta = self.guardar(png_de_prueba(original, filtro=filtro))
                self.assertEqual(apofis.leer_png(ruta), esperado)

    def test_lee_png_con_transparencia(self):
        original = imagen(4, canales=4)
        ruta = self.guardar(png_de_prueba(original, canales=4, filtro=4))
        self.assertEqual(apofis.leer_png(ruta), [[pixel[:3] for pixel in fila] for fila in original])

    def test_png_no_valido_o_inexistente(self):
        self.assertIsNone(apofis.leer_png(Path(self.carpeta.name) / "no-existe.png"))
        self.assertIsNone(apofis.leer_png(self.guardar(b"no es un png")))

    def test_portada_dibuja_dos_pixeles_por_caracter(self):
        ruta = self.guardar(png_de_prueba(imagen(64)))
        lineas = apofis.portada(ruta, color=True)
        self.assertEqual(len(lineas), 16)
        self.assertTrue(all(linea.count("▀") == 32 for linea in lineas))
        # Cada celda promedia un bloque de 2x2 píxeles (#76)
        bloque = [imagen(64)[y][x] for y in (0, 1) for x in (0, 1)]
        r, g, b = (sum(p[i] for p in bloque) // 4 for i in range(3))
        self.assertTrue(lineas[0].startswith(f"\x1b[38;2;{r};{g};{b}m"))

    def test_sin_color_o_sin_icono_no_hay_portada(self):
        ruta = self.guardar(png_de_prueba(imagen(64)))
        self.assertEqual(apofis.portada(ruta, color=False), [])
        self.assertEqual(apofis.portada(Path(self.carpeta.name) / "no-existe.png", color=True), [])

    def test_limpiar_quita_colores(self):
        self.assertEqual(apofis.limpiar("\x1b[33mTPS: \x1b[32m20.0\x1b[0m §aok\n"), "TPS: 20.0 ok")

    def test_nombres_de_jugador(self):
        for nombre in ("4mnesia8476", "Steve", "a_b"):
            self.assertTrue(apofis.NOMBRE_VALIDO.match(nombre), nombre)
        for nombre in ("ab", "x" * 17, "a b", "x;rm -rf", "ñandú"):
            self.assertFalse(apofis.NOMBRE_VALIDO.match(nombre), nombre)

    def test_solo_los_comandos_interactivos_usan_el_teclado(self):
        cfg = apofis.normalizar_config(CONFIG_MINIMA)
        with mock.patch.object(apofis.subprocess, "run") as run:
            apofis.remoto(cfg, "docker compose ps", capturar=True)
            self.assertIs(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            apofis.remoto(cfg, "docker compose logs -f mc", interactivo=True)
            self.assertIsNone(run.call_args.kwargs["stdin"])

    def test_sin_comando_abre_el_menu(self):
        self.assertIsNone(apofis.crear_parser().parse_args([]).comando)
        args = apofis.crear_parser().parse_args(["restart", "--aviso", "0"])
        self.assertEqual(args.aviso, 0)
        self.assertIs(args.func, apofis.cmd_restart)

    def navegar(self, teclas, cfg=None, stdout_remoto=""):
        """Recorre el menú con las teclas dadas; devuelve la salida y las llamadas al server."""
        cfg = cfg or apofis.normalizar_config(CONFIG_MINIMA)
        respuesta = subprocess.CompletedProcess([], 0, stdout=stdout_remoto, stderr="")
        salida = io.StringIO()
        with mock.patch("builtins.input", side_effect=teclas), \
                mock.patch.object(apofis, "remoto", return_value=respuesta) as remoto, \
                mock.patch("sys.stdout", salida):
            apofis.menu(cfg)
        return salida.getvalue(), [llamada.args[1] for llamada in remoto.call_args_list]

    def test_menu_muestra_la_direccion_para_los_amigos(self):
        salida, llamadas = self.navegar(["4", "1", "", "0", "0"], stdout_remoto="nombre.joinmc.link\n")
        self.assertIn("Dirección para tus amigos: nombre.joinmc.link", salida)
        self.assertIn("DIRECCION_PUBLICA", llamadas[0])

    def test_menu_valida_el_nombre_antes_de_mandarlo(self):
        salida, llamadas = self.navegar(["2", "2", "x;rm -rf /", "", "0", "0"])
        self.assertIn("Nombre no válido", salida)
        self.assertEqual(llamadas, [])

    def test_menu_expulsa_a_un_jugador(self):
        salida, llamadas = self.navegar(["2", "2", "Steve", "", "0", "0"], stdout_remoto="Kicked Steve\n")
        self.assertEqual(llamadas, ["docker compose exec -T mc rcon-cli 'kick Steve'"])
        self.assertIn("Kicked Steve", salida)

    def test_menu_no_ofrece_whitelist_ni_op(self):
        salida, _ = self.navegar(["2", "0", "0"])
        self.assertNotIn("whitelist", salida.lower())
        self.assertNotIn("OP", salida)

    def test_menu_opcion_no_valida_y_fin_de_entrada(self):
        salida, _ = self.navegar(["9", "", EOFError()])
        self.assertIn("Opción no válida", salida)

    def test_menu_local_no_ofrece_opciones_de_la_pc_del_admin(self):
        salida, _ = self.navegar(["1", "0", "3", "0", "0"], cfg=apofis.normalizar_config({"Host": "local"}))
        self.assertNotIn("Wake-on-LAN", salida)
        self.assertNotIn("Traer el último backup", salida)
        self.assertIn("en la PC del server", salida)


class TestActualizar(unittest.TestCase):
    """#80: apofis actualizar trae main y solo reinicia cuando hace falta y se puede."""

    BASE = {
        "git fetch": (0, ""),
        "git status --porcelain": (0, ""),
        "git rev-list --count": (0, "2\n"),
        "git diff --name-only": (0, "docker-compose.yml\nREADME.md\n"),
        "ps -q --status running mc": (0, "abc123\n"),
        "minecraft:list": (0, "There are 0 of a max of 20 players online: \n"),
    }

    def actualizar(self, solo_sin_jugadores=True, **cambios):
        respuestas = {**self.BASE, **cambios}
        llamadas = []

        def remoto(_cfg, bash, interactivo=False, capturar=False):
            llamadas.append(bash)
            codigo, salida = next((r for clave, r in respuestas.items() if clave in bash), (0, ""))
            return subprocess.CompletedProcess([], codigo, stdout=salida, stderr="")

        cfg = apofis.normalizar_config(CONFIG_MINIMA)
        args = apofis.crear_parser().parse_args(["actualizar", *(["--solo-sin-jugadores"] if solo_sin_jugadores else [])])
        salida = io.StringIO()
        with mock.patch.object(apofis, "remoto", side_effect=remoto), mock.patch("sys.stdout", salida):
            args.func(cfg, args)
        return salida.getvalue(), llamadas

    def hizo(self, llamadas, texto):
        return any(texto in llamada for llamada in llamadas)

    def test_al_dia_no_toca_nada(self):
        salida, llamadas = self.actualizar(**{"git rev-list --count": (0, "0\n")})
        self.assertIn("ya tiene lo último", salida)
        self.assertFalse(self.hizo(llamadas, "git merge"))

    def test_con_cambios_locales_no_actualiza(self):
        with self.assertRaises(apofis.ErrorApofis):
            self.actualizar(**{"git status --porcelain": (0, " M docker-compose.yml\n")})

    def test_solo_documentacion_no_reinicia(self):
        salida, llamadas = self.actualizar(**{"git diff --name-only": (0, "docs/ACTUALIZACIONES.md\nscripts/apofis.py\n")})
        self.assertTrue(self.hizo(llamadas, "git merge -q --ff-only origin/main"))
        self.assertFalse(self.hizo(llamadas, "backup now"))
        self.assertFalse(self.hizo(llamadas, "up -d"))

    def test_con_jugadores_lo_deja_para_otro_momento(self):
        salida, llamadas = self.actualizar(**{"minecraft:list": (0, "There are 2 of a max of 20 players online: A, B\n")})
        self.assertIn("otro momento", salida)
        self.assertFalse(self.hizo(llamadas, "git merge"))
        self.assertFalse(self.hizo(llamadas, "backup now"))

    def test_sin_jugadores_copia_el_mundo_antes_de_reiniciar(self):
        _, llamadas = self.actualizar(**{"git diff --name-only": (0, "config/server-icon.png\n")})
        copia = next(i for i, c in enumerate(llamadas) if "antes-de-actualizar.tar.zst" in c)
        merge = next(i for i, c in enumerate(llamadas) if "git merge" in c)
        recrear = next(i for i, c in enumerate(llamadas) if "up -d --force-recreate" in c)
        self.assertLess(copia, merge)
        self.assertLess(merge, recrear)

    def test_server_apagado_no_lo_enciende(self):
        salida, llamadas = self.actualizar(**{"ps -q --status running mc": (0, "")})
        self.assertTrue(self.hizo(llamadas, "git merge"))
        self.assertFalse(self.hizo(llamadas, "up -d"))
        self.assertIn("apagado", salida)

    def test_a_mano_reinicia_aunque_haya_jugadores(self):
        _, llamadas = self.actualizar(solo_sin_jugadores=False,
                                      **{"minecraft:list": (0, "There are 1 of a max of 20 players online: A\n")})
        self.assertTrue(self.hizo(llamadas, "up -d --force-recreate"))

    def test_si_falla_la_copia_no_actualiza(self):
        with self.assertRaises(apofis.ErrorApofis):
            self.actualizar(**{"backup now": (1, "")})


class TestWakeOnLan(unittest.TestCase):
    def test_paquete(self):
        paquete = apofis.paquete_wol("AA:BB:CC:DD:EE:FF")
        self.assertEqual(len(paquete), 102)
        self.assertEqual(paquete[:6], b"\xff" * 6)
        self.assertEqual(paquete[6:], bytes.fromhex("AABBCCDDEEFF") * 16)

    def test_acepta_guiones(self):
        self.assertEqual(apofis.paquete_wol("aa-bb-cc-dd-ee-ff"), apofis.paquete_wol("AA:BB:CC:DD:EE:FF"))

    def test_mac_invalida(self):
        for mac in ("AA:BB:CC", "ZZ:BB:CC:DD:EE:FF", "", "AABBCCDDEEFF"):
            with self.subTest(mac=mac), self.assertRaises(apofis.ErrorApofis):
                apofis.paquete_wol(mac)


class TestBackups(unittest.TestCase):
    def test_es_copia(self):
        self.assertTrue(apofis.es_copia("world-20261222-000832.tar.zst"))
        self.assertTrue(apofis.es_copia("world-20261222-000832.tgz"))
        self.assertFalse(apofis.es_copia("latest.tar.zst"))
        self.assertFalse(apofis.es_copia("world-20261222-000832.tar.zst.parcial"))
        self.assertFalse(apofis.es_copia("notas.txt"))

    def test_plan_descargas(self):
        remotas = ["latest.tar.zst", "world-20261221-100000.tar.zst", "world-20261222-100000.tar.zst"]
        locales = {"world-20261221-100000.tar.zst"}
        self.assertEqual(apofis.plan_descargas(remotas, locales), ["world-20261222-100000.tar.zst"])

    def test_plan_poda_borra_las_mas_antiguas(self):
        locales = [f"world-2026122{d}-100000.tar.zst" for d in range(5)] + ["otro-archivo.txt"]
        self.assertEqual(apofis.plan_poda(locales, 3),
                         ["world-20261220-100000.tar.zst", "world-20261221-100000.tar.zst"])

    def test_plan_poda_sin_exceso_o_sin_limite(self):
        locales = ["world-20261220-100000.tar.zst"]
        self.assertEqual(apofis.plan_poda(locales, 30), [])
        self.assertEqual(apofis.plan_poda(locales * 3, 0), [])


class TestPregenerar(unittest.TestCase):
    def test_mundo_normal_y_nether_en_proporcion(self):
        comandos = apofis.comandos_pregenerar(3000)
        self.assertIn("chunky radius 3000", comandos)
        self.assertIn("chunky radius 375", comandos)
        self.assertEqual(comandos.count("chunky start"), 2)
        self.assertLess(comandos.index("chunky world world"), comandos.index("chunky world world_nether"))

    def test_radio_invalido(self):
        with self.assertRaises(apofis.ErrorApofis):
            apofis.comandos_pregenerar(0)

    def test_opciones(self):
        parser = apofis.crear_parser()
        self.assertEqual(parser.parse_args(["pregenerar"]).radio, 3000)
        self.assertTrue(parser.parse_args(["pregenerar", "--pausar"]).pausar)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["pregenerar", "--pausar", "--continuar"])


class TestParser(unittest.TestCase):
    def test_comando_desconocido(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            apofis.crear_parser().parse_args(["volar"])
        self.assertEqual(ctx.exception.code, 2)

    def test_opciones_de_stop(self):
        args = apofis.crear_parser().parse_args(["stop", "--aviso", "0", "--apagar-pc"])
        self.assertEqual(args.aviso, 0)
        self.assertTrue(args.apagar_pc)
        self.assertIs(args.func, apofis.cmd_stop)

    def test_estado_remoto_es_ascii_en_base64(self):
        # El script de estado viaja en base64: debe poder codificarse sin errores
        apofis.ESTADO_REMOTO.strip().encode("utf-8")

    def test_comando_script_conserva_el_script(self):
        comando = apofis.comando_script("echo uno\necho 'dos' \"tres\"\n")
        codificado = comando.split("echo ", 1)[1].split(" |", 1)[0]
        self.assertEqual(base64.b64decode(codificado).decode("utf-8"), "echo uno\necho 'dos' \"tres\"")
        self.assertTrue(comando.startswith('bash -c "$('))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "necesita bash de Linux o macOS")
    def test_comando_script_no_depende_de_la_entrada_estandar(self):
        # #66: un comando que lee la entrada estándar (como docker compose exec -T) no debe
        # tragarse las líneas siguientes del script
        comando = apofis.comando_script("cat > /dev/null\necho segunda linea")
        salida = subprocess.run(["bash", "-c", comando], input="", capture_output=True, text=True)
        self.assertIn("segunda linea", salida.stdout)


if __name__ == "__main__":
    unittest.main()
