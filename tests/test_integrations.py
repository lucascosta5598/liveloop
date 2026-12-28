import base64, hashlib, hmac, json, socket, struct, threading, unittest
from liveloop.integrations.obs import ObsProtocol, ObsWebSocketController, obs_authentication
from liveloop.integrations.tiktok import AuthorizedGiftNormalizer, AuthorizedTikTokEventSource, TikTokWebhookVerifier
from liveloop.integrations.types import IntegrationError

class TikTokTests(unittest.TestCase):
    def test_signature_verification_and_normalization(self):
        body=json.dumps({"event":"authorized.live.gift"},separators=(",",":")).encode();ts=1000;secret="secret";sig=hmac.new(secret.encode(),str(ts).encode()+b"."+body,hashlib.sha256).hexdigest()
        result=TikTokWebhookVerifier(secret).verify(body,f"t={ts},s={sig}",now=1001);self.assertEqual(result.event_type,"authorized.live.gift")
        gift=AuthorizedGiftNormalizer().normalize({"event_id":"evt-1","gift_name":"Rose","sender":"alice","quantity":2});self.assertEqual(gift.quantity,2)
    def test_replay_is_rejected(self):
        body=b"{}";sig=hmac.new(b"s",b"1."+body,hashlib.sha256).hexdigest()
        with self.assertRaises(IntegrationError):TikTokWebhookVerifier("s").verify(body,f"t=1,s={sig}",now=1000)
    def test_authorized_source_publishes_gift(self):
        payload={"event":"authorized.live.gift","content":json.dumps({"event_id":"e1","gift_name":"Rose","sender":"alice","quantity":1})};body=json.dumps(payload).encode();ts=100;sig=hmac.new(b"secret",str(ts).encode()+b"."+body,hashlib.sha256).hexdigest();received=[];source=AuthorizedTikTokEventSource("secret");source.subscribe(received.append);source.ingest(body,f"t={ts},s={sig}",now=101);self.assertEqual(received[0].gift_name,"Rose")

class ObsTests(unittest.TestCase):
    def test_authentication_matches_protocol_formula(self):
        password,salt,challenge="pass","salt","challenge";secret=base64.b64encode(hashlib.sha256((password+salt).encode()).digest()).decode();expected=base64.b64encode(hashlib.sha256((secret+challenge).encode()).digest()).decode();self.assertEqual(obs_authentication(password,salt,challenge),expected)
    def test_identify_and_request(self):
        hello={"op":0,"d":{"rpcVersion":1}};self.assertEqual(ObsProtocol.identify(hello)["op"],1);self.assertEqual(ObsProtocol.request("GetStreamStatus")["op"],6)
    def test_real_local_websocket_transport(self):
        ready=threading.Event();port=[]
        def receive(conn):
            first,second=conn.recv(2);size=second&127
            if size==126:size=struct.unpack("!H",conn.recv(2))[0]
            mask=conn.recv(4);data=b""
            while len(data)<size:data+=conn.recv(size-len(data))
            return json.loads(bytes(b^mask[i%4] for i,b in enumerate(data)).decode())
        def send(conn,obj):
            data=json.dumps(obj).encode();header=bytes([0x81,len(data)]) if len(data)<126 else bytes([0x81,126])+struct.pack("!H",len(data));conn.sendall(header+data)
        def server():
            listener=socket.socket();listener.bind(("127.0.0.1",0));listener.listen(1);port.append(listener.getsockname()[1]);ready.set();conn,_=listener.accept();headers=b""
            while b"\r\n\r\n" not in headers:headers+=conn.recv(4096)
            key=[line.split(b":",1)[1].strip() for line in headers.split(b"\r\n") if line.lower().startswith(b"sec-websocket-key")][0];accept=base64.b64encode(hashlib.sha1(key+b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest());conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "+accept+b"\r\n\r\n");send(conn,{"op":0,"d":{"rpcVersion":1}});receive(conn);send(conn,{"op":2,"d":{"negotiatedRpcVersion":1}});request=receive(conn);send(conn,{"op":7,"d":{"requestId":request["d"]["requestId"],"requestStatus":{"result":True,"code":100},"responseData":{"outputActive":False}}});conn.close();listener.close()
        thread=threading.Thread(target=server,daemon=True);thread.start();ready.wait(2);controller=ObsWebSocketController(port=port[0]);controller.connect();result=controller.request("GetStreamStatus");self.assertFalse(result["outputActive"]);controller.disconnect();thread.join(2)

if __name__=="__main__":unittest.main()
