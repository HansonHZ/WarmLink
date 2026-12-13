"""WarmLink 串口握手体检。

用法（先关闭两个 WarmLink 窗口，串口是独占的）：

    python tools\\doctor.py COM6 COM5

它会以 921600 打开端口，清 DTR/RTS，等板子启动后发送 HOST_HELLO，
并打印是否收到 HOST_HELLO_ACK。只读诊断，不会改配置。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import serial  # noqa: E402
from serial.tools import list_ports  # noqa: E402

from warmlink.core.protocol import (  # noqa: E402
    HOST_HELLO,
    HOST_HELLO_ACK,
    FrameParser,
    build_host_frame,
)


def describe(port: str) -> str:
    for item in list_ports.comports():
        if item.device.upper() == port.upper():
            return f"{item.description} [{item.hwid}]"
    return "未在系统端口列表中找到"


def probe(port: str, baud: int = 921600) -> bool:
    print(f"\n=== {port} @ {baud}")
    print(f"    设备: {describe(port)}")
    try:
        ser = serial.Serial()
        ser.port = port
        ser.baudrate = baud
        ser.timeout = 0.2
        ser.write_timeout = 1.0
        ser.exclusive = True
        ser.open()
        try:
            ser.dtr = False
            ser.rts = False
        except Exception:
            pass
    except Exception as exc:  # noqa: BLE001
        print(f"    [FAIL] 打不开：{exc}")
        print("           另一个 WarmLink / Arduino 串口监视器可能还占着它。")
        return False

    parser = FrameParser()
    got_ack = False
    try:
        time.sleep(1.2)  # 给 ESP32 启动/自动复位后的固件留时间
        ser.reset_input_buffer()
        deadline = time.time() + 4.0
        next_hello = 0.0
        while time.time() < deadline:
            now = time.time()
            if now >= next_hello:
                payload = json.dumps(
                    {
                        "app": "WarmLink-doctor",
                        "proto": 1,
                        "nickname": "doctor",
                        "pair_code": "WARM-LINK",
                        "channel": 6,
                        "mode": "uart",
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                ser.write(build_host_frame(HOST_HELLO, payload))
                ser.flush()
                next_hello = now + 0.9
            data = ser.read(4096)
            if data:
                frames = parser.feed(data)
                for frame in frames:
                    print(f"    <- type=0x{frame.type:02X} payload={frame.json()}")
                    if frame.type == HOST_HELLO_ACK:
                        got_ack = True
                        break
                if not frames and data[:1] != b"\xA5":
                    # Boot banners from the firmware are ASCII; binary noise is
                    # shown as hex so a wrong baud / bad ground is visible.
                    text = data[:80].decode("utf-8", "replace").replace("\r", "\\r").replace("\n", "\\n")
                    print(f"    <- raw {len(data)}B: {text}")
            if got_ack:
                break
            time.sleep(0.03)
    finally:
        ser.close()

    if got_ack:
        print("    [OK] 固件握手成功；如果仍不配对，检查两端 pair_code/channel。")
    else:
        print("    [NO] 4 秒内没有 HOST_HELLO_ACK。")
        print("         说明这块板没有跑 WarmLink 固件，或端口/接线/波特率不对。")
        print("         先确认 Arduino IDE 对它显示过 Done uploading。")
    print(f"    parser: bad={parser.bad_frames} dropped={parser.dropped_bytes}")
    return got_ack


def main() -> int:
    ap = argparse.ArgumentParser(description="WarmLink 串口握手体检")
    ap.add_argument("ports", nargs="*", help="如 COM6 COM5；不填则列出端口")
    ap.add_argument("--baud", type=int, default=921600)
    args = ap.parse_args()
    if not args.ports:
        print("系统串口：")
        for item in list_ports.comports():
            print(f"  {item.device:8} {item.description}  {item.hwid}")
        print("\n用法: python tools\\doctor.py COM6 COM5")
        return 0
    results = [probe(port.upper(), args.baud) for port in args.ports]
    return 0 if any(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
