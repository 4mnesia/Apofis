"""Tests de la CLI apofis (#54). Solo biblioteca estándar: python -m unittest discover -s tests"""

import base64
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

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
            apofis.cargar_config(Path(tempfile.gettempdir()) / "no-existe-apofis.json")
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
