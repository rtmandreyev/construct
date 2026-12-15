# Construct Demo (NetLogo)

A small model to learn the Construct extension for NetLogo by pressing buttons. A rumour spreads through a network of
friends; the extension records the run and draws it as a construct, a hologram of the run in your browser in which
height is time.

Open [`Construct Demo.nlogox`](Construct%20Demo.nlogox) in NetLogo 7 (with the extension installed from the
Extensions Manager, or [built](../README.md#building)), save a copy of your own, then:

- **construct:run** records the whole run and draws it, in one press;
- **start recording**, **go (recording)**, **finish recording** and **draw** do it step by step, with a choice of
  view (auto, space-time, network-time, phase, field), a 3D model of the run and a film;
- **people-move?** lets people wander, so their paths show in the space-time view;
- **where is the recording?** and **use it** (a Python to draw with) cover the rest.

Every button calls one of the extension's primitives; the model's Info tab explains each one and its arguments, and
the Code tab shows them in use (`start-recording`, `go`, `draw-it`). The Info tab also says which view suits which
kind of model and links to the real NetLogo models in Construct's database. The same model ships inside the extension's
zip. Drawing needs Python 3.10 or newer; recording needs only NetLogo.

The model and this folder are original work, Apache-2.0 like the rest of Construct. See
[the NetLogo bridge](../../../docs/NETLOGO.md).
