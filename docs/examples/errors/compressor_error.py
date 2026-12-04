from pashe.compressors import GzipCompressor
from pashe.errors import CompressorError

try:
    GzipCompressor().decompress(b"not gzip")
except CompressorError as error:
    print(error)
