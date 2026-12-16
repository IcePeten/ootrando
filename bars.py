import struct
from dataclasses import dataclass

CODEC_PCM16, CODEC_DSP, CODEC_OPUS = 0, 1, 2


@dataclass
class Channel:
    codec: int
    rate: int
    samples: int
    offset: int
    raw: bytes

    @property
    def coefs(self):
        return struct.unpack_from("<16h", self.raw, 0x10)


@dataclass
class Wave:
    name: str
    hash: int
    amta: bytes
    bwav: bytes
    prefetch: bool
    channels: list


def _amta_name(amta):
    start = 0x24 + struct.unpack_from("<I", amta, 0x24)[0]
    return amta[start:].split(b"\0")[0].decode("utf8", "replace")


def _amta_size(amta):
    return struct.unpack_from("<I", amta, 8)[0]


def parse_bwav(data):
    assert data[:4] == b"BWAV", data[:4]
    count = struct.unpack_from("<H", data, 0xE)[0]
    prefetch = struct.unpack_from("<H", data, 0xC)[0]
    channels = []
    for i in range(count):
        base = 0x10 + i * 0x4C
        codec, _pan = struct.unpack_from("<HH", data, base)
        rate, _samples, samples = struct.unpack_from("<III", data, base + 4)
        offset = struct.unpack_from("<I", data, base + 0x34)[0]
        channels.append(Channel(codec, rate, samples, offset, data[base:base + 0x4C]))
    return bool(prefetch), channels


def decode_dsp(data, channel):
    coefs = channel.coefs
    out = []
    h1 = h2 = 0
    pos = channel.offset
    while len(out) < channel.samples:
        header = data[pos]
        scale = 1 << (header & 0xF)
        c1, c2 = coefs[(header >> 4) * 2], coefs[(header >> 4) * 2 + 1]
        for byte in data[pos + 1:pos + 8]:
            for nib in (byte >> 4, byte & 0xF):
                nib = nib - 16 if nib >= 8 else nib
                s = ((nib * scale) << 11) + 1024 + c1 * h1 + c2 * h2
                s = max(-32768, min(32767, s >> 11))
                out.append(s)
                h2, h1 = h1, s
        pos += 8
    return out[:channel.samples]


def decode(data):
    _, channels = parse_bwav(data)
    return channels[0].rate, [decode_dsp(data, c) for c in channels]


def parse(data):
    assert data[:4] == b"BARS"
    count = struct.unpack_from("<I", data, 0xC)[0]
    hashes = struct.unpack_from(f"<{count}I", data, 0x10)
    table = 0x10 + 4 * count
    waves = []
    pairs = [struct.unpack_from("<II", data, table + 8 * i) for i in range(count)]
    starts = sorted({o for p in pairs for o in p} | {len(data)})
    nxt = {s: starts[k + 1] for k, s in enumerate(starts[:-1])}
    for h, (amta_off, bwav_off) in zip(hashes, pairs):
        amta = data[amta_off:amta_off + _amta_size(data[amta_off:])]
        bwav = data[bwav_off:nxt[bwav_off]]
        prefetch, channels = parse_bwav(bwav)
        waves.append(Wave(_amta_name(amta), h, amta, bwav, prefetch, channels))
    return waves
