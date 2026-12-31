#!/usr/bin/env python3
"""Run a command with a private authenticated software-rendered X11 display.
Server and client are kept in one execution namespace. No access control is disabled.
"""
import argparse,os,secrets,struct,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--xvfb',type=Path,default=ROOT/'ci/xvfb/root/usr/bin/Xvfb');p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
 cmd=a.command[1:] if a.command[:1]==['--'] else a.command
 if not cmd:p.error('A command is required after --')
 with tempfile.TemporaryDirectory(prefix='mythos-x11-') as temp:
  auth=Path(temp)/'Xauthority';number=98
  def field(b):return struct.pack('!H',len(b))+b
  auth.write_bytes(struct.pack('!H',65535)+field(b'')+field(str(number).encode())+field(b'MIT-MAGIC-COOKIE-1')+field(secrets.token_bytes(16)));auth.chmod(0o600)
  env={**os.environ,'DISPLAY':f'127.0.0.1:{number}','XAUTHORITY':str(auth),'LIBGL_ALWAYS_SOFTWARE':'1'}
  with (Path(temp)/'xvfb.log').open('w+') as log:
   server=subprocess.Popen([str(a.xvfb),f':{number}','-screen','0','1280x720x24','-nolisten','unix','-nolisten','local','-listen','tcp','-auth',str(auth)],stdout=log,stderr=log)
   try:
    for _ in range(50):
     if server.poll() is not None:log.seek(0);raise RuntimeError(log.read())
     probe=subprocess.run(['xdpyinfo'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
     if probe.returncode==0:break
     time.sleep(.1)
    else:raise RuntimeError('Xvfb display did not become ready')
    return subprocess.run(cmd,env=env).returncode
   finally:
    server.terminate()
    try:server.wait(timeout=10)
    except subprocess.TimeoutExpired:server.kill();server.wait()
if __name__=='__main__':raise SystemExit(main())
