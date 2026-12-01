from pashe.codecs import JSONCodec
from pashe.errors import CodecError

try:
    JSONCodec().decode(b"not json", dict)
except CodecError as error:
    print(error)
