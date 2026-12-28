import json, socket, threading, unittest
from liveloop.domain import GameCommand
from liveloop.integrations.game_bridge import JsonLineGameAdapter

class GameBridgeTests(unittest.TestCase):
    def test_handshake_state_command_and_health(self):
        ready=threading.Event();port=[];commands=[]
        def server():
            listener=socket.socket();listener.bind(("127.0.0.1",0));listener.listen(1);port.append(listener.getsockname()[1]);ready.set();conn,_=listener.accept();file=conn.makefile("rwb")
            while True:
                line=file.readline()
                if not line:break
                msg=json.loads(line);kind=msg["type"]
                if kind=="hello":response={"type":"hello","protocol":1,"game":"TestGame","game_version":"1.0"}
                elif kind=="snapshot":response={"ok":True,"state":{"alive":True,"lane":1}}
                elif kind=="ping":response={"ok":True,"type":"pong"}
                else:commands.append(msg);response={"ok":True}
                file.write(json.dumps(response).encode()+b"\n");file.flush()
            file.close();conn.close();listener.close()
        thread=threading.Thread(target=server,daemon=True);thread.start();ready.wait(2);adapter=JsonLineGameAdapter(port=port[0]);adapter.connect();self.assertEqual(adapter.game_name,"TestGame");self.assertTrue(adapter.snapshot()["alive"]);adapter.execute(GameCommand("jump"));adapter.pause();adapter.resume();adapter.stop_game();self.assertTrue(adapter.health().healthy);adapter.disconnect();thread.join(2);self.assertEqual(commands[0]["action"],"jump");self.assertEqual([item["action"] for item in commands[1:]],["pause","resume","stop"])

if __name__=="__main__":unittest.main()
