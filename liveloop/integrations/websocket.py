from __future__ import annotations
import base64, hashlib, os, socket, struct
from urllib.parse import urlparse
from .types import IntegrationError

class LocalWebSocket:
    """Cliente RFC 6455 mínimo para integrações JSON locais (ws://)."""
    def __init__(self,url:str,timeout:float=10):self.url=url;self.timeout=timeout;self.sock=None;self._buffer=b""
    def connect(self):
        parsed=urlparse(self.url)
        if parsed.scheme!="ws":raise IntegrationError("Apenas ws:// local é suportado")
        host=parsed.hostname or "127.0.0.1"
        if host not in ("127.0.0.1","localhost","::1"):raise IntegrationError("WebSocket externo bloqueado")
        port=parsed.port or 80;path=parsed.path or "/";key=base64.b64encode(os.urandom(16)).decode();sock=socket.create_connection((host,port),self.timeout);sock.settimeout(self.timeout)
        request=f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode();sock.sendall(request);response,self._buffer=self._read_headers(sock)
        expected=base64.b64encode(hashlib.sha1((key+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        if b" 101 " not in response.split(b"\r\n",1)[0] or f"Sec-WebSocket-Accept: {expected}".lower().encode() not in response.lower():sock.close();raise IntegrationError("Handshake WebSocket recusado")
        self.sock=sock
    @staticmethod
    def _read_headers(sock):
        data=b""
        while b"\r\n\r\n" not in data:
            chunk=sock.recv(4096)
            if not chunk:raise IntegrationError("Conexão encerrada no handshake")
            data+=chunk
            if len(data)>65536:raise IntegrationError("Headers WebSocket excessivos")
        head,remainder=data.split(b"\r\n\r\n",1);return head+b"\r\n\r\n",remainder
    def send_text(self,text:str):
        if not self.sock:raise IntegrationError("WebSocket desconectado")
        payload=text.encode();mask=os.urandom(4);length=len(payload);head=bytearray([0x81])
        if length<126:head.append(0x80|length)
        elif length<65536:head.append(0x80|126);head.extend(struct.pack("!H",length))
        else:head.append(0x80|127);head.extend(struct.pack("!Q",length))
        masked=bytes(byte^mask[i%4] for i,byte in enumerate(payload));self.sock.sendall(bytes(head)+mask+masked)
    def recv_text(self)->str:
        if not self.sock:raise IntegrationError("WebSocket desconectado")
        first,second=self._recv_exact(2);opcode=first&0x0F;length=second&0x7F
        if length==126:length=struct.unpack("!H",self._recv_exact(2))[0]
        elif length==127:length=struct.unpack("!Q",self._recv_exact(8))[0]
        mask=self._recv_exact(4) if second&0x80 else None;payload=self._recv_exact(length)
        if mask:payload=bytes(byte^mask[i%4] for i,byte in enumerate(payload))
        if opcode==8:raise IntegrationError("WebSocket encerrado pelo servidor")
        if opcode!=1:raise IntegrationError(f"Frame WebSocket não suportado: {opcode}")
        return payload.decode()
    def _recv_exact(self,size):
        data=self._buffer[:size];self._buffer=self._buffer[size:]
        while len(data)<size:
            chunk=self.sock.recv(size-len(data))
            if not chunk:raise IntegrationError("Conexão WebSocket encerrada")
            data+=chunk
        return data
    def close(self):
        if self.sock:
            try:self.sock.close()
            finally:self.sock=None
