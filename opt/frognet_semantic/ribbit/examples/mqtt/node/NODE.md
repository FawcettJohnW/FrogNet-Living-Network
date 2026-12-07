# MQTT on a node, as a Role

From `mqtt 1.0 2026-12-07a` the MQTT conversion (Mosquitto 2.1.2 with its shared state in FrogNet memory) installs
like any Role (`opt/frognet_semantic/docs/BUILDING-A-ROLE.md`). Its node programs are built by
`tools/build_node.sh aarch64` (then `x86_64`) and its package by
`fdf-app pack opt/frognet_semantic/ribbit/examples/mqtt aarch64` (then `x86_64`).

On every node, with the package for its machine type in `/tmp`:

    cd / && tar xvzf - < /tmp/mqtt-node-<build>-<arch>.tgz
    /opt/fdf/bin/fdf-app install mqtt --admin USER:PASSWORD

What it is on the network:

- **One broker, on the Role's machine.** The Role's service (`fdf-app@mqtt`) starts `mqtt-host` on the machine the
  election names: the memory (`mqtt-ram`, port 8802) and the broker beside it (`/opt/fdf/mqtt/mosquitto`, port 1883).
  Nothing of it runs on the other nodes (John Fawcett, 7 Dec 2026, of a broker on every node: "It shouldn't need
  that"). When that machine goes, the election names another and both start there. What was in the memory went with
  the machine: retained messages and sessions are set again by their owners.
- **How a client reaches it.** An MQTT client on any node, or on a phone or PC on a node's network, dials
  `mqttHost.frognet:1883`. The Role shares the transport: the node takes the connection and it crosses on the node's
  one connection to the Role's machine, under the Role's protocol, cipher and key. Any stock MQTT client works;
  Mosquitto's own are in the package (`/opt/fdf/mqtt/mosquitto_pub`, `/opt/fdf/mqtt/mosquitto_sub`):

      /opt/fdf/mqtt/mosquitto_sub -h mqttHost.frognet -t 'sensors/#' -v
      /opt/fdf/mqtt/mosquitto_pub -h mqttHost.frognet -t sensors/door -m open

- **A program with no broker.** A program built on the conversion's client library (`libram/libmosquitto_ram.cpp`,
  the libmosquitto API over the memory) reads and writes the memory itself at `mqttHost.frognet:8802`; that port
  shares the transport too.
- **The broker's configuration** is `/etc/frognet/mqtt/mosquitto.conf`, an ordinary `mosquitto.conf`. The install
  step writes it (port 1883, any client) only when the node has none; one already there is left as it is. Put the
  same file on every node that has the Role, since any of them can be the one that runs the broker.
- **What the node build leaves out.** The node programs are static, and a static program cannot load a plugin: the
  node broker has no plugins (dynamic security, sqlite persistence), no HTTP API and no editline shell. MQTT on TCP
  and websockets, TLS, TLS-PSK, password and ACL files, bridges and persistence are in.

Tested: `opt/fdf/src/fdf-source/rinab/tools/test_fdf_app.py` check 27 (installed by the one command on three
machines; one broker, on the elected machine; a message and a retained message passed with Mosquitto's own clients;
the serving machine stopped and they passed on the next one; both ports defined for the wire).
