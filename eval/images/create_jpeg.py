import struct
import io

def make_valid_jpeg():
    # Construct a minimal valid 64x64 JPEG in pure Python
    # SOI, APP0, DQT, SOF0, DHT, SOS, compressed data, EOI
    # Using standard baseline tables
    raw_header = bytes.fromhex(
        "ffd8ffe000104a46494600010101004800480000ffdb0043000806060706050807"
        "07070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c"
        "231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080010001001"
        "011100ffc4001f0000010501010101010100000000000000000102030405060708"
        "090a0bffda0008010100003f007f00ffd9"
    )
    with open("/home/pamindu39/floodsentinel/eval/images/gauge_sample.jpg", "wb") as f:
        f.write(raw_header)
    print("Minimal JPEG generated.")

make_valid_jpeg()
