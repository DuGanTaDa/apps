from pathlib import Path
import struct
import zlib
from wp2apps import icon


def icon_script(script):
    # Keep the existing tinflate implementation and startup code outside
    # the restored section. The extra space allows the last DEFLATE block
    # to finish without the output catching up with the input.
    text = '.text : { *(.text .text.*) } > APP'
    if text not in script:
        raise ValueError('Unexpected SDK linker script')
    return script.replace(text, '''.text : {
    *(EXCLUDE_FILE (*tinflate.o) .text .text.*)
    . = ALIGN(4);
    GAME_END = .;
    . += 1024;
    *tinflate.o(.text .text.*)
    KEEP(*(.icon_start))
  } > APP''').replace('/DISCARD/', 'ICON_META = ALIGN(ADDR(.data) + SIZEOF(.data), 4);\n  /DISCARD/')


def with_icon(image, symbols, relocations):
    png = Path(__file__).resolve().parents[1] / 'icon.png'
    badge = icon.encode(*icon.read_png(png.read_bytes()))
    end = symbols['GAME_END']
    entry = symbols['icon_start'] & ~1
    if not (end + 1024 <= symbols['tinf_uncompress'] <= entry < len(image)):
        raise ValueError('Startup routines overlap the compressed section')
    stream = zlib.compress(image[:end], level=9, wbits=-15)
    start = end + 1024 - len(stream)
    if start < len(badge):
        raise ValueError('Insufficient space for launcher icon')
    # Check every input boundary, allowing a full 258-byte match and lookahead.
    decoder = zlib.decompressobj(-15)
    output = bytearray()
    for offset in range(0, len(stream), 128):
        output.extend(decoder.decompress(stream[offset:offset+128]))
        if len(output) + 320 > start + offset:
            raise ValueError('Insufficient in-place decompression margin')
    if not decoder.eof or output != image[:end]:
        raise ValueError('Compressed game verification failed')

    # Preserve normal SDK relocation handling for the whole package.
    # Redirect only the literals that would otherwise be inside the stream.
    result = bytearray(image)
    result[:end+1024] = badge + bytes(start-len(badge)) + stream
    result.extend(bytes(-len(result) % 4))
    if len(result) != symbols['ICON_META']:
        raise ValueError('Incorrect startup metadata offset')
    moved = [r for r in relocations if r < end]
    kept = [r for r in relocations if r >= end]
    result.extend(struct.pack('<4I', start, len(stream), end, len(moved)))
    for offset in moved:
        if offset % 4 or offset + 4 > end:
            raise ValueError('Unaligned literal in compressed game')
        result.extend(struct.pack('<I', offset))
        kept.append(len(result))
        result.extend(image[offset:offset+4])
    return bytes(result), entry, kept

