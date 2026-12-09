"""Verify BlenderDMX input over a loopback UDP socket using one synthetic frame."""

import importlib
import socket
import struct
import time

import bpy

module = "bl_ext.user_default.open_stage_blender_dmx"
data = importlib.import_module(module + ".data").DMX_Data
scene = bpy.context.scene
dmx = scene.dmx
dmx.new()
dmx.universes[0].input = "ARTNET"
dmx.artnet_enabled = True
try:
    payload = bytes((173, 19, 81, 255)) + bytes(508)
    packet = b"Art-Net\0" + struct.pack("<H", 0x5000)
    packet += struct.pack(">HBB", 14, 1, 0) + struct.pack("<H", 0)
    packet += struct.pack(">H", len(payload)) + payload
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        for _ in range(40):
            sender.sendto(packet, ("127.0.0.1", 6454))
            time.sleep(0.05)
            if bytes(data.get(0, 1, 4)) == payload[:4]:
                print("Art-Net universe 0 channels 1–4 verified:", list(payload[:4]))
                break
        else:
            raise RuntimeError(f"Art-Net test failed. BlenderDMX status: {dmx.artnet_status}")
finally:
    dmx.artnet_enabled = False
