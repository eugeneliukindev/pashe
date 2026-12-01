from pashe.codecs import JsonCodec
from pashe.errors import CodecError

try:
    JsonCodec().decode(b"not json", dict)
except CodecError as error:
    print(error)
