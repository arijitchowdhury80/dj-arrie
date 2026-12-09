# BlenderDMX rehearsal

BlenderDMX 2.3.2 is installed in an isolated Cloud Blender 4.3.2 profile. The UDP smoke test sent a complete synthetic ArtDMX frame to loopback and checked four channels as received by BlenderDMX in universe 0. The expected values were `173, 19, 81, 255`. [Release](https://github.com/open-stage/blender-dmx/releases/tag/v2.3.2) · [BlenderDMX documentation](https://blenderdmx.eu/docs/)

From the repo, repeat the smoke test with the installed Cloud profile.

```sh
BLENDER_USER_CONFIG=/workspace/scratch/soundswitch/simulator/config \
BLENDER_USER_EXTENSIONS=/workspace/scratch/soundswitch/simulator/extensions \
blender --background --python-exit-code 1 --python Soundswitch/verify_artnet.py
```

For the live test, run the visualizer on the SoundSwitch Mac or the same rehearsal network. Add fixtures with the audited model, personality, address and orientation. Set each BlenderDMX universe to Art-Net, then confirm the mapping with a one-channel change before playing a full show. The loopback check used Art-Net universe 0. Confirm on the wire how the show computer maps its displayed universe numbers.

Record the transmitter, selected fixture profiles and the actual DMX values for the baseline. Test the four fixture combinations in the operator notes, making at least two passes through a loop seam. Record who owns color, intensity, position, movement and attributes when two Static Looks are active. Inspect the placement of every lit beam before checking that sequence on hardware. The Cloud test covered receiver input. Native SoundSwitch output, fixture rendering for this rig, and Control One still need to be exercised.
