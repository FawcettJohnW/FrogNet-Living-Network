# A phone or a laptop on any network

30 December 2026. A person sits down in a café, joins its Wi-Fi, and has their own network: its machines, its Roles, a
call home. Then they walk out and the phone goes to cellular. This says how that works, how it is set up on Android and
on Windows, what a stranger on the same Wi-Fi can do, and what each statement was tested with.

## How it works

1. **One UDP port, outward.** The device opens a WireGuard tunnel to its region host. The café's router and the
   carrier's see one UDP conversation that the device started. Nothing is opened, forwarded or configured on them, and
   the device listens on nothing.
2. **The region host has one open port**, the tunnel's own. Its memory, its door and everything else are reached only
   inside the tunnel.
3. **The device logs in** with what its administrator gave it: an invitation line, or a join line (often a QR code)
   with a user and a password. It makes its own private key and never sends it. The door gives it an address of its own.
4. **It is a participant from then on.** It holds a session with the region's memory, sees the network's machines by
   name, and uses the Roles its level reaches.
5. **A Role's own seal is inside all of that.** The tunnel seals what crosses the café. The Role's channel is sealed
   again under the Role's protocol, cipher and key, so a machine in the region that is not in the Role cannot read it.

On the Wi-Fi of one of the network's own nodes a device makes no tunnel: it is on the network already.

| What happens | What the device does |
|---|---|
| Wi-Fi to cellular | The session ends and begins again where the device now is. Its address in the region is the same. |
| The café uses 10.x addresses, as the region does | The region's addresses are reached through the tunnel. A second network that uses the same addresses is reached through aliases of its own. |
| The carrier uses 100.64.0.0/10 | Those addresses are left to the carrier and not used as aliases. |
| Many devices log in at the same moment | Each try at the door is a handshake of its own, so each one gets its own answer. |
| The network it is on blocks UDP | It does not join, and says so. |
| The device is stolen | `fdf-org revoke NAME` at the region host. It is cut off and refused when it logs in again. Remove its user as well, or change the password. |

## Setting it up

**The region host**, once, on any machine every device can reach (a small rented server is enough):

    fdf-region-create AREA PUBLIC_IP

**A level and its people**, for a site that gives out one QR code (on the region host):

    fdf-org level Team --password --reach open       what this level may reach: ram, open, or list:DEST,...
    fdf-org user Team alice                          asks for alice's password
    fdf-org line Team                                prints the join line, and its QR code

**Or one device by name**, on any node already in the region:

    fdf-identity PHONE1 --leaf                       prints one line: this device's key and address. It is a secret.

**Android.** Build the app from `opt/fdf/src/frognet-android` with Android Studio, or `./gradlew :app:assembleDebug`. No
APK ships. Paste the line (or scan the QR code), press Start, and allow the VPN when Android asks. It joins again by
itself when the phone starts.

**Windows.** Build `fdf-windows-<build>.zip` with `opt/fdf/src/frognet-android/windows/make_package.sh`, unzip it on the
PC, and in a terminal opened as Administrator run one of:

    setup.cmd fdfinv1.<...>                          the line fdf-identity printed
    setup.cmd fdfenroll1 URL APP USER                an Admin app's enrolment line; it asks for the password

`setup.cmd` checks what it needs before it changes anything, and makes a task that starts the member with Windows.
`setup.cmd remove` takes the task away.

**A Role's secret** reaches the device by scanning the FrogNet QR code that a machine holding it shows. A device on a
node's own network needs none.

## What was tested, and where

**On real devices.** A Windows laptop behind a NAT reached the network through a rented server on 7 October 2026, with
video at 850x480 and 24 frames a second in 400 to 800 kb/s. A Windows PC off the network reached a node by ping and SSH
through the bridge on 11 October. Android phones have joined and called since October, and an Android to Windows call was
recorded on 27 November with its cipher, key and protocol changed during the call.

**The café itself, in Linux network namespaces**, 30 December 2026, with the real region host, hub, door, member and
packet engine. The member (Kotlin) and packet engine (Go) are the ones the Android app and the Windows bridge run. The
café, the carrier and the home router each do NAT, and another customer records the café's air.
`opt/fdf/src/fdf-source/rinab/tools/netns-public-wifi-test.sh`:

| | what is checked | result |
|---|---|---|
| 1 | From the café, 1,032 TCP ports of the region host are tried | none answers |
| 2 | Two devices behind two different NATs log in | in 1.8 to 2.6 seconds, no port opened on either router |
| 3 | One reads a page on the other through the region | read |
| 4 | What the other customer recorded | only the tunnel's UDP, and no word of the page or the request |
| 5 | The other customer tries both devices | reaches neither |
| 6 | Wi-Fi goes and cellular comes up | the page is read again in 16 to 21 ms, same address, nothing typed |
| 7 | A café that blocks UDP | the device does not join, and says so |
| 8 | A device is stolen and revoked | cut off in about 1.1 seconds, refused when it logs in again; the other device goes on |
| 9 | Eight more devices log in at the same moment | all eight are in, the last after 3.4 to 9.3 seconds |

Check 9 found a fault, which is fixed (`[A_KNOCK_BEGINS_WITH_ITS_OWN_HANDSHAKE_V1]`, member build
`fdf-kt-2026-12-30-a28`). Before it, eight devices together took 25 seconds, with five logins given up and begun again.
Apps built before that member still have it.

While a device is not joined, a program on it that asks for one of the network's addresses asks the café's network, as
any program would. A Role's traffic is sealed whatever carries it. For a plain web page, Android's "Always-on VPN" with
"Block connections without VPN" keeps such a request on the phone.
