"""Standalone USB transport test for the existing WarmLink firmware.

This does NOT modify or replace the current firmware.  It opens the two
native-USB COM ports, performs the normal Host HELLO handshake, then sends
opaque HOST_DATA frames and checks that the peer host receives the identical
HOST_PEER_DATA payload.

Typical use (close the WarmLink GUI first, it holds the COM ports):

    python test_usb\\test_usb_bridge.py --a COM6 --b COM5

If both boards are on native USB, the ports are usually the two entries with
VID:PID 303A:1001.  A is the sender for the first direction; the script then
tests B -> A as well.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from warmlink.core.protocol import (  # noqa: E402
    FrameParser,
    HOST_DATA,
    HOST_ERROR,
    HOST_EVENT,
    HOST_HELLO,
    HOST_HELLO_ACK,
    HOST_PEER_DATA,
    HOST_PING,
    HOST_PONG,
    HostFrame,
    build_host_frame,
)

WIRE_MAGIC = b"USB1"
WIRE_HEADER = struct.Struct("<4sIHH8s")  # magic, seq, total_len, data_len, sha8
MAX_TEST_PAYLOAD = 900
ACK_TIMEOUT = 4.0


@dataclass
class Endpoint:
    port: str
    ser: serial.Serial
    parser: FrameParser
    device: dict

    @classmethod
    def open(cls, port: str) -> "Endpoint":
        ser = serial.Serial(
            port,
            baudrate=921600,
            timeout=0.03,
            write_timeout=1.0,
            rtscts=False,
            dsrdtr=False,
        )
        ser.dtr = True
        ser.rts = False
        time.sleep(0.4)
        ser.reset_input_buffer()
        ep = cls(port=port, ser=ser, parser=FrameParser(), device={})
        for _attempt in range(3):
            ep.send_host(HOST_HELLO, {
                "app": "WarmLink-USB-Test",
                "app_version": 1,
                "proto": 1,
                "nickname": "usb-test",
                "pair_code": "WARM-LINK",
                "channel": 6,
                "mode": "usb",
            })
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline:
                for frame in ep.read_frames(0.05):
                    if frame.type == HOST_HELLO_ACK:
                        ep.device = frame.json()
                        return ep
        raise TimeoutError(f"{port}: no HELLO_ACK (is WarmLink firmware running?)")

    def send_host(self, frame_type: int, payload: bytes | dict, *, seq: int = 0) -> None:
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.ser.write(build_host_frame(frame_type, payload, seq=seq))
        self.ser.flush()

    def read_frames(self, timeout: float = 0.05) -> list[HostFrame]:
        deadline = time.monotonic() + timeout
        frames: list[HostFrame] = []
        while time.monotonic() < deadline:
            waiting = self.ser.in_waiting
            data = self.ser.read(waiting or 1)
            if data:
                frames.extend(self.parser.feed(data))
            else:
                time.sleep(0.002)
        return frames

    def close(self) -> None:
        try:
            self.ser.close()
        except Exception:
            pass


def encode_packet(seq: int, total_len: int, data: bytes) -> bytes:
    sha = hashlib.sha256(data).digest()[:8]
    return WIRE_HEADER.pack(WIRE_MAGIC, seq, total_len, len(data), sha) + data


def decode_packet(payload: bytes) -> tuple[int, int, int, bytes] | None:
    if len(payload) < WIRE_HEADER.size:
        return None
    magic, seq, total_len, data_len, sha = WIRE_HEADER.unpack_from(payload)
    if magic != WIRE_MAGIC or data_len > MAX_TEST_PAYLOAD:
        return None
    data = payload[WIRE_HEADER.size:WIRE_HEADER.size + data_len]
    if len(data) != data_len or hashlib.sha256(data).digest()[:8] != sha:
        return None
    return seq, total_len, data_len, data


def drain(ep: Endpoint) -> None:
    ep.read_frames(0.05)


def run_direction(tx: Endpoint, rx: Endpoint, size: int, rounds: int, seq0: int) -> list[float]:
    times: list[float] = []
    seq = seq0
    for round_no in range(rounds):
        data = bytes((seq * 37 + i * 11) & 0xFF for i in range(size))
        packet = encode_packet(seq, size, data)
        drain(tx)
        drain(rx)
        started = time.monotonic()
        tx.send_host(HOST_DATA, packet, seq=seq & 0xFFFF)
        deadline = started + ACK_TIMEOUT
        got = False
        while time.monotonic() < deadline:
            for frame in tx.read_frames(0.0):
                if frame.type in (HOST_EVENT, HOST_ERROR):
                    print("  tx-event:", frame.payload.decode("utf-8", "replace"))
            for frame in rx.read_frames(0.05):
                if frame.type in (HOST_EVENT, HOST_ERROR):
                    try:
                        print("  event:", frame.payload.decode("utf-8", "replace"))
                    except Exception:
                        pass
                    continue
                if frame.type != HOST_PEER_DATA:
                    continue
                decoded = decode_packet(frame.payload)
                if decoded is None:
                    continue
                rseq, rtotal, _rlen, rdata = decoded
                if rseq == seq and rtotal == size and rdata == data:
                    got = True
                    break
            if got:
                break
        elapsed = time.monotonic() - started
        if not got:
            raise TimeoutError(
                f"{tx.port} -> {rx.port}: size={size} round={round_no} seq={seq} no matching data"
            )
        times.append(elapsed)
        print(f"  {tx.port} -> {rx.port}  {size:4d} B  round {round_no + 1}/{rounds}  {elapsed * 1000:6.1f} ms")
        seq += 1
    return times


def find_native_ports() -> list[str]:
    found = []
    for p in list_ports.comports():
        if (p.vid, p.pid) == (0x303A, 0x1001):
            found.append(p.device)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="WarmLink native-USB transparent transport test")
    parser.add_argument("--a", help="first native-USB COM port, e.g. COM6")
    parser.add_argument("--b", help="second native-USB COM port, e.g. COM5")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--size", type=int, default=512, help="payload bytes (<=900)")
    parser.add_argument("--debug", action="store_true", help="show traceback on failure")
    args = parser.parse_args()

    native = find_native_ports()
    if args.a:
        a = args.a
        b = args.b
    else:
        a = native[0] if len(native) > 0 else None
        b = args.b or (native[1] if len(native) > 1 else None)
    if not a:
        print("Need at least one native-USB port (VID:PID 303A:1001). Found:", native)
        return 2
    if args.size < 1 or args.size > MAX_TEST_PAYLOAD:
        print(f"--size must be 1..{MAX_TEST_PAYLOAD}")
        return 2

    print("native USB ports:", native)
    print("A =", a, " B =", b)
    ep_a = ep_b = None
    try:
        ep_a = Endpoint.open(a)
        print("A device:", json.dumps(ep_a.device, ensure_ascii=False))
        ep_a.send_host(HOST_PING, {"t": int(time.time() * 1000)})
        pong = False
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and not pong:
            for frame in ep_a.read_frames(0.05):
                if frame.type == HOST_PONG:
                    pong = True
                    break
        print("A PING/PONG:", "OK" if pong else "NO")
        if not b:
            print("Only one port supplied; single-port handshake complete. "
                  "Pass --b to test the transparent bridge.")
            return 0 if pong else 1

        ep_b = Endpoint.open(b)
        print("B device:", json.dumps(ep_b.device, ensure_ascii=False))
        time.sleep(1.0)
        drain(ep_a)
        drain(ep_b)

        sizes = sorted({min(args.size, 32), min(args.size, 200), args.size})
        seq = 1
        for size in sizes:
            print(f"== A -> B, {size} B ==")
            run_direction(ep_a, ep_b, size, args.rounds, seq)
            seq += args.rounds + 10
            print(f"== B -> A, {size} B ==")
            run_direction(ep_b, ep_a, size, args.rounds, seq)
            seq += args.rounds + 10
        print("PASS: USB transport delivered every payload intact.")
        return 0
    except Exception as exc:
        print("FAIL:", type(exc).__name__, exc)
        if args.debug:
            traceback.print_exc()
        return 1
    finally:
        if ep_a:
            ep_a.close()
        if ep_b:
            ep_b.close()


if __name__ == "__main__":
    raise SystemExit(main())
