from pashe.contrib.cryptography import AESCipher
from pashe.errors import CipherError

cipher = AESCipher(secret="a secret of sixteen bytes or more")
encrypted = cipher.encrypt(b"ada@example.com", b"user:1")
try:
    cipher.decrypt(encrypted, b"user:2")  # moved to another key
except CipherError as error:
    print(error)
