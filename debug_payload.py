import struct

payloads = [
    "2a642823000001000000fa5a68f030f309a50e",
    "2a642823000003000000fa5a68f030bc0c050b"
]

for p in payloads:
    data = bytes.fromhex(p)
    print(f"Testing payload: {p}")
    for i in range(len(data) - 1):
        big_signed = struct.unpack(">h", data[i:i+2])[0]
        little_signed = struct.unpack("<h", data[i:i+2])[0]
        big_unsigned = struct.unpack(">H", data[i:i+2])[0]
        little_unsigned = struct.unpack("<H", data[i:i+2])[0]
        
        print(f"Offset {i:02d}: {data[i:i+2].hex()} -> BigS={big_signed/10.0:6.1f}, LittleS={little_signed/10.0:6.1f} | BigU={big_unsigned/10.0:6.1f}, LittleU={little_unsigned/10.0:6.1f}")
    print("-" * 40)
