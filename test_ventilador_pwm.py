"""Script de prueba directa de ventilador PC PWM (0% a 100%) sin HW-095."""

import argparse
import sys
import threading
import time

try:
    import serial
except ImportError:
    print("ERROR: Falta la librería 'pyserial'. Instálala con: pip install pyserial")
    sys.exit(1)


class FanTester:
    def __init__(self, ser: serial.Serial, mode: str, pin: int) -> None:
        self.ser = ser
        self.mode = mode
        self.pin = pin
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.current_pct = 0
        self._keepalive_thread: threading.Thread | None = None

    def _write_line(self, line: str) -> None:
        data = (line.rstrip("\r\n") + "\n").encode("ascii")
        with self.lock:
            self.ser.write(data)
            self.ser.flush()

    def init_device(self) -> None:
        time.sleep(1.2)
        with self.lock:
            self.ser.reset_input_buffer()
        if self.mode == "sp2":
            # Configurar canal M1 en modo PWM de 1 solo pin (sin IN1/IN2 de HW-095)
            self._write_line(f"CFG:M1={self.pin};")
            time.sleep(0.15)
            self.set_percent(0)
            self._keepalive_thread = threading.Thread(target=self._keepalive_loop, daemon=True)
            self._keepalive_thread.start()
        else:
            self.set_percent(0)

    def _keepalive_loop(self) -> None:
        # El firmware unificado SP2 apaga motores si pasan 8 s sin trama; enviamos cada 1.0 s
        while not self.stop_event.wait(1.0):
            pwm = round(self.current_pct * 255 / 100)
            try:
                self._write_line(f"M1={pwm};")
            except serial.SerialException:
                break

    def set_percent(self, pct: int) -> None:
        pct = max(0, min(100, int(pct)))
        self.current_pct = pct
        if self.mode == "sp2":
            pwm = round(pct * 255 / 100)
            self._write_line(f"M1={pwm};")
            print(f"-> Ventilador al {pct}% (M1={pwm}/255 en Pin {self.pin})")
        else:
            if pct == 100:
                self._write_line("MAX")
            elif pct == 0:
                self._write_line("STOP")
            else:
                self._write_line(str(pct))
            print(f"-> Ventilador al {pct}% (modo 25 kHz)")

    def send_raw(self, cmd: str) -> None:
        self._write_line(cmd)

    def run_ramp(self) -> None:
        steps = [(0, 4), (25, 4), (50, 4), (75, 4), (100, 6)]
        print("\nIniciando rampa de prueba: 0% -> 25% -> 50% -> 75% -> 100%...")
        for pct, secs in steps:
            if self.stop_event.is_set():
                return
            self.set_percent(pct)
            for _ in range(secs * 10):
                if self.stop_event.is_set():
                    return
                time.sleep(0.1)
        print("Rampa completada (ventilador mantenido al 100%; escribe 'stop' o '0' para parar).\n")

    def close(self) -> None:
        try:
            self.set_percent(0)
        except Exception:
            pass
        self.stop_event.set()
        if self._keepalive_thread and self._keepalive_thread.is_alive():
            self._keepalive_thread.join(timeout=1.5)
        try:
            self.ser.close()
        except Exception:
            pass


def print_menu(mode: str) -> None:
    print("\nComandos disponibles:")
    print("  0..100  -> Fijar velocidad exacta en %")
    print("  test    -> Rampa automática 0% -> 25% -> 50% -> 75% -> 100%")
    print("  max     -> Poner al 100% (velocidad máxima)")
    print("  stop    -> Poner al 0% (parar)")
    if mode == "25khz":
        print("  auto    -> Activar bucle automático interno del sketch 25 kHz")
    print("  q       -> Poner al 0% y salir\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prueba interactiva de velocidad del ventilador PWM sin HW-095."
    )
    parser.add_argument("--port", default="COM23", help="Puerto COM del Arduino (por defecto: COM23)")
    parser.add_argument("--pin", type=int, default=9, help="Pin PWM en modo sp2 (por defecto: 9)")
    parser.add_argument(
        "--mode",
        choices=["sp2", "25khz"],
        default="sp2",
        help="sp2 = firmware actual SP2_CockpitMaker; 25khz = sketch Test_Ventilador_PWM_25kHz.ino",
    )
    parser.add_argument("--baud", type=int, default=115200, help="Baudios serie (por defecto: 115200)")
    args = parser.parse_args()

    try:
        ser = serial.Serial(args.port, args.baud, timeout=0.2)
    except serial.SerialException as exc:
        print(f"\nERROR: No se pudo abrir el puerto {args.port}: {exc}")
        print("Asegúrate de cerrar SP2_CockpitMaker.exe antes de ejecutar este script para liberar COM23.")
        return 1

    tester = FanTester(ser, args.mode, args.pin)
    try:
        print(f"Conectado a {args.port} ({args.baud} baud) en modo '{args.mode}' (Pin {args.pin}).")
        tester.init_device()
        print_menu(args.mode)

        while True:
            raw = input("Comando [0-100 / test / max / stop / q]: ").strip().lower()
            if not raw:
                continue
            if raw in ("q", "quit", "exit", "salir"):
                break
            if raw == "test":
                tester.run_ramp()
            elif raw == "max":
                tester.set_percent(100)
            elif raw == "stop":
                tester.set_percent(0)
            elif raw == "auto" and args.mode == "25khz":
                tester.send_raw("AUTO")
                print("-> Modo AUTO activado en el sketch 25 kHz")
            elif raw in ("help", "?"):
                print_menu(args.mode)
            else:
                try:
                    pct = int(raw)
                except ValueError:
                    print("Comando no válido. Usa 0..100, test, max, stop o q.")
                    continue
                if 0 <= pct <= 100:
                    tester.set_percent(pct)
                else:
                    print("Introduce un porcentaje entre 0 y 100.")
    except (KeyboardInterrupt, EOFError):
        print("\nInterrumpido por el usuario.")
    finally:
        print("Deteniendo ventilador (0%) y cerrando puerto...")
        tester.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
