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
| 02 0f | Straight wall | Seven doubles starting 1342 bytes before the end give length, start XYZ and unit direction XYZ. The reference line elevation and base offset are separate. |
| 3f 08 | Floor | The tail contains indexed straight segments. The reader validates the loop before computing area. |

### Polygonal slabs

Read a uint32 at end minus 142 and subtract eight for the candidate edge count. Starting at end minus 250, step backwards 84 bytes per edge. Each tested entry begins with an eight-byte index, marker 0x01080004 and eight doubles. These give a negative length, a near-zero value, the start XYZ and a reversed unit vector. Add the signed length times that vector to the start to get the next vertex. Check each index, vector, endpoint and loop closure. Compute horizontal area by the shoelace formula in millimetres. Bounds are spans in X and Y. The tested records contain one straight-edged outer ring. Holes, curved segments and sloped profiles remain unsupported.

### IDs and parameters

In the two tested element classes the marker fd 02 01 00 00 00 precedes the element ID and level ID. The type ID starts at marker plus 150 for walls and plus 122 for floors. Type names are candidate UTF-16LE strings on type records tagged 5b 02 or 41 08. Text fields have an int64 parameter ID followed by a uint32 code unit count and UTF-16LE text. Mark uses -1001203 and Comments uses -1010106. Tested length values are doubles immediately **before** the signed ID, including -1001105 for wall height, -1001108 for base offset and -1001951 for floor offset. These are local patterns and may match unrelated bytes. Parameter values are cross-checked against the API on generated projects.

Kind 101 and 103 payloads remain largely uninterpreted.

## Optional Ghidra inspection

Import layout.bin as raw bytes at base zero using a little-endian 64-bit language. Disable automatic code analysis. The file concatenates the first 512 container bytes, decoded element table and normalized partitions. Its addresses differ from physical RVT offsets. See layout.csv for partition bases.

Run RfaLayout.java with a writable report filename as its first script argument in Ghidra headless mode. The script defines table rows and block headers and independently checks the gzip data in this reconstructed layout. Compare each line with the ghidra, kind and decoded_size columns of blocks.csv.
