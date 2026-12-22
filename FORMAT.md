# Observed 2026 layout

Numbers are little-endian. Offsets start at zero. These observations describe the tested files and may change with the model.

1. Open the compound document with olefile. In large streams, retain the first 64,896 bytes of each 65,249-byte span. The intervening bytes have unknown meaning. Gzip checksums validate the reconstructed data in the tested files.
2. Inflate Global/ElemTable. A two-byte tag and four-byte count precede 40-byte rows and a 24-byte tail. Each row begins with a signed 64-bit ID.
3. Scan normalized Partitions streams for tag 0x0F28, four uint32 fields (flags, candidate record starts, L, candidate payload size), then a uint64 kind. Decode L minus 8 bytes of gzip. Check tag 0x0F21 and repeated L. Join adjacent blocks of the same kind before parsing records.
4. Records have a signed 64-bit ID, four additional bytes for kinds 102 and 103, a uint32 payload length, the payload and a repeated length. ID -1 marks a terminator. Keep partition and group alongside each ID.

## Candidate fields in kind 102

Offsets are relative to the payload. Tags below are raw bytes in file order. Geometry uses double precision values interpreted as feet. Multiply lengths by 304.8 to get millimetres.

| Tag | Candidate | Observed fields |
|---|---|---|
| e7 09 | Level | Elevation at 213 and 56 bytes before the payload end. Absolute offsets vary with the level name |
| 02 0f | Straight wall | Level ID at 54, height at 356 and 372. Starting 1342 bytes before the end, seven doubles give length, start XYZ and unit direction XYZ. |
| 3f 08 | Floor | Level ID at 56. Five doubles at 1135 appear consistent with origin-based bounds in these rectangles. |

The reader restricts geometry to the observed payload lengths and checks selected redundant values. These filters cannot rule out false positives. Kind 101 and 103 payloads remain largely uninterpreted.

## Optional Ghidra inspection

Import layout.bin as raw bytes at base zero using a little-endian 64-bit language. Disable automatic code analysis. The file concatenates the first 512 container bytes, decoded element table and normalized partitions. Its addresses differ from physical RVT offsets. See layout.csv for partition bases.

Run RfaLayout.java with a writable report filename as its first script argument in Ghidra headless mode. The script defines table rows and block headers and independently checks the gzip data in this reconstructed layout. Compare each line with the ghidra, kind and decoded_size columns of blocks.csv.
