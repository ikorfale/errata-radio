import socket,time,sys
data=open('/tmp/rt/tone.mp3','rb').read()
port=int(sys.argv[1]); life=float(sys.argv[2])
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',port)); s.listen(5)
c,_=s.accept(); c.recv(1000)
c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\n\r\n")
t0=time.time(); rate=16000; sent=0
while time.time()-t0<life:
    want=int((time.time()-t0+3)*rate)
    if want>sent: c.sendall(data[sent:want]); sent=want
    time.sleep(0.1)
c.close(); s.close()
