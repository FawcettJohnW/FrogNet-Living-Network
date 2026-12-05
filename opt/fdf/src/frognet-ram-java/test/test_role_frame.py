#!/usr/bin/env python3
# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""[EVERY_RAM_SESSION_IS_UNDER_ITS_ROLES_CHANNEL_V1] the Java RAM session (RamSession under RoleFrame) against a real RAM host
that names its Role (WorldShepherd's): the secret made from an admin key; after new keys and another cipher a session
that starts from the admin key alone is told where the Role is and opens; another key and a plain session get none.
    python3 test/test_role_frame.py
"""
import os, sys, subprocess, socket, time, hmac, hashlib, tempfile, json
HERE=os.path.dirname(os.path.abspath(__file__)); OPT=os.path.abspath(os.path.join(HERE,"..","..","..",".."))
W=OPT+"/frognet_semantic/ribbit/examples/worldshepherd"; SEM=OPT+"/frognet_semantic"
J=tempfile.mkdtemp(prefix="jprobe-classes-")
subprocess.run(["bash",os.path.join(HERE,"..","build.sh")],capture_output=True,check=True)
JAR=os.path.join(HERE,"..","build","frognet-ram.jar")
subprocess.run(["javac","-cp",JAR,"-d",J,os.path.join(HERE,"FrameProbe.java")],capture_output=True,check=True)
API="/FawcettInnovations.RINA.ram_interface.php"; ROLE="worldshepherd"
T=tempfile.mkdtemp(prefix="jprobe-"); os.makedirs(T+"/secrets")
akey=os.urandom(32)
open(T+"/secrets/"+ROLE,"wb").write(hmac.new(akey,b"fdf-channel-secret\n"+ROLE.encode(),hashlib.sha384).digest()[:32]); os.chmod(T+"/secrets/"+ROLE,0o600)
open(T+"/fnid","w").write("fnid-j\n")
os.environ.update(FROGNET_CHANNEL_SECRETS=T+"/secrets", RIBBIT_CHANNEL_ROLE=ROLE, FROGNET_GUID_FILE=T+"/fnid")
sys.path[:0]=[W+"/lib",SEM]
import ribbit
from core import channel_setting as C, channel_admin as A
s=socket.socket(); s.bind(("127.0.0.1",0)); port=s.getsockname()[1]; s.close()
log=open(T+"/host.log","w")
host=subprocess.Popen([W+"/bin/worldshepherd-ram","--listen","127.0.0.1:%d"%port,"--api",API],stdout=log,stderr=log)
time.sleep(1.5)
def java(marker, key=akey, role=ROLE, rams=None):
    p=subprocess.run(["java","-cp",JAR+":"+J,"FrameProbe","127.0.0.1",str(port),API,role,key.hex(),marker]+([rams] if rams else []),capture_output=True,text=True,timeout=60)
    out=[l for l in (p.stdout+p.stderr).splitlines() if "Picked up" not in l]
    return "\n".join(out)
fails=0
def check(ok,what,more=""):
    global fails; fails+= (not ok); print(("PASS  " if ok else "FAIL  ")+what+((" :: "+more[:300]) if not ok else ""),flush=True)
try:
    o=java("JAVA-ONE"); check("JAVA-ONE" in o and "READ" in o,"the Java session, secret made from the admin key, opens under the Role's frame, writes and reads back",o)
    m=ribbit.Memory("127.0.0.1",port,API)
    def set_to(v,now):
        v=A.with_step(ROLE,v,now); v["check"]=C.check_of(ROLE,v); m.write("channel","setting",ROLE,v); time.sleep(1.0); return v
    s1=set_to({"driver":"tcp","number":111,"protection":"aes-256-gcm"},{})
    o=java("JAVA-TWO"); check("JAVA-TWO" in o and "learned=1" in o,"after a new key (the Role's secret one step on), a Java session that starts from the password alone is told where the Role is and opens",o)
    s2=set_to({"driver":"tcp","number":222,"protection":"chacha20-poly1305"},s1)
    s3=set_to({"driver":"tcp","number":333,"protection":"chacha20-poly1305"},s2)
    o=java("JAVA-THREE"); check("JAVA-THREE" in o and "chacha20-poly1305" in o,"after another cipher and two more keys, the same: it opens, sealed with chacha20-poly1305",o)
    o=java("JAVA-FOUR",key=os.urandom(32)); check("READ" not in o,"a Java session with another password's key gets no session",o)
    o=java("JAVA-FIVE",role=""); check("READ" not in o,"a Java session that names no Role (plain) gets no session",o)
    o=java("JAVA-SIX",rams="127.0.0.1:%d,10.9.9.9:1"%port); check("JAVA-SIX" in o and "READ" in o,"a program that names its Role's RAMs: a session to one of them is under the Role's frame",o)
    o=java("JAVA-SEVEN",rams="10.9.9.9:1"); check("READ" not in o,"and a session to a RAM that is not one of them names no Role (this host, which is the Role's, gives it no session)",o)
finally:
    host.terminate()
print("RESULT %s   host log %s"%("PASS" if not fails else "FAIL",T+"/host.log"))
