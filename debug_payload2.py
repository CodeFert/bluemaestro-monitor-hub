import struct

payloads = [
    "2a642823000001000000fa5a68f030f309a50e",
    "2a642823000003000000fa5a68f030bc0c050b",
    "2a642823000003000000fa5a68f0303a0c5c0b"
]

for p in payloads:
    data = bytes.fromhex(p)
    temp_raw = struct.unpack("<h", data[15:17])[0]
    temp = temp_raw / 100.0
    hum_raw = struct.unpack("<h", data[17:19])[0]
    hum = hum_raw / 100.0
    batt = data[1]
    print(f"Payload: {p} -> Temp: {temp}C, Hum: {hum}%, Batt: {batt}%")
