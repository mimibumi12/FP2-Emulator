# FP2 Studio

[简体中文](README.md) · **English**

Explore a virtual SIGMA fp2 on your Mac. Rotate the 3D camera, tilt the screen, and practice shooting and playback. The camera menus run on the original firmware you import. No physical camera is required.

**[Download for Mac](https://github.com/mimibumi12/FP2-Emulator/releases/latest)** · [SHA-256 checksum](https://github.com/mimibumi12/FP2-Emulator/releases/latest/download/SHA256SUMS.txt)

Requires a Mac with Apple silicon running macOS 15 or later. The app is locally signed and has not been notarized by Apple.

## Quick start

1. Download and unzip the Mac package, then drag `FP2 Studio.app` into Applications.
2. Download the full FP2 1.01 firmware file, `FP2_V101.BIN`, from [SIGMA](https://www.sigma-global.com/en/support/firmware/fp2/). Firmware is not included.
3. Open the app, click **EN** in the upper right, then click **Choose firmware** and select the BIN file. Once the camera starts, press **MENU** on the back.

**Optional lens**  After startup, choose **Firmware → Import firmware** and select `S-R1840V020.zip` from [Panasonic](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/r1840.html) or the enclosed `4016V020.plf`. Quit and reopen the app to attach the LUMIX S 18–40 mm to the default camera. The camera also works without a lens.

Use **EN / 中文** to switch the simulator interface. Set the camera menu language separately under **SYSTEM**.

## Controls

| Action | How |
| --- | --- |
| Explore the camera | Drag to rotate and scroll to zoom. Drag the screen frame to tilt it or double-click it to see the top and rear together. |
| Take a photo | Click **Scene** to select a test chart or a local image. Hold the shutter for a half-press, then drag to **Press shutter** and release for a full press. |
| Navigate menus | Use the four directions on the rear dial, press the center to confirm, and press **MENU** to go back. |
| Review photos and files | Press Play to review photos. To browse files, open the battery door, press the SD card to eject it, click again to remove it, then click **SD** in the upper right. |
| Inspect accessories | Click the battery or SD card on the left, drag to rotate, and press **Esc** to return. Drag it to its slot and release when it snaps into place. |

FP2 Studio is an unofficial simulator. Simulated live view, exposure, and color cannot be used to evaluate real camera image quality.

[Build and verification guide (Chinese)](docs/BUILD.md) · After building locally, launch `FP2 Studio.app` from the repository root.
